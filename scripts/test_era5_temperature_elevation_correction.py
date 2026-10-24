"""
ERA5 hőmérséklet magasságkorrekciós sensitivity teszt
======================================================

Cél
---
Megvizsgáljuk, hogy az ERA5 és a MeteoTrentino állomások
közötti felszínmagasság-különbség figyelembevétele mennyire
javítja a napi átlaghőmérséklet egyezését.

FONTOS
------
Ez NEM változtatja meg a baseline validációt.

A nyers ERA5 ↔ station eredmények továbbra is az elsődleges
validációs eredmények.

Ez egy külön diagnosztikai / sensitivity analysis.

Korrekció
---------
Ha az ERA5 modellfelszín magasabban van, mint az állomás,
akkor az ERA5 hőmérsékletét lefelé transzformálva melegíteni kell.

Ha alacsonyabban van, akkor hűteni kell.

Képlet:

    corrected_era5 =
        raw_era5
        +
        lapse_rate_c_per_km
        *
        (era5_elevation_m - station_elevation_m)
        / 1000

Példa
-----
ERA5 felszín:
    1300 m

Station:
    500 m

Eltérés:
    +800 m

6.5 °C/km lapse rate mellett:

    correction = +5.2 °C

A teszt több lapse rate értéket próbál ki.

Kimenet
-------
Megmutatjuk állomásonként és összesítve:

- MAE
- RMSE
- bias
- Pearson r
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
    "era5_temperature_elevation_correction_test.csv"
)


# ============================================================
# 3. ERA5 MODELLMAGASSÁGOK
# ============================================================

ERA5_ELEVATIONS = {
    "T0179": 1356.42,
    "T0032": 1015.83,
    "T0103": 1613.28,
}


# ============================================================
# 4. TESZTELT LAPSE RATE ÉRTÉKEK
# ============================================================
#
# 0.0 = nincs korrekció, vagyis baseline.
#
# A 6.5 °C/km klasszikus referenciaérték is szerepel.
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
# 5. METRIKÁK
# ============================================================

def calculate_metrics(
    station_values: pd.Series,
    era5_values: pd.Series,
) -> dict:
    """
    Validációs metrikákat számít.

    Error:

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
        len(station_values) >= 2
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
        "n": len(station_values),
        "mae": mae,
        "rmse": rmse,
        "bias": bias,
        "pearson_r": pearson_r,
    }


# ============================================================
# 6. EGY LAPSE RATE TESZTELÉSE
# ============================================================

def evaluate_lapse_rate(
    dataframe: pd.DataFrame,
    lapse_rate: float,
) -> list[dict]:
    """
    Egy adott lapse rate mellett elvégzi a
    magasságkorrekciót és állomásonként metrikákat számít.
    """

    records = []


    corrected_frames = []


    for station_id in sorted(
        dataframe[
            "station_id"
        ].unique()
    ):

        station = dataframe[
            dataframe[
                "station_id"
            ]
            ==
            station_id
        ].copy()


        station_name = (
            station[
                "station_name"
            ]
            .iloc[0]
        )


        station_elevation = float(
            station[
                "station_elevation_m"
            ]
            .iloc[0]
        )


        era5_elevation = (
            ERA5_ELEVATIONS[
                station_id
            ]
        )


        elevation_difference = (
            era5_elevation
            -
            station_elevation
        )


        # ----------------------------------------------------
        # Csak quality == 1 napi átlaghőmérséklet
        # ----------------------------------------------------

        valid = station[
            (
                station[
                    "temperature_mean_quality"
                ]
                ==
                1
            )
            &
            station[
                "temperature_mean_c"
            ].notna()
            &
            station[
                "avg_temp_c"
            ].notna()
        ].copy()


        # ----------------------------------------------------
        # Magasságkorrekció
        # ----------------------------------------------------

        correction_c = (
            lapse_rate
            *
            elevation_difference
            /
            1000.0
        )


        valid[
            "corrected_era5_temp_c"
        ] = (
            valid[
                "avg_temp_c"
            ]
            +
            correction_c
        )


        metrics = calculate_metrics(
            valid[
                "temperature_mean_c"
            ].astype(float),

            valid[
                "corrected_era5_temp_c"
            ].astype(float),
        )


        records.append(
            {
                "scope": "station",

                "station_id": station_id,

                "station_name": station_name,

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
        )


        valid[
            "station_id"
        ] = station_id


        corrected_frames.append(
            valid[
                [
                    "station_id",
                    "temperature_mean_c",
                    "corrected_era5_temp_c",
                ]
            ]
        )


    # ========================================================
    # ÖSSZESÍTETT METRIKA
    # ========================================================

    combined = pd.concat(
        corrected_frames,
        ignore_index=True,
    )


    combined_metrics = calculate_metrics(
        combined[
            "temperature_mean_c"
        ].astype(float),

        combined[
            "corrected_era5_temp_c"
        ].astype(float),
    )


    records.append(
        {
            "scope": "combined",

            "station_id": "ALL",

            "station_name": "All selected stations",

            "station_elevation_m": np.nan,

            "era5_elevation_m": np.nan,

            "elevation_difference_m": np.nan,

            "lapse_rate_c_per_km": (
                lapse_rate
            ),

            "temperature_correction_c": np.nan,

            "n": (
                combined_metrics[
                    "n"
                ]
            ),

            "mae": (
                combined_metrics[
                    "mae"
                ]
            ),

            "rmse": (
                combined_metrics[
                    "rmse"
                ]
            ),

            "bias_era5_minus_station": (
                combined_metrics[
                    "bias"
                ]
            ),

            "pearson_r": (
                combined_metrics[
                    "pearson_r"
                ]
            ),
        }
    )


    return records


# ============================================================
# 7. FŐPROGRAM
# ============================================================

def main() -> None:
    """
    Lefuttatja az elevation-correction sensitivity tesztet.
    """

    print()

    print(
        "============================================================"
    )

    print(
        "ERA5 HŐMÉRSÉKLET ELEVATION-CORRECTION TESZT"
    )

    print(
        "============================================================"
    )


    if not INPUT_FILE.exists():

        raise FileNotFoundError(
            f"Nem található input:\n{INPUT_FILE}"
        )


    dataframe = pd.read_csv(
        INPUT_FILE,
        parse_dates=[
            "observation_date",
        ],
    )


    records = []


    for lapse_rate in LAPSE_RATES:

        records.extend(
            evaluate_lapse_rate(
                dataframe,
                lapse_rate,
            )
        )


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


    # ========================================================
    # STATION EREDMÉNYEK
    # ========================================================

    print()

    print(
        "ÁLLOMÁSONKÉNTI LEGJOBB RMSE"
    )

    print(
        "------------------------------------------------------------"
    )


    station_results = result[
        result[
            "scope"
        ]
        ==
        "station"
    ]


    best_station = (
        station_results
        .sort_values(
            "rmse"
        )
        .groupby(
            [
                "station_id",
                "station_name",
            ],
            as_index=False,
        )
        .first()
    )


    print(
        best_station[
            [
                "station_id",
                "station_name",
                "elevation_difference_m",
                "lapse_rate_c_per_km",
                "temperature_correction_c",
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


    # ========================================================
    # COMBINED EREDMÉNY
    # ========================================================

    print()

    print(
        "ÖSSZESÍTETT LAPSE-RATE TESZT"
    )

    print(
        "------------------------------------------------------------"
    )


    combined = result[
        result[
            "scope"
        ]
        ==
        "combined"
    ].sort_values(
        "lapse_rate_c_per_km"
    )


    print(
        combined[
            [
                "lapse_rate_c_per_km",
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


    best_combined = combined.sort_values(
        "rmse"
    ).iloc[0]


    print()

    print(
        "Legjobb összesített RMSE:"
    )


    print(
        f"  lapse rate = "
        f"{best_combined['lapse_rate_c_per_km']:.1f} °C/km"
    )


    print(
        f"  RMSE = "
        f"{best_combined['rmse']:.4f} °C"
    )


    print(
        f"  MAE = "
        f"{best_combined['mae']:.4f} °C"
    )


    print(
        f"  bias = "
        f"{best_combined['bias_era5_minus_station']:.4f} °C"
    )


    print()

    print(
        "FONTOS:"
    )


    print(
        "  Ez sensitivity analysis, nem automatikus"
    )


    print(
        "  ERA5 bias-korrekció."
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
        "ELEVATION-CORRECTION TESZT BEFEJEZVE ✅"
    )

    print(
        "============================================================"
    )


if __name__ == "__main__":

    main()