"""
South Tyrol ERA5 temperature elevation-correction sensitivity test
==================================================================

Cél
---
A South Tyrol ERA5 ↔ corrected station Tmin/Tmax baseline validáció
után megvizsgáljuk, mennyire változnak a hibák egyszerű
elevation-based temperature correction mellett.

Ez ugyanaz a módszertani sensitivity test, amelyet korábban
MeteoTrentinónál is alkalmaztunk.

Végleges állomások
------------------
LOW
    22210MS  St. Martin in Passeier

MID
    41000MS  Toblach / Dobbiaco

HIGH
    11400MS  Hintermartell / Alta Val Martello

Korrekció
---------
Az ERA5 model elevation és a station elevation különbsége:

    elevation_difference_m
        =
    era5_elevation_m - station_elevation_m

A korrigált ERA5 hőmérséklet:

    corrected_era5_temp
        =
    raw_era5_temp
        +
    lapse_rate_c_per_km
        *
    elevation_difference_m / 1000

Példa
-----
Ha:

    station elevation = 600 m
    ERA5 elevation    = 1600 m

akkor:

    elevation difference = +1000 m

Az ERA5 modellfelszín magasabban van, tehát várhatóan hidegebb.
6 °C/km sensitivity correction mellett:

    corrected = raw ERA5 + 6 °C

FONTOS
------
Ez NEM egy fizikailag "helyes" vagy tényleges lapse rate becslése.

A teszt célja:

    - sensitivity analysis;
    - az orography-related bias vizsgálata;
    - annak ellenőrzése, hogy a magasságkorrekció
      csökkenti-e az ERA5 hibát.

A station-specific optimumok különbözhetnek egymástól.

A South Tyrol corrected temperature local calendar day
00:00-24:00, míg a jelenlegi ERA5 Silver UTC calendar day.

Ezért ez továbbra is SAME-DATE BASELINE sensitivity test.

Bias convention
---------------
    bias = ERA5 - station

Tesztelt lapse rate-ek
----------------------
Ugyanazok, mint a Trentino tesztben:

    0.0
    2.0
    3.0
    4.0
    5.0
    6.0
    6.5
    7.0
    8.0
    9.0 °C/km

0.0 = baseline, nincs elevation correction.

Értékelés
---------
Külön vizsgáljuk:

    Tmin
    Tmax

és három szinten:

    1. station × variable
    2. ALL stations × Tmin/Tmax
    3. ALL stations × ALL temperature variables

Metrics:

    n
    MAE
    RMSE
    bias
    Pearson correlation

Elsődleges optimalizációs metric:

    RMSE

Output
------
reports/validation/south_tyrol/

    south_tyrol_temperature_elevation_correction_sensitivity.csv

    south_tyrol_temperature_elevation_correction_best.csv
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


# ============================================================
# 1. INPUT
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
# 2. OUTPUT
# ============================================================

OUTPUT_DIR = Path(
    "reports/validation/south_tyrol"
)

OUTPUT_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_temperature_elevation_correction_sensitivity.csv"
)

BEST_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_temperature_elevation_correction_best.csv"
)


# ============================================================
# 3. TESTED LAPSE RATES
# ============================================================
#
# Ugyanaz a sensitivity grid, mint MeteoTrentinónál.
#
# Ez fontos, mert így a két régió tesztje közvetlenül
# összehasonlítható.
#
# 0.0:
#     baseline / nincs elevation correction
#
# 6.5:
#     klasszikus referenciaérték
#
# FONTOS:
# A teszt eredményéből nem következik, hogy a legjobb
# numerikus érték egy fizikailag univerzális lapse rate.
# ============================================================

LAPSE_RATES = [
    0.0,
    2.0,
    3.0,
    4.0,
    5.0,
    6.0,
    6.5,
    7.0,
    8.0,
    9.0,
]


# ============================================================
# 4. VARIABLE DEFINITIONS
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
# 5. METRIC CALCULATION
# ============================================================

def calculate_metrics(
    station_values: pd.Series,
    era5_values: pd.Series,
) -> dict:
    """
    Standard ERA5 ↔ station validation metrics.

    Missing value esetén az adott pár kiesik.

    Bias convention:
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
# 6. LOAD DAILY PAIRS
# ============================================================

def load_daily_pairs() -> pd.DataFrame:
    """
    Betölti a korábbi South Tyrol Tmin/Tmax baseline
    validation napi pair tábláját.
    """

    if not DAILY_PAIRS_FILE.exists():

        raise FileNotFoundError(
            f"Daily validation pairs nem található:\n"
            f"{DAILY_PAIRS_FILE}"
        )


    dataframe = pd.read_csv(
        DAILY_PAIRS_FILE
    )


    required_columns = {
        "station_code",
        "station_name",
        "validation_role",
        "era5_grid_id",
        "observation_date",
        "tmin_c",
        "min_temp_c",
        "tmax_c",
        "max_temp_c",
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
            "Hiányzó daily-pair oszlopok: "
            f"{sorted(missing_columns)}"
        )


    dataframe[
        "observation_date"
    ] = pd.to_datetime(
        dataframe[
            "observation_date"
        ],
        errors="coerce",
    )


    return dataframe


# ============================================================
# 7. LOAD ELEVATION MISMATCH
# ============================================================

def load_elevation_data() -> pd.DataFrame:
    """
    Betölti a már elkészült station ↔ ERA5
    model-elevation diagnosztikát.
    """

    if not ELEVATION_FILE.exists():

        raise FileNotFoundError(
            f"Elevation mismatch file nem található:\n"
            f"{ELEVATION_FILE}"
        )


    elevation = pd.read_csv(
        ELEVATION_FILE
    )


    required_columns = {
        "station_code",
        "station_elevation_m",
        "era5_elevation_m",
        "elevation_difference_m",
    }


    missing_columns = (
        required_columns
        -
        set(
            elevation.columns
        )
    )


    if missing_columns:

        raise RuntimeError(
            "Hiányzó elevation oszlopok: "
            f"{sorted(missing_columns)}"
        )


    # --------------------------------------------------------
    # Station code-nként pontosan egy elevation row kell.
    # --------------------------------------------------------

    duplicates = int(
        elevation[
            "station_code"
        ]
        .duplicated(
            keep=False
        )
        .sum()
    )


    if duplicates > 0:

        raise RuntimeError(
            f"{duplicates} duplicate station row "
            f"az elevation inputban."
        )


    return elevation[
        [
            "station_code",
            "station_elevation_m",
            "era5_elevation_m",
            "elevation_difference_m",
        ]
    ].copy()


# ============================================================
# 8. BUILD ANALYSIS TABLE
# ============================================================

def build_analysis_table(
    daily_pairs: pd.DataFrame,
    elevation: pd.DataFrame,
) -> pd.DataFrame:
    """
    Hozzárendeli minden napi validation pairhez a station
    és ERA5 modellmagasságot.

    many_to_one:
        sok napi row
            ->
        egy station elevation row
    """

    merged = daily_pairs.merge(
        elevation,
        on="station_code",
        how="left",
        validate="many_to_one",
    )


    missing_elevation = (
        merged[
            "elevation_difference_m"
        ]
        .isna()
    )


    if missing_elevation.any():

        affected = sorted(
            merged.loc[
                missing_elevation,
                "station_code",
            ]
            .dropna()
            .unique()
        )


        raise RuntimeError(
            "Hiányzó ERA5 elevation adat stationökhöz: "
            f"{affected}"
        )


    return merged


# ============================================================
# 9. APPLY ELEVATION CORRECTION
# ============================================================

def corrected_temperature(
    raw_era5_temperature: pd.Series,
    elevation_difference_m: pd.Series,
    lapse_rate_c_per_km: float,
) -> pd.Series:
    """
    Egyszerű elevation sensitivity correction.

    Formula
    -------
    corrected =
        raw ERA5
        +
        lapse rate
        *
        (ERA5 elevation - station elevation) / 1000

    Példa
    -----
    ERA5 model surface 1000 m-rel magasabb:

        difference = +1000 m

    6 °C/km mellett:

        corrected ERA5 = raw ERA5 + 6 °C

    Ha az ERA5 modellfelszín alacsonyabban van,
    a difference negatív, tehát a correction lehűti
    az ERA5 értéket.
    """

    correction_c = (
        lapse_rate_c_per_km
        *
        elevation_difference_m
        /
        1000.0
    )


    return (
        raw_era5_temperature
        +
        correction_c
    )


# ============================================================
# 10. SINGLE STATION × VARIABLE EVALUATION
# ============================================================

def evaluate_station_variable(
    station_data: pd.DataFrame,
    station_code: str,
    station_name: str,
    validation_role: str,
    variable_name: str,
    station_column: str,
    era5_column: str,
    lapse_rate: float,
) -> dict:
    """
    Egy station × variable × lapse-rate kombináció
    validációs metricjeit számolja.
    """

    corrected = corrected_temperature(
        raw_era5_temperature=(
            station_data[
                era5_column
            ]
        ),
        elevation_difference_m=(
            station_data[
                "elevation_difference_m"
            ]
        ),
        lapse_rate_c_per_km=(
            lapse_rate
        ),
    )


    metrics = calculate_metrics(
        station_values=(
            station_data[
                station_column
            ]
        ),
        era5_values=(
            corrected
        ),
    )


    station_elevation = float(
        station_data[
            "station_elevation_m"
        ]
        .iloc[
            0
        ]
    )


    era5_elevation = float(
        station_data[
            "era5_elevation_m"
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


    correction_c = (
        lapse_rate
        *
        elevation_difference
        /
        1000.0
    )


    return {
        "scope": "station",

        "station_code": (
            station_code
        ),

        "station_name": (
            station_name
        ),

        "validation_role": (
            validation_role
        ),

        "variable": (
            variable_name
        ),

        "station_elevation_m": (
            station_elevation
        ),

        "era5_elevation_m": (
            era5_elevation
        ),

        "elevation_difference_m": (
            elevation_difference
        ),

        "lapse_rate_c_per_km": (
            lapse_rate
        ),

        "temperature_correction_c": (
            correction_c
        ),

        "n": (
            metrics[
                "n"
            ]
        ),

        "mae_c": (
            metrics[
                "mae_c"
            ]
        ),

        "rmse_c": (
            metrics[
                "rmse_c"
            ]
        ),

        "bias_c": (
            metrics[
                "bias_c"
            ]
        ),

        "correlation": (
            metrics[
                "correlation"
            ]
        ),
    }


# ============================================================
# 11. ALL-STATION VARIABLE EVALUATION
# ============================================================

def evaluate_all_stations_variable(
    dataframe: pd.DataFrame,
    variable_name: str,
    station_column: str,
    era5_column: str,
    lapse_rate: float,
) -> dict:
    """
    Egy adott variable-re az összes kiválasztott station
    napi pairjeit együttesen értékeli.

    Példa:
        ALL stations × Tmin
    """

    corrected = corrected_temperature(
        raw_era5_temperature=(
            dataframe[
                era5_column
            ]
        ),
        elevation_difference_m=(
            dataframe[
                "elevation_difference_m"
            ]
        ),
        lapse_rate_c_per_km=(
            lapse_rate
        ),
    )


    metrics = calculate_metrics(
        station_values=(
            dataframe[
                station_column
            ]
        ),
        era5_values=(
            corrected
        ),
    )


    return {
        "scope": "all_stations",

        "station_code": "ALL",

        "station_name": (
            "All selected South Tyrol stations"
        ),

        "validation_role": "all",

        "variable": (
            variable_name
        ),

        "station_elevation_m": np.nan,

        "era5_elevation_m": np.nan,

        "elevation_difference_m": np.nan,

        "lapse_rate_c_per_km": (
            lapse_rate
        ),

        "temperature_correction_c": np.nan,

        "n": (
            metrics[
                "n"
            ]
        ),

        "mae_c": (
            metrics[
                "mae_c"
            ]
        ),

        "rmse_c": (
            metrics[
                "rmse_c"
            ]
        ),

        "bias_c": (
            metrics[
                "bias_c"
            ]
        ),

        "correlation": (
            metrics[
                "correlation"
            ]
        ),
    }


# ============================================================
# 12. ALL VARIABLES COMBINED
# ============================================================

def evaluate_all_temperatures(
    dataframe: pd.DataFrame,
    lapse_rate: float,
) -> dict:
    """
    Tmin és Tmax pair-eket egymás alá fűzi, és egyetlen
    combined RMSE / MAE / bias metricet számol.

    Ez használható arra, hogy legyen egy egyszerű
    "overall South Tyrol" sensitivity score.

    A Tmin és Tmax külön eredménye továbbra is elsődlegesen
    megmarad és külön értelmezendő.
    """

    frames = []


    for variable_name, config in VARIABLES.items():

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


        corrected = corrected_temperature(
            raw_era5_temperature=(
                dataframe[
                    era5_column
                ]
            ),
            elevation_difference_m=(
                dataframe[
                    "elevation_difference_m"
                ]
            ),
            lapse_rate_c_per_km=(
                lapse_rate
            ),
        )


        frame = pd.DataFrame(
            {
                "variable": (
                    variable_name
                ),

                "station": (
                    dataframe[
                        station_column
                    ]
                ),

                "era5": (
                    corrected
                ),
            }
        )


        frames.append(
            frame
        )


    combined = pd.concat(
        frames,
        ignore_index=True,
    )


    metrics = calculate_metrics(
        station_values=(
            combined[
                "station"
            ]
        ),
        era5_values=(
            combined[
                "era5"
            ]
        ),
    )


    return {
        "scope": "all_stations_all_variables",

        "station_code": "ALL",

        "station_name": (
            "All selected South Tyrol stations"
        ),

        "validation_role": "all",

        "variable": "all_temperature",

        "station_elevation_m": np.nan,

        "era5_elevation_m": np.nan,

        "elevation_difference_m": np.nan,

        "lapse_rate_c_per_km": (
            lapse_rate
        ),

        "temperature_correction_c": np.nan,

        "n": (
            metrics[
                "n"
            ]
        ),

        "mae_c": (
            metrics[
                "mae_c"
            ]
        ),

        "rmse_c": (
            metrics[
                "rmse_c"
            ]
        ),

        "bias_c": (
            metrics[
                "bias_c"
            ]
        ),

        "correlation": (
            metrics[
                "correlation"
            ]
        ),
    }


# ============================================================
# 13. MAIN
# ============================================================

def main() -> None:
    """
    Lefuttatja a teljes South Tyrol lapse-rate
    sensitivity tesztet.
    """

    print()

    print(
        "=" * 105
    )

    print(
        "SOUTH TYROL ERA5 TEMPERATURE ELEVATION-CORRECTION SENSITIVITY TEST"
    )

    print(
        "=" * 105
    )


    print(
        "Bias convention: ERA5 - station"
    )


    print(
        "Correction:"
    )


    print(
        "  ERA5 corrected = ERA5 raw "
        "+ lapse_rate * "
        "(ERA5 elevation - station elevation) / 1000"
    )


    print()

    print(
        "Tested lapse rates:"
    )


    print(
        "  "
        +
        ", ".join(
            f"{value:g}"
            for value
            in LAPSE_RATES
        )
        +
        " °C/km"
    )


    # ========================================================
    # 14. LOAD INPUTS
    # ========================================================

    daily_pairs = (
        load_daily_pairs()
    )


    elevation = (
        load_elevation_data()
    )


    dataframe = (
        build_analysis_table(
            daily_pairs=daily_pairs,
            elevation=elevation,
        )
    )


    print()

    print(
        f"Daily calendar rows: "
        f"{len(dataframe):,}"
    )


    print(
        f"Stations: "
        f"{dataframe['station_code'].nunique()}"
    )


    # ========================================================
    # 15. ELEVATION INVENTORY
    # ========================================================

    print()

    print(
        "=" * 105
    )

    print(
        "ELEVATION INPUT"
    )

    print(
        "=" * 105
    )


    elevation_display = (
        dataframe[
            [
                "station_code",
                "station_name",
                "validation_role",
                "station_elevation_m",
                "era5_elevation_m",
                "elevation_difference_m",
            ]
        ]
        .drop_duplicates(
            subset=[
                "station_code",
            ]
        )
        .sort_values(
            "station_elevation_m"
        )
    )


    print(
        elevation_display.to_string(
            index=False,
            float_format=lambda value: (
                f"{value:.3f}"
            ),
        )
    )


    result_records = []


    # ========================================================
    # 16. LAPSE-RATE LOOP
    # ========================================================

    for lapse_rate in LAPSE_RATES:

        # ====================================================
        # 17. INDIVIDUAL STATIONS
        # ====================================================

        for (
            station_code,
            station_data,
        ) in dataframe.groupby(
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


            for (
                variable_name,
                config,
            ) in VARIABLES.items():

                result_records.append(
                    evaluate_station_variable(
                        station_data=station_data,
                        station_code=station_code,
                        station_name=station_name,
                        validation_role=validation_role,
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
                        lapse_rate=(
                            lapse_rate
                        ),
                    )
                )


        # ====================================================
        # 18. ALL STATIONS × VARIABLE
        # ====================================================

        for (
            variable_name,
            config,
        ) in VARIABLES.items():

            result_records.append(
                evaluate_all_stations_variable(
                    dataframe=dataframe,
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
                    lapse_rate=(
                        lapse_rate
                    ),
                )
            )


        # ====================================================
        # 19. ALL STATIONS × ALL VARIABLES
        # ====================================================

        result_records.append(
            evaluate_all_temperatures(
                dataframe=dataframe,
                lapse_rate=lapse_rate,
            )
        )


    # ========================================================
    # 20. RESULT DATAFRAME
    # ========================================================

    results = pd.DataFrame(
        result_records
    )


    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    results.to_csv(
        OUTPUT_FILE,
        index=False,
    )


    # ========================================================
    # 21. STATION-SPECIFIC BEST LAPSE RATE
    # ========================================================

    station_results = results[
        results[
            "scope"
        ]
        ==
        "station"
    ].copy()


    station_best = (
        station_results
        .sort_values(
            [
                "station_code",
                "variable",
                "rmse_c",
                "mae_c",
            ]
        )
        .groupby(
            [
                "station_code",
                "variable",
            ],
            as_index=False,
        )
        .first()
    )


    # ========================================================
    # 22. ALL-STATION Tmin/Tmax BEST
    # ========================================================

    all_station_results = results[
        results[
            "scope"
        ]
        ==
        "all_stations"
    ].copy()


    all_station_best = (
        all_station_results
        .sort_values(
            [
                "variable",
                "rmse_c",
                "mae_c",
            ]
        )
        .groupby(
            "variable",
            as_index=False,
        )
        .first()
    )


    # ========================================================
    # 23. OVERALL BEST
    # ========================================================

    overall_results = results[
        results[
            "scope"
        ]
        ==
        "all_stations_all_variables"
    ].copy()


    overall_best = (
        overall_results
        .sort_values(
            [
                "rmse_c",
                "mae_c",
            ]
        )
        .iloc[
            0
        ]
    )


    # ========================================================
    # 24. SAVE BEST RESULTS
    # ========================================================

    best_output_parts = []


    station_best_output = (
        station_best.copy()
    )


    station_best_output[
        "best_category"
    ] = (
        "station_variable"
    )


    best_output_parts.append(
        station_best_output
    )


    all_station_best_output = (
        all_station_best.copy()
    )


    all_station_best_output[
        "best_category"
    ] = (
        "all_stations_variable"
    )


    best_output_parts.append(
        all_station_best_output
    )


    overall_best_output = pd.DataFrame(
        [
            overall_best.to_dict()
        ]
    )


    overall_best_output[
        "best_category"
    ] = (
        "all_stations_all_variables"
    )


    best_output_parts.append(
        overall_best_output
    )


    best_output = pd.concat(
        best_output_parts,
        ignore_index=True,
    )


    best_output.to_csv(
        BEST_FILE,
        index=False,
    )


    # ========================================================
    # 25. PRINT STATION-SPECIFIC RESULTS
    # ========================================================

    print()

    print(
        "=" * 105
    )

    print(
        "BEST LAPSE RATE BY STATION × VARIABLE"
    )

    print(
        "=" * 105
    )


    print(
        station_best[
            [
                "station_code",
                "station_name",
                "validation_role",
                "variable",
                "elevation_difference_m",
                "lapse_rate_c_per_km",
                "temperature_correction_c",
                "n",
                "mae_c",
                "rmse_c",
                "bias_c",
                "correlation",
            ]
        ]
        .sort_values(
            [
                "validation_role",
                "variable",
            ]
        )
        .to_string(
            index=False,
            float_format=lambda value: (
                f"{value:.4f}"
            ),
        )
    )


    # ========================================================
    # 26. ALL-STATION Tmin/Tmax RESULTS
    # ========================================================

    print()

    print(
        "=" * 105
    )

    print(
        "BEST LAPSE RATE — ALL STATIONS BY VARIABLE"
    )

    print(
        "=" * 105
    )


    print(
        all_station_best[
            [
                "variable",
                "lapse_rate_c_per_km",
                "n",
                "mae_c",
                "rmse_c",
                "bias_c",
                "correlation",
            ]
        ]
        .sort_values(
            "variable"
        )
        .to_string(
            index=False,
            float_format=lambda value: (
                f"{value:.4f}"
            ),
        )
    )


    # ========================================================
    # 27. OVERALL SOUTH TYROL RESULT
    # ========================================================

    print()

    print(
        "=" * 105
    )

    print(
        "OVERALL SOUTH TYROL LAPSE-RATE TEST"
    )

    print(
        "=" * 105
    )


    print(
        f"Best combined lapse rate: "
        f"{overall_best['lapse_rate_c_per_km']:.1f} °C/km"
    )


    print(
        f"n:    "
        f"{int(overall_best['n']):,}"
    )


    print(
        f"MAE:  "
        f"{overall_best['mae_c']:.4f} °C"
    )


    print(
        f"RMSE: "
        f"{overall_best['rmse_c']:.4f} °C"
    )


    print(
        f"bias: "
        f"{overall_best['bias_c']:+.4f} °C"
    )


    print(
        f"r:    "
        f"{overall_best['correlation']:.4f}"
    )


    # ========================================================
    # 28. BASELINE VS BEST
    # ========================================================

    baseline = (
        overall_results[
            np.isclose(
                overall_results[
                    "lapse_rate_c_per_km"
                ],
                0.0,
            )
        ]
        .iloc[
            0
        ]
    )


    rmse_improvement = (
        baseline[
            "rmse_c"
        ]
        -
        overall_best[
            "rmse_c"
        ]
    )


    mae_improvement = (
        baseline[
            "mae_c"
        ]
        -
        overall_best[
            "mae_c"
        ]
    )


    print()

    print(
        "Baseline (0.0 °C/km):"
    )


    print(
        f"  MAE:  "
        f"{baseline['mae_c']:.4f} °C"
    )


    print(
        f"  RMSE: "
        f"{baseline['rmse_c']:.4f} °C"
    )


    print(
        f"  bias: "
        f"{baseline['bias_c']:+.4f} °C"
    )


    print()

    print(
        "Improvement vs baseline:"
    )


    print(
        f"  MAE reduction:  "
        f"{mae_improvement:.4f} °C"
    )


    print(
        f"  RMSE reduction: "
        f"{rmse_improvement:.4f} °C"
    )


    # ========================================================
    # 29. BOUNDARY CHECK
    # ========================================================
    #
    # Ha a legjobb combined érték a tesztelt tartomány
    # maximumán van, akkor nem jelentjük ki, hogy 9 °C/km
    # az optimum.
    #
    # Ilyenkor a következő körben csak kibővítjük a
    # sensitivity gridet.
    # ========================================================

    max_tested_lapse_rate = max(
        LAPSE_RATES
    )


    print()

    print(
        "=" * 105
    )

    print(
        "SENSITIVITY INTERPRETATION"
    )

    print(
        "=" * 105
    )


    if np.isclose(
        overall_best[
            "lapse_rate_c_per_km"
        ],
        max_tested_lapse_rate,
    ):

        print(
            "⚠️ A combined minimum RMSE a tesztelt "
            "felső határon van."
        )


        print(
            "Ez NEM jelenti azt, hogy 9 °C/km a valódi "
            "vagy optimális fizikai lapse rate."
        )


        print(
            "Ha szükséges, a sensitivity range-et később "
            "kibővítjük."
        )

    else:

        print(
            "A combined minimum RMSE a tesztelt tartomány "
            "belső értékén található."
        )


    print()

    print(
        "FONTOS:"
    )


    print(
        "A legjobb numerikus lapse rate-et sensitivity "
        "eredményként értelmezzük, nem univerzális "
        "fizikai lapse rate-ként."
    )


    # ========================================================
    # 30. OUTPUT
    # ========================================================

    print()

    print(
        "Output:"
    )


    print(
        f"  {OUTPUT_FILE}"
    )


    print(
        f"  {BEST_FILE}"
    )


    print()

    print(
        "=" * 105
    )

    print(
        "ELEVATION-CORRECTION SENSITIVITY TEST COMPLETE ✅"
    )

    print(
        "=" * 105
    )


if __name__ == "__main__":

    main()