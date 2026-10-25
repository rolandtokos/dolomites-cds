"""
South Tyrol ERA5 precipitation aligned to corrected 09:00 UTC+1 day
===================================================================

Cél
---
A South Tyrol corrected daily precipitation adatokat pontosan ugyanarra
a 24 órás időablakra aggregált ERA5 precipitationnel hasonlítsuk össze.

Corrected station precipitation semantics
-----------------------------------------
Az observation_date = D naphoz tartozó precipitation:

    D-1 09:00 UTC+1
        ->
    D   09:00 UTC+1

Mivel az official dokumentáció fix UTC+1-et ad meg:

    D-1 08:00 UTC
        ->
    D   08:00 UTC

ERA5 hourly semantics
---------------------
Az ERA5 hourly total_precipitation timestamp T értéke az előző egy óra
csapadékát reprezentálja.

Ezért a fizikai:

    D-1 08:00 UTC
        ->
    D   08:00 UTC

intervallumhoz ezek az ERA5 validity timestamp-ek tartoznak:

    D-1 09:00 UTC
    D-1 10:00 UTC
    ...
    D   07:00 UTC
    D   08:00 UTC

Összesen pontosan 24 hourly timestamp.

Earth Engine strategy
---------------------
A lekérést station × month chunkokra bontjuk, hogy elkerüljük az
interactive Earth Engine memory / concurrent aggregation limiteket.

A napi 09->09 aggregáció lokálisan pandasban történik.

Missing-data policy
-------------------
- Ha a 24 hourly timestampből valamelyik teljesen hiányzik, az továbbra is
  hard QC hiba.
- Ha mind a 24 timestamp megvan, de egy vagy több total_precipitation érték
  maszkolt / NaN, akkor az adott napi precipitation NEM kerül imputálásra.
- A napi ERA5 precipitation NaN marad, a hiány dokumentálva lesz, és a futás
  tovább folytatódik.
- A hiányzó ERA5 precipitation értéket soha nem tekintjük automatikusan 0 mm-nek.

Cache
-----
Minden sikeresen feldolgozott station-month külön CSV cache-be kerül.
Így egy megszakadt hosszú futás a már elkészült hónapokat nem tölti le újra.

Output
------
data/processed/stations/south_tyrol/era5_aligned/

    south_tyrol_era5_precipitation_09utc1_<start>_<end>.csv
"""

from __future__ import annotations

import argparse
import calendar
import time
from pathlib import Path

import ee
import pandas as pd

try:
    from tqdm.auto import tqdm
except ImportError as exception:
    raise ImportError(
        "A progress barhoz szükséges a tqdm package.\n"
        "Telepítés:\n"
        "    pip install tqdm"
    ) from exception


# ============================================================
# 1. EARTH ENGINE CONFIGURATION
# ============================================================

GCP_PROJECT = "dolomites-weather-thesis-2026"
GEE_DATASET = "ECMWF/ERA5/HOURLY"
PRECIPITATION_BAND = "total_precipitation"


# ============================================================
# 2. INPUT / OUTPUT
# ============================================================

STATION_METADATA_FILE = Path(
    "data/processed/stations/south_tyrol/"
    "south_tyrol_station_metadata.csv"
)

OUTPUT_DIR = Path(
    "data/processed/stations/south_tyrol/"
    "era5_aligned"
)

CACHE_DIR = OUTPUT_DIR / "cache"


# ============================================================
# 3. FINAL SOUTH TYROL STATIONS
# ============================================================

FINAL_STATION_CODES = [
    "22210MS",
    "41000MS",
    "11400MS",
]

ROLE_MAP = {
    "22210MS": "low",
    "41000MS": "mid",
    "11400MS": "high",
}

ROLE_ORDER = {
    "low": 0,
    "mid": 1,
    "high": 2,
}


# ============================================================
# 4. RETRY CONFIGURATION
# ============================================================

MAX_ATTEMPTS = 5


# ============================================================
# 5. CLI
# ============================================================

def parse_arguments() -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(
        description=(
            "Export South Tyrol ERA5 precipitation aligned "
            "to corrected 09:00 UTC+1 daily observations."
        )
    )

    parser.add_argument(
        "--start-year",
        type=int,
        required=True,
        help="First observation year, inclusive.",
    )

    parser.add_argument(
        "--end-year",
        type=int,
        required=True,
        help="Last observation year, inclusive.",
    )

    parser.add_argument(
        "--force-refresh",
        action="store_true",
        help=(
            "Ignore monthly cache files and query "
            "Earth Engine again."
        ),
    )

    return parser.parse_args()


# ============================================================
# 6. EARTH ENGINE INITIALIZATION
# ============================================================

def initialize_earth_engine() -> None:
    """Initialize Earth Engine with the thesis GCP project."""

    print(
        f"Initializing Earth Engine "
        f"with project: {GCP_PROJECT}"
    )

    ee.Initialize(project=GCP_PROJECT)


# ============================================================
# 7. GRID-ID PARSING
# ============================================================

def parse_grid_id(grid_id: str) -> tuple[float, float]:
    """
    Parse an ERA5 grid id.

    Example:
        46.75_11.25 -> (46.75, 11.25)
    """

    parts = str(grid_id).split("_")

    if len(parts) != 2:
        raise ValueError(
            f"Invalid ERA5 grid ID: {grid_id}"
        )

    latitude = float(parts[0])
    longitude = float(parts[1])

    return latitude, longitude


# ============================================================
# 8. LOAD FINAL STATION METADATA
# ============================================================

def load_station_metadata() -> pd.DataFrame:
    """Load and order the three final South Tyrol stations."""

    if not STATION_METADATA_FILE.exists():
        raise FileNotFoundError(
            f"Station metadata not found:\n"
            f"{STATION_METADATA_FILE}"
        )

    metadata = pd.read_csv(STATION_METADATA_FILE)

    required_columns = {
        "station_code",
        "station_name_de",
        "nearest_era5_grid_id",
    }

    missing_columns = (
        required_columns
        - set(metadata.columns)
    )

    if missing_columns:
        raise RuntimeError(
            "Missing station metadata columns: "
            f"{sorted(missing_columns)}"
        )

    metadata = metadata[
        metadata["station_code"].isin(
            FINAL_STATION_CODES
        )
    ].copy()

    missing_stations = (
        set(FINAL_STATION_CODES)
        - set(metadata["station_code"])
    )

    if missing_stations:
        raise RuntimeError(
            "Missing final stations: "
            f"{sorted(missing_stations)}"
        )

    metadata["validation_role"] = (
        metadata["station_code"].map(ROLE_MAP)
    )

    metadata["_role_order"] = (
        metadata["validation_role"].map(ROLE_ORDER)
    )

    metadata = (
        metadata
        .sort_values("_role_order")
        .drop(columns=["_role_order"])
        .reset_index(drop=True)
    )

    return metadata


# ============================================================
# 9. ERA5 NATIVE SCALE
# ============================================================

def get_native_scale() -> float:
    """Read the nominal scale of the ERA5 precipitation band."""

    image = ee.Image(
        ee.ImageCollection(GEE_DATASET)
        .filterDate(
            "2025-01-01",
            "2025-01-02",
        )
        .first()
    )

    scale = (
        image
        .select(PRECIPITATION_BAND)
        .projection()
        .nominalScale()
        .getInfo()
    )

    return float(scale)


# ============================================================
# 10. RETRYABLE EARTH ENGINE REQUEST
# ============================================================

def get_info_with_retry(
    ee_object,
    description: str,
):
    """
    Execute a small interactive Earth Engine request.

    Structural errors are not retried because waiting will not fix them.
    Temporary backend/network errors use exponential backoff.
    """

    structural_errors = [
        "User memory limit exceeded",
        "Too many concurrent aggregations",
    ]

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return ee_object.getInfo()

        except Exception as exception:
            message = str(exception)

            if any(
                text in message
                for text in structural_errors
            ):
                raise

            if attempt == MAX_ATTEMPTS:
                raise

            wait_seconds = 2 ** (attempt - 1)

            tqdm.write(
                f"Temporary Earth Engine error during "
                f"{description}. "
                f"Retry {attempt}/{MAX_ATTEMPTS} "
                f"after {wait_seconds}s..."
            )

            time.sleep(wait_seconds)


# ============================================================
# 11. MONTH DATE RANGE
# ============================================================

def get_month_date_range(
    year: int,
    month: int,
) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Return first and last observation date of a calendar month."""

    last_day = calendar.monthrange(
        year,
        month,
    )[1]

    start = pd.Timestamp(
        year=year,
        month=month,
        day=1,
    )

    end = pd.Timestamp(
        year=year,
        month=month,
        day=last_day,
    )

    return start, end


# ============================================================
# 12. BUILD MONTHLY HOURLY COLLECTION
# ============================================================

def build_hourly_collection(
    year: int,
    month: int,
) -> ee.ImageCollection:
    """
    Build the hourly ERA5 collection required for one observation month.

    Example: January 2025 observation dates need ERA5 validity timestamps
    from 2024-12-31 09:00 UTC through 2025-01-31 08:00 UTC.

    Earth Engine filterDate() is start-inclusive / end-exclusive.
    """

    month_start = ee.Date.fromYMD(
        year,
        month,
        1,
    )

    if month == 12:
        next_month_start = ee.Date.fromYMD(
            year + 1,
            1,
            1,
        )
    else:
        next_month_start = ee.Date.fromYMD(
            year,
            month + 1,
            1,
        )

    filter_start = (
        month_start
        .advance(-1, "day")
        .advance(9, "hour")
    )

    # End-exclusive. Example January:
    # 2025-01-31 09:00 UTC is excluded, so the last selected
    # validity timestamp is 2025-01-31 08:00 UTC.
    filter_end = (
        next_month_start
        .advance(-1, "day")
        .advance(9, "hour")
    )

    return (
        ee.ImageCollection(GEE_DATASET)
        .filterDate(
            filter_start,
            filter_end,
        )
        .select(PRECIPITATION_BAND)
        .sort("system:time_start")
    )


# ============================================================
# 13. DOWNLOAD ONE STATION × MONTH
# ============================================================

def download_station_month_hourly(
    station: pd.Series,
    year: int,
    month: int,
    native_scale: float,
) -> pd.DataFrame:
    """
    Download one station-gridpoint × month of ERA5 hourly precipitation.

    No daily reduction happens inside Earth Engine.
    """

    station_code = station["station_code"]
    grid_id = station["nearest_era5_grid_id"]

    (
        grid_latitude,
        grid_longitude,
    ) = parse_grid_id(grid_id)

    point = ee.Geometry.Point(
        [
            grid_longitude,
            grid_latitude,
        ]
    )

    collection = build_hourly_collection(
        year=year,
        month=month,
    )

    region = collection.getRegion(
        geometry=point,
        scale=native_scale,
    )

    raw = get_info_with_retry(
        region,
        description=(
            f"{station_code} "
            f"{year}-{month:02d}"
        ),
    )

    if raw is None or len(raw) < 2:
        raise RuntimeError(
            f"{station_code} "
            f"{year}-{month:02d}: "
            f"no hourly data returned."
        )

    columns = raw[0]

    dataframe = pd.DataFrame(
        raw[1:],
        columns=columns,
    )

    required_columns = {
        "time",
        PRECIPITATION_BAND,
    }

    missing_columns = (
        required_columns
        - set(dataframe.columns)
    )

    if missing_columns:
        raise RuntimeError(
            f"{station_code} "
            f"{year}-{month:02d}: "
            f"missing getRegion columns: "
            f"{sorted(missing_columns)}"
        )

    dataframe["timestamp_utc"] = pd.to_datetime(
        dataframe["time"],
        unit="ms",
        utc=True,
        errors="coerce",
    )

    dataframe["precipitation_m"] = pd.to_numeric(
        dataframe[PRECIPITATION_BAND],
        errors="coerce",
    )

    dataframe["station_code"] = station_code
    dataframe["station_name"] = station["station_name_de"]
    dataframe["validation_role"] = station["validation_role"]
    dataframe["era5_grid_id"] = grid_id
    dataframe["expected_grid_latitude"] = grid_latitude
    dataframe["expected_grid_longitude"] = grid_longitude

    return dataframe[
        [
            "station_code",
            "station_name",
            "validation_role",
            "era5_grid_id",
            "expected_grid_latitude",
            "expected_grid_longitude",
            "timestamp_utc",
            "precipitation_m",
        ]
    ].copy()


# ============================================================
# 14. HOURLY -> OBSERVATION DAY
# ============================================================

def aggregate_station_month(
    hourly: pd.DataFrame,
    year: int,
    month: int,
) -> pd.DataFrame:
    """
    Aggregate one station-month to corrected South Tyrol precipitation days.

    ERA5 validity timestamps belonging to observation_date D:

        D-1 09:00 UTC ... D 08:00 UTC

    Convenient grouping rule:

        observation_date = date(timestamp_utc + 15 hours)
    """

    data = hourly.copy()

    if data["timestamp_utc"].isna().any():
        raise RuntimeError(
            f"{year}-{month:02d}: invalid hourly timestamps."
        )

    duplicate_timestamps = data[
        "timestamp_utc"
    ].duplicated(keep=False)

    if duplicate_timestamps.any():
        raise RuntimeError(
            f"{year}-{month:02d}: duplicate ERA5 hourly timestamps."
        )

    data["observation_date"] = (
        data["timestamp_utc"]
        + pd.Timedelta(hours=15)
    ).dt.date

    data["observation_date"] = pd.to_datetime(
        data["observation_date"]
    )

    (
        month_start,
        month_end,
    ) = get_month_date_range(
        year,
        month,
    )

    data = data[
        data["observation_date"].between(
            month_start,
            month_end,
        )
    ].copy()

    grouped = (
        data
        .groupby(
            [
                "station_code",
                "station_name",
                "validation_role",
                "era5_grid_id",
                "expected_grid_latitude",
                "expected_grid_longitude",
                "observation_date",
            ],
            as_index=False,
        )
        .agg(
            hour_count=(
                "timestamp_utc",
                "size",
            ),
            precipitation_value_count=(
                "precipitation_m",
                "count",
            ),
            precipitation_sum_m=(
                "precipitation_m",
                lambda values: values.sum(
                    min_count=24
                ),
            ),
            first_era5_timestamp_utc=(
                "timestamp_utc",
                "min",
            ),
            last_era5_timestamp_utc=(
                "timestamp_utc",
                "max",
            ),
        )
    )

    grouped["era5_precipitation_09utc1_mm"] = (
        grouped["precipitation_sum_m"]
        * 1000.0
    )

    # --------------------------------------------------------
    # Missing-data diagnostics.
    # --------------------------------------------------------

    grouped["missing_precipitation_hour_count"] = (
        24
        - grouped["precipitation_value_count"]
    )

    grouped["precipitation_day_complete"] = (
        grouped["precipitation_value_count"]
        == 24
    )

    # --------------------------------------------------------
    # ERA5 validity-time filter interval.
    # --------------------------------------------------------

    grouped["era5_filter_start_utc"] = (
        grouped["observation_date"]
        - pd.Timedelta(days=1)
        + pd.Timedelta(hours=9)
    )

    grouped["era5_filter_end_utc"] = (
        grouped["observation_date"]
        + pd.Timedelta(hours=9)
    )

    # --------------------------------------------------------
    # Physical accumulation interval represented by the ERA5
    # hourly validity timestamps.
    # --------------------------------------------------------

    grouped["physical_interval_start_utc"] = (
        grouped["observation_date"]
        - pd.Timedelta(days=1)
        + pd.Timedelta(hours=8)
    )

    grouped["physical_interval_end_utc"] = (
        grouped["observation_date"]
        + pd.Timedelta(hours=8)
    )

    return grouped


# ============================================================
# 15. MONTH QC
# ============================================================

def validate_station_month(
    dataframe: pd.DataFrame,
    station_code: str,
    year: int,
    month: int,
) -> None:
    """
    Validate one station-month.

    Timeline completeness remains strict.
    Missing precipitation pixel values are documented but not fatal.
    """

    expected_days = calendar.monthrange(
        year,
        month,
    )[1]

    if len(dataframe) != expected_days:
        raise RuntimeError(
            f"{station_code} "
            f"{year}-{month:02d}: "
            f"expected {expected_days} daily rows, "
            f"got {len(dataframe)}."
        )

    invalid_hours = dataframe[
        dataframe["hour_count"] != 24
    ]

    if not invalid_hours.empty:
        raise RuntimeError(
            f"{station_code} "
            f"{year}-{month:02d}: "
            f"day found with hour_count != 24."
        )

    duplicates = dataframe[
        [
            "station_code",
            "observation_date",
        ]
    ].duplicated(keep=False)

    if duplicates.any():
        raise RuntimeError(
            f"{station_code} "
            f"{year}-{month:02d}: "
            f"duplicate station-date rows."
        )

    incomplete = dataframe[
        dataframe["precipitation_value_count"] != 24
    ]

    if not incomplete.empty:
        dates = ", ".join(
            pd.to_datetime(
                incomplete["observation_date"]
            )
            .dt.strftime("%Y-%m-%d")
            .tolist()
        )

        # Every incomplete daily precipitation total MUST remain NaN.
        if incomplete[
            "era5_precipitation_09utc1_mm"
        ].notna().any():
            raise RuntimeError(
                f"{station_code} "
                f"{year}-{month:02d}: "
                f"incomplete hourly precipitation produced "
                f"a non-NaN daily total."
            )

        tqdm.write(
            f"⚠️ {station_code} "
            f"{year}-{month:02d}: "
            f"{len(incomplete)} daily row(s) contain "
            f"missing hourly ERA5 precipitation values. "
            f"Daily precipitation kept as NaN. "
            f"Dates: {dates}"
        )


# ============================================================
# 16. CACHE PATH
# ============================================================

def get_cache_file(
    station_code: str,
    year: int,
    month: int,
) -> Path:
    """Return the monthly cache path."""

    return (
        CACHE_DIR
        / (
            f"{station_code}_"
            f"{year}_"
            f"{month:02d}.csv"
        )
    )


# ============================================================
# 17. SAVE MONTH CACHE
# ============================================================

def save_month_cache(
    dataframe: pd.DataFrame,
    path: Path,
) -> None:
    """Save one validated station-month to cache."""

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    dataframe.to_csv(
        path,
        index=False,
    )


# ============================================================
# 18. LOAD / UPGRADE MONTH CACHE
# ============================================================

def load_month_cache(path: Path) -> pd.DataFrame:
    """
    Load a cached month and make older cache files compatible.

    Older cache files were created before the explicit columns:

        missing_precipitation_hour_count
        precipitation_day_complete

    were added. They are reconstructed from precipitation_value_count.
    """

    dataframe = pd.read_csv(path)

    date_columns = [
        "observation_date",
        "era5_filter_start_utc",
        "era5_filter_end_utc",
        "physical_interval_start_utc",
        "physical_interval_end_utc",
    ]

    utc_date_columns = [
        "first_era5_timestamp_utc",
        "last_era5_timestamp_utc",
    ]

    for column in date_columns:
        if column in dataframe.columns:
            dataframe[column] = pd.to_datetime(
                dataframe[column],
                errors="coerce",
            )

    for column in utc_date_columns:
        if column in dataframe.columns:
            dataframe[column] = pd.to_datetime(
                dataframe[column],
                errors="coerce",
                utc=True,
            )

    numeric_columns = [
        "hour_count",
        "precipitation_value_count",
        "precipitation_sum_m",
        "era5_precipitation_09utc1_mm",
        "expected_grid_latitude",
        "expected_grid_longitude",
    ]

    for column in numeric_columns:
        if column in dataframe.columns:
            dataframe[column] = pd.to_numeric(
                dataframe[column],
                errors="coerce",
            )

    if "precipitation_value_count" not in dataframe.columns:
        raise RuntimeError(
            f"Cache missing precipitation_value_count: {path}"
        )

    dataframe["missing_precipitation_hour_count"] = (
        24
        - dataframe["precipitation_value_count"]
    )

    dataframe["precipitation_day_complete"] = (
        dataframe["precipitation_value_count"]
        == 24
    )

    return dataframe


# ============================================================
# 19. YEAR QC
# ============================================================

def validate_year(
    dataframe: pd.DataFrame,
    year: int,
) -> None:
    """
    Final QC after combining all three stations for a year.

    Missing precipitation pixel values are allowed only as explicit NaN
    daily totals. Missing hourly timestamps are not allowed.
    """

    expected_days = (
        pd.Timestamp(
            year=year + 1,
            month=1,
            day=1,
        )
        - pd.Timestamp(
            year=year,
            month=1,
            day=1,
        )
    ).days

    expected_rows = (
        expected_days
        * len(FINAL_STATION_CODES)
    )

    if len(dataframe) != expected_rows:
        raise RuntimeError(
            f"{year}: expected "
            f"{expected_rows} daily rows, "
            f"got {len(dataframe)}."
        )

    invalid_hour_rows = dataframe[
        dataframe["hour_count"] != 24
    ]

    if not invalid_hour_rows.empty:
        raise RuntimeError(
            f"{year}: hour_count QC failed."
        )

    duplicates = dataframe[
        [
            "station_code",
            "observation_date",
        ]
    ].duplicated(keep=False)

    if duplicates.any():
        raise RuntimeError(
            f"{year}: duplicate station-date rows."
        )

    incomplete = dataframe[
        dataframe["precipitation_value_count"] != 24
    ]

    if not incomplete.empty:
        if incomplete[
            "era5_precipitation_09utc1_mm"
        ].notna().any():
            raise RuntimeError(
                f"{year}: incomplete precipitation day "
                f"contains a non-NaN daily total."
            )

        tqdm.write(
            f"{year}: ⚠️ "
            f"{len(incomplete)} station-day row(s) have "
            f"incomplete ERA5 precipitation coverage "
            f"and are retained as NaN."
        )


# ============================================================
# 20. MAIN
# ============================================================

def main() -> None:
    """Run the complete monthly-chunk ERA5 precipitation export."""

    args = parse_arguments()

    if args.end_year < args.start_year:
        raise ValueError(
            "--end-year must be >= --start-year"
        )

    print()
    print("=" * 100)
    print(
        "SOUTH TYROL ERA5 PRECIPITATION — "
        "09:00 UTC+1 ALIGNED"
    )
    print("=" * 100)

    print(
        f"Years: "
        f"{args.start_year} -> {args.end_year}"
    )

    print()
    print("Official station interval:")
    print(
        "  previous day 09:00 UTC+1 "
        "-> current day 09:00 UTC+1"
    )

    print("Physical UTC interval:")
    print(
        "  previous day 08:00 UTC "
        "-> current day 08:00 UTC"
    )

    print("ERA5 validity timestamps:")
    print(
        "  previous day 09:00 UTC "
        "-> current day 08:00 UTC"
    )

    # ========================================================
    # 21. INITIALIZATION
    # ========================================================

    initialize_earth_engine()

    metadata = load_station_metadata()
    native_scale = get_native_scale()

    print(
        f"ERA5 native nominal scale: "
        f"{native_scale:.2f} m"
    )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    CACHE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    year_count = (
        args.end_year
        - args.start_year
        + 1
    )

    total_chunks = (
        year_count
        * len(metadata)
        * 12
    )

    print()
    print(
        f"Total monthly chunks: "
        f"{total_chunks}"
    )
    print(
        f"Cache: {CACHE_DIR}"
    )
    print()

    all_year_frames: list[pd.DataFrame] = []

    # ========================================================
    # 22. GLOBAL PROGRESS BAR
    # ========================================================

    with tqdm(
        total=total_chunks,
        desc="ERA5 precipitation",
        unit="chunk",
        dynamic_ncols=True,
        smoothing=0.1,
    ) as progress:

        # ====================================================
        # 23. YEAR LOOP
        # ====================================================

        for year in range(
            args.start_year,
            args.end_year + 1,
        ):

            year_station_frames: list[pd.DataFrame] = []

            # =================================================
            # 24. STATION LOOP
            # =================================================

            for _, station in metadata.iterrows():

                station_code = station["station_code"]
                station_month_frames: list[pd.DataFrame] = []

                # =============================================
                # 25. MONTH LOOP
                # =============================================

                for month in range(1, 13):

                    progress.set_postfix_str(
                        (
                            f"{year}-{month:02d} | "
                            f"{station_code}"
                        ),
                        refresh=True,
                    )

                    cache_file = get_cache_file(
                        station_code=station_code,
                        year=year,
                        month=month,
                    )

                    # -----------------------------------------
                    # CACHE HIT
                    # -----------------------------------------

                    if (
                        cache_file.exists()
                        and not args.force_refresh
                    ):

                        daily = load_month_cache(
                            cache_file
                        )

                        validate_station_month(
                            dataframe=daily,
                            station_code=station_code,
                            year=year,
                            month=month,
                        )

                        station_month_frames.append(
                            daily
                        )

                        progress.update(1)
                        continue

                    # -----------------------------------------
                    # EARTH ENGINE QUERY
                    # -----------------------------------------

                    hourly = download_station_month_hourly(
                        station=station,
                        year=year,
                        month=month,
                        native_scale=native_scale,
                    )

                    daily = aggregate_station_month(
                        hourly=hourly,
                        year=year,
                        month=month,
                    )

                    validate_station_month(
                        dataframe=daily,
                        station_code=station_code,
                        year=year,
                        month=month,
                    )

                    # Save even when a daily precipitation total is NaN.
                    # This is a valid, documented source-data gap.
                    save_month_cache(
                        dataframe=daily,
                        path=cache_file,
                    )

                    station_month_frames.append(
                        daily
                    )

                    progress.update(1)

                # =============================================
                # 26. COMPLETE STATION-YEAR
                # =============================================

                station_year = pd.concat(
                    station_month_frames,
                    ignore_index=True,
                )

                station_year = (
                    station_year
                    .sort_values("observation_date")
                    .reset_index(drop=True)
                )

                year_station_frames.append(
                    station_year
                )

            # =================================================
            # 27. COMPLETE YEAR QC
            # =================================================

            year_data = pd.concat(
                year_station_frames,
                ignore_index=True,
            )

            validate_year(
                dataframe=year_data,
                year=year,
            )

            incomplete_count = int(
                (
                    year_data[
                        "precipitation_value_count"
                    ]
                    != 24
                ).sum()
            )

            if incomplete_count == 0:
                tqdm.write(
                    f"{year}: QC passed ✅ "
                    f"({len(year_data):,} daily rows)"
                )
            else:
                tqdm.write(
                    f"{year}: QC passed with "
                    f"{incomplete_count} documented "
                    f"incomplete station-day row(s) ⚠️ "
                    f"({len(year_data):,} daily rows)"
                )

            all_year_frames.append(
                year_data
            )

    # ========================================================
    # 28. FINAL CONCAT
    # ========================================================

    result = pd.concat(
        all_year_frames,
        ignore_index=True,
    )

    result = (
        result
        .sort_values(
            [
                "station_code",
                "observation_date",
            ]
        )
        .reset_index(drop=True)
    )

    # ========================================================
    # 29. GLOBAL QC / DIAGNOSTICS
    # ========================================================

    duplicate_rows = int(
        result[
            [
                "station_code",
                "observation_date",
            ]
        ]
        .duplicated(keep=False)
        .sum()
    )

    invalid_hour_rows = int(
        (
            result["hour_count"] != 24
        ).sum()
    )

    invalid_precip_value_rows = int(
        (
            result[
                "precipitation_value_count"
            ]
            != 24
        ).sum()
    )

    incomplete_daily_precipitation = result[
        result[
            "precipitation_value_count"
        ]
        != 24
    ].copy()

    negative = result[
        result[
            "era5_precipitation_09utc1_mm"
        ]
        < 0
    ]

    # ========================================================
    # 30. SAVE FINAL OUTPUT
    # ========================================================

    output_file = (
        OUTPUT_DIR
        / (
            "south_tyrol_era5_precipitation_09utc1_"
            f"{args.start_year}_{args.end_year}.csv"
        )
    )

    result.to_csv(
        output_file,
        index=False,
    )

    # ========================================================
    # 31. FINAL SUMMARY
    # ========================================================

    print()
    print("=" * 100)
    print("EXPORT SUMMARY")
    print("=" * 100)

    print(
        f"Rows: "
        f"{len(result):,}"
    )

    print(
        f"Stations: "
        f"{result['station_code'].nunique()}"
    )

    print(
        f"First observation date: "
        f"{result['observation_date'].min().date()}"
    )

    print(
        f"Last observation date:  "
        f"{result['observation_date'].max().date()}"
    )

    print(
        f"Duplicate station-date rows: "
        f"{duplicate_rows}"
    )

    print(
        f"Rows with hour_count != 24: "
        f"{invalid_hour_rows}"
    )

    print(
        "Rows with precipitation_value_count != 24: "
        f"{invalid_precip_value_rows}"
    )

    print(
        f"Daily precipitation rows kept as NaN: "
        f"{len(incomplete_daily_precipitation)}"
    )

    print(
        f"Negative precipitation rows: "
        f"{len(negative)}"
    )

    if not negative.empty:
        print(
            f"Minimum precipitation: "
            f"{negative['era5_precipitation_09utc1_mm'].min():.10f} mm"
        )

    if not incomplete_daily_precipitation.empty:

        print()
        print(
            "Incomplete precipitation station-days:"
        )

        print(
            incomplete_daily_precipitation[
                [
                    "station_code",
                    "station_name",
                    "observation_date",
                    "hour_count",
                    "precipitation_value_count",
                    "missing_precipitation_hour_count",
                    "era5_precipitation_09utc1_mm",
                ]
            ].to_string(
                index=False
            )
        )

    print()
    print("Sample:")

    print(
        result[
            [
                "station_code",
                "observation_date",
                "era5_filter_start_utc",
                "era5_filter_end_utc",
                "first_era5_timestamp_utc",
                "last_era5_timestamp_utc",
                "hour_count",
                "precipitation_value_count",
                "era5_precipitation_09utc1_mm",
            ]
        ]
        .head(12)
        .to_string(index=False)
    )

    print()
    print("Output:")
    print(
        f"  {output_file}"
    )

    print("Cache:")
    print(
        f"  {CACHE_DIR}"
    )

    print()
    print("=" * 100)
    print(
        "ALIGNED PRECIPITATION EXPORT COMPLETE ✅"
    )
    print("=" * 100)


if __name__ == "__main__":
    main()