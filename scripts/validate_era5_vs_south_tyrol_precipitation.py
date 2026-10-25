"""
ERA5 vs South Tyrol corrected precipitation validation
========================================================

Cél
---
A három végleges South Tyrol meteorológiai állomás corrected daily
precipitation adatait összehasonlítjuk az időben pontosan illesztett
ERA5 hourly precipitation aggregátumokkal.

Végleges állomások
------------------
LOW
    22210MS
    St. Martin in Passeier

MID
    41000MS
    Toblach

HIGH
    11400MS
    Hintermartell

Időszak
-------
2010-01-01 -> 2025-12-31

Ez a station-validation projekt egységes referencia-időszaka.

Station precipitation
---------------------
South Tyrol corrected archive:

    precipitation_mm

A corrected station daily precipitation időablaka:

    previous day 09:00 UTC+1
        ->
    current day 09:00 UTC+1

ERA5 precipitation
------------------
A külön előállított aligned ERA5 dataset:

    era5_precipitation_09utc1_mm

ugyanezt a fizikai 24 órás időablakot reprezentálja.

Ezért ez már valódi apples-to-apples precipitation comparison.

Missing ERA5 precipitation
--------------------------
A teljes 2010-2025 export során három source-side ERA5 napot
azonosítottunk, amelyeknél mindhárom gridponton 7 hourly
total_precipitation value hiányzott:

    2022-05-01
    2022-08-01
    2024-02-01

Ezek napi ERA5 precipitation értéke NaN.

NINCS imputáció.

Az ilyen station-day pair automatikusan kiesik a validációból.

Negatív ERA5 numerical noise
----------------------------
Az ERA5 exportban előfordulnak nagyon kis negatív precipitation
értékek, tipikusan ~1e-5 mm nagyságrendben.

A raw aligned exportot NEM módosítjuk.

Csak ebben a validation working copy-ban:

    ERA5 precipitation < 0
        ->
    0.0 mm

A script dokumentálja, hány értéket érintett a normalizálás.

Bias convention
---------------
    bias = ERA5 - station

Tehát:

    positive bias
        ->
    ERA5 túlbecsli a precipitation amountot

    negative bias
        ->
    ERA5 alulbecsli

Continuous metrics
------------------
Minden valid station-day pairre:

    n
    station mean
    ERA5 mean
    MAE
    RMSE
    bias
    Pearson correlation

A metrikákat számoljuk:

    stationenként
    ALL stations pooled
    station × year szinten

Wet-day definition
------------------
A Trentino elemzéssel azonos definíció:

    wet day >= 1.0 mm/day

Wet-day categorical metrics
---------------------------
Hit:
    station wet
    ERA5 wet

Miss:
    station wet
    ERA5 dry

False alarm:
    station dry
    ERA5 wet

Correct negative:
    station dry
    ERA5 dry

POD:
    hits / (hits + misses)

FAR:
    false alarms / (hits + false alarms)

CSI:
    hits / (hits + misses + false alarms)

Frequency Bias:
    ERA5 wet days / observed wet days

Interpretáció:

    POD -> 1 jobb
    FAR -> 0 jobb
    CSI -> 1 jobb
    Frequency Bias -> 1 ideális

Observed wet-day amount metrics
-------------------------------
Azokra a napokra, amikor:

    station precipitation >= 1.0 mm

külön continuous amount metrikákat is számolunk.

Precipitation thresholds
------------------------
Pontosan ugyanazok, mint a MeteoTrentino elemzésben:

    0.1 mm/day
    1.0 mm/day
    5.0 mm/day
    10.0 mm/day
    20.0 mm/day

Minden threshold esetén:

    hits
    misses
    false alarms
    correct negatives

    POD
    FAR
    CSI
    Frequency Bias

és külön precipitation-amount metrics azokra a napokra,
amikor a station elérte az adott thresholdot.

Output
------
reports/validation/south_tyrol/

    south_tyrol_precipitation_validation_daily_pairs_2010_2025.csv

    south_tyrol_precipitation_validation_summary_2010_2025.csv

    south_tyrol_precipitation_validation_by_year_2010_2025.csv

    south_tyrol_precipitation_wet_day_skill_2010_2025.csv

    south_tyrol_precipitation_threshold_skill_2010_2025.csv
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd


# ============================================================
# 1. ANALYSIS PERIOD
# ============================================================

START_DATE = pd.Timestamp(
    "2010-01-01"
)

END_DATE = pd.Timestamp(
    "2025-12-31"
)


# ============================================================
# 2. FINAL STATIONS
# ============================================================

FINAL_STATION_CODES = [
    "22210MS",
    "41000MS",
    "11400MS",
]


ROLE_MAP = {
    "22210MS": "low",
    "41000MS": "mid",
    "11400MS": "high",
}


ROLE_ORDER = {
    "low": 0,
    "mid": 1,
    "high": 2,
}


# ============================================================
# 3. INPUT
# ============================================================

STATION_DIR = Path(
    "data/processed/stations/south_tyrol/"
    "corrected_daily/normalized"
)


ERA5_FILE = Path(
    "data/processed/stations/south_tyrol/"
    "era5_aligned/"
    "south_tyrol_era5_precipitation_09utc1_2010_2025.csv"
)


# ============================================================
# 4. OUTPUT
# ============================================================

OUTPUT_DIR = Path(
    "reports/validation/south_tyrol"
)


DAILY_PAIRS_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_precipitation_validation_"
    "daily_pairs_2010_2025.csv"
)


SUMMARY_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_precipitation_validation_"
    "summary_2010_2025.csv"
)


BY_YEAR_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_precipitation_validation_"
    "by_year_2010_2025.csv"
)


WET_DAY_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_precipitation_wet_day_skill_"
    "2010_2025.csv"
)


THRESHOLD_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_precipitation_threshold_skill_"
    "2010_2025.csv"
)


# ============================================================
# 5. PRECIPITATION DEFINITIONS
# ============================================================

WET_DAY_THRESHOLD_MM = 1.0


THRESHOLDS_MM = [
    0.1,
    1.0,
    5.0,
    10.0,
    20.0,
]


# ============================================================
# 6. SAFE DIVISION
# ============================================================

def safe_divide(
    numerator: float,
    denominator: float,
) -> float:
    """
    Biztonságos osztás categorical skill metrikákhoz.

    Ha a denominator 0, NaN-t adunk vissza.
    """

    if denominator == 0:
        return np.nan

    return float(
        numerator
        /
        denominator
    )


# ============================================================
# 7. CONTINUOUS METRICS
# ============================================================

def calculate_continuous_metrics(
    station_values: pd.Series,
    era5_values: pd.Series,
) -> dict:
    """
    Standard continuous precipitation validation metrics.

    Bias convention:
        ERA5 - station

    Missing pair kiesik.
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
            "station_mean_mm": np.nan,
            "era5_mean_mm": np.nan,
            "mae_mm": np.nan,
            "rmse_mm": np.nan,
            "bias_mm": np.nan,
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


    station_mean = float(
        pair[
            "station"
        ].mean()
    )


    era5_mean = float(
        pair[
            "era5"
        ].mean()
    )


    mae = float(
        np.abs(
            error
        ).mean()
    )


    rmse = float(
        math.sqrt(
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
        ].std()
        >
        0
        and
        pair[
            "era5"
        ].std()
        >
        0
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
        "station_mean_mm": station_mean,
        "era5_mean_mm": era5_mean,
        "mae_mm": mae,
        "rmse_mm": rmse,
        "bias_mm": bias,
        "correlation": correlation,
    }


# ============================================================
# 8. LOAD ONE STATION FILE
# ============================================================

def load_station_precipitation(
    station_code: str,
) -> pd.DataFrame:
    """
    Betölti egy South Tyrol corrected daily station CSV-jét.
    """

    path = (
        STATION_DIR
        /
        f"{station_code}_corrected_daily.csv"
    )


    if not path.exists():
        raise FileNotFoundError(
            f"Station file not found:\n"
            f"{path}"
        )


    dataframe = pd.read_csv(
        path
    )


    required_columns = {
        "observation_date",
        "precipitation_mm",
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
            f"{station_code}: missing station columns: "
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


    dataframe[
        "precipitation_mm"
    ] = pd.to_numeric(
        dataframe[
            "precipitation_mm"
        ],
        errors="coerce",
    )


    dataframe = dataframe[
        dataframe[
            "observation_date"
        ].between(
            START_DATE,
            END_DATE,
        )
    ].copy()


    duplicate_dates = dataframe[
        "observation_date"
    ].duplicated(
        keep=False
    )


    if duplicate_dates.any():
        raise RuntimeError(
            f"{station_code}: duplicate station dates."
        )


    dataframe[
        "station_code"
    ] = (
        station_code
    )


    dataframe[
        "validation_role"
    ] = (
        ROLE_MAP[
            station_code
        ]
    )


    return dataframe[
        [
            "station_code",
            "validation_role",
            "observation_date",
            "precipitation_mm",
        ]
    ].copy()


# ============================================================
# 9. LOAD ERA5 ALIGNED PRECIPITATION
# ============================================================

def load_era5_precipitation() -> pd.DataFrame:
    """
    Betölti a 09:00 UTC+1 station dayhez illesztett ERA5
    precipitation exportot.

    A raw precipitation értéket megőrizzük.

    A validation working copy-ban minden apró negatív ERA5
    precipitation értéket 0 mm-re normalizálunk.
    """

    if not ERA5_FILE.exists():
        raise FileNotFoundError(
            f"Aligned ERA5 file not found:\n"
            f"{ERA5_FILE}"
        )


    dataframe = pd.read_csv(
        ERA5_FILE
    )


    required_columns = {
        "station_code",
        "station_name",
        "validation_role",
        "era5_grid_id",
        "observation_date",
        "hour_count",
        "precipitation_value_count",
        "era5_precipitation_09utc1_mm",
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
            "Missing aligned ERA5 columns: "
            f"{sorted(missing_columns)}"
        )


    dataframe = dataframe[
        dataframe[
            "station_code"
        ].isin(
            FINAL_STATION_CODES
        )
    ].copy()


    dataframe[
        "observation_date"
    ] = pd.to_datetime(
        dataframe[
            "observation_date"
        ],
        errors="coerce",
    )


    dataframe[
        "era5_precipitation_raw_mm"
    ] = pd.to_numeric(
        dataframe[
            "era5_precipitation_09utc1_mm"
        ],
        errors="coerce",
    )


    dataframe = dataframe[
        dataframe[
            "observation_date"
        ].between(
            START_DATE,
            END_DATE,
        )
    ].copy()


    duplicate_rows = dataframe[
        [
            "station_code",
            "observation_date",
        ]
    ].duplicated(
        keep=False
    )


    if duplicate_rows.any():
        raise RuntimeError(
            "Duplicate station-date rows in ERA5 input."
        )


    # --------------------------------------------------------
    # Numerical-noise normalization.
    #
    # Raw value remains untouched in:
    #     era5_precipitation_raw_mm
    #
    # Only the validation working copy is clipped.
    # --------------------------------------------------------

    dataframe[
        "era5_negative_noise_clipped"
    ] = (
        dataframe[
            "era5_precipitation_raw_mm"
        ]
        <
        0
    )


    dataframe[
        "era5_precipitation_mm"
    ] = (
        dataframe[
            "era5_precipitation_raw_mm"
        ]
        .clip(
            lower=0.0
        )
    )


    return dataframe[
        [
            "station_code",
            "station_name",
            "validation_role",
            "era5_grid_id",
            "observation_date",
            "hour_count",
            "precipitation_value_count",
            "era5_precipitation_raw_mm",
            "era5_negative_noise_clipped",
            "era5_precipitation_mm",
        ]
    ].copy()


# ============================================================
# 10. BUILD DAILY VALIDATION PAIRS
# ============================================================

def build_daily_pairs(
    era5: pd.DataFrame,
) -> pd.DataFrame:
    """
    Station corrected precipitation + aligned ERA5 precipitation
    összeillesztése station_code + observation_date alapján.
    """

    frames = []


    for station_code in FINAL_STATION_CODES:

        station = load_station_precipitation(
            station_code
        )


        era5_station = era5[
            era5[
                "station_code"
            ]
            ==
            station_code
        ].copy()


        merged = station.merge(
            era5_station,
            on=[
                "station_code",
                "validation_role",
                "observation_date",
            ],
            how="inner",
            validate="one_to_one",
        )


        expected_days = len(
            pd.date_range(
                START_DATE,
                END_DATE,
                freq="D",
            )
        )


        if len(merged) != expected_days:
            raise RuntimeError(
                f"{station_code}: expected "
                f"{expected_days} calendar rows, "
                f"got {len(merged)}."
            )


        frames.append(
            merged
        )


    result = pd.concat(
        frames,
        ignore_index=True,
    )


    result[
        "year"
    ] = (
        result[
            "observation_date"
        ]
        .dt
        .year
    )


    result[
        "station_precipitation_valid"
    ] = (
        result[
            "precipitation_mm"
        ]
        .notna()
    )


    result[
        "era5_precipitation_valid"
    ] = (
        result[
            "era5_precipitation_mm"
        ]
        .notna()
    )


    result[
        "validation_pair_valid"
    ] = (
        result[
            "station_precipitation_valid"
        ]
        &
        result[
            "era5_precipitation_valid"
        ]
    )


    return (
        result
        .sort_values(
            [
                "station_code",
                "observation_date",
            ]
        )
        .reset_index(
            drop=True
        )
    )


# ============================================================
# 11. ONE CONTINUOUS SUMMARY ROW
# ============================================================

def create_summary_row(
    data: pd.DataFrame,
    station_code: str,
    station_name: str,
    validation_role: str,
) -> dict:
    """Continuous precipitation validation summary."""

    metrics = calculate_continuous_metrics(
        station_values=(
            data[
                "precipitation_mm"
            ]
        ),
        era5_values=(
            data[
                "era5_precipitation_mm"
            ]
        ),
    )


    return {
        "station_code": station_code,
        "station_name": station_name,
        "validation_role": validation_role,

        "calendar_rows": len(data),

        "station_missing_rows": int(
            data[
                "precipitation_mm"
            ]
            .isna()
            .sum()
        ),

        "era5_missing_rows": int(
            data[
                "era5_precipitation_mm"
            ]
            .isna()
            .sum()
        ),

        "era5_negative_noise_clipped_rows": int(
            data[
                "era5_negative_noise_clipped"
            ]
            .sum()
        ),

        **metrics,
    }


# ============================================================
# 12. BUILD CONTINUOUS SUMMARY
# ============================================================

def build_summary(
    daily_pairs: pd.DataFrame,
) -> pd.DataFrame:
    """
    Stationenként + pooled ALL stations continuous metrics.
    """

    records = []


    for station_code in FINAL_STATION_CODES:

        station_data = daily_pairs[
            daily_pairs[
                "station_code"
            ]
            ==
            station_code
        ]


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


        records.append(
            create_summary_row(
                data=station_data,
                station_code=station_code,
                station_name=station_name,
                validation_role=validation_role,
            )
        )


    records.append(
        create_summary_row(
            data=daily_pairs,
            station_code="ALL",
            station_name=(
                "All selected South Tyrol stations"
            ),
            validation_role="all",
        )
    )


    return pd.DataFrame(
        records
    )


# ============================================================
# 13. BUILD BY-YEAR VALIDATION
# ============================================================

def build_by_year(
    daily_pairs: pd.DataFrame,
) -> pd.DataFrame:
    """
    Station × year continuous precipitation metrics.
    """

    records = []


    for (
        station_code,
        year,
    ), subset in daily_pairs.groupby(
        [
            "station_code",
            "year",
        ]
    ):

        station_name = (
            subset[
                "station_name"
            ]
            .iloc[
                0
            ]
        )


        validation_role = (
            subset[
                "validation_role"
            ]
            .iloc[
                0
            ]
        )


        metrics = calculate_continuous_metrics(
            station_values=(
                subset[
                    "precipitation_mm"
                ]
            ),
            era5_values=(
                subset[
                    "era5_precipitation_mm"
                ]
            ),
        )


        records.append(
            {
                "station_code": station_code,
                "station_name": station_name,
                "validation_role": validation_role,
                "year": int(year),

                "calendar_rows": len(
                    subset
                ),

                "station_missing_rows": int(
                    subset[
                        "precipitation_mm"
                    ]
                    .isna()
                    .sum()
                ),

                "era5_missing_rows": int(
                    subset[
                        "era5_precipitation_mm"
                    ]
                    .isna()
                    .sum()
                ),

                **metrics,
            }
        )


    return pd.DataFrame(
        records
    )


# ============================================================
# 14. CATEGORICAL PRECIPITATION SKILL
# ============================================================

def calculate_threshold_skill(
    data: pd.DataFrame,
    threshold_mm: float,
) -> dict:
    """
    Categorical precipitation-event skill.

    Csak valid station + ERA5 pair-eket használunk.
    """

    valid = data[
        data[
            "validation_pair_valid"
        ]
    ].copy()


    observed_event = (
        valid[
            "precipitation_mm"
        ]
        >=
        threshold_mm
    )


    era5_event = (
        valid[
            "era5_precipitation_mm"
        ]
        >=
        threshold_mm
    )


    hits = int(
        (
            observed_event
            &
            era5_event
        ).sum()
    )


    misses = int(
        (
            observed_event
            &
            ~era5_event
        ).sum()
    )


    false_alarms = int(
        (
            ~observed_event
            &
            era5_event
        ).sum()
    )


    correct_negatives = int(
        (
            ~observed_event
            &
            ~era5_event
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


    # --------------------------------------------------------
    # Continuous precipitation amount metrics only on days
    # where the STATION reached the threshold.
    # --------------------------------------------------------

    observed_event_days = valid[
        observed_event
    ]


    amount_metrics = calculate_continuous_metrics(
        station_values=(
            observed_event_days[
                "precipitation_mm"
            ]
        ),
        era5_values=(
            observed_event_days[
                "era5_precipitation_mm"
            ]
        ),
    )


    return {
        "threshold_mm": threshold_mm,

        "n_valid_pairs": len(
            valid
        ),

        "hits": hits,
        "misses": misses,
        "false_alarms": false_alarms,
        "correct_negatives": correct_negatives,

        "observed_event_days": observed_events,
        "era5_event_days": era5_events,

        "observed_event_frequency": safe_divide(
            observed_events,
            len(valid),
        ),

        "era5_event_frequency": safe_divide(
            era5_events,
            len(valid),
        ),

        "pod": pod,
        "far": far,
        "csi": csi,
        "frequency_bias": frequency_bias,

        "observed_event_amount_n": (
            amount_metrics[
                "n"
            ]
        ),

        "observed_event_station_mean_mm": (
            amount_metrics[
                "station_mean_mm"
            ]
        ),

        "observed_event_era5_mean_mm": (
            amount_metrics[
                "era5_mean_mm"
            ]
        ),

        "observed_event_mae_mm": (
            amount_metrics[
                "mae_mm"
            ]
        ),

        "observed_event_rmse_mm": (
            amount_metrics[
                "rmse_mm"
            ]
        ),

        "observed_event_bias_mm": (
            amount_metrics[
                "bias_mm"
            ]
        ),

        "observed_event_correlation": (
            amount_metrics[
                "correlation"
            ]
        ),
    }


# ============================================================
# 15. BUILD WET-DAY SKILL
# ============================================================

def build_wet_day_skill(
    daily_pairs: pd.DataFrame,
) -> pd.DataFrame:
    """
    Main 1.0 mm/day wet-day skill.

    Stationenként + pooled ALL stations.
    """

    records = []


    for station_code in FINAL_STATION_CODES:

        subset = daily_pairs[
            daily_pairs[
                "station_code"
            ]
            ==
            station_code
        ]


        record = calculate_threshold_skill(
            data=subset,
            threshold_mm=(
                WET_DAY_THRESHOLD_MM
            ),
        )


        record[
            "station_code"
        ] = (
            station_code
        )


        record[
            "station_name"
        ] = (
            subset[
                "station_name"
            ]
            .iloc[
                0
            ]
        )


        record[
            "validation_role"
        ] = (
            subset[
                "validation_role"
            ]
            .iloc[
                0
            ]
        )


        records.append(
            record
        )


    all_record = calculate_threshold_skill(
        data=daily_pairs,
        threshold_mm=(
            WET_DAY_THRESHOLD_MM
        ),
    )


    all_record[
        "station_code"
    ] = "ALL"


    all_record[
        "station_name"
    ] = (
        "All selected South Tyrol stations"
    )


    all_record[
        "validation_role"
    ] = "all"


    records.append(
        all_record
    )


    result = pd.DataFrame(
        records
    )


    preferred_columns = [
        "station_code",
        "station_name",
        "validation_role",
        "threshold_mm",
        "n_valid_pairs",
        "hits",
        "misses",
        "false_alarms",
        "correct_negatives",
        "observed_event_days",
        "era5_event_days",
        "observed_event_frequency",
        "era5_event_frequency",
        "pod",
        "far",
        "csi",
        "frequency_bias",
        "observed_event_amount_n",
        "observed_event_station_mean_mm",
        "observed_event_era5_mean_mm",
        "observed_event_mae_mm",
        "observed_event_rmse_mm",
        "observed_event_bias_mm",
        "observed_event_correlation",
    ]


    return result[
        preferred_columns
    ]


# ============================================================
# 16. BUILD MULTI-THRESHOLD SKILL
# ============================================================

def build_threshold_skill(
    daily_pairs: pd.DataFrame,
) -> pd.DataFrame:
    """
    Station × precipitation threshold skill table.

    A pooled ALL station resultet is hozzáadjuk minden thresholdhoz.
    """

    records = []


    for station_code in FINAL_STATION_CODES:

        subset = daily_pairs[
            daily_pairs[
                "station_code"
            ]
            ==
            station_code
        ]


        station_name = (
            subset[
                "station_name"
            ]
            .iloc[
                0
            ]
        )


        validation_role = (
            subset[
                "validation_role"
            ]
            .iloc[
                0
            ]
        )


        for threshold_mm in THRESHOLDS_MM:

            record = calculate_threshold_skill(
                data=subset,
                threshold_mm=threshold_mm,
            )


            record[
                "station_code"
            ] = (
                station_code
            )


            record[
                "station_name"
            ] = (
                station_name
            )


            record[
                "validation_role"
            ] = (
                validation_role
            )


            records.append(
                record
            )


    # --------------------------------------------------------
    # ALL stations pooled.
    # --------------------------------------------------------

    for threshold_mm in THRESHOLDS_MM:

        record = calculate_threshold_skill(
            data=daily_pairs,
            threshold_mm=threshold_mm,
        )


        record[
            "station_code"
        ] = "ALL"


        record[
            "station_name"
        ] = (
            "All selected South Tyrol stations"
        )


        record[
            "validation_role"
        ] = "all"


        records.append(
            record
        )


    result = pd.DataFrame(
        records
    )


    preferred_columns = [
        "station_code",
        "station_name",
        "validation_role",
        "threshold_mm",
        "n_valid_pairs",
        "hits",
        "misses",
        "false_alarms",
        "correct_negatives",
        "observed_event_days",
        "era5_event_days",
        "observed_event_frequency",
        "era5_event_frequency",
        "pod",
        "far",
        "csi",
        "frequency_bias",
        "observed_event_amount_n",
        "observed_event_station_mean_mm",
        "observed_event_era5_mean_mm",
        "observed_event_mae_mm",
        "observed_event_rmse_mm",
        "observed_event_bias_mm",
        "observed_event_correlation",
    ]


    return result[
        preferred_columns
    ]


# ============================================================
# 17. MAIN
# ============================================================

def main() -> None:
    """
    Lefuttatja a teljes South Tyrol precipitation validationt.
    """

    print()

    print(
        "=" * 110
    )

    print(
        "ERA5 VS SOUTH TYROL CORRECTED PRECIPITATION VALIDATION"
    )

    print(
        "=" * 110
    )


    print(
        f"Period: "
        f"{START_DATE.date()} -> {END_DATE.date()}"
    )


    print(
        "Bias convention: ERA5 - station"
    )


    print(
        "Wet-day threshold: "
        f"{WET_DAY_THRESHOLD_MM:.1f} mm/day"
    )


    print(
        "Thresholds: "
        +
        ", ".join(
            f"{value:g}"
            for value in THRESHOLDS_MM
        )
        +
        " mm/day"
    )


    # ========================================================
    # 18. LOAD ERA5
    # ========================================================

    era5 = load_era5_precipitation()


    negative_noise_count = int(
        era5[
            "era5_negative_noise_clipped"
        ]
        .sum()
    )


    raw_negative_values = era5.loc[
        era5[
            "era5_negative_noise_clipped"
        ],
        "era5_precipitation_raw_mm",
    ]


    print()

    print(
        "ERA5 aligned input:"
    )


    print(
        f"  rows: "
        f"{len(era5):,}"
    )


    print(
        f"  stations: "
        f"{era5['station_code'].nunique()}"
    )


    print(
        f"  missing daily ERA5 precipitation: "
        f"{int(era5['era5_precipitation_raw_mm'].isna().sum())}"
    )


    print(
        f"  negative numerical-noise values clipped to 0 "
        f"in validation copy: "
        f"{negative_noise_count:,}"
    )


    if negative_noise_count > 0:

        print(
            f"  minimum raw ERA5 precipitation: "
            f"{raw_negative_values.min():.10f} mm"
        )


    # ========================================================
    # 19. BUILD DAILY PAIRS
    # ========================================================

    daily_pairs = build_daily_pairs(
        era5
    )


    expected_calendar_rows = (
        len(
            pd.date_range(
                START_DATE,
                END_DATE,
                freq="D",
            )
        )
        *
        len(
            FINAL_STATION_CODES
        )
    )


    print()

    print(
        "Daily validation pairs:"
    )


    print(
        f"  expected calendar rows: "
        f"{expected_calendar_rows:,}"
    )


    print(
        f"  actual calendar rows:   "
        f"{len(daily_pairs):,}"
    )


    print(
        f"  valid precipitation pairs: "
        f"{int(daily_pairs['validation_pair_valid'].sum()):,}"
    )


    print(
        f"  station missing rows: "
        f"{int(daily_pairs['precipitation_mm'].isna().sum()):,}"
    )


    print(
        f"  ERA5 missing rows: "
        f"{int(daily_pairs['era5_precipitation_mm'].isna().sum()):,}"
    )


    # ========================================================
    # 20. ANALYSES
    # ========================================================

    summary = build_summary(
        daily_pairs
    )


    by_year = build_by_year(
        daily_pairs
    )


    wet_day = build_wet_day_skill(
        daily_pairs
    )


    threshold_skill = build_threshold_skill(
        daily_pairs
    )


    # ========================================================
    # 21. SAVE
    # ========================================================

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    daily_pairs.to_csv(
        DAILY_PAIRS_FILE,
        index=False,
    )


    summary.to_csv(
        SUMMARY_FILE,
        index=False,
    )


    by_year.to_csv(
        BY_YEAR_FILE,
        index=False,
    )


    wet_day.to_csv(
        WET_DAY_FILE,
        index=False,
    )


    threshold_skill.to_csv(
        THRESHOLD_FILE,
        index=False,
    )


    # ========================================================
    # 22. CONTINUOUS VALIDATION SUMMARY
    # ========================================================

    print()

    print(
        "=" * 110
    )

    print(
        "CONTINUOUS PRECIPITATION VALIDATION"
    )

    print(
        "=" * 110
    )


    print(
        summary[
            [
                "station_code",
                "station_name",
                "validation_role",
                "calendar_rows",
                "n",
                "era5_missing_rows",
                "era5_negative_noise_clipped_rows",
                "station_mean_mm",
                "era5_mean_mm",
                "mae_mm",
                "rmse_mm",
                "bias_mm",
                "correlation",
            ]
        ]
        .to_string(
            index=False,
            float_format=lambda value: (
                f"{value:.4f}"
            ),
        )
    )


    # ========================================================
    # 23. WET-DAY SKILL
    # ========================================================

    print()

    print(
        "=" * 110
    )

    print(
        "WET-DAY SKILL — >= 1.0 MM/DAY"
    )

    print(
        "=" * 110
    )


    print(
        wet_day[
            [
                "station_code",
                "station_name",
                "validation_role",
                "n_valid_pairs",
                "observed_event_days",
                "era5_event_days",
                "hits",
                "misses",
                "false_alarms",
                "pod",
                "far",
                "csi",
                "frequency_bias",
            ]
        ]
        .to_string(
            index=False,
            float_format=lambda value: (
                f"{value:.4f}"
            ),
        )
    )


    # ========================================================
    # 24. OBSERVED WET-DAY AMOUNT METRICS
    # ========================================================

    print()

    print(
        "=" * 110
    )

    print(
        "PRECIPITATION AMOUNT METRICS ON OBSERVED WET DAYS"
    )

    print(
        "=" * 110
    )


    print(
        wet_day[
            [
                "station_code",
                "station_name",
                "observed_event_amount_n",
                "observed_event_station_mean_mm",
                "observed_event_era5_mean_mm",
                "observed_event_mae_mm",
                "observed_event_rmse_mm",
                "observed_event_bias_mm",
                "observed_event_correlation",
            ]
        ]
        .to_string(
            index=False,
            float_format=lambda value: (
                f"{value:.4f}"
            ),
        )
    )


    # ========================================================
    # 25. THRESHOLD FREQUENCY BIAS
    # ========================================================

    print()

    print(
        "=" * 110
    )

    print(
        "PRECIPITATION THRESHOLD FREQUENCY BIAS"
    )

    print(
        "=" * 110
    )


    frequency_bias_pivot = (
        threshold_skill
        .pivot(
            index="threshold_mm",
            columns="station_code",
            values="frequency_bias",
        )
    )


    print(
        frequency_bias_pivot.to_string(
            float_format=lambda value: (
                f"{value:.4f}"
            ),
        )
    )


    # ========================================================
    # 26. THRESHOLD CSI
    # ========================================================

    print()

    print(
        "=" * 110
    )

    print(
        "PRECIPITATION THRESHOLD CSI"
    )

    print(
        "=" * 110
    )


    csi_pivot = (
        threshold_skill
        .pivot(
            index="threshold_mm",
            columns="station_code",
            values="csi",
        )
    )


    print(
        csi_pivot.to_string(
            float_format=lambda value: (
                f"{value:.4f}"
            ),
        )
    )


    # ========================================================
    # 27. HEAVY PRECIPITATION — 20 MM
    # ========================================================

    print()

    print(
        "=" * 110
    )

    print(
        "HEAVY PRECIPITATION SKILL — >= 20 MM/DAY"
    )

    print(
        "=" * 110
    )


    heavy = threshold_skill[
        np.isclose(
            threshold_skill[
                "threshold_mm"
            ],
            20.0,
        )
    ]


    print(
        heavy[
            [
                "station_code",
                "station_name",
                "observed_event_days",
                "era5_event_days",
                "hits",
                "misses",
                "false_alarms",
                "pod",
                "far",
                "csi",
                "frequency_bias",
                "observed_event_station_mean_mm",
                "observed_event_era5_mean_mm",
                "observed_event_bias_mm",
            ]
        ]
        .to_string(
            index=False,
            float_format=lambda value: (
                f"{value:.4f}"
            ),
        )
    )


    # ========================================================
    # 28. OUTPUT
    # ========================================================

    print()

    print(
        "Output:"
    )


    for path in [
        DAILY_PAIRS_FILE,
        SUMMARY_FILE,
        BY_YEAR_FILE,
        WET_DAY_FILE,
        THRESHOLD_FILE,
    ]:
        print(
            f"  {path}"
        )


    print()

    print(
        "=" * 110
    )

    print(
        "SOUTH TYROL PRECIPITATION VALIDATION COMPLETE ✅"
    )

    print(
        "=" * 110
    )


if __name__ == "__main__":
    main()