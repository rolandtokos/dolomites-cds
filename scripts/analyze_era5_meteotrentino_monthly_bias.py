"""
ERA5 ↔ MeteoTrentino havi hőmérsékleti bias elemzés
====================================================

Cél
---
A három kiválasztott MeteoTrentino referenciaállomáson
megvizsgáljuk, hogyan változik az ERA5 napi átlaghőmérsékleti
hibája hónapról hónapra.

Ez a szezonális bias elemzés finomabb változata.

Vizsgálati kérdés
-----------------
A bias:

- közel állandó egész évben;
- csak évszakosan változik;
- vagy konkrét havi szerkezete van?

A vizsgálat a NYERS, nem magasságkorrigált ERA5
hőmérsékletet használja.

Error definíció
---------------
    error = ERA5 - station

Pozitív bias:
    ERA5 melegebb az állomásnál.

Negatív bias:
    ERA5 hidegebb az állomásnál.

Számított metrikák
------------------
Állomás × hónap bontásban:

- n
- station mean
- ERA5 mean
- MAE
- RMSE
- bias
- Pearson r

Output
------
data/processed/analytics/stations/meteotrentino/validation/
    era5_vs_meteotrentino_monthly_temperature_metrics.csv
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
    "era5_vs_meteotrentino_monthly_temperature_metrics.csv"
)


# ============================================================
# 3. HÓNAPNEVEK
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


# ============================================================
# 4. METRIKASZÁMÍTÁS
# ============================================================

def calculate_metrics(
    dataframe: pd.DataFrame,
) -> dict:
    """
    Napi átlaghőmérséklet alapján validációs
    metrikákat számít.

    Error definíció:

        ERA5 - station
    """

    station_values = dataframe[
        "temperature_mean_c"
    ].astype(float)


    era5_values = dataframe[
        "avg_temp_c"
    ].astype(float)


    errors = (
        era5_values
        -
        station_values
    )


    # --------------------------------------------------------
    # MAE
    # --------------------------------------------------------

    mae = (
        errors
        .abs()
        .mean()
    )


    # --------------------------------------------------------
    # RMSE
    # --------------------------------------------------------

    rmse = math.sqrt(
        np.mean(
            np.square(
                errors
            )
        )
    )


    # --------------------------------------------------------
    # BIAS
    # --------------------------------------------------------

    bias = (
        errors.mean()
    )


    # --------------------------------------------------------
    # PEARSON KORRELÁCIÓ
    # --------------------------------------------------------

    if (
        len(
            dataframe
        )
        >= 2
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
        "n": len(
            dataframe
        ),

        "station_mean_c": (
            station_values.mean()
        ),

        "era5_mean_c": (
            era5_values.mean()
        ),

        "mae_c": mae,

        "rmse_c": rmse,

        "bias_era5_minus_station_c": (
            bias
        ),

        "pearson_r": (
            pearson_r
        ),
    }


# ============================================================
# 5. FŐPROGRAM
# ============================================================

def main() -> None:
    """
    Állomás × hónap bontásban kiszámítja az ERA5 ↔
    MeteoTrentino napi átlaghőmérsékleti metrikákat.
    """

    print()

    print(
        "============================================================"
    )

    print(
        "ERA5 ↔ METEOTRENTINO HAVI HŐMÉRSÉKLETI BIAS"
    )

    print(
        "============================================================"
    )


    # --------------------------------------------------------
    # Input ellenőrzése
    # --------------------------------------------------------

    if not INPUT_FILE.exists():

        raise FileNotFoundError(
            f"Nem található input:\n"
            f"{INPUT_FILE}"
        )


    # --------------------------------------------------------
    # Daily pairs betöltése
    # --------------------------------------------------------

    dataframe = pd.read_csv(
        INPUT_FILE,
        parse_dates=[
            "observation_date",
        ],
    )


    # --------------------------------------------------------
    # Csak valid állomási hőmérsékletek
    # --------------------------------------------------------
    #
    # Ugyanazt a quality szabályt használjuk,
    # mint a baseline validációban:
    #
    #     temperature_mean_quality == 1
    #
    # Hiányzó adatot nem imputálunk.
    # --------------------------------------------------------

    dataframe = dataframe[
        (
            dataframe[
                "temperature_mean_quality"
            ]
            ==
            1
        )
        &
        dataframe[
            "temperature_mean_c"
        ].notna()
        &
        dataframe[
            "avg_temp_c"
        ].notna()
    ].copy()


    # --------------------------------------------------------
    # Hónap meghatározása
    # --------------------------------------------------------

    dataframe[
        "month"
    ] = (
        dataframe[
            "observation_date"
        ]
        .dt
        .month
    )


    # ========================================================
    # 6. STATION × MONTH METRIKÁK
    # ========================================================

    records = []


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
            .iloc[0]
        )


        for month in range(
            1,
            13,
        ):

            monthly = station_data[
                station_data[
                    "month"
                ]
                ==
                month
            ].copy()


            if monthly.empty:

                continue


            metrics = calculate_metrics(
                monthly
            )


            records.append(
                {
                    "station_id": (
                        station_id
                    ),

                    "station_name": (
                        station_name
                    ),

                    "month": (
                        month
                    ),

                    "month_name": (
                        MONTH_NAMES[
                            month
                        ]
                    ),

                    "n": (
                        metrics[
                            "n"
                        ]
                    ),

                    "station_mean_c": (
                        metrics[
                            "station_mean_c"
                        ]
                    ),

                    "era5_mean_c": (
                        metrics[
                            "era5_mean_c"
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

                    "bias_era5_minus_station_c": (
                        metrics[
                            "bias_era5_minus_station_c"
                        ]
                    ),

                    "pearson_r": (
                        metrics[
                            "pearson_r"
                        ]
                    ),
                }
            )


    result = pd.DataFrame(
        records
    )


    # --------------------------------------------------------
    # Stabil rendezés
    # --------------------------------------------------------

    result = result.sort_values(
        [
            "station_id",
            "month",
        ]
    ).reset_index(
        drop=True
    )


    # ========================================================
    # 7. CSV MENTÉS
    # ========================================================

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )


    result.to_csv(
        OUTPUT_FILE,
        index=False,
    )


    # ========================================================
    # 8. TERMINÁL OUTPUT
    # ========================================================

    print()


    for station_id in sorted(
        result[
            "station_id"
        ].unique()
    ):

        station_result = result[
            result[
                "station_id"
            ]
            ==
            station_id
        ]


        station_name = (
            station_result[
                "station_name"
            ]
            .iloc[0]
        )


        print(
            "------------------------------------------------------------"
        )

        print(
            f"{station_id} / {station_name}"
        )

        print(
            "------------------------------------------------------------"
        )


        print(
            station_result[
                [
                    "month",
                    "month_name",
                    "n",
                    "mae_c",
                    "rmse_c",
                    "bias_era5_minus_station_c",
                    "pearson_r",
                ]
            ].to_string(
                index=False,
                float_format=lambda value: (
                    f"{value:.4f}"
                ),
            )
        )


        # ----------------------------------------------------
        # Legnagyobb abszolút havi bias
        # ----------------------------------------------------

        station_result = (
            station_result.copy()
        )


        station_result[
            "abs_bias"
        ] = (
            station_result[
                "bias_era5_minus_station_c"
            ]
            .abs()
        )


        worst_bias = (
            station_result
            .sort_values(
                "abs_bias",
                ascending=False,
            )
            .iloc[0]
        )


        best_bias = (
            station_result
            .sort_values(
                "abs_bias",
                ascending=True,
            )
            .iloc[0]
        )


        print()


        print(
            "Legnagyobb abszolút havi bias:"
        )


        print(
            f"  {worst_bias['month_name']} "
            f"({int(worst_bias['month'])})"
            f" -> "
            f"{worst_bias['bias_era5_minus_station_c']:+.4f} °C"
        )


        print(
            "Legkisebb abszolút havi bias:"
        )


        print(
            f"  {best_bias['month_name']} "
            f"({int(best_bias['month'])})"
            f" -> "
            f"{best_bias['bias_era5_minus_station_c']:+.4f} °C"
        )


        print()


    # ========================================================
    # 9. BEFEJEZÉS
    # ========================================================

    print(
        "Bias definíció:"
    )

    print(
        "  ERA5 - station"
    )


    print()

    print(
        f"Output:"
    )

    print(
        f"  {OUTPUT_FILE}"
    )


    print()

    print(
        "============================================================"
    )

    print(
        "HAVI BIAS ELEMZÉS BEFEJEZVE ✅"
    )

    print(
        "============================================================"
    )


if __name__ == "__main__":

    main()