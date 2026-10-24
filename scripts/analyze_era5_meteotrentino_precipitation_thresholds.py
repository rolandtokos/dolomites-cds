"""
ERA5 ↔ MeteoTrentino többküszöbös csapadék skill analysis
==========================================================

Cél
---
A három kiválasztott MeteoTrentino referenciaállomáson
megvizsgáljuk, hogyan változik az ERA5 csapadék-esemény
felismerési képessége különböző napi csapadékküszöbök mellett.

Vizsgált küszöbök
-----------------
    0.1 mm/day
    1.0 mm/day
    5.0 mm/day
    10.0 mm/day
    20.0 mm/day

A cél annak megértése, hogy az ERA5:

- túl sok nagyon gyenge csapadékos napot jelez-e;
- hogyan viselkedik közepes csapadéknál;
- mennyire ismeri fel a jelentősebb eseményeket.

Kontingenciatábla
-----------------
HIT:
    station >= threshold
    ERA5 >= threshold

MISS:
    station >= threshold
    ERA5 < threshold

FALSE ALARM:
    station < threshold
    ERA5 >= threshold

CORRECT NEGATIVE:
    station < threshold
    ERA5 < threshold

Skill metrikák
--------------
POD:
    H / (H + M)

FAR:
    F / (H + F)

CSI:
    H / (H + M + F)

Frequency Bias:
    (H + F) / (H + M)

Értelmezés
----------
POD:
    1.0 ideális

FAR:
    0.0 ideális

CSI:
    1.0 ideális

Frequency Bias:
    1.0 ideális

    > 1.0:
        ERA5 túl sok eseményt jelez

    < 1.0:
        ERA5 túl kevés eseményt jelez

Mennyiségi metrikák
-------------------
Minden threshold esetén külön kiszámítjuk a csapadék
mennyiségi hibákat azokra a napokra, amikor a station
elérte az adott küszöböt.

Számított metrikák:

- MAE
- RMSE
- bias
- Pearson r

Quality filtering
-----------------
Csak:

    precipitation_quality == 1

állomási adatokat használunk.

Hiányzó értéket nem imputálunk.

Error definíció
---------------
    ERA5 - station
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
    "era5_vs_meteotrentino_precipitation_threshold_skill.csv"
)


# ============================================================
# 3. TESZTELT CSAPADÉKKÜSZÖBÖK
# ============================================================

THRESHOLDS_MM = [
    0.1,
    1.0,
    5.0,
    10.0,
    20.0,
]


# ============================================================
# 4. BIZTONSÁGOS OSZTÁS
# ============================================================

def safe_divide(
    numerator: float,
    denominator: float,
) -> float:
    """
    Nullával történő osztás esetén NaN értéket ad vissza.
    """

    if denominator == 0:
        return np.nan

    return (
        numerator
        /
        denominator
    )


# ============================================================
# 5. MENNYISÉGI METRIKÁK
# ============================================================

def calculate_continuous_metrics(
    station_values: pd.Series,
    era5_values: pd.Series,
) -> dict:
    """
    Kiszámítja a csapadékmennyiség validációs metrikáit.

    Error:
        ERA5 - station
    """

    if len(
        station_values
    ) == 0:

        return {
            "mae_mm": np.nan,
            "rmse_mm": np.nan,
            "bias_era5_minus_station_mm": np.nan,
            "pearson_r": np.nan,
        }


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
        "mae_mm": mae,

        "rmse_mm": rmse,

        "bias_era5_minus_station_mm": (
            bias
        ),

        "pearson_r": (
            pearson_r
        ),
    }


# ============================================================
# 6. EGY STATION × THRESHOLD KOMBINÁCIÓ
# ============================================================

def analyze_threshold(
    station_data: pd.DataFrame,
    threshold_mm: float,
) -> dict:
    """
    Egy állomás egy adott csapadékküszöb melletti
    skill metrikáit számítja ki.
    """

    station_id = (
        station_data[
            "station_id"
        ]
        .iloc[0]
    )


    station_name = (
        station_data[
            "station_name"
        ]
        .iloc[0]
    )


    # --------------------------------------------------------
    # Csak megfelelő minőségű csapadékadat
    # --------------------------------------------------------

    valid = station_data[
        (
            station_data[
                "precipitation_quality"
            ]
            ==
            1
        )
        &
        station_data[
            "precipitation_mm"
        ].notna()
        &
        station_data[
            "daily_precipitation_mm"
        ].notna()
    ].copy()


    # ========================================================
    # 7. EVENT CLASSIFICATION
    # ========================================================

    valid[
        "station_event"
    ] = (
        valid[
            "precipitation_mm"
        ]
        >=
        threshold_mm
    )


    valid[
        "era5_event"
    ] = (
        valid[
            "daily_precipitation_mm"
        ]
        >=
        threshold_mm
    )


    # ========================================================
    # 8. CONTINGENCY TABLE
    # ========================================================

    hits = int(
        (
            valid[
                "station_event"
            ]
            &
            valid[
                "era5_event"
            ]
        ).sum()
    )


    misses = int(
        (
            valid[
                "station_event"
            ]
            &
            ~valid[
                "era5_event"
            ]
        ).sum()
    )


    false_alarms = int(
        (
            ~valid[
                "station_event"
            ]
            &
            valid[
                "era5_event"
            ]
        ).sum()
    )


    correct_negatives = int(
        (
            ~valid[
                "station_event"
            ]
            &
            ~valid[
                "era5_event"
            ]
        ).sum()
    )


    observed_events = (
        hits
        +
        misses
    )


    era5_events = (
        hits
        +
        false_alarms
    )


    # ========================================================
    # 9. SKILL METRICS
    # ========================================================

    pod = safe_divide(
        hits,
        hits + misses,
    )


    far = safe_divide(
        false_alarms,
        hits + false_alarms,
    )


    csi = safe_divide(
        hits,
        (
            hits
            +
            misses
            +
            false_alarms
        ),
    )


    frequency_bias = safe_divide(
        era5_events,
        observed_events,
    )


    accuracy = safe_divide(
        (
            hits
            +
            correct_negatives
        ),
        len(
            valid
        ),
    )


    # ========================================================
    # 10. MENNYISÉGI HIBA A STATION EVENT NAPOKON
    # ========================================================
    #
    # Például 10 mm threshold esetén csak azokat a napokat
    # nézzük, amikor az állomás legalább 10 mm-t mért.
    #
    # Ez megmutatja, hogyan becsüli az ERA5 a ténylegesen
    # jelentős események mennyiségét.
    # ========================================================

    observed_event_days = valid[
        valid[
            "station_event"
        ]
    ].copy()


    continuous = (
        calculate_continuous_metrics(
            observed_event_days[
                "precipitation_mm"
            ].astype(
                float
            ),

            observed_event_days[
                "daily_precipitation_mm"
            ].astype(
                float
            ),
        )
    )


    # --------------------------------------------------------
    # Átlagos csapadék az eseménynapokon
    # --------------------------------------------------------

    station_event_mean = (
        observed_event_days[
            "precipitation_mm"
        ]
        .mean()
    )


    era5_event_mean = (
        observed_event_days[
            "daily_precipitation_mm"
        ]
        .mean()
    )


    return {
        "station_id": (
            station_id
        ),

        "station_name": (
            station_name
        ),

        "threshold_mm": (
            threshold_mm
        ),

        "valid_days": (
            len(
                valid
            )
        ),

        "observed_events": (
            observed_events
        ),

        "era5_events": (
            era5_events
        ),

        "hits": (
            hits
        ),

        "misses": (
            misses
        ),

        "false_alarms": (
            false_alarms
        ),

        "correct_negatives": (
            correct_negatives
        ),

        "pod": (
            pod
        ),

        "far": (
            far
        ),

        "csi": (
            csi
        ),

        "frequency_bias": (
            frequency_bias
        ),

        "accuracy": (
            accuracy
        ),

        "station_event_mean_mm": (
            station_event_mean
        ),

        "era5_on_station_event_mean_mm": (
            era5_event_mean
        ),

        **continuous,
    }


# ============================================================
# 11. FŐPROGRAM
# ============================================================

def main() -> None:
    """
    Lefuttatja az összes:

        station × precipitation threshold

    kombinációt.
    """

    print()

    print(
        "============================================================"
    )

    print(
        "ERA5 ↔ METEOTRENTINO TÖBBKÜSZÖBÖS "
        "CSAPADÉK SKILL"
    )

    print(
        "============================================================"
    )


    if not INPUT_FILE.exists():

        raise FileNotFoundError(
            f"Nem található input:\n"
            f"{INPUT_FILE}"
        )


    dataframe = pd.read_csv(
        INPUT_FILE,
        parse_dates=[
            "observation_date",
        ],
    )


    records = []


    # ========================================================
    # 12. ÁLLOMÁS × THRESHOLD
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


        for threshold_mm in (
            THRESHOLDS_MM
        ):

            record = analyze_threshold(
                station_data,
                threshold_mm,
            )


            records.append(
                record
            )


    result = pd.DataFrame(
        records
    )


    result = result.sort_values(
        [
            "station_id",
            "threshold_mm",
        ]
    ).reset_index(
        drop=True
    )


    # ========================================================
    # 13. OUTPUT MENTÉS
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
    # 14. TERMINÁL OUTPUT ÁLLOMÁSONKÉNT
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
        ].copy()


        station_name = (
            station_result[
                "station_name"
            ]
            .iloc[0]
        )


        print(
            "============================================================"
        )

        print(
            f"{station_id} / {station_name}"
        )

        print(
            "============================================================"
        )


        # ----------------------------------------------------
        # Eseményszámok
        # ----------------------------------------------------

        print()

        print(
            "ESEMÉNYSZÁMOK"
        )

        print(
            "------------------------------------------------------------"
        )


        print(
            station_result[
                [
                    "threshold_mm",
                    "observed_events",
                    "era5_events",
                    "hits",
                    "misses",
                    "false_alarms",
                ]
            ].to_string(
                index=False,
            )
        )


        # ----------------------------------------------------
        # Skill
        # ----------------------------------------------------

        print()

        print(
            "SKILL METRIKÁK"
        )

        print(
            "------------------------------------------------------------"
        )


        print(
            station_result[
                [
                    "threshold_mm",
                    "pod",
                    "far",
                    "csi",
                    "frequency_bias",
                    "accuracy",
                ]
            ].to_string(
                index=False,
                float_format=lambda value: (
                    f"{value:.4f}"
                ),
            )
        )


        # ----------------------------------------------------
        # Mennyiségi metrikák
        # ----------------------------------------------------

        print()

        print(
            "MENNYISÉGI METRIKÁK "
            "A STATION EVENT NAPOKON"
        )

        print(
            "------------------------------------------------------------"
        )


        print(
            station_result[
                [
                    "threshold_mm",
                    "station_event_mean_mm",
                    "era5_on_station_event_mean_mm",
                    "mae_mm",
                    "rmse_mm",
                    "bias_era5_minus_station_mm",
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


    # ========================================================
    # 15. FREQUENCY BIAS ÖSSZEFOGLALÓ
    # ========================================================

    print(
        "============================================================"
    )

    print(
        "FREQUENCY BIAS ÖSSZEFOGLALÓ"
    )

    print(
        "============================================================"
    )


    frequency_pivot = result.pivot(
        index="threshold_mm",
        columns="station_name",
        values="frequency_bias",
    )


    print(
        frequency_pivot.to_string(
            float_format=lambda value: (
                f"{value:.3f}"
            ),
        )
    )


    # ========================================================
    # 16. CSI ÖSSZEFOGLALÓ
    # ========================================================

    print()

    print(
        "============================================================"
    )

    print(
        "CSI ÖSSZEFOGLALÓ"
    )

    print(
        "============================================================"
    )


    csi_pivot = result.pivot(
        index="threshold_mm",
        columns="station_name",
        values="csi",
    )


    print(
        csi_pivot.to_string(
            float_format=lambda value: (
                f"{value:.3f}"
            ),
        )
    )


    # ========================================================
    # 17. BEFEJEZÉS
    # ========================================================

    print()

    print(
        "Értelmezés:"
    )

    print(
        "  POD -> 1.0 a jobb"
    )

    print(
        "  FAR -> 0.0 a jobb"
    )

    print(
        "  CSI -> 1.0 a jobb"
    )

    print(
        "  Frequency bias -> 1.0 az ideális"
    )

    print(
        "  Bias(mm) = ERA5 - station"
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
        "TÖBBKÜSZÖBÖS CSAPADÉK SKILL BEFEJEZVE ✅"
    )

    print(
        "============================================================"
    )


if __name__ == "__main__":

    main()