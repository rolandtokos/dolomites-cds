"""
ERA5 ↔ MeteoTrentino dátumillesztési sanity check
==================================================

Cél
---
A baseline station-validation elkészülte után ellenőrizzük,
hogy az ERA5 és MeteoTrentino napi adatok valóban ugyanahhoz
a meteorológiai naphoz vannak-e rendelve.

A vizsgálat szándékosan összehasonlítja:

    station D
    ↔ ERA5 D-2

    station D
    ↔ ERA5 D-1

    station D
    ↔ ERA5 D

    station D
    ↔ ERA5 D+1

    station D
    ↔ ERA5 D+2

A helyes időillesztés esetén a 0 napos lagnek kell
a legerősebb kapcsolatot adnia.

Különösen fontos ez csapadéknál, mert a MeteoTrentino
Hydstra napi csapadék timestampjét korábban egy nappal
vissza kellett normalizálnunk.

Vizsgált változók
-----------------
1. napi átlaghőmérséklet
2. napi csapadék

A minimum és maximum hőmérsékletet ehhez a sanity checkhez
nem szükséges külön vizsgálni.

Lag definíció
-------------
lag_days = 0

    station D ↔ ERA5 D

lag_days = +1

    station D ↔ ERA5 D+1

lag_days = -1

    station D ↔ ERA5 D-1

Elvárt eredmény
---------------
Mindhárom állomásnál és mindkét változónál várhatóan:

    lag_days = 0

adja a legjobb vagy egyértelműen legjobb eredményt.

Ha nem, akkor a dátumillesztést újra kell vizsgálnunk.
"""

from pathlib import Path

import math

import numpy as np
import pandas as pd


# ============================================================
# 1. INPUT
# ============================================================

INPUT_FILE = Path(
    "data/processed/analytics/stations/"
    "meteotrentino/validation/"
    "era5_vs_meteotrentino_daily_pairs_2010_2025.csv"
)


# ============================================================
# 2. OUTPUT
# ============================================================

OUTPUT_FILE = Path(
    "data/processed/analytics/stations/"
    "meteotrentino/validation/"
    "era5_vs_meteotrentino_date_alignment_check.csv"
)


# ============================================================
# 3. TESZTELT LAG-EK
# ============================================================

LAGS = [
    -2,
    -1,
    0,
    1,
    2,
]


# ============================================================
# 4. VÁLTOZÓK
# ============================================================

VARIABLES = [
    {
        "variable": "mean_temperature",
        "station_column": "temperature_mean_c",
        "quality_column": "temperature_mean_quality",
        "era5_column": "avg_temp_c",
    },
    {
        "variable": "precipitation",
        "station_column": "precipitation_mm",
        "quality_column": "precipitation_quality",
        "era5_column": "daily_precipitation_mm",
    },
]


# ============================================================
# 5. METRIKÁK
# ============================================================

def calculate_metrics(
    station_values: pd.Series,
    era5_values: pd.Series,
) -> dict:
    """
    MAE, RMSE, bias és Pearson-korreláció számítása.

    Error definíció:

        ERA5 - station
    """

    errors = (
        era5_values
        -
        station_values
    )


    mae = (
        errors
        .abs()
        .mean()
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


    if (
        len(
            station_values
        )
        >=
        2
        and
        station_values.std() > 0
        and
        era5_values.std() > 0
    ):

        pearson_r = station_values.corr(
            era5_values
        )


    else:

        pearson_r = np.nan


    return {
        "mae": mae,
        "rmse": rmse,
        "bias": bias,
        "pearson_r": pearson_r,
    }


# ============================================================
# 6. EGY STATION / VARIABLE / LAG TESZT
# ============================================================

def evaluate_lag(
    station_data: pd.DataFrame,
    variable: dict,
    lag_days: int,
) -> dict:
    """
    Összekapcsolja a station D napot az ERA5 D+lag nappal.

    Példa:

        lag_days = +1

    esetén:

        station 2015-01-10
        ↔
        ERA5    2015-01-11
    """

    station_column = variable[
        "station_column"
    ]


    quality_column = variable[
        "quality_column"
    ]


    era5_column = variable[
        "era5_column"
    ]


    # --------------------------------------------------------
    # STATION OLDAL
    # --------------------------------------------------------

    station_frame = station_data[
        [
            "observation_date",
            station_column,
            quality_column,
        ]
    ].copy()


    station_frame = station_frame[
        (
            station_frame[
                quality_column
            ]
            ==
            1
        )
        &
        station_frame[
            station_column
        ].notna()
    ]


    # --------------------------------------------------------
    # ERA5 OLDAL
    # --------------------------------------------------------

    era5_frame = station_data[
        [
            "observation_date",
            era5_column,
        ]
    ].copy()


    era5_frame = era5_frame.rename(
        columns={
            "observation_date": (
                "era5_source_date"
            ),
        }
    )


    # Ha lag = +1:
    #
    # station D
    # ↔ ERA5 D+1
    #
    # ezért az ERA5 source date-ből egy napot
    # levonunk a join key létrehozásához.
    era5_frame[
        "station_comparison_date"
    ] = (
        era5_frame[
            "era5_source_date"
        ]
        -
        pd.Timedelta(
            days=lag_days
        )
    )


    # --------------------------------------------------------
    # MERGE
    # --------------------------------------------------------

    comparison = station_frame.merge(
        era5_frame,
        left_on="observation_date",
        right_on="station_comparison_date",
        how="inner",
        validate="one_to_one",
    )


    comparison = comparison[
        comparison[
            era5_column
        ].notna()
    ].copy()


    n = len(
        comparison
    )


    metrics = calculate_metrics(
        comparison[
            station_column
        ].astype(
            float
        ),
        comparison[
            era5_column
        ].astype(
            float
        ),
    )


    return {
        "n": n,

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

        "pearson_r": (
            metrics[
                "pearson_r"
            ]
        ),
    }


# ============================================================
# 7. FŐPROGRAM
# ============================================================

def main() -> None:
    """
    Lefuttatja az összes station × variable × lag
    kombinációt.
    """

    print()

    print(
        "============================================================"
    )

    print(
        "ERA5 ↔ METEOTRENTINO DÁTUMILLESZTÉS TESZT"
    )

    print(
        "============================================================"
    )


    if not INPUT_FILE.exists():

        raise FileNotFoundError(
            f"Nem található:\n{INPUT_FILE}"
        )


    dataframe = pd.read_csv(
        INPUT_FILE,
        parse_dates=[
            "observation_date",
        ],
    )


    records = []


    # ========================================================
    # ÁLLOMÁSONKÉNT
    # ========================================================

    for station_id in sorted(
        dataframe[
            "station_id"
        ].unique()
    ):

        station_data = dataframe[
            dataframe[
                "station_id"
            ]
            ==
            station_id
        ].copy()


        station_name = (
            station_data[
                "station_name"
            ]
            .iloc[
                0
            ]
        )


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


        # ====================================================
        # VÁLTOZÓNKÉNT
        # ====================================================

        for variable in VARIABLES:

            print()

            print(
                variable[
                    "variable"
                ].upper()
            )


            variable_records = []


            for lag_days in LAGS:

                metrics = evaluate_lag(
                    station_data,
                    variable,
                    lag_days,
                )


                record = {
                    "station_id": station_id,

                    "station_name": (
                        station_name
                    ),

                    "variable": (
                        variable[
                            "variable"
                        ]
                    ),

                    "lag_days": (
                        lag_days
                    ),

                    "n": (
                        metrics[
                            "n"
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
                            "bias_era5_minus_station"
                        ]
                    ),

                    "pearson_r": (
                        metrics[
                            "pearson_r"
                        ]
                    ),
                }


                records.append(
                    record
                )


                variable_records.append(
                    record
                )


            variable_df = pd.DataFrame(
                variable_records
            )


            print(
                variable_df[
                    [
                        "lag_days",
                        "n",
                        "mae",
                        "rmse",
                        "bias_era5_minus_station",
                        "pearson_r",
                    ]
                ].to_string(
                    index=False,
                    float_format=lambda value: (
                        f"{value:.4f}"
                    ),
                )
            )


            # ------------------------------------------------
            # Legjobb korreláció
            # ------------------------------------------------

            best_correlation = (
                variable_df
                .sort_values(
                    "pearson_r",
                    ascending=False,
                )
                .iloc[
                    0
                ]
            )


            # ------------------------------------------------
            # Legkisebb RMSE
            # ------------------------------------------------

            best_rmse = (
                variable_df
                .sort_values(
                    "rmse",
                    ascending=True,
                )
                .iloc[
                    0
                ]
            )


            print()


            print(
                "Legjobb Pearson r:"
            )


            print(
                f"  lag = "
                f"{int(best_correlation['lag_days']):+d} nap"
                f" | r = "
                f"{best_correlation['pearson_r']:.4f}"
            )


            print(
                "Legkisebb RMSE:"
            )


            print(
                f"  lag = "
                f"{int(best_rmse['lag_days']):+d} nap"
                f" | RMSE = "
                f"{best_rmse['rmse']:.4f}"
            )


    # ========================================================
    # OUTPUT
    # ========================================================

    result = pd.DataFrame(
        records
    )


    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )


    result.to_csv(
        OUTPUT_FILE,
        index=False,
    )


    print()

    print(
        "============================================================"
    )

    print(
        "DÁTUMILLESZTÉS TESZT BEFEJEZVE ✅"
    )

    print(
        "============================================================"
    )


    print(
        f"Output:"
    )


    print(
        f"  {OUTPUT_FILE}"
    )


if __name__ == "__main__":

    main()