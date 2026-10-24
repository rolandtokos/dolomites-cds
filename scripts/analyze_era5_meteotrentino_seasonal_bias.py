"""
ERA5 ↔ MeteoTrentino szezonális bias elemzés
=============================================

Cél
---
A három kiválasztott MeteoTrentino referenciaállomáson
megvizsgáljuk, hogy az ERA5 napi átlaghőmérsékleti hibája
évszakonként változik-e.

Ez fontos annak eldöntéséhez, hogy:

- a bias közel konstans-e;
- vagy jelentős szezonális szerkezete van.

A szezonok:

    DJF = tél
    MAM = tavasz
    JJA = nyár
    SON = ősz

A vizsgálat a NYERS, nem magasságkorrigált ERA5
hőmérsékleteket használja.

Error definíció:

    error = ERA5 - station
"""

from pathlib import Path

import math

import numpy as np
import pandas as pd


# ============================================================
# 1. INPUT / OUTPUT
# ============================================================

INPUT_FILE = Path(
    "data/processed/analytics/stations/"
    "meteotrentino/validation/"
    "era5_vs_meteotrentino_daily_pairs_2010_2025.csv"
)

OUTPUT_FILE = Path(
    "data/processed/analytics/stations/"
    "meteotrentino/validation/"
    "era5_vs_meteotrentino_seasonal_temperature_metrics.csv"
)


# ============================================================
# 2. SZEZON HOZZÁRENDELÉS
# ============================================================

def get_season(month: int) -> str:
    """
    Hónapból meteorológiai évszakot képez.
    """

    if month in (12, 1, 2):
        return "DJF"

    if month in (3, 4, 5):
        return "MAM"

    if month in (6, 7, 8):
        return "JJA"

    return "SON"


# ============================================================
# 3. METRIKÁK
# ============================================================

def calculate_metrics(
    dataframe: pd.DataFrame,
) -> dict:
    """
    Napi átlaghőmérsékleti validációs metrikák.

    Error:
        ERA5 - station
    """

    station = dataframe[
        "temperature_mean_c"
    ].astype(float)

    era5 = dataframe[
        "avg_temp_c"
    ].astype(float)

    error = (
        era5
        -
        station
    )

    mae = (
        error
        .abs()
        .mean()
    )

    rmse = math.sqrt(
        np.mean(
            np.square(
                error
            )
        )
    )

    bias = (
        error.mean()
    )

    pearson_r = (
        station.corr(
            era5
        )
    )

    return {
        "n": len(dataframe),

        "station_mean_c": (
            station.mean()
        ),

        "era5_mean_c": (
            era5.mean()
        ),

        "mae_c": mae,

        "rmse_c": rmse,

        "bias_era5_minus_station_c": bias,

        "pearson_r": pearson_r,
    }


# ============================================================
# 4. FŐPROGRAM
# ============================================================

def main() -> None:
    """
    Állomás × szezon bontásban kiszámítja
    a napi átlaghőmérsékleti metrikákat.
    """

    print()

    print(
        "============================================================"
    )

    print(
        "ERA5 ↔ METEOTRENTINO SZEZONÁLIS BIAS"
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


    # --------------------------------------------------------
    # Csak megfelelő minőségű station átlaghőmérséklet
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


    dataframe[
        "month"
    ] = dataframe[
        "observation_date"
    ].dt.month


    dataframe[
        "season"
    ] = dataframe[
        "month"
    ].map(
        get_season
    )


    records = []


    # ========================================================
    # STATION × SEASON
    # ========================================================

    season_order = [
        "DJF",
        "MAM",
        "JJA",
        "SON",
    ]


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
        ]


        station_name = (
            station_data[
                "station_name"
            ]
            .iloc[0]
        )


        for season in season_order:

            seasonal = station_data[
                station_data[
                    "season"
                ]
                ==
                season
            ]


            metrics = calculate_metrics(
                seasonal
            )


            records.append(
                {
                    "station_id": station_id,

                    "station_name": (
                        station_name
                    ),

                    "season": season,

                    **metrics,
                }
            )


    result = pd.DataFrame(
        records
    )


    # ========================================================
    # OUTPUT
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
    # TERMINÁL
    # ========================================================

    print()

    print(
        result[
            [
                "station_id",
                "station_name",
                "season",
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


    print()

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
        "SZEZONÁLIS BIAS ELEMZÉS BEFEJEZVE ✅"
    )

    print(
        "============================================================"
    )


if __name__ == "__main__":

    main()