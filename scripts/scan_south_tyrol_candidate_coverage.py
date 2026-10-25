"""
South Tyrol / Alto Adige candidate station coverage scan
=========================================================

Cél
---
A 9 előre kiválasztott South Tyrol referenciaállomás
2010-2025 közötti historikus adatlefedettségének vizsgálata.

Candidate-ek
------------
LOW:
    83200MS  Bozen / Bolzano
    22210MS  St. Martin in Passeier
    88820MS  Salurn / Salorno

MID:
    75600MS  Völs am Schlern
    41000MS  Toblach / Dobbiaco
    79300MS  Ritten Siffian

HIGH:
    11400MS  Hintermartell
    90200MS  Gantkofel / Macaion
    74200MS  Seiser Alm Zallinger

Vizsgált sensorok
-----------------
LT:
    air temperature
    nominális felbontás: 10 perc
    nominális napi recordszám: 144

N:
    precipitation
    nominális felbontás: 5 perc
    nominális napi recordszám: 288

Időkezelés
----------
A South Tyrol API:

    CET télen
    CEST nyáron

időbélyegeket használ.

A timestamp-eket ELŐSZÖR UTC-ra konvertáljuk,
és csak utána aggregáljuk napi szintre.

Ez azért fontos, mert az ERA5 történelmi napi datasetünk
UTC naptári nap szerint épült.

Coverage szabály
----------------
Egy sensor adott napi adata usable, ha legalább a
nominális napi minták 95%-a rendelkezésre áll.

LT:
    144 * 0.95 = 136.8
    minimum 137 valid rekord

N:
    288 * 0.95 = 273.6
    minimum 274 valid rekord

Hiányzó adatot nem imputálunk.

API stratégia
-------------
Az adatokat állomás × év × sensor bontásban kérjük le.

Egy teljes évnyi N adat:

    ~105 000 rekord

így biztonságosan az API rekordlimit alatt marad.

Az év végéhez +1 nap buffer kerül lekérésre,
hogy a december 31-i UTC nap teljes legyen.

Output
------
1.
data/processed/stations/south_tyrol/coverage/
    south_tyrol_candidate_coverage_summary_2010_2025.csv

2.
data/processed/stations/south_tyrol/coverage/
    south_tyrol_candidate_coverage_by_year_2010_2025.csv

3.
data/processed/stations/south_tyrol/coverage/
    south_tyrol_candidate_coverage_errors_2010_2025.csv

4.
data/processed/stations/south_tyrol/coverage/coverage_daily/
    <station_code>_daily_coverage_2010_2025.csv
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import math
import time

import numpy as np
import pandas as pd
import requests

from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


# ============================================================
# 1. IDŐSZAK
# ============================================================

START_YEAR = 2010
END_YEAR = 2025

START_DATE = pd.Timestamp(
    f"{START_YEAR}-01-01"
)

END_DATE_EXCLUSIVE = pd.Timestamp(
    f"{END_YEAR + 1}-01-01"
)


# ============================================================
# 2. INPUT METADATA
# ============================================================

METADATA_FILE = Path(
    "data/processed/stations/south_tyrol/"
    "south_tyrol_station_metadata.csv"
)


# ============================================================
# 3. OUTPUT
# ============================================================

OUTPUT_DIR = Path(
    "data/processed/stations/south_tyrol/coverage"
)

DAILY_OUTPUT_DIR = (
    OUTPUT_DIR
    /
    "coverage_daily"
)

SUMMARY_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_candidate_coverage_summary_2010_2025.csv"
)

YEARLY_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_candidate_coverage_by_year_2010_2025.csv"
)

ERROR_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_candidate_coverage_errors_2010_2025.csv"
)


# ============================================================
# 4. API
# ============================================================

TIMESERIES_URL = (
    "https://geoservices.buergernetz.bz.it/"
    "services/meteo/v1/timeseries"
)

REQUEST_TIMEOUT_SECONDS = 120

# Kíméljük az API-t a sok egymást követő kérésnél.
REQUEST_PAUSE_SECONDS = 0.05


# ============================================================
# 5. CANDIDATE-EK
# ============================================================

CANDIDATE_CODES = [
    # LOW
    "83200MS",   # Bozen / Bolzano
    "22210MS",   # St. Martin in Passeier
    "88820MS",   # Salurn / Salorno

    # MID
    "75600MS",   # Völs am Schlern
    "41000MS",   # Toblach / Dobbiaco
    "79300MS",   # Ritten Siffian

    # HIGH
    "11400MS",   # Hintermartell
    "90200MS",   # Gantkofel / Macaion
    "74200MS",   # Seiser Alm Zallinger
]


# ============================================================
# 6. SENSOR DEFINÍCIÓ
# ============================================================

SENSOR_CONFIG = {
    "LT": {
        "name": "temperature",
        "nominal_interval_minutes": 10,
        "expected_records_per_day": 144,
    },

    "N": {
        "name": "precipitation",
        "nominal_interval_minutes": 5,
        "expected_records_per_day": 288,
    },
}


# ============================================================
# 7. DAILY USABLE THRESHOLD
# ============================================================

DAILY_COMPLETENESS_THRESHOLD = 0.95


def minimum_required_records(
    expected_records: int,
) -> int:
    """
    Megadja a 95%-os napi usable thresholdhöz
    szükséges minimum rekordmennyiséget.

    Példa:

        LT:
            ceil(144 * 0.95) = 137

        N:
            ceil(288 * 0.95) = 274
    """

    return math.ceil(
        expected_records
        *
        DAILY_COMPLETENESS_THRESHOLD
    )


# ============================================================
# 8. HTTP SESSION + RETRY
# ============================================================

def create_http_session() -> requests.Session:
    """
    Retry-képes HTTP sessiont hoz létre.

    A coverage scan több száz API kérést végez,
    ezért fontos, hogy egy átmeneti 429 / 5xx hiba
    ne állítsa le az egész feldolgozást.
    """

    retry = Retry(
        total=5,
        connect=5,
        read=5,
        backoff_factor=1.0,
        status_forcelist=[
            429,
            500,
            502,
            503,
            504,
        ],
        allowed_methods=frozenset(
            [
                "GET",
            ]
        ),
        raise_on_status=False,
    )


    adapter = HTTPAdapter(
        max_retries=retry
    )


    session = requests.Session()

    session.mount(
        "https://",
        adapter,
    )

    session.mount(
        "http://",
        adapter,
    )


    return session


# ============================================================
# 9. CET / CEST -> UTC NORMALIZÁLÁS
# ============================================================

def normalize_timeseries(
    payload: list[dict],
) -> pd.DataFrame:
    """
    Az API JSON választ normalizálja.

    A DATE mező például:

        2025-01-01T12:00:00CET

    vagy:

        2025-07-01T12:00:00CEST

    A timezone suffixet explicit módon feldolgozzuk.

    CET:
        UTC+1

    CEST:
        UTC+2

    Eredmény:
        utc_timestamp
        value

    Az UTC konverzió előtt NEM dobjuk el a suffixet.
    """

    dataframe = pd.DataFrame(
        payload
    )


    if dataframe.empty:

        return pd.DataFrame(
            columns=[
                "utc_timestamp",
                "value",
            ]
        )


    required_columns = {
        "DATE",
        "VALUE",
    }


    missing_columns = (
        required_columns
        -
        set(
            dataframe.columns
        )
    )


    if missing_columns:

        raise RuntimeError(
            "Hiányzó timeseries mezők: "
            f"{sorted(missing_columns)}"
        )


    raw_timestamp = (
        dataframe[
            "DATE"
        ]
        .astype(
            str
        )
        .str
        .strip()
    )


    # --------------------------------------------------------
    # CET / CEST suffix felismerése.
    # --------------------------------------------------------

    timezone_suffix = (
        raw_timestamp
        .str
        .extract(
            r"(CET|CEST)$",
            expand=False,
        )
    )


    unknown_timezone_count = int(
        timezone_suffix
        .isna()
        .sum()
    )


    if unknown_timezone_count > 0:

        raise RuntimeError(
            f"{unknown_timezone_count} timestamp "
            f"nem CET/CEST formátumú."
        )


    # --------------------------------------------------------
    # A timezone suffix nélküli local clock timestamp.
    # --------------------------------------------------------

    local_timestamp = pd.to_datetime(
        raw_timestamp
        .str
        .replace(
            r"(CET|CEST)$",
            "",
            regex=True,
        ),
        errors="coerce",
    )


    if local_timestamp.isna().any():

        raise RuntimeError(
            "Nem sikerült minden DATE mezőt "
            "timestampként feldolgozni."
        )


    # --------------------------------------------------------
    # Explicit UTC offset.
    #
    # CET  -> local - 1h
    # CEST -> local - 2h
    # --------------------------------------------------------

    offset_hours = (
        timezone_suffix
        .map(
            {
                "CET": 1,
                "CEST": 2,
            }
        )
        .astype(
            int
        )
    )


    utc_naive = (
        local_timestamp
        -
        pd.to_timedelta(
            offset_hours,
            unit="h",
        )
    )


    utc_timestamp = (
        utc_naive
        .dt
        .tz_localize(
            "UTC"
        )
    )


    values = pd.to_numeric(
        dataframe[
            "VALUE"
        ],
        errors="coerce",
    )


    result = pd.DataFrame(
        {
            "utc_timestamp": (
                utc_timestamp
            ),

            "value": (
                values
            ),
        }
    )


    # --------------------------------------------------------
    # Ha az API esetleg ugyanazt a valós UTC időpontot
    # kétszer adná vissza, coverage szempontból csak
    # egyszer számoljuk.
    # --------------------------------------------------------

    result = (
        result
        .sort_values(
            "utc_timestamp"
        )
        .drop_duplicates(
            subset=[
                "utc_timestamp",
            ],
            keep="last",
        )
        .reset_index(
            drop=True
        )
    )


    return result


# ============================================================
# 10. API LEKÉRÉS
# ============================================================

def fetch_sensor_year(
    session: requests.Session,
    station_code: str,
    sensor_code: str,
    year: int,
) -> pd.DataFrame:
    """
    Letölti egy állomás egy sensorának egy évnyi adatát.

    Query tartomány:

        year-01-01
            ->
        next_year-01-02

    A plusz egy nap azért kell, mert egy teljes
    december 31-i UTC nap vége helyi idő szerint már
    január 1-re esik.

    A letöltés után kizárólag az adott UTC év rekordjai
    maradnak meg.
    """

    date_from = (
        f"{year}0101"
    )

    date_to = (
        f"{year + 1}0102"
    )


    response = session.get(
        TIMESERIES_URL,
        params={
            "station_code": (
                station_code
            ),

            "sensor_code": (
                sensor_code
            ),

            "output_format": "JSON",

            "date_from": (
                date_from
            ),

            "date_to": (
                date_to
            ),
        },
        timeout=REQUEST_TIMEOUT_SECONDS,
    )


    response.raise_for_status()


    payload = response.json()


    if not isinstance(
        payload,
        list,
    ):

        raise RuntimeError(
            "A timeseries API root objektuma "
            "nem lista."
        )


    dataframe = normalize_timeseries(
        payload
    )


    # --------------------------------------------------------
    # Csak a cél UTC év marad.
    # --------------------------------------------------------

    utc_start = pd.Timestamp(
        f"{year}-01-01",
        tz="UTC",
    )

    utc_end = pd.Timestamp(
        f"{year + 1}-01-01",
        tz="UTC",
    )


    dataframe = dataframe[
        (
            dataframe[
                "utc_timestamp"
            ]
            >=
            utc_start
        )
        &
        (
            dataframe[
                "utc_timestamp"
            ]
            <
            utc_end
        )
    ].copy()


    time.sleep(
        REQUEST_PAUSE_SECONDS
    )


    return dataframe


# ============================================================
# 11. DOMINÁNS MINTAVÉTELI INTERVALLUM
# ============================================================

def calculate_dominant_interval_minutes(
    dataframe: pd.DataFrame,
) -> float:
    """
    Kiszámítja az adott év leggyakoribb UTC
    mintavételi intervallumát percben.

    Ez különösen fontos historikus adatoknál.

    Ha például egy régebbi időszakban a sensor nem
    10, hanem 15 perces volt, azt itt észrevesszük,
    ahelyett hogy csendben hiányos adatként kezelnénk.

    Nagy, több órás adatkimaradásokat nem tekintünk
    sampling intervalnak.
    """

    timestamps = (
        dataframe[
            "utc_timestamp"
        ]
        .dropna()
        .drop_duplicates()
        .sort_values()
    )


    if len(
        timestamps
    ) < 2:

        return np.nan


    differences = (
        timestamps
        .diff()
        .dropna()
        .dt
        .total_seconds()
        .div(
            60
        )
    )


    # --------------------------------------------------------
    # Normál meteorológiai mintavételi intervallumokat
    # keresünk, nem több órás / napos adatgapeket.
    # --------------------------------------------------------

    differences = differences[
        (
            differences
            >
            0
        )
        &
        (
            differences
            <=
            60
        )
    ]


    if differences.empty:

        return np.nan


    rounded = differences.round(
        3
    )


    return float(
        rounded
        .value_counts()
        .idxmax()
    )


# ============================================================
# 12. SENSOR -> DAILY COVERAGE
# ============================================================

def create_daily_sensor_coverage(
    dataframe: pd.DataFrame,
    year: int,
    sensor_code: str,
) -> pd.DataFrame:
    """
    Egy sensor UTC idősort napi coverage táblává alakít.

    Minden naptári UTC napra kiszámítjuk:

        valid_records
        expected_records
        completeness_pct
        usable

    Missing calendar days is bekerülnek 0 rekorddal.
    """

    config = SENSOR_CONFIG[
        sensor_code
    ]


    expected_records = int(
        config[
            "expected_records_per_day"
        ]
    )


    minimum_records = (
        minimum_required_records(
            expected_records
        )
    )


    calendar = pd.DataFrame(
        {
            "observation_date": (
                pd.date_range(
                    start=f"{year}-01-01",
                    end=f"{year}-12-31",
                    freq="D",
                )
            )
        }
    )


    if dataframe.empty:

        daily_counts = pd.DataFrame(
            columns=[
                "observation_date",
                "valid_records",
            ]
        )

    else:

        valid = dataframe[
            dataframe[
                "value"
            ].notna()
        ].copy()


        # ----------------------------------------------------
        # UTC calendar day.
        # ----------------------------------------------------

        valid[
            "observation_date"
        ] = (
            valid[
                "utc_timestamp"
            ]
            .dt
            .floor(
                "D"
            )
            .dt
            .tz_localize(
                None
            )
        )


        daily_counts = (
            valid
            .groupby(
                "observation_date",
                as_index=False,
            )
            .agg(
                valid_records=(
                    "utc_timestamp",
                    "nunique",
                )
            )
        )


    daily = calendar.merge(
        daily_counts,
        on="observation_date",
        how="left",
    )


    daily[
        "valid_records"
    ] = (
        daily[
            "valid_records"
        ]
        .fillna(
            0
        )
        .astype(
            int
        )
    )


    daily[
        "expected_records"
    ] = (
        expected_records
    )


    daily[
        "minimum_required_records"
    ] = (
        minimum_records
    )


    # --------------------------------------------------------
    # Nem clipeljük 100%-ra.
    #
    # Ha egy historikus időszakban sűrűbb volt a
    # mintavétel, azt szeretnénk látni.
    # --------------------------------------------------------

    daily[
        "completeness_pct"
    ] = (
        daily[
            "valid_records"
        ]
        /
        expected_records
        *
        100.0
    )


    daily[
        "usable"
    ] = (
        daily[
            "valid_records"
        ]
        >=
        minimum_records
    )


    return daily


# ============================================================
# 13. LEGHOSSZABB BELSŐ GAP
# ============================================================

def find_longest_internal_gap(
    usable: pd.Series,
    dates: pd.Series,
) -> tuple[
    int,
    Optional[pd.Timestamp],
    Optional[pd.Timestamp],
]:
    """
    Megkeresi a leghosszabb egymást követő unusable
    periódust az első és az utolsó usable nap között.

    Így az állomás indulása előtti vagy megszűnése utáni
    időszak nem torzítja a belső gap mutatót.
    """

    usable = usable.astype(
        bool
    )


    usable_positions = np.flatnonzero(
        usable.to_numpy()
    )


    if len(
        usable_positions
    ) < 2:

        return (
            0,
            None,
            None,
        )


    first_position = int(
        usable_positions[
            0
        ]
    )

    last_position = int(
        usable_positions[
            -1
        ]
    )


    longest_length = 0
    longest_start = None
    longest_end = None

    current_length = 0
    current_start = None


    for position in range(
        first_position,
        last_position + 1,
    ):

        if not usable.iloc[
            position
        ]:

            if current_length == 0:

                current_start = (
                    dates.iloc[
                        position
                    ]
                )


            current_length += 1


            if (
                current_length
                >
                longest_length
            ):

                longest_length = (
                    current_length
                )

                longest_start = (
                    current_start
                )

                longest_end = (
                    dates.iloc[
                        position
                    ]
                )

        else:

            current_length = 0
            current_start = None


    return (
        longest_length,
        longest_start,
        longest_end,
    )


# ============================================================
# 14. METADATA BETÖLTÉS
# ============================================================

def load_candidates() -> pd.DataFrame:
    """
    Betölti a korábban elkészített South Tyrol station
    metadata fájlt, majd kiválasztja a 9 candidate-et.
    """

    if not METADATA_FILE.exists():

        raise FileNotFoundError(
            f"Nem található metadata:\n"
            f"{METADATA_FILE}"
        )


    metadata = pd.read_csv(
        METADATA_FILE
    )


    candidates = metadata[
        metadata[
            "station_code"
        ].isin(
            CANDIDATE_CODES
        )
    ].copy()


    found_codes = set(
        candidates[
            "station_code"
        ]
    )


    missing_codes = (
        set(
            CANDIDATE_CODES
        )
        -
        found_codes
    )


    if missing_codes:

        raise RuntimeError(
            "A következő candidate kódok "
            "hiányoznak a metadata CSV-ből: "
            f"{sorted(missing_codes)}"
        )


    candidates[
        "candidate_order"
    ] = (
        candidates[
            "station_code"
        ]
        .map(
            {
                code: index
                for (
                    index,
                    code,
                )
                in enumerate(
                    CANDIDATE_CODES
                )
            }
        )
    )


    candidates = (
        candidates
        .sort_values(
            "candidate_order"
        )
        .reset_index(
            drop=True
        )
    )


    return candidates


# ============================================================
# 15. FŐPROGRAM
# ============================================================

def main() -> None:
    """
    Lefuttatja a 9 South Tyrol candidate teljes
    2010-2025 coverage scan-jét.
    """

    print()

    print(
        "============================================================"
    )

    print(
        "SOUTH TYROL CANDIDATE COVERAGE SCAN"
    )

    print(
        "============================================================"
    )


    print(
        f"Period: {START_YEAR}-{END_YEAR}"
    )


    print(
        f"Daily completeness threshold: "
        f"{DAILY_COMPLETENESS_THRESHOLD * 100:.1f}%"
    )


    print(
        "LT usable minimum:"
    )

    print(
        f"  {minimum_required_records(144)} / 144 records"
    )


    print(
        "N usable minimum:"
    )

    print(
        f"  {minimum_required_records(288)} / 288 records"
    )


    candidates = load_candidates()


    print()

    print(
        f"Candidate stations: "
        f"{len(candidates)}"
    )


    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    DAILY_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    session = create_http_session()


    yearly_records = []
    summary_records = []
    error_records = []


    # ========================================================
    # 16. STATION LOOP
    # ========================================================

    for (
        station_index,
        station,
    ) in candidates.iterrows():

        station_code = (
            station[
                "station_code"
            ]
        )


        station_name = (
            station[
                "station_name_de"
            ]
        )


        print()

        print(
            "============================================================"
        )

        print(
            f"[{station_index + 1}/{len(candidates)}] "
            f"{station_code} / {station_name}"
        )

        print(
            "============================================================"
        )


        station_daily_parts = []


        # ====================================================
        # 17. YEAR LOOP
        # ====================================================

        for year in range(
            START_YEAR,
            END_YEAR + 1,
        ):

            print(
                f"  {year}: ",
                end="",
                flush=True,
            )


            sensor_year_data = {}


            # =================================================
            # 18. SENSOR LOOP
            # =================================================

            for sensor_code in [
                "LT",
                "N",
            ]:

                try:

                    sensor_dataframe = (
                        fetch_sensor_year(
                            session=session,
                            station_code=(
                                station_code
                            ),
                            sensor_code=(
                                sensor_code
                            ),
                            year=year,
                        )
                    )


                    sensor_year_data[
                        sensor_code
                    ] = (
                        sensor_dataframe
                    )


                except Exception as exception:

                    print(
                        f"\n    ⚠️ {sensor_code} API error: "
                        f"{exception}"
                    )


                    error_records.append(
                        {
                            "station_code": (
                                station_code
                            ),

                            "station_name": (
                                station_name
                            ),

                            "year": (
                                year
                            ),

                            "sensor_code": (
                                sensor_code
                            ),

                            "error": (
                                str(
                                    exception
                                )
                            ),
                        }
                    )


                    sensor_year_data[
                        sensor_code
                    ] = pd.DataFrame(
                        columns=[
                            "utc_timestamp",
                            "value",
                        ]
                    )


            # =================================================
            # 19. DOMINÁNS INTERVALLUM
            # =================================================

            lt_interval = (
                calculate_dominant_interval_minutes(
                    sensor_year_data[
                        "LT"
                    ]
                )
            )


            n_interval = (
                calculate_dominant_interval_minutes(
                    sensor_year_data[
                        "N"
                    ]
                )
            )


            # =================================================
            # 20. DAILY COVERAGE
            # =================================================

            temperature_daily = (
                create_daily_sensor_coverage(
                    dataframe=(
                        sensor_year_data[
                            "LT"
                        ]
                    ),
                    year=year,
                    sensor_code="LT",
                )
            )


            precipitation_daily = (
                create_daily_sensor_coverage(
                    dataframe=(
                        sensor_year_data[
                            "N"
                        ]
                    ),
                    year=year,
                    sensor_code="N",
                )
            )


            daily = (
                temperature_daily[
                    [
                        "observation_date",
                        "valid_records",
                        "completeness_pct",
                        "usable",
                    ]
                ]
                .rename(
                    columns={
                        "valid_records": (
                            "temperature_valid_records"
                        ),

                        "completeness_pct": (
                            "temperature_completeness_pct"
                        ),

                        "usable": (
                            "temperature_usable"
                        ),
                    }
                )
                .merge(
                    precipitation_daily[
                        [
                            "observation_date",
                            "valid_records",
                            "completeness_pct",
                            "usable",
                        ]
                    ]
                    .rename(
                        columns={
                            "valid_records": (
                                "precipitation_valid_records"
                            ),

                            "completeness_pct": (
                                "precipitation_completeness_pct"
                            ),

                            "usable": (
                                "precipitation_usable"
                            ),
                        }
                    ),
                    on="observation_date",
                    how="outer",
                )
            )


            daily[
                "joint_usable"
            ] = (
                daily[
                    "temperature_usable"
                ]
                &
                daily[
                    "precipitation_usable"
                ]
            )


            daily[
                "station_code"
            ] = (
                station_code
            )


            daily[
                "station_name"
            ] = (
                station_name
            )


            daily[
                "year"
            ] = (
                year
            )


            station_daily_parts.append(
                daily
            )


            # =================================================
            # 21. YEARLY SUMMARY
            # =================================================

            expected_days = len(
                daily
            )


            temperature_usable_days = int(
                daily[
                    "temperature_usable"
                ].sum()
            )


            precipitation_usable_days = int(
                daily[
                    "precipitation_usable"
                ].sum()
            )


            joint_usable_days = int(
                daily[
                    "joint_usable"
                ].sum()
            )


            yearly_records.append(
                {
                    "station_code": (
                        station_code
                    ),

                    "station_name": (
                        station_name
                    ),

                    "elevation_m": (
                        station[
                            "elevation_m"
                        ]
                    ),

                    "elevation_band": (
                        station[
                            "elevation_band"
                        ]
                    ),

                    "year": (
                        year
                    ),

                    "expected_days": (
                        expected_days
                    ),

                    "temperature_usable_days": (
                        temperature_usable_days
                    ),

                    "temperature_coverage_pct": (
                        temperature_usable_days
                        /
                        expected_days
                        *
                        100.0
                    ),

                    "precipitation_usable_days": (
                        precipitation_usable_days
                    ),

                    "precipitation_coverage_pct": (
                        precipitation_usable_days
                        /
                        expected_days
                        *
                        100.0
                    ),

                    "joint_usable_days": (
                        joint_usable_days
                    ),

                    "joint_coverage_pct": (
                        joint_usable_days
                        /
                        expected_days
                        *
                        100.0
                    ),

                    "temperature_dominant_interval_min": (
                        lt_interval
                    ),

                    "precipitation_dominant_interval_min": (
                        n_interval
                    ),
                }
            )


            print(
                f"T={temperature_usable_days}/{expected_days} "
                f"P={precipitation_usable_days}/{expected_days} "
                f"J={joint_usable_days}/{expected_days} "
                f"| intervals "
                f"LT={lt_interval} "
                f"N={n_interval}"
            )


        # ====================================================
        # 22. TELJES STATION DAILY DATASET
        # ====================================================

        station_daily = pd.concat(
            station_daily_parts,
            ignore_index=True,
        )


        station_daily = (
            station_daily
            .sort_values(
                "observation_date"
            )
            .reset_index(
                drop=True
            )
        )


        daily_file = (
            DAILY_OUTPUT_DIR
            /
            (
                f"{station_code}_"
                f"daily_coverage_"
                f"{START_YEAR}_{END_YEAR}.csv"
            )
        )


        station_daily.to_csv(
            daily_file,
            index=False,
        )


        # ====================================================
        # 23. STATION OVERALL COVERAGE
        # ====================================================

        expected_days = len(
            station_daily
        )


        temperature_usable_days = int(
            station_daily[
                "temperature_usable"
            ].sum()
        )


        precipitation_usable_days = int(
            station_daily[
                "precipitation_usable"
            ].sum()
        )


        joint_usable_days = int(
            station_daily[
                "joint_usable"
            ].sum()
        )


        # ====================================================
        # 24. INTERNAL GAPOK
        # ====================================================

        (
            temperature_gap_days,
            temperature_gap_start,
            temperature_gap_end,
        ) = find_longest_internal_gap(
            usable=(
                station_daily[
                    "temperature_usable"
                ]
            ),
            dates=(
                station_daily[
                    "observation_date"
                ]
            ),
        )


        (
            precipitation_gap_days,
            precipitation_gap_start,
            precipitation_gap_end,
        ) = find_longest_internal_gap(
            usable=(
                station_daily[
                    "precipitation_usable"
                ]
            ),
            dates=(
                station_daily[
                    "observation_date"
                ]
            ),
        )


        (
            joint_gap_days,
            joint_gap_start,
            joint_gap_end,
        ) = find_longest_internal_gap(
            usable=(
                station_daily[
                    "joint_usable"
                ]
            ),
            dates=(
                station_daily[
                    "observation_date"
                ]
            ),
        )


        summary_records.append(
            {
                "station_code": (
                    station_code
                ),

                "station_name_de": (
                    station[
                        "station_name_de"
                    ]
                ),

                "station_name_it": (
                    station[
                        "station_name_it"
                    ]
                ),

                "elevation_m": (
                    station[
                        "elevation_m"
                    ]
                ),

                "elevation_band": (
                    station[
                        "elevation_band"
                    ]
                ),

                "latitude": (
                    station[
                        "latitude"
                    ]
                ),

                "longitude": (
                    station[
                        "longitude"
                    ]
                ),

                "nearest_era5_grid_id": (
                    station[
                        "nearest_era5_grid_id"
                    ]
                ),

                "distance_to_era5_grid_km": (
                    station[
                        "distance_to_era5_grid_km"
                    ]
                ),

                "expected_days": (
                    expected_days
                ),

                "temperature_usable_days": (
                    temperature_usable_days
                ),

                "temperature_coverage_pct": (
                    temperature_usable_days
                    /
                    expected_days
                    *
                    100.0
                ),

                "precipitation_usable_days": (
                    precipitation_usable_days
                ),

                "precipitation_coverage_pct": (
                    precipitation_usable_days
                    /
                    expected_days
                    *
                    100.0
                ),

                "joint_usable_days": (
                    joint_usable_days
                ),

                "joint_coverage_pct": (
                    joint_usable_days
                    /
                    expected_days
                    *
                    100.0
                ),

                "max_internal_temperature_gap_days": (
                    temperature_gap_days
                ),

                "max_internal_temperature_gap_start": (
                    temperature_gap_start
                ),

                "max_internal_temperature_gap_end": (
                    temperature_gap_end
                ),

                "max_internal_precipitation_gap_days": (
                    precipitation_gap_days
                ),

                "max_internal_precipitation_gap_start": (
                    precipitation_gap_start
                ),

                "max_internal_precipitation_gap_end": (
                    precipitation_gap_end
                ),

                "max_internal_joint_gap_days": (
                    joint_gap_days
                ),

                "max_internal_joint_gap_start": (
                    joint_gap_start
                ),

                "max_internal_joint_gap_end": (
                    joint_gap_end
                ),
            }
        )


        print()

        print(
            "  OVERALL:"
        )


        print(
            f"    temperature: "
            f"{temperature_usable_days}/{expected_days} "
            f"({temperature_usable_days / expected_days * 100:.3f}%)"
        )


        print(
            f"    precipitation: "
            f"{precipitation_usable_days}/{expected_days} "
            f"({precipitation_usable_days / expected_days * 100:.3f}%)"
        )


        print(
            f"    joint: "
            f"{joint_usable_days}/{expected_days} "
            f"({joint_usable_days / expected_days * 100:.3f}%)"
        )


        print(
            f"    max internal joint gap: "
            f"{joint_gap_days} days"
        )


    # ========================================================
    # 25. OUTPUT TÁBLÁK
    # ========================================================

    summary = pd.DataFrame(
        summary_records
    )


    yearly = pd.DataFrame(
        yearly_records
    )


    errors = pd.DataFrame(
        error_records
    )


    # --------------------------------------------------------
    # Candidate ranking:
    #
    # elsősorban joint coverage,
    # másodsorban ERA5 távolság.
    # --------------------------------------------------------

    summary = (
        summary
        .sort_values(
            [
                "elevation_band",
                "joint_coverage_pct",
                "distance_to_era5_grid_km",
            ],
            ascending=[
                True,
                False,
                True,
            ],
        )
        .reset_index(
            drop=True
        )
    )


    summary.to_csv(
        SUMMARY_FILE,
        index=False,
    )


    yearly.to_csv(
        YEARLY_FILE,
        index=False,
    )


    errors.to_csv(
        ERROR_FILE,
        index=False,
    )


    # ========================================================
    # 26. TERMINÁL ÖSSZEFOGLALÓ
    # ========================================================

    print()

    print(
        "============================================================"
    )

    print(
        "FINAL COVERAGE SUMMARY"
    )

    print(
        "============================================================"
    )


    print(
        summary[
            [
                "station_code",
                "station_name_de",
                "elevation_m",
                "elevation_band",
                "temperature_coverage_pct",
                "precipitation_coverage_pct",
                "joint_coverage_pct",
                "max_internal_joint_gap_days",
                "distance_to_era5_grid_km",
            ]
        ].to_string(
            index=False,
            float_format=lambda value: (
                f"{value:.3f}"
            ),
        )
    )


    # ========================================================
    # 27. ÉVENKÉNTI 95% ALATTI ÉVEK
    # ========================================================

    print()

    print(
        "============================================================"
    )

    print(
        "ÉVEK, AHOL JOINT COVERAGE < 95%"
    )

    print(
        "============================================================"
    )


    weak_years = yearly[
        yearly[
            "joint_coverage_pct"
        ]
        <
        95.0
    ].copy()


    if weak_years.empty:

        print(
            "Nincs ilyen év. ✅"
        )

    else:

        print(
            weak_years[
                [
                    "station_code",
                    "station_name",
                    "year",
                    "temperature_coverage_pct",
                    "precipitation_coverage_pct",
                    "joint_coverage_pct",
                    "temperature_dominant_interval_min",
                    "precipitation_dominant_interval_min",
                ]
            ].to_string(
                index=False,
                float_format=lambda value: (
                    f"{value:.3f}"
                ),
            )
        )


    # ========================================================
    # 28. NEM NOMINÁLIS HISTORIKUS SAMPLING
    # ========================================================

    print()

    print(
        "============================================================"
    )

    print(
        "NEM NOMINÁLIS MINTAVÉTELI INTERVALLUMOK"
    )

    print(
        "============================================================"
    )


    unusual_intervals = yearly[
        (
            yearly[
                "temperature_dominant_interval_min"
            ].notna()
            &
            (
                yearly[
                    "temperature_dominant_interval_min"
                ]
                !=
                10.0
            )
        )
        |
        (
            yearly[
                "precipitation_dominant_interval_min"
            ].notna()
            &
            (
                yearly[
                    "precipitation_dominant_interval_min"
                ]
                !=
                5.0
            )
        )
    ].copy()


    if unusual_intervals.empty:

        print(
            "Minden rendelkezésre álló évben "
            "LT=10 min és N=5 min. ✅"
        )

    else:

        print(
            unusual_intervals[
                [
                    "station_code",
                    "station_name",
                    "year",
                    "temperature_dominant_interval_min",
                    "precipitation_dominant_interval_min",
                ]
            ].to_string(
                index=False
            )
        )


    # ========================================================
    # 29. ERROR SUMMARY
    # ========================================================

    print()

    print(
        "API / PARSING ERRORS:"
    )

    print(
        f"  {len(errors)}"
    )


    if not errors.empty:

        print()

        print(
            errors.to_string(
                index=False
            )
        )


    # ========================================================
    # 30. OUTPUT PATHS
    # ========================================================

    print()

    print(
        "Output:"
    )

    print(
        f"  {SUMMARY_FILE}"
    )

    print(
        f"  {YEARLY_FILE}"
    )

    print(
        f"  {ERROR_FILE}"
    )

    print(
        f"  {DAILY_OUTPUT_DIR}/"
    )


    print()

    print(
        "============================================================"
    )

    print(
        "SOUTH TYROL COVERAGE SCAN BEFEJEZVE ✅"
    )

    print(
        "============================================================"
    )


if __name__ == "__main__":

    main()