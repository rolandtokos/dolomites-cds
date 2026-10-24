"""
ERA5 ↔ MeteoTrentino csapadék skill analysis
==============================================

Cél
---
A három kiválasztott MeteoTrentino referenciaállomáson
megvizsgáljuk, hogy az ERA5:

1. mennyire jól becsüli a napi csapadékmennyiséget;
2. mennyire jól ismeri fel a csapadékos napokat.

A baseline validációban már kiszámítottuk:

- MAE
- RMSE
- bias
- Pearson r

A csapadék esetében azonban ezek önmagukban nem elegendők.

Ezért esemény-alapú validációt is végzünk.

Csapadékos nap definíció
------------------------
Egy nap csapadékosnak számít, ha:

    precipitation >= 1.0 mm/day

Mind a station, mind az ERA5 esetében ugyanazt a
küszöbértéket használjuk.

Kontingenciatábla
-----------------
HIT:
    station wet
    ERA5 wet

MISS:
    station wet
    ERA5 dry

FALSE ALARM:
    station dry
    ERA5 wet

CORRECT NEGATIVE:
    station dry
    ERA5 dry

Skill metrikák
--------------
POD - Probability of Detection

    H / (H + M)

Megmutatja, hogy a tényleges csapadékos napok mekkora
részét találta el az ERA5.

FAR - False Alarm Ratio

    F / (H + F)

Megmutatja, hogy az ERA5 által jelzett csapadékos napok
mekkora része volt téves riasztás.

CSI - Critical Success Index

    H / (H + M + F)

A csapadékos események összesített találati mutatója.

Frequency Bias

    (H + F) / (H + M)

Értelmezés:

    1.0  -> megfelelő eseménygyakoriság
    >1.0 -> ERA5 túl sok wet day-t jelez
    <1.0 -> ERA5 túl kevés wet day-t jelez

Continuous wet-day metrics
--------------------------
A tényleges station wet day-ekre külön kiszámítjuk:

- MAE
- RMSE
- bias
- Pearson r

Így a száraz napok nagy száma nem javítja mesterségesen
a csapadékmennyiségi validációt.

Quality filtering
-----------------
Csak:

    precipitation_quality == 1

állomási napokat használunk.

Hiányzó adatot nem imputálunk.

Error definíció
---------------
    ERA5 - station

Pozitív bias:
    ERA5 túlbecsüli a csapadékot.

Negatív bias:
    ERA5 alulbecsüli a csapadékot.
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
    "era5_vs_meteotrentino_precipitation_skill_1mm.csv"
)


# ============================================================
# 3. CSAPADÉKOS NAP KÜSZÖB
# ============================================================

WET_DAY_THRESHOLD_MM = 1.0


# ============================================================
# 4. BIZTONSÁGOS OSZTÁS
# ============================================================

def safe_divide(
    numerator: float,
    denominator: float,
) -> float:
    """
    Nullával való osztás esetén NaN-t ad vissza.

    Ez azért szükséges, mert egy esetleges nagyon kis
    részhalmazban előfordulhat, hogy valamely eseménytípus
    egyáltalán nem fordul elő.
    """

    if denominator == 0:

        return np.nan


    return (
        numerator
        /
        denominator
    )


# ============================================================
# 5. FOLYTONOS CSAPADÉKMETRIKÁK
# ============================================================

def calculate_continuous_metrics(
    station_values: pd.Series,
    era5_values: pd.Series,
) -> dict:
    """
    Csapadékmennyiségi metrikákat számít.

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


    # --------------------------------------------------------
    # Pearson korreláció
    # --------------------------------------------------------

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
        "bias_era5_minus_station_mm": bias,
        "pearson_r": pearson_r,
    }


# ============================================================
# 6. EGY ÁLLOMÁS SKILL METRIKÁI
# ============================================================

def analyze_station(
    station_data: pd.DataFrame,
) -> dict:
    """
    Egy állomás teljes csapadék-validációját elvégzi.

    Kiszámítja:

    - contingency table;
    - POD;
    - FAR;
    - CSI;
    - frequency bias;
    - accuracy;
    - wet-day csapadékmennyiségi hibákat.
    """

    station_id = (
        station_data[
            "station_id"
        ]
        .iloc[
            0
        ]
    )


    station_name = (
        station_data[
            "station_name"
        ]
        .iloc[
            0
        ]
    )


    # --------------------------------------------------------
    # Quality filtering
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
    # 7. WET / DRY CLASSIFICATION
    # ========================================================

    valid[
        "station_wet"
    ] = (
        valid[
            "precipitation_mm"
        ]
        >=
        WET_DAY_THRESHOLD_MM
    )


    valid[
        "era5_wet"
    ] = (
        valid[
            "daily_precipitation_mm"
        ]
        >=
        WET_DAY_THRESHOLD_MM
    )


    # ========================================================
    # 8. CONTINGENCY TABLE
    # ========================================================

    hits = int(
        (
            valid[
                "station_wet"
            ]
            &
            valid[
                "era5_wet"
            ]
        ).sum()
    )


    misses = int(
        (
            valid[
                "station_wet"
            ]
            &
            ~valid[
                "era5_wet"
            ]
        ).sum()
    )


    false_alarms = int(
        (
            ~valid[
                "station_wet"
            ]
            &
            valid[
                "era5_wet"
            ]
        ).sum()
    )


    correct_negatives = int(
        (
            ~valid[
                "station_wet"
            ]
            &
            ~valid[
                "era5_wet"
            ]
        ).sum()
    )


    # ========================================================
    # 9. EVENT SKILL METRICS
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
        (
            hits
            +
            false_alarms
        ),
        (
            hits
            +
            misses
        ),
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
    # 10. OBSERVED WET DAY CONTINUOUS METRICS
    # ========================================================
    #
    # Itt kizárólag azok a napok szerepelnek,
    # amikor a MeteoTrentino szerint ténylegesen
    # legalább 1 mm csapadék hullott.
    # ========================================================

    observed_wet_days = valid[
        valid[
            "station_wet"
        ]
    ].copy()


    continuous_metrics = (
        calculate_continuous_metrics(
            observed_wet_days[
                "precipitation_mm"
            ].astype(
                float
            ),
            observed_wet_days[
                "daily_precipitation_mm"
            ].astype(
                float
            ),
        )
    )


    # ========================================================
    # 11. ÁTLAGOS CSAPADÉK
    # ========================================================

    station_wet_mean = (
        observed_wet_days[
            "precipitation_mm"
        ]
        .mean()
    )


    era5_on_station_wet_mean = (
        observed_wet_days[
            "daily_precipitation_mm"
        ]
        .mean()
    )


    return {
        "station_id": station_id,

        "station_name": station_name,

        "threshold_mm": (
            WET_DAY_THRESHOLD_MM
        ),

        "valid_days": (
            len(
                valid
            )
        ),

        "observed_wet_days": (
            hits
            +
            misses
        ),

        "era5_wet_days": (
            hits
            +
            false_alarms
        ),

        "hits": hits,

        "misses": misses,

        "false_alarms": (
            false_alarms
        ),

        "correct_negatives": (
            correct_negatives
        ),

        "pod": pod,

        "far": far,

        "csi": csi,

        "frequency_bias": (
            frequency_bias
        ),

        "accuracy": (
            accuracy
        ),

        "station_wet_mean_mm": (
            station_wet_mean
        ),

        "era5_on_station_wet_mean_mm": (
            era5_on_station_wet_mean
        ),

        **continuous_metrics,
    }


# ============================================================
# 12. FŐPROGRAM
# ============================================================

def main() -> None:
    """
    Lefuttatja a csapadék skill analysis-t
    mindhárom kiválasztott referenciaállomásra.
    """

    print()

    print(
        "============================================================"
    )

    print(
        "ERA5 ↔ METEOTRENTINO CSAPADÉK SKILL ANALYSIS"
    )

    print(
        "============================================================"
    )


    print(
        f"Wet-day threshold: "
        f"{WET_DAY_THRESHOLD_MM:.1f} mm/day"
    )


    # --------------------------------------------------------
    # Input ellenőrzés
    # --------------------------------------------------------

    if not INPUT_FILE.exists():

        raise FileNotFoundError(
            f"Nem található:\n"
            f"{INPUT_FILE}"
        )


    # --------------------------------------------------------
    # Dataset
    # --------------------------------------------------------

    dataframe = pd.read_csv(
        INPUT_FILE,
        parse_dates=[
            "observation_date",
        ],
    )


    records = []


    # ========================================================
    # 13. ÁLLOMÁSONKÉNT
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


        record = analyze_station(
            station_data
        )


        records.append(
            record
        )


    result = pd.DataFrame(
        records
    )


    # ========================================================
    # 14. OUTPUT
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
    # 15. CONTINGENCY TABLE SUMMARY
    # ========================================================

    print()

    print(
        "CONTINGENCY TABLE"
    )

    print(
        "------------------------------------------------------------"
    )


    print(
        result[
            [
                "station_id",
                "station_name",
                "valid_days",
                "observed_wet_days",
                "era5_wet_days",
                "hits",
                "misses",
                "false_alarms",
                "correct_negatives",
            ]
        ].to_string(
            index=False,
        )
    )


    # ========================================================
    # 16. SKILL METRICS
    # ========================================================

    print()

    print(
        "WET-DAY SKILL METRICS"
    )

    print(
        "------------------------------------------------------------"
    )


    print(
        result[
            [
                "station_id",
                "station_name",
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


    # ========================================================
    # 17. WET-DAY AMOUNT METRICS
    # ========================================================

    print()

    print(
        "CSAPADÉKOS NAPOK MENNYISÉGI METRIKÁI"
    )

    print(
        "------------------------------------------------------------"
    )


    print(
        result[
            [
                "station_id",
                "station_name",
                "station_wet_mean_mm",
                "era5_on_station_wet_mean_mm",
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


    # ========================================================
    # 18. METRIKÁK ÉRTELMEZÉSE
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
        "CSAPADÉK SKILL ANALYSIS BEFEJEZVE ✅"
    )

    print(
        "============================================================"
    )


if __name__ == "__main__":

    main()