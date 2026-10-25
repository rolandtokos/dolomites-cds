"""
ERA5 ↔ South Tyrol corrected station temperature validation
=============================================================

Cél
---
A három végleges South Tyrol referenciaállomás corrected daily
Tmin / Tmax értékeinek összehasonlítása a legközelebbi ERA5
gridpont napi minimum / maximum hőmérsékletével.

Végleges állomások
------------------
LOW
    22210MS  St. Martin in Passeier
    station elevation: 588 m
    ERA5 grid: 46.75, 11.25

MID
    41000MS  Toblach / Dobbiaco
    station elevation: 1219 m
    ERA5 grid: 46.75, 12.25

HIGH
    11400MS  Hintermartell / Alta Val Martello
    station elevation: 1720 m
    ERA5 grid: 46.50, 10.75

Validation period
-----------------
2010-01-01 -> 2025-12-31

FONTOS IDŐDEFINÍCIÓ
-------------------
South Tyrol corrected temperature:
    local daily 00:00 -> 24:00 Tmin / Tmax

ERA5 historical Silver:
    UTC daily 00:00 -> 24:00 Tmin / Tmax

Ezért ez a script egy SAME-DATE BASELINE összehasonlítás.

A station és ERA5 napi ablak között kb. 1-2 óra eltérés lehet
CET / CEST miatt.

Ez napi Tmin/Tmax esetén várhatóan kisebb probléma, mint például
csapadéknál, de a dolgozatban ezt explicit módon dokumentálni kell.

A precízebb local-calendar-day ERA5 összehasonlítást később
órás ERA5 adatokból készítjük el.

Bias convention
---------------
bias = ERA5 - station

Pozitív bias:
    ERA5 magasabb értéket ad, mint az állomás.

Negatív bias:
    ERA5 alacsonyabb értéket ad, mint az állomás.

Metrics
-------
Minden station × variable kombinációra:

    n
    MAE
    RMSE
    bias
    Pearson correlation

Variables
---------
    Tmin:
        station tmin_c
        ERA5 min_temp_c

    Tmax:
        station tmax_c
        ERA5 max_temp_c

Nincs imputáció.

Output
------
reports/validation/south_tyrol/

    south_tyrol_temperature_validation_summary_2010_2025.csv

    south_tyrol_temperature_validation_by_year_2010_2025.csv

    south_tyrol_temperature_validation_daily_pairs_2010_2025.csv
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


# ============================================================
# 1. VALIDATION PERIOD
# ============================================================

START_DATE = pd.Timestamp(
    "2010-01-01"
)

END_DATE = pd.Timestamp(
    "2025-12-31"
)


# ============================================================
# 2. FINAL SOUTH TYROL STATIONS
# ============================================================

FINAL_STATION_CODES = [
    "22210MS",   # LOW  - St. Martin in Passeier
    "41000MS",   # MID  - Toblach
    "11400MS",   # HIGH - Hintermartell
]


# ============================================================
# 3. INPUT PATHS
# ============================================================

STATION_METADATA_FILE = Path(
    "data/processed/stations/south_tyrol/"
    "south_tyrol_station_metadata.csv"
)

STATION_DATA_DIR = Path(
    "data/processed/stations/south_tyrol/"
    "corrected_daily/normalized"
)

ERA5_SILVER_FILE = Path(
    "data/processed/historical/"
    "silver_era5_dolomites_daily_1976_2025.parquet"
)


# ============================================================
# 4. OUTPUT PATHS
# ============================================================

OUTPUT_DIR = Path(
    "reports/validation/south_tyrol"
)

SUMMARY_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_temperature_validation_summary_2010_2025.csv"
)

YEARLY_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_temperature_validation_by_year_2010_2025.csv"
)

DAILY_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_temperature_validation_daily_pairs_2010_2025.csv"
)


# ============================================================
# 5. VARIABLE DEFINITIONS
# ============================================================

VARIABLES = {
    "tmin": {
        "station_column": "tmin_c",
        "era5_column": "min_temp_c",
    },

    "tmax": {
        "station_column": "tmax_c",
        "era5_column": "max_temp_c",
    },
}


# ============================================================
# 6. GRID ID PARSING
# ============================================================

def parse_grid_id(
    grid_id: str,
) -> tuple[float, float]:
    """
    ERA5 grid ID -> latitude / longitude.

    Példa
    -----
    "46.75_11.25"

        ->
    latitude  = 46.75
    longitude = 11.25

    Az ERA5 Silverben nincs külön grid_id oszlop,
    ezért latitude + longitude alapján választjuk ki
    a megfelelő gridpontot.
    """

    parts = str(
        grid_id
    ).split(
        "_"
    )


    if len(
        parts
    ) != 2:

        raise ValueError(
            f"Érvénytelen ERA5 grid ID: {grid_id}"
        )


    latitude = float(
        parts[
            0
        ]
    )


    longitude = float(
        parts[
            1
        ]
    )


    return (
        latitude,
        longitude,
    )


# ============================================================
# 7. METRIC CALCULATION
# ============================================================

def calculate_metrics(
    station_values: pd.Series,
    era5_values: pd.Series,
) -> dict:
    """
    Kiszámítja a standard ERA5 ↔ station validation
    metrikákat.

    Missing pair esetén az adott nap kiesik.

    Bias:
        ERA5 - station
    """

    pair = pd.DataFrame(
        {
            "station": pd.to_numeric(
                station_values,
                errors="coerce",
            ),

            "era5": pd.to_numeric(
                era5_values,
                errors="coerce",
            ),
        }
    )


    pair = pair.dropna()


    n = len(
        pair
    )


    if n == 0:

        return {
            "n": 0,
            "mae": np.nan,
            "rmse": np.nan,
            "bias": np.nan,
            "correlation": np.nan,
        }


    error = (
        pair[
            "era5"
        ]
        -
        pair[
            "station"
        ]
    )


    mae = float(
        np.mean(
            np.abs(
                error
            )
        )
    )


    rmse = float(
        np.sqrt(
            np.mean(
                np.square(
                    error
                )
            )
        )
    )


    bias = float(
        np.mean(
            error
        )
    )


    # --------------------------------------------------------
    # Pearson correlation.
    #
    # Ha valamelyik sorozat konstans lenne, correlation nem
    # értelmezhető.
    # --------------------------------------------------------

    if (
        n >= 2
        and
        pair[
            "station"
        ].nunique()
        >
        1
        and
        pair[
            "era5"
        ].nunique()
        >
        1
    ):

        correlation = float(
            pair[
                "station"
            ]
            .corr(
                pair[
                    "era5"
                ]
            )
        )

    else:

        correlation = np.nan


    return {
        "n": n,
        "mae": mae,
        "rmse": rmse,
        "bias": bias,
        "correlation": correlation,
    }


# ============================================================
# 8. LOAD FINAL STATION METADATA
# ============================================================

def load_station_metadata() -> pd.DataFrame:
    """
    Betölti a station metadata táblát és csak a három
    végleges állomást tartja meg.
    """

    if not STATION_METADATA_FILE.exists():

        raise FileNotFoundError(
            f"Nem található station metadata:\n"
            f"{STATION_METADATA_FILE}"
        )


    metadata = pd.read_csv(
        STATION_METADATA_FILE
    )


    metadata = metadata[
        metadata[
            "station_code"
        ].isin(
            FINAL_STATION_CODES
        )
    ].copy()


    found_codes = set(
        metadata[
            "station_code"
        ]
    )


    missing_codes = (
        set(
            FINAL_STATION_CODES
        )
        -
        found_codes
    )


    if missing_codes:

        raise RuntimeError(
            "Hiányzó station code-ok: "
            f"{sorted(missing_codes)}"
        )


    role_map = {
        "22210MS": "low",
        "41000MS": "mid",
        "11400MS": "high",
    }


    role_order = {
        "low": 0,
        "mid": 1,
        "high": 2,
    }


    metadata[
        "validation_role"
    ] = (
        metadata[
            "station_code"
        ]
        .map(
            role_map
        )
    )


    metadata[
        "_role_order"
    ] = (
        metadata[
            "validation_role"
        ]
        .map(
            role_order
        )
    )


    return (
        metadata
        .sort_values(
            "_role_order"
        )
        .drop(
            columns=[
                "_role_order",
            ]
        )
        .reset_index(
            drop=True
        )
    )


# ============================================================
# 9. LOAD ERA5 SILVER
# ============================================================

def load_era5() -> pd.DataFrame:
    """
    Betölti a 1976-2025 historical daily ERA5 Silvert.

    Csak a validációhoz szükséges oszlopokat tartjuk meg.
    """

    if not ERA5_SILVER_FILE.exists():

        raise FileNotFoundError(
            f"ERA5 Silver nem található:\n"
            f"{ERA5_SILVER_FILE}"
        )


    columns = [
        "date",
        "latitude",
        "longitude",
        "min_temp_c",
        "max_temp_c",
    ]


    era5 = pd.read_parquet(
        ERA5_SILVER_FILE,
        columns=columns,
    )


    era5[
        "date"
    ] = pd.to_datetime(
        era5[
            "date"
        ],
        errors="coerce",
    )


    era5 = era5[
        era5[
            "date"
        ]
        .between(
            START_DATE,
            END_DATE,
        )
    ].copy()


    return era5


# ============================================================
# 10. SELECT ERA5 GRID
# ============================================================

def select_era5_grid(
    era5: pd.DataFrame,
    latitude: float,
    longitude: float,
) -> pd.DataFrame:
    """
    Kiválasztja a megfelelő ERA5 gridpontot.

    np.isclose használata azért jobb, mint a direkt float
    egyenlőség, mert lebegőpontos reprezentációból adódhat
    minimális numerikus eltérés.
    """

    mask = (
        np.isclose(
            era5[
                "latitude"
            ],
            latitude,
            atol=1e-8,
        )
        &
        np.isclose(
            era5[
                "longitude"
            ],
            longitude,
            atol=1e-8,
        )
    )


    grid = era5[
        mask
    ].copy()


    grid = (
        grid
        .sort_values(
            "date"
        )
        .reset_index(
            drop=True
        )
    )


    return grid


# ============================================================
# 11. LOAD STATION DAILY DATA
# ============================================================

def load_station_data(
    station_code: str,
) -> pd.DataFrame:
    """
    Betölti a normalizált corrected daily station CSV-t.
    """

    path = (
        STATION_DATA_DIR
        /
        f"{station_code}_corrected_daily.csv"
    )


    if not path.exists():

        raise FileNotFoundError(
            f"Station CSV nem található:\n"
            f"{path}"
        )


    station = pd.read_csv(
        path
    )


    station[
        "observation_date"
    ] = pd.to_datetime(
        station[
            "observation_date"
        ],
        errors="coerce",
    )


    station = station[
        station[
            "observation_date"
        ]
        .between(
            START_DATE,
            END_DATE,
        )
    ].copy()


    station = (
        station
        .sort_values(
            "observation_date"
        )
        .reset_index(
            drop=True
        )
    )


    return station


# ============================================================
# 12. MAIN
# ============================================================

def main() -> None:
    """
    Lefuttatja a három South Tyrol station same-date
    Tmin/Tmax baseline validációját.
    """

    print()

    print(
        "=" * 100
    )

    print(
        "ERA5 ↔ SOUTH TYROL CORRECTED TEMPERATURE VALIDATION"
    )

    print(
        "=" * 100
    )


    print(
        f"Period: "
        f"{START_DATE.date()} -> {END_DATE.date()}"
    )


    print(
        "Bias convention: ERA5 - station"
    )


    print(
        "Time alignment: SAME DATE baseline "
        "(ERA5 UTC day vs station local calendar day)"
    )


    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    metadata = (
        load_station_metadata()
    )


    era5 = (
        load_era5()
    )


    summary_records = []

    yearly_records = []

    daily_pair_frames = []


    # ========================================================
    # 13. STATION LOOP
    # ========================================================

    for _, station_meta in metadata.iterrows():

        station_code = (
            station_meta[
                "station_code"
            ]
        )


        station_name = (
            station_meta[
                "station_name_de"
            ]
        )


        role = (
            station_meta[
                "validation_role"
            ]
        )


        grid_id = (
            station_meta[
                "nearest_era5_grid_id"
            ]
        )


        grid_latitude, grid_longitude = (
            parse_grid_id(
                grid_id
            )
        )


        print()

        print(
            "=" * 100
        )

        print(
            f"{station_code} / "
            f"{station_name} / "
            f"{role.upper()}"
        )

        print(
            "=" * 100
        )


        print(
            f"ERA5 grid: "
            f"{grid_latitude:.2f}, "
            f"{grid_longitude:.2f}"
        )


        # ====================================================
        # 14. STATION DATA
        # ====================================================

        station_daily = (
            load_station_data(
                station_code
            )
        )


        # ====================================================
        # 15. ERA5 GRID
        # ====================================================

        era5_grid = (
            select_era5_grid(
                era5=era5,
                latitude=grid_latitude,
                longitude=grid_longitude,
            )
        )


        print(
            f"Station rows: "
            f"{len(station_daily):,}"
        )


        print(
            f"ERA5 grid rows: "
            f"{len(era5_grid):,}"
        )


        if era5_grid.empty:

            raise RuntimeError(
                f"{station_code}: ERA5 grid üres."
            )


        era5_duplicate_dates = int(
            era5_grid[
                "date"
            ]
            .duplicated(
                keep=False
            )
            .sum()
        )


        if era5_duplicate_dates > 0:

            raise RuntimeError(
                f"{station_code}: "
                f"{era5_duplicate_dates} duplicate "
                f"ERA5 date row."
            )


        # ====================================================
        # 16. MERGE
        # ====================================================

        pairs = station_daily.merge(
            era5_grid,
            left_on="observation_date",
            right_on="date",
            how="inner",
            validate="one_to_one",
        )


        print(
            f"Merged calendar rows: "
            f"{len(pairs):,}"
        )


        # ====================================================
        # 17. DAILY ERROR COLUMNS
        # ====================================================

        pairs[
            "station_code"
        ] = (
            station_code
        )


        pairs[
            "station_name"
        ] = (
            station_name
        )


        pairs[
            "validation_role"
        ] = (
            role
        )


        pairs[
            "era5_grid_id"
        ] = (
            grid_id
        )


        pairs[
            "tmin_error_c"
        ] = (
            pairs[
                "min_temp_c"
            ]
            -
            pairs[
                "tmin_c"
            ]
        )


        pairs[
            "tmax_error_c"
        ] = (
            pairs[
                "max_temp_c"
            ]
            -
            pairs[
                "tmax_c"
            ]
        )


        daily_pair_frames.append(
            pairs[
                [
                    "station_code",
                    "station_name",
                    "validation_role",
                    "era5_grid_id",
                    "observation_date",
                    "tmin_c",
                    "min_temp_c",
                    "tmin_error_c",
                    "tmax_c",
                    "max_temp_c",
                    "tmax_error_c",
                ]
            ].copy()
        )


        # ====================================================
        # 18. OVERALL METRICS
        # ====================================================

        for (
            variable_name,
            config,
        ) in VARIABLES.items():

            station_column = (
                config[
                    "station_column"
                ]
            )


            era5_column = (
                config[
                    "era5_column"
                ]
            )


            metrics = calculate_metrics(
                station_values=(
                    pairs[
                        station_column
                    ]
                ),
                era5_values=(
                    pairs[
                        era5_column
                    ]
                ),
            )


            summary_records.append(
                {
                    "station_code": (
                        station_code
                    ),

                    "station_name": (
                        station_name
                    ),

                    "validation_role": (
                        role
                    ),

                    "station_elevation_m": (
                        station_meta[
                            "elevation_m"
                        ]
                    ),

                    "era5_grid_id": (
                        grid_id
                    ),

                    "distance_to_era5_grid_km": (
                        station_meta[
                            "distance_to_era5_grid_km"
                        ]
                    ),

                    "variable": (
                        variable_name
                    ),

                    "n": (
                        metrics[
                            "n"
                        ]
                    ),

                    "mae_c": (
                        metrics[
                            "mae"
                        ]
                    ),

                    "rmse_c": (
                        metrics[
                            "rmse"
                        ]
                    ),

                    "bias_c": (
                        metrics[
                            "bias"
                        ]
                    ),

                    "correlation": (
                        metrics[
                            "correlation"
                        ]
                    ),

                    "bias_definition": (
                        "ERA5 - station"
                    ),

                    "alignment": (
                        "same_date_era5_utc_vs_station_local_day"
                    ),
                }
            )


            print()

            print(
                f"{variable_name.upper()}"
            )


            print(
                f"  n:    "
                f"{metrics['n']:,}"
            )


            print(
                f"  MAE:  "
                f"{metrics['mae']:.4f} °C"
            )


            print(
                f"  RMSE: "
                f"{metrics['rmse']:.4f} °C"
            )


            print(
                f"  bias: "
                f"{metrics['bias']:+.4f} °C"
            )


            print(
                f"  r:    "
                f"{metrics['correlation']:.4f}"
            )


            # =================================================
            # 19. YEARLY METRICS
            # =================================================

            pairs_for_variable = pairs[
                [
                    "observation_date",
                    station_column,
                    era5_column,
                ]
            ].copy()


            pairs_for_variable[
                "year"
            ] = (
                pairs_for_variable[
                    "observation_date"
                ]
                .dt
                .year
            )


            for (
                year,
                year_data,
            ) in pairs_for_variable.groupby(
                "year"
            ):

                year_metrics = (
                    calculate_metrics(
                        station_values=(
                            year_data[
                                station_column
                            ]
                        ),
                        era5_values=(
                            year_data[
                                era5_column
                            ]
                        ),
                    )
                )


                yearly_records.append(
                    {
                        "station_code": (
                            station_code
                        ),

                        "station_name": (
                            station_name
                        ),

                        "validation_role": (
                            role
                        ),

                        "variable": (
                            variable_name
                        ),

                        "year": (
                            int(
                                year
                            )
                        ),

                        "n": (
                            year_metrics[
                                "n"
                            ]
                        ),

                        "mae_c": (
                            year_metrics[
                                "mae"
                            ]
                        ),

                        "rmse_c": (
                            year_metrics[
                                "rmse"
                            ]
                        ),

                        "bias_c": (
                            year_metrics[
                                "bias"
                            ]
                        ),

                        "correlation": (
                            year_metrics[
                                "correlation"
                            ]
                        ),
                    }
                )


    # ========================================================
    # 20. OUTPUT
    # ========================================================

    summary = pd.DataFrame(
        summary_records
    )


    yearly = pd.DataFrame(
        yearly_records
    )


    daily_pairs = pd.concat(
        daily_pair_frames,
        ignore_index=True,
    )


    summary.to_csv(
        SUMMARY_FILE,
        index=False,
    )


    yearly.to_csv(
        YEARLY_FILE,
        index=False,
    )


    daily_pairs.to_csv(
        DAILY_FILE,
        index=False,
    )


    # ========================================================
    # 21. FINAL SUMMARY
    # ========================================================

    print()

    print(
        "=" * 100
    )

    print(
        "FINAL SOUTH TYROL TEMPERATURE VALIDATION SUMMARY"
    )

    print(
        "=" * 100
    )


    print(
        summary[
            [
                "station_code",
                "station_name",
                "validation_role",
                "variable",
                "n",
                "mae_c",
                "rmse_c",
                "bias_c",
                "correlation",
                "distance_to_era5_grid_km",
            ]
        ]
        .to_string(
            index=False,
            float_format=lambda value: (
                f"{value:.4f}"
            ),
        )
    )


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
        f"  {DAILY_FILE}"
    )


    print()

    print(
        "=" * 100
    )

    print(
        "TEMPERATURE BASELINE VALIDATION COMPLETE ✅"
    )

    print(
        "=" * 100
    )


if __name__ == "__main__":

    main()