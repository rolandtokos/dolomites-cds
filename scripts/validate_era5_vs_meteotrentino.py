"""
ERA5 ↔ MeteoTrentino napi validáció
====================================

Cél
---
A három kiválasztott MeteoTrentino referenciaállomás
napi megfigyeléseit összehasonlítja a hozzájuk legközelebbi
ERA5 rácspont napi értékeivel 2010–2025 között.

Kiválasztott állomások
----------------------

LOW:
    T0179 / Tione
    533 m
    ERA5: 46.00, 10.75

MID:
    T0032 / Lavarone
    1155 m
    ERA5: 46.00, 11.25

HIGH:
    T0103 / Passo Rolle
    2012 m
    ERA5: 46.25, 11.75

Miért ezek?
-----------
A station-selection során együtt vizsgáltuk:

- 2010–2025 adatlefedettséget;
- quality flag-eket;
- hosszabb adathiányokat;
- magassági kategóriát;
- térbeli eloszlást;
- legközelebbi ERA5 gridpontot;
- station-grid távolságot.

Időillesztés
------------
A MeteoTrentino Hydstra napi output működését külön
Point vs Day tesztekkel empirikusan ellenőriztük.

Hőmérséklet:
    a napi aggregáció a D naphoz tartozik és
    gyakorlatilag a következő konvenciót követi:

        (D 00:00, D+1 00:00]

Csapadék:
    a Hydstra timestamp a periódus végével van címkézve,
    ezért a coverage pipeline-ban már:

        observation_date = hydstra_timestamp - 1 nap

normalizálást alkalmaztunk.

Az ERA5 historical daily Silver GEE órás adatokból készült.

A napi ERA5 rekordhoz 24 órás mező tartozik.

A validációban ezért a station observation_date és
az ERA5 date közvetlenül kapcsolható össze.

Fontos tudományos megjegyzés
----------------------------
A station és ERA5 nem ugyanazt a térbeli reprezentációt méri:

- MeteoTrentino:
    pontszerű állomási megfigyelés

- ERA5:
    kb. 0.25° rácscella reprezentatív reanalízise

Ezért a validáció célja NEM a tökéletes egyezés bizonyítása,
hanem az ERA5 reprezentativitásának és biasának számszerűsítése.

Vizsgált változók
-----------------
1. napi átlaghőmérséklet
2. napi minimum hőmérséklet
3. napi maximum hőmérséklet
4. napi csapadékösszeg

Elsődleges hőmérsékleti validáció:
    napi átlaghőmérséklet

A minimum és maximum érték másodlagos diagnosztika,
mert:

- MeteoTrentino: 15 perces mintavétel;
- ERA5: órás időfelbontás.

Ezért az ERA5 napi minimum és maximum természetesen
kevésbé szélsőséges lehet.

Minőségszűrés
-------------
Csak quality == 1 állomási adat kerül a metrikákba.

Hiányzó station adatot:

- nem interpolálunk;
- nem imputálunk;
- nem pótolunk ERA5-ból.

Error definíció
---------------
Mindenhol:

    error = ERA5 - station

Ezért:

    pozitív bias:
        ERA5 felülbecsüli az állomást

    negatív bias:
        ERA5 alulbecsüli az állomást

Számított metrikák
------------------
- N
- coverage %
- station mean
- ERA5 mean
- MAE
- RMSE
- bias
- maximum abszolút hiba
- Pearson r

Outputok
--------
data/processed/analytics/stations/meteotrentino/validation/

    era5_vs_meteotrentino_daily_pairs_2010_2025.csv

    era5_vs_meteotrentino_summary_2010_2025.csv

    era5_vs_meteotrentino_yearly_metrics_2010_2025.csv

Ez a baseline validáció.

Később külön elemezhetjük:

- szezonális bias;
- wet-day precipitation skill;
- szélsőséges napok;
- elevation mismatch;
- ML / Vertex AI bias correction.
"""

from pathlib import Path

import math

import numpy as np
import pandas as pd


# ============================================================
# 1. VIZSGÁLATI IDŐSZAK
# ============================================================

START_DATE = pd.Timestamp(
    "2010-01-01"
)

END_DATE = pd.Timestamp(
    "2025-12-31"
)


EXPECTED_DAYS = len(
    pd.date_range(
        START_DATE,
        END_DATE,
        freq="D",
    )
)


assert EXPECTED_DAYS == 5844


# ============================================================
# 2. INPUT FÁJLOK
# ============================================================

ERA5_FILE = Path(
    "data/processed/historical/"
    "silver_era5_dolomites_daily_1976_2025.parquet"
)


STATION_DIR = Path(
    "data/processed/analytics/stations/"
    "meteotrentino/coverage_daily"
)


# ============================================================
# 3. OUTPUT KÖNYVTÁR
# ============================================================

OUTPUT_DIR = Path(
    "data/processed/analytics/stations/"
    "meteotrentino/validation"
)


DAILY_PAIRS_FILE = (
    OUTPUT_DIR
    /
    "era5_vs_meteotrentino_daily_pairs_2010_2025.csv"
)


SUMMARY_FILE = (
    OUTPUT_DIR
    /
    "era5_vs_meteotrentino_summary_2010_2025.csv"
)


YEARLY_FILE = (
    OUTPUT_DIR
    /
    "era5_vs_meteotrentino_yearly_metrics_2010_2025.csv"
)


# ============================================================
# 4. KIVÁLASZTOTT ÁLLOMÁSOK
# ============================================================

STATIONS = [
    {
        "station_id": "T0179",
        "station_name": "Tione",
        "elevation_band": "low",
        "elevation_m": 533.0,
        "era5_latitude": 46.00,
        "era5_longitude": 10.75,
        "era5_distance_km": 4.801,
    },
    {
        "station_id": "T0032",
        "station_name": "Lavarone",
        "elevation_band": "mid",
        "elevation_m": 1155.0,
        "era5_latitude": 46.00,
        "era5_longitude": 11.25,
        "era5_distance_km": 6.644,
    },
    {
        "station_id": "T0103",
        "station_name": "Passo Rolle",
        "elevation_band": "high",
        "elevation_m": 2012.0,
        "era5_latitude": 46.25,
        "era5_longitude": 11.75,
        "era5_distance_km": 6.044,
    },
]


# ============================================================
# 5. VALIDÁLANDÓ VÁLTOZÓK
# ============================================================

VARIABLES = [
    {
        "variable": "mean_temperature",
        "unit": "degC",
        "station_column": "temperature_mean_c",
        "era5_column": "avg_temp_c",
        "station_quality_column": "temperature_mean_quality",
    },
    {
        "variable": "min_temperature",
        "unit": "degC",
        "station_column": "temperature_min_c",
        "era5_column": "min_temp_c",
        "station_quality_column": "temperature_min_quality",
    },
    {
        "variable": "max_temperature",
        "unit": "degC",
        "station_column": "temperature_max_c",
        "era5_column": "max_temp_c",
        "station_quality_column": "temperature_max_quality",
    },
    {
        "variable": "precipitation",
        "unit": "mm",
        "station_column": "precipitation_mm",
        "era5_column": "daily_precipitation_mm",
        "station_quality_column": "precipitation_quality",
    },
]


# ============================================================
# 6. ERA5 INPUT BETÖLTÉSE
# ============================================================

def load_era5() -> pd.DataFrame:
    """
    Betölti a historical ERA5 napi Silver datasetet.

    Csak a validációhoz szükséges:

    - időszakot;
    - három gridpontot;
    - meteorológiai változókat

    tartjuk meg.
    """

    if not ERA5_FILE.exists():

        raise FileNotFoundError(
            f"Nem található ERA5 fájl:\n"
            f"{ERA5_FILE}"
        )


    print(
        "ERA5 historical Silver betöltése..."
    )


    dataframe = pd.read_parquet(
        ERA5_FILE
    )


    dataframe[
        "date"
    ] = pd.to_datetime(
        dataframe[
            "date"
        ]
    )


    # --------------------------------------------------------
    # 2010–2025 időszak
    # --------------------------------------------------------

    dataframe = dataframe[
        (
            dataframe[
                "date"
            ]
            >=
            START_DATE
        )
        &
        (
            dataframe[
                "date"
            ]
            <=
            END_DATE
        )
    ].copy()


    print(
        f"  2010–2025 ERA5 rekordok: "
        f"{len(dataframe):,}"
    )


    return dataframe


# ============================================================
# 7. STATION INPUT BETÖLTÉSE
# ============================================================

def load_station(
    station_id: str,
) -> pd.DataFrame:
    """
    Betölti egy kiválasztott MeteoTrentino állomás
    napi coverage fájlját.
    """

    station_file = (
        STATION_DIR
        /
        f"{station_id}_coverage_2010_2025.csv"
    )


    if not station_file.exists():

        raise FileNotFoundError(
            f"Nem található station fájl:\n"
            f"{station_file}"
        )


    dataframe = pd.read_csv(
        station_file,
        parse_dates=[
            "observation_date",
        ],
    )


    # --------------------------------------------------------
    # Naptári méret ellenőrzése
    # --------------------------------------------------------

    if len(
        dataframe
    ) != EXPECTED_DAYS:

        raise ValueError(
            f"{station_id}: "
            f"hibás station sorok száma: "
            f"{len(dataframe):,}; "
            f"várt: {EXPECTED_DAYS:,}"
        )


    duplicate_dates = (
        dataframe[
            "observation_date"
        ]
        .duplicated()
        .sum()
    )


    if duplicate_dates > 0:

        raise ValueError(
            f"{station_id}: "
            f"{duplicate_dates} duplikált station dátum."
        )


    return dataframe


# ============================================================
# 8. ERA5 GRIDPONT KIVÁLASZTÁSA
# ============================================================

def select_era5_gridpoint(
    era5: pd.DataFrame,
    station: dict,
) -> pd.DataFrame:
    """
    Kiválasztja az adott állomáshoz rendelt
    ERA5 rácspont 2010–2025 napi rekordjait.

    np.isclose használata szándékos:
    lebegőpontos koordináták esetén robusztusabb,
    mint a közvetlen == összehasonlítás.
    """

    latitude = station[
        "era5_latitude"
    ]

    longitude = station[
        "era5_longitude"
    ]


    mask = (
        np.isclose(
            era5[
                "latitude"
            ],
            latitude,
        )
        &
        np.isclose(
            era5[
                "longitude"
            ],
            longitude,
        )
    )


    grid = era5[
        mask
    ].copy()


    grid = grid.sort_values(
        "date"
    ).reset_index(
        drop=True
    )


    # --------------------------------------------------------
    # Minden nap pontosan egy rekord
    # --------------------------------------------------------

    if len(
        grid
    ) != EXPECTED_DAYS:

        raise ValueError(
            f"{station['station_id']}: "
            f"ERA5 grid rekordok száma "
            f"{len(grid):,}; "
            f"várt: {EXPECTED_DAYS:,}"
        )


    duplicate_dates = (
        grid[
            "date"
        ]
        .duplicated()
        .sum()
    )


    if duplicate_dates > 0:

        raise ValueError(
            f"{station['station_id']}: "
            f"{duplicate_dates} duplikált ERA5 dátum."
        )


    # --------------------------------------------------------
    # 24 órás ERA5 napi aggregáció ellenőrzése
    # --------------------------------------------------------

    invalid_hour_count = (
        grid[
            "hour_count"
        ]
        !=
        24
    ).sum()


    if invalid_hour_count > 0:

        raise ValueError(
            f"{station['station_id']}: "
            f"{invalid_hour_count} ERA5 napon "
            f"hour_count != 24."
        )


    return grid


# ============================================================
# 9. STATION + ERA5 ÖSSZEKAPCSOLÁSA
# ============================================================

def create_station_pairs(
    station: dict,
    station_data: pd.DataFrame,
    era5_grid: pd.DataFrame,
) -> pd.DataFrame:
    """
    Dátum szerint összekapcsolja az állomási és ERA5 adatot.

    A merge validálása:
        one_to_one

    mert mindkét oldalon egy naphoz pontosan egy rekord
    tartozhat.
    """

    era5_columns = [
        "date",
        "avg_temp_c",
        "min_temp_c",
        "max_temp_c",
        "daily_precipitation_mm",
        "hour_count",
    ]


    merged = station_data.merge(
        era5_grid[
            era5_columns
        ],
        left_on="observation_date",
        right_on="date",
        how="left",
        validate="one_to_one",
    )


    if len(
        merged
    ) != EXPECTED_DAYS:

        raise ValueError(
            f"{station['station_id']}: "
            "a merge után hibás rekordszám."
        )


    missing_era5 = (
        merged[
            "date"
        ]
        .isna()
        .sum()
    )


    if missing_era5 > 0:

        raise ValueError(
            f"{station['station_id']}: "
            f"{missing_era5} station naphoz "
            f"nem található ERA5 rekord."
        )


    # --------------------------------------------------------
    # Station metadata hozzáadása
    # --------------------------------------------------------

    merged[
        "station_id"
    ] = station[
        "station_id"
    ]


    merged[
        "station_name"
    ] = station[
        "station_name"
    ]


    merged[
        "elevation_band"
    ] = station[
        "elevation_band"
    ]


    merged[
        "station_elevation_m"
    ] = station[
        "elevation_m"
    ]


    merged[
        "era5_latitude"
    ] = station[
        "era5_latitude"
    ]


    merged[
        "era5_longitude"
    ] = station[
        "era5_longitude"
    ]


    merged[
        "era5_distance_km"
    ] = station[
        "era5_distance_km"
    ]


    # Az observation_date a validáció fő dátuma.
    merged = merged.drop(
        columns=[
            "date",
        ]
    )


    return merged


# ============================================================
# 10. METRIKÁK
# ============================================================

def calculate_metrics(
    dataframe: pd.DataFrame,
    station_column: str,
    era5_column: str,
) -> dict:
    """
    Validációs metrikákat számít.

    Error definíció:

        ERA5 - station

    A correlation Pearson lineáris korreláció.
    """

    valid = dataframe[
        [
            station_column,
            era5_column,
        ]
    ].dropna()


    n = len(
        valid
    )


    if n == 0:

        return {
            "n": 0,
            "station_mean": np.nan,
            "era5_mean": np.nan,
            "mae": np.nan,
            "rmse": np.nan,
            "bias": np.nan,
            "max_abs_error": np.nan,
            "pearson_r": np.nan,
        }


    station_values = valid[
        station_column
    ].astype(
        float
    )


    era5_values = valid[
        era5_column
    ].astype(
        float
    )


    errors = (
        era5_values
        -
        station_values
    )


    absolute_errors = errors.abs()


    mae = (
        absolute_errors.mean()
    )


    rmse = math.sqrt(
        np.mean(
            np.square(
                errors
            )
        )
    )


    bias = (
        errors.mean()
    )


    max_abs_error = (
        absolute_errors.max()
    )


    # --------------------------------------------------------
    # Pearson korreláció
    # --------------------------------------------------------

    if (
        n >= 2
        and
        station_values.std() > 0
        and
        era5_values.std() > 0
    ):

        pearson_r = (
            station_values.corr(
                era5_values
            )
        )


    else:

        pearson_r = np.nan


    return {
        "n": n,

        "station_mean": (
            station_values.mean()
        ),

        "era5_mean": (
            era5_values.mean()
        ),

        "mae": mae,

        "rmse": rmse,

        "bias": bias,

        "max_abs_error": (
            max_abs_error
        ),

        "pearson_r": (
            pearson_r
        ),
    }


# ============================================================
# 11. QUALITY SZŰRÉS
# ============================================================

def filter_variable_data(
    pairs: pd.DataFrame,
    variable: dict,
) -> pd.DataFrame:
    """
    Egy meteorológiai változóhoz csak azokat a napokat
    tartja meg, ahol:

    - station value létezik;
    - station quality == 1;
    - ERA5 value létezik.

    A station hiányokat nem imputáljuk.
    """

    station_column = variable[
        "station_column"
    ]


    era5_column = variable[
        "era5_column"
    ]


    quality_column = variable[
        "station_quality_column"
    ]


    result = pairs[
        (
            pairs[
                quality_column
            ]
            ==
            1
        )
        &
        pairs[
            station_column
        ].notna()
        &
        pairs[
            era5_column
        ].notna()
    ].copy()


    return result


# ============================================================
# 12. TELJES IDŐSZAKOS SUMMARY
# ============================================================

def create_summary_records(
    station: dict,
    pairs: pd.DataFrame,
) -> list[dict]:
    """
    Egy station minden meteorológiai változójára
    kiszámítja a teljes 2010–2025 validációs metrikákat.
    """

    records = []


    for variable in VARIABLES:

        valid = filter_variable_data(
            pairs,
            variable,
        )


        metrics = calculate_metrics(
            valid,
            variable[
                "station_column"
            ],
            variable[
                "era5_column"
            ],
        )


        coverage_pct = (
            metrics[
                "n"
            ]
            /
            EXPECTED_DAYS
            *
            100.0
        )


        records.append(
            {
                "station_id": (
                    station[
                        "station_id"
                    ]
                ),

                "station_name": (
                    station[
                        "station_name"
                    ]
                ),

                "elevation_band": (
                    station[
                        "elevation_band"
                    ]
                ),

                "station_elevation_m": (
                    station[
                        "elevation_m"
                    ]
                ),

                "era5_latitude": (
                    station[
                        "era5_latitude"
                    ]
                ),

                "era5_longitude": (
                    station[
                        "era5_longitude"
                    ]
                ),

                "era5_distance_km": (
                    station[
                        "era5_distance_km"
                    ]
                ),

                "variable": (
                    variable[
                        "variable"
                    ]
                ),

                "unit": (
                    variable[
                        "unit"
                    ]
                ),

                "expected_days": (
                    EXPECTED_DAYS
                ),

                "n": (
                    metrics[
                        "n"
                    ]
                ),

                "coverage_pct": round(
                    coverage_pct,
                    3,
                ),

                "station_mean": (
                    metrics[
                        "station_mean"
                    ]
                ),

                "era5_mean": (
                    metrics[
                        "era5_mean"
                    ]
                ),

                "mae": (
                    metrics[
                        "mae"
                    ]
                ),

                "rmse": (
                    metrics[
                        "rmse"
                    ]
                ),

                "bias_era5_minus_station": (
                    metrics[
                        "bias"
                    ]
                ),

                "max_abs_error": (
                    metrics[
                        "max_abs_error"
                    ]
                ),

                "pearson_r": (
                    metrics[
                        "pearson_r"
                    ]
                ),
            }
        )


    return records


# ============================================================
# 13. ÉVES METRIKÁK
# ============================================================

def create_yearly_records(
    station: dict,
    pairs: pd.DataFrame,
) -> list[dict]:
    """
    Állomás × változó × év bontásban számítja ki
    ugyanazokat a validációs metrikákat.

    Az éves n és coverage különösen fontos,
    mert például Passo Rolle 2014-es station coverage-e
    lényegesen gyengébb.
    """

    records = []


    for year in range(
        START_DATE.year,
        END_DATE.year + 1,
    ):

        expected_days_year = len(
            pd.date_range(
                f"{year}-01-01",
                f"{year}-12-31",
                freq="D",
            )
        )


        year_pairs = pairs[
            pairs[
                "observation_date"
            ].dt.year
            ==
            year
        ]


        for variable in VARIABLES:

            valid = filter_variable_data(
                year_pairs,
                variable,
            )


            metrics = calculate_metrics(
                valid,
                variable[
                    "station_column"
                ],
                variable[
                    "era5_column"
                ],
            )


            coverage_pct = (
                metrics[
                    "n"
                ]
                /
                expected_days_year
                *
                100.0
            )


            records.append(
                {
                    "station_id": (
                        station[
                            "station_id"
                        ]
                    ),

                    "station_name": (
                        station[
                            "station_name"
                        ]
                    ),

                    "variable": (
                        variable[
                            "variable"
                        ]
                    ),

                    "unit": (
                        variable[
                            "unit"
                        ]
                    ),

                    "year": year,

                    "expected_days": (
                        expected_days_year
                    ),

                    "n": (
                        metrics[
                            "n"
                        ]
                    ),

                    "coverage_pct": round(
                        coverage_pct,
                        3,
                    ),

                    "station_mean": (
                        metrics[
                            "station_mean"
                        ]
                    ),

                    "era5_mean": (
                        metrics[
                            "era5_mean"
                        ]
                    ),

                    "mae": (
                        metrics[
                            "mae"
                        ]
                    ),

                    "rmse": (
                        metrics[
                            "rmse"
                        ]
                    ),

                    "bias_era5_minus_station": (
                        metrics[
                            "bias"
                        ]
                    ),

                    "max_abs_error": (
                        metrics[
                            "max_abs_error"
                        ]
                    ),

                    "pearson_r": (
                        metrics[
                            "pearson_r"
                        ]
                    ),
                }
            )


    return records


# ============================================================
# 14. DAILY ERROR OSZLOPOK
# ============================================================

def add_daily_errors(
    dataframe: pd.DataFrame,
) -> pd.DataFrame:
    """
    A napi párosított datasethez explicit error mezőket ad.

    Ezek később használhatók:

    - scatter plothoz;
    - bias-idősorhoz;
    - seasonal elemzéshez;
    - Vertex AI feature/target előkészítéshez.
    """

    result = dataframe.copy()


    result[
        "mean_temperature_error_c"
    ] = (
        result[
            "avg_temp_c"
        ]
        -
        result[
            "temperature_mean_c"
        ]
    )


    result[
        "min_temperature_error_c"
    ] = (
        result[
            "min_temp_c"
        ]
        -
        result[
            "temperature_min_c"
        ]
    )


    result[
        "max_temperature_error_c"
    ] = (
        result[
            "max_temp_c"
        ]
        -
        result[
            "temperature_max_c"
        ]
    )


    result[
        "precipitation_error_mm"
    ] = (
        result[
            "daily_precipitation_mm"
        ]
        -
        result[
            "precipitation_mm"
        ]
    )


    return result


# ============================================================
# 15. FŐPROGRAM
# ============================================================

def main() -> None:
    """
    Lefuttatja a három MeteoTrentino állomás
    baseline ERA5 validációját.
    """

    print()

    print(
        "============================================================"
    )

    print(
        "ERA5 ↔ METEOTRENTINO NAPI VALIDÁCIÓ"
    )

    print(
        "============================================================"
    )


    print(
        f"Időszak: "
        f"{START_DATE.date()} -> "
        f"{END_DATE.date()}"
    )


    print(
        f"Napok: {EXPECTED_DAYS:,}"
    )


    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # ERA5
    # --------------------------------------------------------

    era5 = load_era5()


    # --------------------------------------------------------
    # EREDMÉNYTÁROLÓK
    # --------------------------------------------------------

    pair_frames = []

    summary_records = []

    yearly_records = []


    # --------------------------------------------------------
    # ÁLLOMÁSOK
    # --------------------------------------------------------

    for station in STATIONS:

        station_id = station[
            "station_id"
        ]


        station_name = station[
            "station_name"
        ]


        print()

        print(
            "------------------------------------------------------------"
        )

        print(
            f"{station_id} / {station_name}"
        )

        print(
            "------------------------------------------------------------"
        )


        # ----------------------------------------------------
        # Station
        # ----------------------------------------------------

        station_data = load_station(
            station_id
        )


        # ----------------------------------------------------
        # ERA5 nearest grid
        # ----------------------------------------------------

        era5_grid = select_era5_gridpoint(
            era5,
            station,
        )


        print(
            f"ERA5 grid: "
            f"{station['era5_latitude']:.2f}, "
            f"{station['era5_longitude']:.2f}"
        )


        print(
            f"Távolság: "
            f"{station['era5_distance_km']:.3f} km"
        )


        # ----------------------------------------------------
        # Pairing
        # ----------------------------------------------------

        pairs = create_station_pairs(
            station,
            station_data,
            era5_grid,
        )


        pairs = add_daily_errors(
            pairs
        )


        pair_frames.append(
            pairs
        )


        # ----------------------------------------------------
        # Full-period metrics
        # ----------------------------------------------------

        summary_records.extend(
            create_summary_records(
                station,
                pairs,
            )
        )


        # ----------------------------------------------------
        # Yearly metrics
        # ----------------------------------------------------

        yearly_records.extend(
            create_yearly_records(
                station,
                pairs,
            )
        )


    # ========================================================
    # 16. DAILY PAIRS OUTPUT
    # ========================================================

    daily_pairs = pd.concat(
        pair_frames,
        ignore_index=True,
    )


    daily_pairs = daily_pairs.sort_values(
        [
            "station_id",
            "observation_date",
        ]
    )


    daily_pairs.to_csv(
        DAILY_PAIRS_FILE,
        index=False,
    )


    # ========================================================
    # 17. SUMMARY OUTPUT
    # ========================================================

    summary = pd.DataFrame(
        summary_records
    )


    summary.to_csv(
        SUMMARY_FILE,
        index=False,
    )


    # ========================================================
    # 18. YEARLY OUTPUT
    # ========================================================

    yearly = pd.DataFrame(
        yearly_records
    )


    yearly.to_csv(
        YEARLY_FILE,
        index=False,
    )


    # ========================================================
    # 19. TERMINÁL SUMMARY
    # ========================================================

    print()

    print(
        "============================================================"
    )

    print(
        "VALIDÁCIÓS ÖSSZEFOGLALÓ"
    )

    print(
        "============================================================"
    )


    display_columns = [
        "station_id",
        "station_name",
        "variable",
        "n",
        "coverage_pct",
        "mae",
        "rmse",
        "bias_era5_minus_station",
        "pearson_r",
    ]


    print(
        summary[
            display_columns
        ].to_string(
            index=False,
            float_format=lambda value: (
                f"{value:.4f}"
            ),
        )
    )


    print()

    print(
        "Error konvenció:"
    )


    print(
        "  error = ERA5 - station"
    )


    print(
        "  pozitív bias -> ERA5 felülbecslés"
    )


    print(
        "  negatív bias -> ERA5 alulbecslés"
    )


    print()

    print(
        "Outputok:"
    )


    print(
        f"  Daily pairs:"
    )


    print(
        f"    {DAILY_PAIRS_FILE}"
    )


    print(
        f"  Summary:"
    )


    print(
        f"    {SUMMARY_FILE}"
    )


    print(
        f"  Yearly:"
    )


    print(
        f"    {YEARLY_FILE}"
    )


    print()

    print(
        "============================================================"
    )

    print(
        "ERA5 ↔ METEOTRENTINO VALIDÁCIÓ BEFEJEZVE ✅"
    )

    print(
        "============================================================"
    )


if __name__ == "__main__":

    main()