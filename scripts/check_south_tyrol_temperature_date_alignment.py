"""
South Tyrol ERA5 ↔ station temperature date-alignment check
============================================================

Cél
---
A South Tyrol corrected daily Tmin/Tmax baseline validáció után
ellenőrizzük, hogy nincs-e egy teljes napos dátumeltolás az ERA5
és az állomási idősor között.

Tesztelt lag-ek
---------------
    -2
    -1
     0
    +1
    +2 nap

Lag definíció
-------------
lag = 0
    ERA5 D ↔ station D

lag = +1
    ERA5 D ↔ station D+1

lag = -1
    ERA5 D ↔ station D-1

A station corrected hőmérséklet:
    local calendar day 00:00–24:00

A jelenlegi ERA5 Silver:
    UTC calendar day 00:00–24:00

A CET/CEST miatti 1–2 órás különbséget ez a teszt NEM oldja fel,
de azt megmutatja, hogy nincs-e véletlenül egy teljes napos
label-alignment probléma.

Értékelés
---------
Minden station × variable × lag kombinációra:

    n
    MAE
    RMSE
    bias = ERA5 - station
    Pearson r

A legjobb lag-et két szempontból is kiírjuk:

    1. highest correlation
    2. lowest RMSE

Ha mindkettő lag=0:
    a napi dátumillesztés rendben van.

Output
------
reports/validation/south_tyrol/
    south_tyrol_temperature_date_alignment_2010_2025.csv
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


# ============================================================
# 1. INPUT / OUTPUT
# ============================================================

INPUT_FILE = Path(
    "reports/validation/south_tyrol/"
    "south_tyrol_temperature_validation_daily_pairs_2010_2025.csv"
)

OUTPUT_FILE = Path(
    "reports/validation/south_tyrol/"
    "south_tyrol_temperature_date_alignment_2010_2025.csv"
)


# ============================================================
# 2. TESTED LAGS
# ============================================================

LAGS = [
    -2,
    -1,
    0,
    1,
    2,
]


# ============================================================
# 3. VARIABLES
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
# 4. METRICS
# ============================================================

def calculate_metrics(
    station_values: pd.Series,
    era5_values: pd.Series,
) -> dict:
    """
    Standard validation metrics.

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
        pair["era5"]
        -
        pair["station"]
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
        pair["station"].nunique() > 1
        and
        pair["era5"].nunique() > 1
    ):

        correlation = float(
            pair["station"].corr(
                pair["era5"]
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
# 5. MAIN
# ============================================================

def main() -> None:
    """
    Lefuttatja a lag sensitivity tesztet.
    """

    print()

    print(
        "=" * 100
    )

    print(
        "SOUTH TYROL TEMPERATURE DATE-ALIGNMENT CHECK"
    )

    print(
        "=" * 100
    )


    if not INPUT_FILE.exists():

        raise FileNotFoundError(
            f"Nem található input:\n"
            f"{INPUT_FILE}"
        )


    data = pd.read_csv(
        INPUT_FILE
    )


    data[
        "observation_date"
    ] = pd.to_datetime(
        data[
            "observation_date"
        ],
        errors="coerce",
    )


    required_columns = {
        "station_code",
        "station_name",
        "validation_role",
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
            data.columns
        )
    )


    if missing_columns:

        raise RuntimeError(
            "Hiányzó input columns: "
            f"{sorted(missing_columns)}"
        )


    result_records = []


    # ========================================================
    # 6. STATION LOOP
    # ========================================================

    for station_code, station_data in data.groupby(
        "station_code"
    ):

        station_data = (
            station_data
            .sort_values(
                "observation_date"
            )
            .reset_index(
                drop=True
            )
        )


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


        print()

        print(
            "=" * 100
        )

        print(
            f"{station_code} / "
            f"{station_name} / "
            f"{validation_role.upper()}"
        )

        print(
            "=" * 100
        )


        # ====================================================
        # 7. VARIABLE LOOP
        # ====================================================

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


            print()

            print(
                variable_name.upper()
            )


            # ------------------------------------------------
            # ERA5 series:
            #
            # date
            # era5_value
            # ------------------------------------------------

            era5_series = (
                station_data[
                    [
                        "observation_date",
                        era5_column,
                    ]
                ]
                .rename(
                    columns={
                        "observation_date": "era5_date",
                        era5_column: "era5_value",
                    }
                )
                .copy()
            )


            # ------------------------------------------------
            # Station series:
            #
            # station_date
            # station_value
            # ------------------------------------------------

            station_series = (
                station_data[
                    [
                        "observation_date",
                        station_column,
                    ]
                ]
                .rename(
                    columns={
                        "observation_date": "station_date",
                        station_column: "station_value",
                    }
                )
                .copy()
            )


            # =================================================
            # 8. LAG LOOP
            # =================================================

            for lag_days in LAGS:

                shifted_station = (
                    station_series.copy()
                )


                # --------------------------------------------
                # Definíció:
                #
                # lag +1:
                # ERA5 D ↔ station D+1
                #
                # Ezért station D+1-hez
                # compare_date = D.
                # --------------------------------------------

                shifted_station[
                    "era5_date"
                ] = (
                    shifted_station[
                        "station_date"
                    ]
                    -
                    pd.to_timedelta(
                        lag_days,
                        unit="D",
                    )
                )


                merged = era5_series.merge(
                    shifted_station[
                        [
                            "era5_date",
                            "station_date",
                            "station_value",
                        ]
                    ],
                    on="era5_date",
                    how="inner",
                    validate="one_to_one",
                )


                metrics = calculate_metrics(
                    station_values=(
                        merged[
                            "station_value"
                        ]
                    ),
                    era5_values=(
                        merged[
                            "era5_value"
                        ]
                    ),
                )


                result_records.append(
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

                        "variable": (
                            variable_name
                        ),

                        "lag_days": (
                            lag_days
                        ),

                        "lag_definition": (
                            "ERA5 D vs station D+lag"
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
                )


                print(
                    f"  lag={lag_days:+d} "
                    f"| n={metrics['n']:4d} "
                    f"| MAE={metrics['mae_c']:.4f} "
                    f"| RMSE={metrics['rmse_c']:.4f} "
                    f"| bias={metrics['bias_c']:+.4f} "
                    f"| r={metrics['correlation']:.4f}"
                )


    # ========================================================
    # 9. RESULT DATAFRAME
    # ========================================================

    results = pd.DataFrame(
        result_records
    )


    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )


    results.to_csv(
        OUTPUT_FILE,
        index=False,
    )


    # ========================================================
    # 10. BEST LAG SUMMARY
    # ========================================================

    print()

    print(
        "=" * 100
    )

    print(
        "BEST LAG SUMMARY"
    )

    print(
        "=" * 100
    )


    summary_records = []


    for (
        station_code,
        variable,
    ), subset in results.groupby(
        [
            "station_code",
            "variable",
        ]
    ):

        subset = subset.copy()


        best_r_row = (
            subset
            .sort_values(
                [
                    "correlation",
                    "rmse_c",
                ],
                ascending=[
                    False,
                    True,
                ],
            )
            .iloc[
                0
            ]
        )


        best_rmse_row = (
            subset
            .sort_values(
                [
                    "rmse_c",
                    "correlation",
                ],
                ascending=[
                    True,
                    False,
                ],
            )
            .iloc[
                0
            ]
        )


        station_name = (
            subset[
                "station_name"
            ]
            .iloc[
                0
            ]
        )


        summary_records.append(
            {
                "station_code": (
                    station_code
                ),

                "station_name": (
                    station_name
                ),

                "variable": (
                    variable
                ),

                "best_correlation_lag": (
                    int(
                        best_r_row[
                            "lag_days"
                        ]
                    )
                ),

                "best_correlation": (
                    float(
                        best_r_row[
                            "correlation"
                        ]
                    )
                ),

                "best_rmse_lag": (
                    int(
                        best_rmse_row[
                            "lag_days"
                        ]
                    )
                ),

                "best_rmse_c": (
                    float(
                        best_rmse_row[
                            "rmse_c"
                        ]
                    )
                ),
            }
        )


    summary = pd.DataFrame(
        summary_records
    )


    print(
        summary.to_string(
            index=False,
            float_format=lambda value: (
                f"{value:.4f}"
            ),
        )
    )


    # ========================================================
    # 11. ZERO-LAG DECISION
    # ========================================================

    zero_lag_closed = (
        (
            summary[
                "best_correlation_lag"
            ]
            ==
            0
        )
        &
        (
            summary[
                "best_rmse_lag"
            ]
            ==
            0
        )
    )


    print()

    print(
        "=" * 100
    )

    print(
        "ALIGNMENT DECISION"
    )

    print(
        "=" * 100
    )


    print(
        f"Station-variable combinations: "
        f"{len(summary)}"
    )


    print(
        f"Best r AND best RMSE at lag 0: "
        f"{int(zero_lag_closed.sum())}"
        f"/"
        f"{len(summary)}"
    )


    if zero_lag_closed.all():

        print()

        print(
            "Date alignment closed ✅"
        )

        print(
            "All Tmin/Tmax combinations prefer lag=0."
        )

    else:

        print()

        print(
            "⚠️ At least one combination prefers "
            "a non-zero lag."
        )


    print()

    print(
        f"Output: {OUTPUT_FILE}"
    )


if __name__ == "__main__":

    main()