"""
South Tyrol temperature bias seasonality analysis
==================================================

Cél
---
A South Tyrol ERA5 ↔ corrected station Tmin/Tmax validáció
hónap- és évszakfüggő biasának vizsgálata.

A korábbi sensitivity teszt eredménye:

    combined best tested lapse rate = 6.0 °C/km

Ezt az egyetlen közös értéket használjuk mindhárom állomásra.

Miért nem station-specifikus optimumot használunk?
--------------------------------------------------
A station-specifikus optimum túlzottan hozzáigazítaná a korrekciót
az adott állomás teljes 2010-2025 idősorához.

A cél itt nem egy végleges bias-correction modell létrehozása,
hanem annak diagnosztizálása, hogy:

    1. mennyit javít egy egyszerű elevation correction;
    2. marad-e szezonális / havi struktúra a residual biasban.

Ha a corrected bias továbbra is station- és season-dependent,
az fontos motiváció a későbbi többváltozós ML bias correctionhöz.

Időszak
-------
2010-01-01 -> 2025-12-31

Variables
---------
Tmin:
    station = tmin_c
    ERA5    = min_temp_c

Tmax:
    station = tmax_c
    ERA5    = max_temp_c

Bias convention
---------------
    bias = ERA5 - station

Elevation correction
--------------------
    corrected ERA5
        =
    raw ERA5
        +
    6.0 °C/km
        *
    (ERA5 elevation - station elevation) / 1000

Seasons
-------
DJF = Dec, Jan, Feb
MAM = Mar, Apr, May
JJA = Jun, Jul, Aug
SON = Sep, Oct, Nov

Output
------
reports/validation/south_tyrol/

    south_tyrol_temperature_monthly_bias_raw_vs_elevcorr_2010_2025.csv

    south_tyrol_temperature_seasonal_bias_raw_vs_elevcorr_2010_2025.csv
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


# ============================================================
# 1. CONFIGURATION
# ============================================================

LAPSE_RATE_C_PER_KM = 6.0


# ============================================================
# 2. INPUT
# ============================================================

DAILY_PAIRS_FILE = Path(
    "reports/validation/south_tyrol/"
    "south_tyrol_temperature_validation_daily_pairs_2010_2025.csv"
)

ELEVATION_FILE = Path(
    "reports/validation/south_tyrol/"
    "south_tyrol_era5_elevation_mismatch.csv"
)


# ============================================================
# 3. OUTPUT
# ============================================================

OUTPUT_DIR = Path(
    "reports/validation/south_tyrol"
)

MONTHLY_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_temperature_monthly_bias_"
    "raw_vs_elevcorr_2010_2025.csv"
)

SEASONAL_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_temperature_seasonal_bias_"
    "raw_vs_elevcorr_2010_2025.csv"
)


# ============================================================
# 4. VARIABLES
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
# 5. MONTH / SEASON DEFINITIONS
# ============================================================

MONTH_NAMES = {
    1: "Jan",
    2: "Feb",
    3: "Mar",
    4: "Apr",
    5: "May",
    6: "Jun",
    7: "Jul",
    8: "Aug",
    9: "Sep",
    10: "Oct",
    11: "Nov",
    12: "Dec",
}


SEASON_MAP = {
    12: "DJF",
    1: "DJF",
    2: "DJF",

    3: "MAM",
    4: "MAM",
    5: "MAM",

    6: "JJA",
    7: "JJA",
    8: "JJA",

    9: "SON",
    10: "SON",
    11: "SON",
}


SEASON_ORDER = {
    "DJF": 0,
    "MAM": 1,
    "JJA": 2,
    "SON": 3,
}


# ============================================================
# 6. METRICS
# ============================================================

def calculate_metrics(
    station_values: pd.Series,
    era5_values: pd.Series,
) -> dict:
    """
    Standard validation metrics.

    Missing pair esetén az adott observation kiesik.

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
    ).dropna()


    n = len(
        pair
    )


    if n == 0:

        return {
            "n": 0,
            "mae_c": np.nan,
            "rmse_c": np.nan,
            "bias_c": np.nan,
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
        np.abs(
            error
        ).mean()
    )


    rmse = float(
        np.sqrt(
            np.square(
                error
            ).mean()
        )
    )


    bias = float(
        error.mean()
    )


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
            ].corr(
                pair[
                    "era5"
                ]
            )
        )

    else:

        correlation = np.nan


    return {
        "n": n,
        "mae_c": mae,
        "rmse_c": rmse,
        "bias_c": bias,
        "correlation": correlation,
    }


# ============================================================
# 7. LOAD INPUTS
# ============================================================

def load_analysis_data() -> pd.DataFrame:
    """
    Betölti a napi validation pair-eket és hozzájuk rendeli
    az ERA5-station elevation mismatch-et.
    """

    if not DAILY_PAIRS_FILE.exists():

        raise FileNotFoundError(
            f"Daily pairs nem található:\n"
            f"{DAILY_PAIRS_FILE}"
        )


    if not ELEVATION_FILE.exists():

        raise FileNotFoundError(
            f"Elevation mismatch nem található:\n"
            f"{ELEVATION_FILE}"
        )


    daily = pd.read_csv(
        DAILY_PAIRS_FILE
    )


    elevation = pd.read_csv(
        ELEVATION_FILE
    )


    daily[
        "observation_date"
    ] = pd.to_datetime(
        daily[
            "observation_date"
        ],
        errors="coerce",
    )


    elevation = elevation[
        [
            "station_code",
            "station_elevation_m",
            "era5_elevation_m",
            "elevation_difference_m",
        ]
    ].copy()


    data = daily.merge(
        elevation,
        on="station_code",
        how="left",
        validate="many_to_one",
    )


    if (
        data[
            "elevation_difference_m"
        ]
        .isna()
        .any()
    ):

        raise RuntimeError(
            "Hiányzó elevation mismatch található."
        )


    # --------------------------------------------------------
    # Calendar fields.
    # --------------------------------------------------------

    data[
        "month"
    ] = (
        data[
            "observation_date"
        ]
        .dt
        .month
    )


    data[
        "month_name"
    ] = (
        data[
            "month"
        ]
        .map(
            MONTH_NAMES
        )
    )


    data[
        "season"
    ] = (
        data[
            "month"
        ]
        .map(
            SEASON_MAP
        )
    )


    return data


# ============================================================
# 8. APPLY COMMON ELEVATION CORRECTION
# ============================================================

def add_corrected_temperature_columns(
    data: pd.DataFrame,
) -> pd.DataFrame:
    """
    Létrehozza a common 6.0 °C/km sensitivity-corrected
    Tmin és Tmax ERA5 oszlopokat.
    """

    result = data.copy()


    correction = (
        LAPSE_RATE_C_PER_KM
        *
        result[
            "elevation_difference_m"
        ]
        /
        1000.0
    )


    result[
        "elevation_correction_c"
    ] = (
        correction
    )


    result[
        "min_temp_corrected_c"
    ] = (
        result[
            "min_temp_c"
        ]
        +
        correction
    )


    result[
        "max_temp_corrected_c"
    ] = (
        result[
            "max_temp_c"
        ]
        +
        correction
    )


    return result


# ============================================================
# 9. ONE GROUP ANALYSIS
# ============================================================

def evaluate_group(
    subset: pd.DataFrame,
    variable_name: str,
    station_column: str,
    era5_column: str,
    corrected_column: str,
) -> dict:
    """
    Egy adott station / month vagy station / season csoport
    raw és corrected metricjeit számolja.
    """

    raw_metrics = calculate_metrics(
        station_values=(
            subset[
                station_column
            ]
        ),
        era5_values=(
            subset[
                era5_column
            ]
        ),
    )


    corrected_metrics = calculate_metrics(
        station_values=(
            subset[
                station_column
            ]
        ),
        era5_values=(
            subset[
                corrected_column
            ]
        ),
    )


    return {
        "variable": (
            variable_name
        ),

        "n_raw": (
            raw_metrics[
                "n"
            ]
        ),

        "raw_mae_c": (
            raw_metrics[
                "mae_c"
            ]
        ),

        "raw_rmse_c": (
            raw_metrics[
                "rmse_c"
            ]
        ),

        "raw_bias_c": (
            raw_metrics[
                "bias_c"
            ]
        ),

        "raw_correlation": (
            raw_metrics[
                "correlation"
            ]
        ),

        "n_corrected": (
            corrected_metrics[
                "n"
            ]
        ),

        "corrected_mae_c": (
            corrected_metrics[
                "mae_c"
            ]
        ),

        "corrected_rmse_c": (
            corrected_metrics[
                "rmse_c"
            ]
        ),

        "corrected_bias_c": (
            corrected_metrics[
                "bias_c"
            ]
        ),

        "corrected_correlation": (
            corrected_metrics[
                "correlation"
            ]
        ),

        "rmse_change_c": (
            corrected_metrics[
                "rmse_c"
            ]
            -
            raw_metrics[
                "rmse_c"
            ]
        ),

        "bias_change_c": (
            corrected_metrics[
                "bias_c"
            ]
            -
            raw_metrics[
                "bias_c"
            ]
        ),
    }


# ============================================================
# 10. MONTHLY ANALYSIS
# ============================================================

def build_monthly_analysis(
    data: pd.DataFrame,
) -> pd.DataFrame:
    """
    Station × variable × calendar month raw/corrected metrics.
    """

    records = []


    for (
        station_code,
        station_data,
    ) in data.groupby(
        "station_code"
    ):

        station_name = (
            station_data[
                "station_name"
            ]
            .iloc[
                0
            ]
        )


        validation_role = (
            station_data[
                "validation_role"
            ]
            .iloc[
                0
            ]
        )


        elevation_difference = float(
            station_data[
                "elevation_difference_m"
            ]
            .iloc[
                0
            ]
        )


        correction_c = float(
            station_data[
                "elevation_correction_c"
            ]
            .iloc[
                0
            ]
        )


        for month in range(
            1,
            13,
        ):

            month_data = station_data[
                station_data[
                    "month"
                ]
                ==
                month
            ]


            for (
                variable_name,
                config,
            ) in VARIABLES.items():

                corrected_column = (
                    "min_temp_corrected_c"
                    if variable_name == "tmin"
                    else
                    "max_temp_corrected_c"
                )


                metrics = evaluate_group(
                    subset=month_data,
                    variable_name=variable_name,
                    station_column=(
                        config[
                            "station_column"
                        ]
                    ),
                    era5_column=(
                        config[
                            "era5_column"
                        ]
                    ),
                    corrected_column=(
                        corrected_column
                    ),
                )


                records.append(
                    {
                        "station_code": (
                            station_code
                        ),

                        "station_name": (
                            station_name
                        ),

                        "validation_role": (
                            validation_role
                        ),

                        "month": (
                            month
                        ),

                        "month_name": (
                            MONTH_NAMES[
                                month
                            ]
                        ),

                        "elevation_difference_m": (
                            elevation_difference
                        ),

                        "lapse_rate_c_per_km": (
                            LAPSE_RATE_C_PER_KM
                        ),

                        "elevation_correction_c": (
                            correction_c
                        ),

                        **metrics,
                    }
                )


    return pd.DataFrame(
        records
    )


# ============================================================
# 11. SEASONAL ANALYSIS
# ============================================================

def build_seasonal_analysis(
    data: pd.DataFrame,
) -> pd.DataFrame:
    """
    Station × variable × season raw/corrected metrics.

    A season itt pooled climatological season:
    minden 2010-2025 közötti DJF nap egy csoportban stb.

    Nem éves seasonal trendet számolunk.
    """

    records = []


    for (
        station_code,
        station_data,
    ) in data.groupby(
        "station_code"
    ):

        station_name = (
            station_data[
                "station_name"
            ]
            .iloc[
                0
            ]
        )


        validation_role = (
            station_data[
                "validation_role"
            ]
            .iloc[
                0
            ]
        )


        elevation_difference = float(
            station_data[
                "elevation_difference_m"
            ]
            .iloc[
                0
            ]
        )


        correction_c = float(
            station_data[
                "elevation_correction_c"
            ]
            .iloc[
                0
            ]
        )


        for season in [
            "DJF",
            "MAM",
            "JJA",
            "SON",
        ]:

            season_data = station_data[
                station_data[
                    "season"
                ]
                ==
                season
            ]


            for (
                variable_name,
                config,
            ) in VARIABLES.items():

                corrected_column = (
                    "min_temp_corrected_c"
                    if variable_name == "tmin"
                    else
                    "max_temp_corrected_c"
                )


                metrics = evaluate_group(
                    subset=season_data,
                    variable_name=variable_name,
                    station_column=(
                        config[
                            "station_column"
                        ]
                    ),
                    era5_column=(
                        config[
                            "era5_column"
                        ]
                    ),
                    corrected_column=(
                        corrected_column
                    ),
                )


                records.append(
                    {
                        "station_code": (
                            station_code
                        ),

                        "station_name": (
                            station_name
                        ),

                        "validation_role": (
                            validation_role
                        ),

                        "season": (
                            season
                        ),

                        "season_order": (
                            SEASON_ORDER[
                                season
                            ]
                        ),

                        "elevation_difference_m": (
                            elevation_difference
                        ),

                        "lapse_rate_c_per_km": (
                            LAPSE_RATE_C_PER_KM
                        ),

                        "elevation_correction_c": (
                            correction_c
                        ),

                        **metrics,
                    }
                )


    return pd.DataFrame(
        records
    )


# ============================================================
# 12. MAIN
# ============================================================

def main() -> None:
    """
    Lefuttatja a South Tyrol monthly / seasonal residual-bias
    diagnosztikát.
    """

    print()

    print(
        "=" * 110
    )

    print(
        "SOUTH TYROL TEMPERATURE BIAS SEASONALITY"
    )

    print(
        "=" * 110
    )


    print(
        f"Common elevation-correction sensitivity: "
        f"{LAPSE_RATE_C_PER_KM:.1f} °C/km"
    )


    # ========================================================
    # 13. LOAD + CORRECT
    # ========================================================

    data = load_analysis_data()


    data = add_corrected_temperature_columns(
        data
    )


    print(
        f"Daily calendar rows: "
        f"{len(data):,}"
    )


    # ========================================================
    # 14. ANALYSES
    # ========================================================

    monthly = build_monthly_analysis(
        data
    )


    seasonal = build_seasonal_analysis(
        data
    )


    # ========================================================
    # 15. SAVE
    # ========================================================

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    monthly.to_csv(
        MONTHLY_FILE,
        index=False,
    )


    seasonal.to_csv(
        SEASONAL_FILE,
        index=False,
    )


    # ========================================================
    # 16. SEASONAL TERMINAL SUMMARY
    # ========================================================

    print()

    print(
        "=" * 110
    )

    print(
        "SEASONAL RAW VS ELEVATION-CORRECTED BIAS"
    )

    print(
        "=" * 110
    )


    seasonal_display = (
        seasonal[
            [
                "station_code",
                "station_name",
                "validation_role",
                "season",
                "season_order",
                "variable",
                "n_raw",
                "raw_rmse_c",
                "raw_bias_c",
                "corrected_rmse_c",
                "corrected_bias_c",
            ]
        ]
        .sort_values(
            [
                "validation_role",
                "season_order",
                "variable",
            ]
        )
        .drop(
            columns=[
                "season_order",
            ]
        )
    )


    print(
        seasonal_display.to_string(
            index=False,
            float_format=lambda value: (
                f"{value:.4f}"
            ),
        )
    )


    # ========================================================
    # 17. MONTHLY RESIDUAL-BIAS EXTREMES
    # ========================================================

    print()

    print(
        "=" * 110
    )

    print(
        "MONTHLY CORRECTED-BIAS RANGE BY STATION × VARIABLE"
    )

    print(
        "=" * 110
    )


    range_records = []


    for (
        station_code,
        variable,
    ), subset in monthly.groupby(
        [
            "station_code",
            "variable",
        ]
    ):

        min_row = (
            subset
            .sort_values(
                "corrected_bias_c"
            )
            .iloc[
                0
            ]
        )


        max_row = (
            subset
            .sort_values(
                "corrected_bias_c",
                ascending=False,
            )
            .iloc[
                0
            ]
        )


        range_records.append(
            {
                "station_code": (
                    station_code
                ),

                "station_name": (
                    subset[
                        "station_name"
                    ]
                    .iloc[
                        0
                    ]
                ),

                "variable": (
                    variable
                ),

                "most_negative_month": (
                    min_row[
                        "month_name"
                    ]
                ),

                "most_negative_bias_c": (
                    min_row[
                        "corrected_bias_c"
                    ]
                ),

                "most_positive_month": (
                    max_row[
                        "month_name"
                    ]
                ),

                "most_positive_bias_c": (
                    max_row[
                        "corrected_bias_c"
                    ]
                ),

                "monthly_bias_range_c": (
                    max_row[
                        "corrected_bias_c"
                    ]
                    -
                    min_row[
                        "corrected_bias_c"
                    ]
                ),
            }
        )


    bias_ranges = pd.DataFrame(
        range_records
    )


    print(
        bias_ranges.to_string(
            index=False,
            float_format=lambda value: (
                f"{value:.4f}"
            ),
        )
    )


    # ========================================================
    # 18. OUTPUT
    # ========================================================

    print()

    print(
        "Output:"
    )


    print(
        f"  {MONTHLY_FILE}"
    )


    print(
        f"  {SEASONAL_FILE}"
    )


    print()

    print(
        "=" * 110
    )

    print(
        "SEASONALITY ANALYSIS COMPLETE ✅"
    )

    print(
        "=" * 110
    )


if __name__ == "__main__":

    main()