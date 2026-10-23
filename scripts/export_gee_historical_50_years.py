from pathlib import Path

import argparse
import calendar
import re
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone

import ee
import pandas as pd


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------

DEFAULT_START_YEAR = 1976
DEFAULT_END_YEAR = 2025

EXPECTED_GRID_POINTS = 50
EXPECTED_HOURS_PER_DAY = 24

PRECIPITATION_TOLERANCE_MM = -0.001

POLL_SECONDS = 10

GCP_PROJECT = "dolomites-weather-thesis-2026"

GCS_BUCKET = "dolomites-weather-thesis-2026-data"

EXPORT_SCRIPT = Path(
    "scripts/export_gee_era5_daily_period.py"
)

LOCAL_BASE_DIR = Path(
    "data/processed/gee_historical"
)


YEARLY_DESCRIPTION_RE = re.compile(
    r"^era5_dolomites_daily_(\d{4})_01_01_to_(\d{4})_01_01$"
)


# ------------------------------------------------------------
# 2. ARGUMENTUMOK
# ------------------------------------------------------------

def parse_arguments() -> argparse.Namespace:

    parser = argparse.ArgumentParser(
        description=(
            "ERA5 teljes historikus GEE batch export "
            "és validáció."
        )
    )

    parser.add_argument(
        "--start-year",
        type=int,
        default=DEFAULT_START_YEAR,
        help="Első feldolgozandó év. Alapértelmezés: 1976",
    )

    parser.add_argument(
        "--end-year",
        type=int,
        default=DEFAULT_END_YEAR,
        help="Utolsó feldolgozandó év. Alapértelmezés: 2025",
    )

    parser.add_argument(
        "--poll-seconds",
        type=int,
        default=POLL_SECONDS,
        help=(
            "GEE task állapot lekérdezési időköze "
            "másodpercben. Alapértelmezés: 10."
        ),
    )

    return parser.parse_args()


# ------------------------------------------------------------
# 3. SEGÉDFÜGGVÉNYEK
# ------------------------------------------------------------

def validate_year_range(
    start_year: int,
    end_year: int,
) -> None:

    if end_year < start_year:

        raise ValueError(
            "Az end-year nem lehet kisebb "
            "a start-year értékénél."
        )


def get_year_dates(
    year: int,
) -> tuple[str, str]:

    return (
        f"{year}-01-01",
        f"{year + 1}-01-01",
    )


def get_expected_days(
    year: int,
) -> int:

    return (
        366
        if calendar.isleap(year)
        else 365
    )


def get_expected_rows(
    year: int,
) -> int:

    return (
        get_expected_days(year)
        *
        EXPECTED_GRID_POINTS
    )


def get_local_dir(
    year: int,
) -> Path:

    return (
        LOCAL_BASE_DIR
        /
        str(year)
    )


def get_file_pattern(
    year: int,
) -> str:

    return (
        f"era5_dolomites_daily_"
        f"{year}_01_01_to_"
        f"{year + 1}_01_01*.csv"
    )


def get_gcs_pattern(
    year: int,
) -> str:

    return (
        f"gs://{GCS_BUCKET}/"
        f"historical/era5/daily/"
        f"{get_file_pattern(year)}"
    )


def get_task_description(
    year: int,
) -> str:

    return (
        f"era5_dolomites_daily_"
        f"{year}_01_01_to_"
        f"{year + 1}_01_01"
    )


def find_local_files(
    year: int,
) -> list[Path]:

    local_dir = get_local_dir(
        year
    )

    if not local_dir.exists():

        return []

    return sorted(
        local_dir.glob(
            get_file_pattern(year)
        )
    )


# ------------------------------------------------------------
# 4. PARANCS FUTTATÁS
# ------------------------------------------------------------

def run_command(
    command: list[str],
) -> None:

    print()

    print(
        "Futtatás:"
    )

    print(
        "  "
        +
        " ".join(
            str(part)
            for part in command
        ),
        flush=True,
    )

    subprocess.run(
        command,
        check=True,
    )


# ------------------------------------------------------------
# 5. IDŐ FORMÁZÁS
# ------------------------------------------------------------

def format_duration(
    seconds: float | None,
) -> str:

    if seconds is None:

        return "n/a"

    seconds = max(
        0,
        int(
            round(seconds)
        ),
    )

    hours, remainder = divmod(
        seconds,
        3600,
    )

    minutes, seconds = divmod(
        remainder,
        60,
    )

    return (
        f"{hours:02d}:"
        f"{minutes:02d}:"
        f"{seconds:02d}"
    )


# ------------------------------------------------------------
# 6. EARTH ENGINE IDŐBÉLYEGEK
# ------------------------------------------------------------

def parse_ee_time(
    value,
) -> datetime | None:

    if not value:

        return None

    if isinstance(
        value,
        (int, float),
    ):

        return datetime.fromtimestamp(
            value / 1000.0,
            tz=timezone.utc,
        )

    text = str(
        value
    ).strip()

    if not text:

        return None

    try:

        return datetime.fromisoformat(
            text.replace(
                "Z",
                "+00:00",
            )
        )

    except ValueError:

        return None


def meta_get(
    metadata: dict,
    *names,
):

    for name in names:

        if (
            name in metadata
            and metadata[name]
            not in (
                None,
                "",
            )
        ):

            return metadata[name]

    return None


# ------------------------------------------------------------
# 7. EARTH ENGINE OPERATION SEGÉDEK
# ------------------------------------------------------------

def operation_metadata(
    operation: dict,
) -> dict:

    metadata = (
        operation.get(
            "metadata"
        )
        or {}
    )

    if isinstance(
        metadata,
        dict,
    ):

        return metadata

    return {}


def operation_description(
    operation: dict,
) -> str:

    metadata = operation_metadata(
        operation
    )

    return str(
        meta_get(
            metadata,
            "description",
        )
        or ""
    )


def operation_state(
    operation: dict,
) -> str:

    metadata = operation_metadata(
        operation
    )

    state = str(
        meta_get(
            metadata,
            "state",
        )
        or "UNKNOWN"
    ).upper()

    aliases = {
        "READY": "PENDING",
        "COMPLETED": "SUCCEEDED",
        "CANCEL_REQUESTED": "CANCELLING",
    }

    return aliases.get(
        state,
        state,
    )


def operation_start_time(
    operation: dict,
) -> datetime | None:

    metadata = operation_metadata(
        operation
    )

    return parse_ee_time(
        meta_get(
            metadata,
            "start_time",
            "startTime",
            "start_timestamp_ms",
            "startTimestampMs",
        )
    )


def operation_create_time(
    operation: dict,
) -> datetime | None:

    metadata = operation_metadata(
        operation
    )

    return parse_ee_time(
        meta_get(
            metadata,
            "create_time",
            "createTime",
            "creation_timestamp_ms",
            "creationTimestampMs",
        )
    )


def operation_end_time(
    operation: dict,
) -> datetime | None:

    metadata = operation_metadata(
        operation
    )

    return parse_ee_time(
        meta_get(
            metadata,
            "end_time",
            "endTime",
            "completion_timestamp_ms",
            "completionTimestampMs",
        )
    )


def operation_error_message(
    operation: dict,
) -> str:

    error = (
        operation.get(
            "error"
        )
        or {}
    )

    if (
        isinstance(
            error,
            dict,
        )
        and error.get(
            "message"
        )
    ):

        return str(
            error["message"]
        )

    metadata = operation_metadata(
        operation
    )

    return str(
        meta_get(
            metadata,
            "error_message",
            "errorMessage",
        )
        or "Ismeretlen hiba"
    )


def operation_name(
    operation: dict,
) -> str:

    return str(
        operation.get(
            "name"
        )
        or ""
    )


def operation_sort_time(
    operation: dict,
) -> datetime:

    return (
        operation_create_time(
            operation
        )
        or operation_start_time(
            operation
        )
        or datetime(
            1970,
            1,
            1,
            tzinfo=timezone.utc,
        )
    )


# ------------------------------------------------------------
# 8. EARTH ENGINE INICIALIZÁLÁS
# ------------------------------------------------------------

def initialize_earth_engine() -> None:

    print(
        "Google Earth Engine inicializálása..."
    )

    ee.Initialize(
        project=GCP_PROJECT
    )

    print(
        "Google Earth Engine kapcsolat: OK"
    )


# ------------------------------------------------------------
# 9. EARTH ENGINE TASK LISTA
# ------------------------------------------------------------

def list_operations() -> list[dict]:

    operations = (
        ee.data.listOperations()
    )

    if isinstance(
        operations,
        list,
    ):

        return operations

    return []


def find_matching_operations(
    description: str,
) -> list[dict]:

    matches = [
        operation
        for operation
        in list_operations()
        if operation_description(
            operation
        )
        == description
    ]

    return sorted(
        matches,
        key=operation_sort_time,
        reverse=True,
    )


def find_best_operation(
    description: str,
) -> dict | None:

    matches = (
        find_matching_operations(
            description
        )
    )

    active_states = {
        "PENDING",
        "RUNNING",
        "CANCELLING",
    }

    active = [
        operation
        for operation
        in matches
        if operation_state(
            operation
        )
        in active_states
    ]

    if active:

        return active[0]

    if matches:

        return matches[0]

    return None


# ------------------------------------------------------------
# 10. KORÁBBI FUTÁSIDŐK
# ------------------------------------------------------------

def get_successful_yearly_durations() -> list[float]:

    durations = []

    for operation in list_operations():

        description = operation_description(
            operation
        )

        match = YEARLY_DESCRIPTION_RE.match(
            description
        )

        if not match:

            continue

        if operation_state(
            operation
        ) != "SUCCEEDED":

            continue

        start = operation_start_time(
            operation
        )

        end = operation_end_time(
            operation
        )

        if (
            start
            and end
            and end > start
        ):

            durations.append(
                (
                    end
                    -
                    start
                ).total_seconds()
            )

    return durations


def get_median_export_duration() -> tuple[
    float | None,
    int,
]:

    durations = (
        get_successful_yearly_durations()
    )

    if not durations:

        return (
            None,
            0,
        )

    return (
        float(
            statistics.median(
                durations
            )
        ),
        len(
            durations
        ),
    )


# ------------------------------------------------------------
# 11. GCS ELLENŐRZÉS
# ------------------------------------------------------------

def gcs_year_exists(
    year: int,
) -> bool:

    result = subprocess.run(
        [
            "gcloud",
            "storage",
            "ls",
            get_gcs_pattern(
                year
            ),
        ],
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:

        return False

    return any(
        line.strip().endswith(
            ".csv"
        )
        for line
        in result.stdout.splitlines()
    )


# ------------------------------------------------------------
# 12. ÚJ GEE EXPORT INDÍTÁSA
# ------------------------------------------------------------

def start_new_export(
    year: int,
) -> None:

    (
        start_date,
        end_date,
    ) = get_year_dates(
        year
    )

    print()

    print(
        "============================================"
    )

    print(
        f"ÚJ GEE EXPORT INDÍTÁSA: {year}"
    )

    print(
        "============================================"
    )

    # FONTOS:
    #
    # NINCS --wait.
    #
    # A gyermek script csak elindítja a GEE taskot,
    # majd ez a batch script veszi át a monitorozást.

    command = [
        sys.executable,
        str(
            EXPORT_SCRIPT
        ),
        "--start-date",
        start_date,
        "--end-date",
        end_date,
    ]

    run_command(
        command
    )


# ------------------------------------------------------------
# 13. ÚJ TASK MEGJELENÉSÉNEK MEGVÁRÁSA
# ------------------------------------------------------------

def wait_for_operation_to_appear(
    description: str,
    timeout_seconds: int = 90,
) -> dict:

    deadline = (
        time.monotonic()
        +
        timeout_seconds
    )

    while (
        time.monotonic()
        <
        deadline
    ):

        operation = (
            find_best_operation(
                description
            )
        )

        if operation is not None:

            return operation

        time.sleep(
            2
        )

    raise RuntimeError(
        "Az új Earth Engine task "
        f"nem jelent meg {timeout_seconds} "
        "másodpercen belül: "
        f"{description}"
    )


# ------------------------------------------------------------
# 14. GEE FUTÁS BECSÜLT PROGRESS
# ------------------------------------------------------------

def estimate_task_progress(
    elapsed: float,
    median_duration: float | None,
) -> tuple[str, str]:

    if (
        not median_duration
        or median_duration <= 0
    ):

        return (
            "n/a",
            "n/a",
        )

    ratio = (
        elapsed
        /
        median_duration
    )

    if ratio < 1:

        percent = min(
            99.0,
            ratio * 100.0,
        )

        remaining = max(
            0.0,
            median_duration
            -
            elapsed,
        )

        return (
            f"~{percent:5.1f}%",
            "~"
            +
            format_duration(
                remaining
            ),
        )

    return (
        ">~100%",
        "medián idő túllépve",
    )


# ------------------------------------------------------------
# 15. GEE TASK MONITOROZÁSA
# ------------------------------------------------------------

def wait_for_operation(
    operation: dict,
    year: int,
    year_index: int,
    total_years: int,
    completed_years: int,
    batch_started_monotonic: float,
    median_duration: float | None,
    timing_sample_count: int,
    poll_seconds: int,
) -> None:

    name = operation_name(
        operation
    )

    if not name:

        raise RuntimeError(
            f"{year}: "
            "a GEE operation name hiányzik."
        )

    print()

    print(
        "Earth Engine export figyelése"
    )

    print(
        f"Task: "
        f"{name.split('/')[-1]}"
    )

    if median_duration:

        print(
            f"ETA alap: "
            f"{timing_sample_count} "
            "korábbi sikeres éves export "
            "mediánja = "
            f"{format_duration(median_duration)}"
        )

    else:

        print(
            "ETA alap: még nincs használható "
            "korábbi időminta."
        )

    print()

    while True:

        operation = (
            ee.data.getOperation(
                name
            )
        )

        state = operation_state(
            operation
        )

        now = datetime.now(
            timezone.utc
        )

        start = operation_start_time(
            operation
        )

        created = operation_create_time(
            operation
        )

        reference = (
            start
            or created
        )

        elapsed = (
            (
                now
                -
                reference
            ).total_seconds()
            if reference
            else None
        )

        batch_elapsed = (
            time.monotonic()
            -
            batch_started_monotonic
        )

        exact_batch_percent = (
            completed_years
            /
            total_years
            *
            100.0
        )

        (
            stage_percent,
            task_eta,
        ) = estimate_task_progress(
            elapsed
            or 0.0,
            median_duration,
        )

        print(
            f"[{year_index:02d}/{total_years:02d} | "
            f"{exact_batch_percent:5.1f}% év kész] "
            f"{year} | "
            f"GEE={state:<10} | "
            f"eltelt={format_duration(elapsed)} | "
            f"becsült export={stage_percent} | "
            f"becsült hátra={task_eta} | "
            f"batch eltelt="
            f"{format_duration(batch_elapsed)}",
            flush=True,
        )

        if state == "SUCCEEDED":

            print()

            print(
                f"{year}: "
                "GEE EXPORT SIKERES ✅"
            )

            return

        if state in {
            "FAILED",
            "CANCELLED",
        }:

            raise RuntimeError(
                f"{year}: "
                "Earth Engine export sikertelen "
                f"({state}): "
                f"{operation_error_message(operation)}"
            )

        time.sleep(
            poll_seconds
        )


# ------------------------------------------------------------
# 16. GCS → LOCAL
# ------------------------------------------------------------

def download_year(
    year: int,
) -> None:

    local_dir = get_local_dir(
        year
    )

    local_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    print()

    print(
        "--------------------------------------------"
    )

    print(
        f"GCS → LOCAL LETÖLTÉS: {year}"
    )

    print(
        "--------------------------------------------"
    )

    run_command(
        [
            "gcloud",
            "storage",
            "cp",
            get_gcs_pattern(
                year
            ),
            str(
                local_dir
            )
            + "/",
        ]
    )


# ------------------------------------------------------------
# 17. ÉVES VALIDÁCIÓ
# ------------------------------------------------------------

def validate_local_year(
    year: int,
    files: list[Path],
) -> None:

    if not files:

        raise FileNotFoundError(
            f"{year}: "
            "nem található helyi CSV fájl."
        )

    print()

    print(
        f"{year}: "
        f"{len(files)} CSV fájl validálása..."
    )

    required_columns = [
        "date",
        "latitude",
        "longitude",
        "avg_temp_c",
        "min_temp_c",
        "max_temp_c",
        "daily_precipitation_mm",
        "avg_wind_speed_10m",
        "max_wind_speed_10m",
        "avg_u10",
        "avg_v10",
        "avg_surface_pressure_pa",
        "hour_count",
    ]

    frames = []

    for file in files:

        df_part = pd.read_csv(
            file
        )

        missing_columns = [
            column
            for column
            in required_columns
            if column
            not in df_part.columns
        ]

        if missing_columns:

            raise ValueError(
                f"{year}: "
                "hiányzó oszlopok ebben "
                f"a fájlban: {file}\n"
                f"{missing_columns}"
            )

        frames.append(
            df_part[
                required_columns
            ]
        )

    df = pd.concat(
        frames,
        ignore_index=True,
    )

    df["date"] = pd.to_datetime(
        df["date"],
        errors="raise",
    )

    expected_days = (
        get_expected_days(
            year
        )
    )

    expected_rows = (
        get_expected_rows(
            year
        )
    )


    # --------------------------------------------------------
    # Rekordszám
    # --------------------------------------------------------

    if len(df) != expected_rows:

        raise ValueError(
            f"{year}: "
            f"hibás rekordszám: "
            f"{len(df):,}; "
            f"várt: {expected_rows:,}"
        )


    # --------------------------------------------------------
    # Napok
    # --------------------------------------------------------

    unique_days = (
        df["date"]
        .nunique()
    )

    if unique_days != expected_days:

        raise ValueError(
            f"{year}: "
            f"hibás napszám: "
            f"{unique_days}; "
            f"várt: {expected_days}"
        )


    # --------------------------------------------------------
    # Dátumtartomány
    # --------------------------------------------------------

    if (
        df["date"].min()
        !=
        pd.Timestamp(
            f"{year}-01-01"
        )
    ):

        raise ValueError(
            f"{year}: "
            f"hibás első dátum: "
            f"{df['date'].min()}"
        )

    if (
        df["date"].max()
        !=
        pd.Timestamp(
            f"{year}-12-31"
        )
    ):

        raise ValueError(
            f"{year}: "
            f"hibás utolsó dátum: "
            f"{df['date'].max()}"
        )


    # --------------------------------------------------------
    # Rácspontok
    # --------------------------------------------------------

    grid_points = (
        df[
            [
                "latitude",
                "longitude",
            ]
        ]
        .drop_duplicates()
        .shape[0]
    )

    if (
        grid_points
        !=
        EXPECTED_GRID_POINTS
    ):

        raise ValueError(
            f"{year}: "
            f"hibás rácspontszám: "
            f"{grid_points}; "
            f"várt: "
            f"{EXPECTED_GRID_POINTS}"
        )


    # --------------------------------------------------------
    # Napi 50 rekord
    # --------------------------------------------------------

    rows_per_day = (
        df
        .groupby(
            "date"
        )
        .size()
    )

    invalid_days = (
        rows_per_day[
            rows_per_day
            !=
            EXPECTED_GRID_POINTS
        ]
    )

    if not invalid_days.empty:

        raise ValueError(
            f"{year}: "
            "van olyan nap, amely nem pontosan "
            f"{EXPECTED_GRID_POINTS} "
            "rácspontot tartalmaz."
        )


    # --------------------------------------------------------
    # 24 óra / nap
    # --------------------------------------------------------

    invalid_hour_count = (
        df["hour_count"]
        !=
        EXPECTED_HOURS_PER_DAY
    ).sum()

    if invalid_hour_count > 0:

        raise ValueError(
            f"{year}: "
            f"{invalid_hour_count:,} "
            "rekordnál nem 24 "
            "az hour_count."
        )


    # --------------------------------------------------------
    # Duplikációk
    # --------------------------------------------------------

    duplicate_rows = (
        df
        .duplicated(
            subset=[
                "date",
                "latitude",
                "longitude",
            ]
        )
        .sum()
    )

    if duplicate_rows > 0:

        raise ValueError(
            f"{year}: "
            f"{duplicate_rows:,} "
            "duplikált napi "
            "rácspontos rekord."
        )


    # --------------------------------------------------------
    # Hiányzó meteorológiai értékek
    # --------------------------------------------------------

    meteorological_columns = [
        "avg_temp_c",
        "min_temp_c",
        "max_temp_c",
        "daily_precipitation_mm",
        "avg_wind_speed_10m",
        "max_wind_speed_10m",
        "avg_u10",
        "avg_v10",
        "avg_surface_pressure_pa",
    ]

    missing_values = (
        df[
            meteorological_columns
        ]
        .isna()
        .sum()
        .sum()
    )

    if missing_values > 0:

        raise ValueError(
            f"{year}: "
            f"{missing_values:,} "
            "hiányzó meteorológiai érték."
        )


    # --------------------------------------------------------
    # Csapadék numerikus tolerancia
    # --------------------------------------------------------

    negative_precipitation = (
        df[
            "daily_precipitation_mm"
        ]
        < 0
    ).sum()

    significant_negative = (
        df[
            "daily_precipitation_mm"
        ]
        <
        PRECIPITATION_TOLERANCE_MM
    ).sum()

    if significant_negative > 0:

        minimum = (
            df[
                "daily_precipitation_mm"
            ]
            .min()
        )

        raise ValueError(
            f"{year}: "
            f"{significant_negative:,} "
            "érdemi negatív csapadékérték. "
            f"Minimum: "
            f"{minimum:.12f} mm"
        )

    if negative_precipitation > 0:

        minimum = (
            df[
                "daily_precipitation_mm"
            ]
            .min()
        )

        print(
            f"  Megjegyzés: "
            f"{negative_precipitation:,} "
            "apró negatív csapadékérték "
            "numerikus zajként elfogadva."
        )

        print(
            f"  Minimum csapadék: "
            f"{minimum:.12f} mm"
        )


    print(
        f"{year}: "
        "VALIDÁCIÓ SIKERES ✅"
    )

    print(
        f"  Napok: "
        f"{expected_days}"
    )

    print(
        f"  Rácspontok: "
        f"{grid_points}"
    )

    print(
        f"  Rekordok: "
        f"{len(df):,}"
    )


# ------------------------------------------------------------
# 18. EGY ÉV FELDOLGOZÁSA
# ------------------------------------------------------------

def process_year(
    year: int,
    year_index: int,
    total_years: int,
    completed_years: int,
    batch_started_monotonic: float,
    poll_seconds: int,
) -> str:

    print()

    print(
        "############################################"
    )

    print(
        f"[{year_index:02d}/{total_years:02d}] "
        f"ÉV FELDOLGOZÁSA: {year} | "
        f"előtte kész: "
        f"{completed_years / total_years * 100.0:.1f}%"
    )

    print(
        "############################################"
    )


    # --------------------------------------------------------
    # 1. HELYBEN MÁR MEGVAN
    # --------------------------------------------------------

    local_files = find_local_files(
        year
    )

    if local_files:

        print(
            f"{year}: "
            "helyi adat már létezik."
        )

        validate_local_year(
            year,
            local_files,
        )

        print(
            f"{year}: "
            "átugorva. ✅"
        )

        return "skipped_local"


    # --------------------------------------------------------
    # 2. GCS-BEN MÁR MEGVAN
    # --------------------------------------------------------

    if gcs_year_exists(
        year
    ):

        print(
            f"{year}: "
            "az export már megtalálható "
            "GCS-ben."
        )

        print(
            "Új GEE export nem szükséges."
        )

        download_year(
            year
        )

        validate_local_year(
            year,
            find_local_files(
                year
            ),
        )

        return "downloaded_gcs"


    # --------------------------------------------------------
    # 3. VAN MÁR FUTÓ / KORÁBBI TASK?
    # --------------------------------------------------------

    description = (
        get_task_description(
            year
        )
    )

    operation = (
        find_best_operation(
            description
        )
    )

    if operation is not None:

        state = operation_state(
            operation
        )

        if state in {
            "PENDING",
            "RUNNING",
            "CANCELLING",
        }:

            print(
                f"{year}: "
                "már létezik aktív "
                f"GEE task ({state})."
            )

            print(
                "Visszacsatlakozom hozzá, "
                "nem indítok újat. ✅"
            )

        elif state == "SUCCEEDED":

            print(
                f"{year}: "
                "korábbi GEE task már "
                "SUCCEEDED állapotú."
            )

        else:

            print(
                f"{year}: "
                f"korábbi task állapota "
                f"{state}; "
                "új export indul."
            )

            operation = None


    # --------------------------------------------------------
    # 4. NINCS TASK → ÚJ EXPORT
    # --------------------------------------------------------

    if operation is None:

        print(
            f"{year}: "
            "sem helyben, sem GCS-ben "
            "nincs kész adat."
        )

        start_new_export(
            year
        )

        operation = (
            wait_for_operation_to_appear(
                description
            )
        )


    # --------------------------------------------------------
    # 5. TASK MONITOROZÁS
    # --------------------------------------------------------

    state = operation_state(
        operation
    )

    if state != "SUCCEEDED":

        (
            median_duration,
            sample_count,
        ) = get_median_export_duration()

        wait_for_operation(
            operation=operation,
            year=year,
            year_index=year_index,
            total_years=total_years,
            completed_years=completed_years,
            batch_started_monotonic=(
                batch_started_monotonic
            ),
            median_duration=(
                median_duration
            ),
            timing_sample_count=(
                sample_count
            ),
            poll_seconds=(
                poll_seconds
            ),
        )


    # --------------------------------------------------------
    # 6. GCS FÁJL MEGJELENÉSE
    # --------------------------------------------------------

    for attempt in range(
        1,
        13,
    ):

        if gcs_year_exists(
            year
        ):

            break

        print(
            f"{year}: "
            "GCS fájl megjelenésére várok "
            f"({attempt}/12)...",
            flush=True,
        )

        time.sleep(
            5
        )

    else:

        raise FileNotFoundError(
            f"{year}: "
            "sikeres GEE task után sem "
            "található a GCS CSV."
        )


    # --------------------------------------------------------
    # 7. LETÖLTÉS + VALIDÁCIÓ
    # --------------------------------------------------------

    download_year(
        year
    )

    validate_local_year(
        year,
        find_local_files(
            year
        ),
    )

    return "exported_or_resumed"


# ------------------------------------------------------------
# 19. MAIN
# ------------------------------------------------------------

def main() -> None:

    args = parse_arguments()

    validate_year_range(
        args.start_year,
        args.end_year,
    )

    if args.poll_seconds < 2:

        raise ValueError(
            "A --poll-seconds "
            "legalább 2 legyen."
        )


    years = list(
        range(
            args.start_year,
            args.end_year + 1,
        )
    )

    total_years = len(
        years
    )

    total_days = sum(
        get_expected_days(
            year
        )
        for year
        in years
    )

    total_expected_rows = (
        total_days
        *
        EXPECTED_GRID_POINTS
    )

    batch_started_monotonic = (
        time.monotonic()
    )


    print()

    print(
        "============================================"
    )

    print(
        "ERA5 GEE TELJES HISTORIKUS BATCH"
    )

    print(
        "============================================"
    )

    print(
        f"Időszak: "
        f"{args.start_year}–"
        f"{args.end_year}"
    )

    print(
        f"Évek száma: "
        f"{total_years}"
    )

    print(
        f"Összes nap: "
        f"{total_days:,}"
    )

    print(
        f"Várt teljes rekordszám: "
        f"{total_expected_rows:,}"
    )

    print(
        f"GEE státusz frissítés: "
        f"{args.poll_seconds} másodperc"
    )

    print(
        "============================================"
    )


    # --------------------------------------------------------
    # EARTH ENGINE
    # --------------------------------------------------------

    initialize_earth_engine()


    # --------------------------------------------------------
    # KORÁBBI IDŐMINTÁK
    # --------------------------------------------------------

    (
        median_duration,
        sample_count,
    ) = get_median_export_duration()

    if median_duration:

        print()

        print(
            "Korábbi éves GEE exportok alapján:"
        )

        print(
            f"  Időminták száma: "
            f"{sample_count}"
        )

        print(
            f"  Medián futásidő: "
            f"{format_duration(median_duration)}"
        )

        print(
            "Az ETA ebből készül."
        )

        print(
            "Ez becslés, nem a GEE által "
            "jelentett valódi progress."
        )

    else:

        print()

        print(
            "Még nincs használható "
            "GEE időminta."
        )

        print(
            "Az ETA az első sikeres "
            "exportok után javul."
        )


    # --------------------------------------------------------
    # EREDMÉNYEK
    # --------------------------------------------------------

    results = {
        "skipped_local": [],
        "downloaded_gcs": [],
        "exported_or_resumed": [],
    }

    completed_years = 0


    # --------------------------------------------------------
    # 50 ÉV
    # --------------------------------------------------------

    for (
        year_index,
        year,
    ) in enumerate(
        years,
        start=1,
    ):

        result = process_year(
            year=year,
            year_index=year_index,
            total_years=total_years,
            completed_years=completed_years,
            batch_started_monotonic=(
                batch_started_monotonic
            ),
            poll_seconds=(
                args.poll_seconds
            ),
        )

        results[
            result
        ].append(
            year
        )

        completed_years += 1


        # ----------------------------------------------------
        # BATCH PROGRESS
        # ----------------------------------------------------

        batch_elapsed = (
            time.monotonic()
            -
            batch_started_monotonic
        )

        exact_percent = (
            completed_years
            /
            total_years
            *
            100.0
        )

        (
            median_duration,
            sample_count,
        ) = get_median_export_duration()

        remaining_years = (
            total_years
            -
            completed_years
        )

        rough_batch_eta = (
            remaining_years
            *
            median_duration
            if median_duration
            is not None
            else None
        )


        print()

        print(
            "--------------------------------------------"
        )

        print(
            f"BATCH HALADÁS: "
            f"{completed_years}/"
            f"{total_years} év kész | "
            f"{exact_percent:.1f}%"
        )

        print(
            f"Eltelt idő: "
            f"{format_duration(batch_elapsed)}"
        )

        if rough_batch_eta is not None:

            print(
                f"Durva hátralévő idő: "
                f"~{format_duration(rough_batch_eta)} "
                f"({sample_count} "
                "GEE időminta alapján)"
            )

        else:

            print(
                "Durva hátralévő idő: "
                "még nem becsülhető."
            )

        print(
            "--------------------------------------------"
        )


    # --------------------------------------------------------
    # VÉGE
    # --------------------------------------------------------

    batch_elapsed = (
        time.monotonic()
        -
        batch_started_monotonic
    )


    print()

    print(
        "############################################"
    )

    print(
        "TELJES HISTORIKUS BATCH BEFEJEZŐDÖTT"
    )

    print(
        "############################################"
    )

    print(
        f"Teljes időszak: "
        f"{args.start_year}–"
        f"{args.end_year}"
    )

    print(
        f"Évek száma: "
        f"{total_years}"
    )

    print(
        f"Elvárt teljes rekordszám: "
        f"{total_expected_rows:,}"
    )

    print(
        f"Teljes futási idő: "
        f"{format_duration(batch_elapsed)}"
    )

    print(
        f"Helyben már megvolt: "
        f"{len(results['skipped_local'])} év"
    )

    print(
        f"GCS-ből letöltve: "
        f"{len(results['downloaded_gcs'])} év"
    )

    print(
        f"GEE export / visszacsatlakozás: "
        f"{len(results['exported_or_resumed'])} év"
    )

    print()

    print(
        "MINDEN ÉV SIKERESEN VALIDÁLVA. ✅"
    )


# ------------------------------------------------------------
# 20. INDÍTÁS
# ------------------------------------------------------------

if __name__ == "__main__":
    main()