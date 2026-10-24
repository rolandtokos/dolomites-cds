from pathlib import Path
import argparse

import numpy as np
import pandas as pd
from scipy import stats


DEFAULT_START_YEAR = 1976
DEFAULT_END_YEAR = 2025
DEFAULT_BASELINE_START = 1991
DEFAULT_BASELINE_END = 2020
EXPECTED_GRID_POINTS = 50

HISTORICAL_DIR = Path("data/processed/historical")
ANALYTICS_DIR = Path("data/processed/analytics")

SEASON_NAMES_HU = {
    "DJF": "tél",
    "MAM": "tavasz",
    "JJA": "nyár",
    "SON": "ősz",
}

SEASON_ORDER = {
    "DJF": 1,
    "MAM": 2,
    "JJA": 3,
    "SON": 4,
}

SEASON_MONTHS = {
    "DJF": {12, 1, 2},
    "MAM": {3, 4, 5},
    "JJA": {6, 7, 8},
    "SON": {9, 10, 11},
}


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="ERA5 Dolomitok klímaanalitika és trendvizsgálat."
    )

    parser.add_argument(
        "--start-year",
        type=int,
        default=DEFAULT_START_YEAR,
    )

    parser.add_argument(
        "--end-year",
        type=int,
        default=DEFAULT_END_YEAR,
    )

    parser.add_argument(
        "--baseline-start",
        type=int,
        default=DEFAULT_BASELINE_START,
    )

    parser.add_argument(
        "--baseline-end",
        type=int,
        default=DEFAULT_BASELINE_END,
    )

    return parser.parse_args()


def monthly_input(
    start_year: int,
    end_year: int,
) -> Path:
    return (
        HISTORICAL_DIR
        / (
            "gold_era5_dolomites_monthly_grid_"
            f"{start_year}_{end_year}.parquet"
        )
    )


def annual_input(
    start_year: int,
    end_year: int,
) -> Path:
    return (
        HISTORICAL_DIR
        / (
            "gold_era5_dolomites_annual_grid_"
            f"{start_year}_{end_year}.parquet"
        )
    )


def area_weights(
    latitude: pd.Series,
) -> np.ndarray:
    return np.cos(
        np.deg2rad(
            latitude.astype(float)
        )
    )


def weighted_average(
    values: pd.Series,
    weights: np.ndarray,
) -> float:
    return float(
        np.average(
            values.astype(float),
            weights=weights,
        )
    )


def load_gold(
    monthly_path: Path,
    annual_path: Path,
) -> tuple[
    pd.DataFrame,
    pd.DataFrame,
]:

    if not monthly_path.exists():
        raise FileNotFoundError(
            f"Hiányzó havi Gold dataset: "
            f"{monthly_path}"
        )

    if not annual_path.exists():
        raise FileNotFoundError(
            f"Hiányzó éves Gold dataset: "
            f"{annual_path}"
        )

    print(
        f"Havi Gold beolvasása: "
        f"{monthly_path}"
    )

    monthly_df = pd.read_parquet(
        monthly_path
    )

    print(
        f"  Rekordok: "
        f"{len(monthly_df):,}"
    )

    print(
        f"Éves Gold beolvasása: "
        f"{annual_path}"
    )

    annual_df = pd.read_parquet(
        annual_path
    )

    print(
        f"  Rekordok: "
        f"{len(annual_df):,}"
    )

    return (
        monthly_df,
        annual_df,
    )


def create_regional_annual(
    annual_df: pd.DataFrame,
) -> pd.DataFrame:

    rows = []

    for year, group in annual_df.groupby(
        "year",
        sort=True,
    ):

        weights = area_weights(
            group["latitude"]
        )

        rows.append(
            {
                "year": int(year),

                "regional_avg_temp_c": weighted_average(
                    group[
                        "annual_avg_temp_c"
                    ],
                    weights,
                ),

                "regional_min_temp_c": float(
                    group[
                        "annual_min_temp_c"
                    ]
                    .min()
                ),

                "regional_max_temp_c": float(
                    group[
                        "annual_max_temp_c"
                    ]
                    .max()
                ),

                "regional_annual_precipitation_mm": (
                    weighted_average(
                        group[
                            "annual_total_precipitation_mm"
                        ],
                        weights,
                    )
                ),

                "regional_max_daily_precipitation_mm": float(
                    group[
                        "max_daily_precipitation_mm"
                    ]
                    .max()
                ),

                "regional_avg_wind_speed_10m": (
                    weighted_average(
                        group[
                            "annual_avg_wind_speed_10m"
                        ],
                        weights,
                    )
                ),

                "regional_max_wind_speed_10m": float(
                    group[
                        "annual_max_wind_speed_10m"
                    ]
                    .max()
                ),

                "regional_avg_surface_pressure_pa": (
                    weighted_average(
                        group[
                            "annual_avg_surface_pressure_pa"
                        ],
                        weights,
                    )
                ),

                "grid_point_count": int(
                    len(group)
                ),
            }
        )

    return pd.DataFrame(
        rows
    )


def add_annual_anomalies(
    annual_df: pd.DataFrame,
    baseline_start: int,
    baseline_end: int,
) -> tuple[
    pd.DataFrame,
    float,
    float,
]:

    baseline = annual_df[
        annual_df[
            "year"
        ]
        .between(
            baseline_start,
            baseline_end,
        )
    ]

    expected = (
        baseline_end
        -
        baseline_start
        +
        1
    )

    if len(baseline) != expected:
        raise ValueError(
            "A referencia-időszak nem teljes. "
            f"Várt: {expected}; "
            f"kapott: {len(baseline)}"
        )

    normal_temp = float(
        baseline[
            "regional_avg_temp_c"
        ]
        .mean()
    )

    normal_precip = float(
        baseline[
            "regional_annual_precipitation_mm"
        ]
        .mean()
    )

    result = annual_df.copy()

    result[
        "temperature_anomaly_c"
    ] = (
        result[
            "regional_avg_temp_c"
        ]
        -
        normal_temp
    )

    result[
        "precipitation_anomaly_mm"
    ] = (
        result[
            "regional_annual_precipitation_mm"
        ]
        -
        normal_precip
    )

    result[
        "precipitation_anomaly_percent"
    ] = (
        result[
            "precipitation_anomaly_mm"
        ]
        /
        normal_precip
        *
        100.0
    )

    return (
        result,
        normal_temp,
        normal_precip,
    )


def create_regional_monthly(
    monthly_df: pd.DataFrame,
) -> pd.DataFrame:

    rows = []

    for (
        year,
        month,
    ), group in monthly_df.groupby(
        [
            "year",
            "month",
        ],
        sort=True,
    ):

        weights = area_weights(
            group[
                "latitude"
            ]
        )

        day_counts = (
            group[
                "day_count"
            ]
            .unique()
        )

        if len(day_counts) != 1:
            raise ValueError(
                f"{year}-{int(month):02d}: "
                "eltérő day_count értékek."
            )

        rows.append(
            {
                "year": int(year),
                "month": int(month),

                "regional_monthly_avg_temp_c": (
                    weighted_average(
                        group[
                            "monthly_avg_temp_c"
                        ],
                        weights,
                    )
                ),

                "regional_monthly_min_temp_c": float(
                    group[
                        "monthly_min_temp_c"
                    ]
                    .min()
                ),

                "regional_monthly_max_temp_c": float(
                    group[
                        "monthly_max_temp_c"
                    ]
                    .max()
                ),

                "regional_monthly_precipitation_mm": (
                    weighted_average(
                        group[
                            "monthly_total_precipitation_mm"
                        ],
                        weights,
                    )
                ),

                "regional_max_daily_precipitation_mm": float(
                    group[
                        "max_daily_precipitation_mm"
                    ]
                    .max()
                ),

                "regional_monthly_avg_wind_speed_10m": (
                    weighted_average(
                        group[
                            "monthly_avg_wind_speed_10m"
                        ],
                        weights,
                    )
                ),

                "regional_monthly_max_wind_speed_10m": float(
                    group[
                        "monthly_max_wind_speed_10m"
                    ]
                    .max()
                ),

                "regional_monthly_avg_surface_pressure_pa": (
                    weighted_average(
                        group[
                            "monthly_avg_surface_pressure_pa"
                        ],
                        weights,
                    )
                ),

                "day_count": int(
                    day_counts[0]
                ),
            }
        )

    return pd.DataFrame(
        rows
    )


def get_season(
    month: int,
) -> str:

    if month in {
        12,
        1,
        2,
    }:
        return "DJF"

    if month in {
        3,
        4,
        5,
    }:
        return "MAM"

    if month in {
        6,
        7,
        8,
    }:
        return "JJA"

    return "SON"


def season_year(
    year: int,
    month: int,
) -> int:

    if month == 12:
        return (
            year
            +
            1
        )

    return year


def create_regional_seasonal(
    monthly_df: pd.DataFrame,
    start_year: int,
    end_year: int,
) -> pd.DataFrame:

    df = monthly_df.copy()

    df[
        "season"
    ] = (
        df[
            "month"
        ]
        .apply(
            get_season
        )
    )

    df[
        "season_year"
    ] = [
        season_year(
            int(year),
            int(month),
        )
        for year, month
        in zip(
            df[
                "year"
            ],
            df[
                "month"
            ],
        )
    ]

    rows = []

    for (
        year,
        season,
    ), group in df.groupby(
        [
            "season_year",
            "season",
        ],
        sort=True,
    ):

        if (
            year < start_year
            or
            year > end_year
        ):
            continue

        actual_months = set(
            group[
                "month"
            ]
            .astype(int)
            .tolist()
        )

        if (
            actual_months
            !=
            SEASON_MONTHS[
                season
            ]
        ):
            continue

        day_weights = (
            group[
                "day_count"
            ]
            .astype(float)
            .to_numpy()
        )

        rows.append(
            {
                "year": int(year),

                "season": season,

                "season_name_hu": (
                    SEASON_NAMES_HU[
                        season
                    ]
                ),

                "season_order": (
                    SEASON_ORDER[
                        season
                    ]
                ),

                "season_avg_temp_c": float(
                    np.average(
                        group[
                            "regional_monthly_avg_temp_c"
                        ],
                        weights=day_weights,
                    )
                ),

                "season_min_temp_c": float(
                    group[
                        "regional_monthly_min_temp_c"
                    ]
                    .min()
                ),

                "season_max_temp_c": float(
                    group[
                        "regional_monthly_max_temp_c"
                    ]
                    .max()
                ),

                "season_total_precipitation_mm": float(
                    group[
                        "regional_monthly_precipitation_mm"
                    ]
                    .sum()
                ),

                "season_max_daily_precipitation_mm": float(
                    group[
                        "regional_max_daily_precipitation_mm"
                    ]
                    .max()
                ),

                "season_avg_wind_speed_10m": float(
                    np.average(
                        group[
                            "regional_monthly_avg_wind_speed_10m"
                        ],
                        weights=day_weights,
                    )
                ),

                "season_max_wind_speed_10m": float(
                    group[
                        "regional_monthly_max_wind_speed_10m"
                    ]
                    .max()
                ),

                "season_avg_surface_pressure_pa": float(
                    np.average(
                        group[
                            "regional_monthly_avg_surface_pressure_pa"
                        ],
                        weights=day_weights,
                    )
                ),

                "day_count": int(
                    group[
                        "day_count"
                    ]
                    .sum()
                ),

                "month_count": int(
                    len(group)
                ),
            }
        )

    return (
        pd.DataFrame(
            rows
        )
        .sort_values(
            [
                "year",
                "season_order",
            ]
        )
        .reset_index(
            drop=True
        )
    )


def add_seasonal_anomalies(
    seasonal_df: pd.DataFrame,
    baseline_start: int,
    baseline_end: int,
) -> pd.DataFrame:

    result = seasonal_df.copy()

    result[
        "temperature_anomaly_c"
    ] = np.nan

    result[
        "precipitation_anomaly_mm"
    ] = np.nan

    result[
        "precipitation_anomaly_percent"
    ] = np.nan

    expected = (
        baseline_end
        -
        baseline_start
        +
        1
    )

    for season in [
        "DJF",
        "MAM",
        "JJA",
        "SON",
    ]:

        baseline = result[
            (
                result[
                    "season"
                ]
                ==
                season
            )
            &
            result[
                "year"
            ]
            .between(
                baseline_start,
                baseline_end,
            )
        ]

        if len(baseline) != expected:
            raise ValueError(
                f"{season}: "
                "hiányos évszakos referencia-időszak. "
                f"Várt: {expected}; "
                f"kapott: {len(baseline)}"
            )

        normal_temp = float(
            baseline[
                "season_avg_temp_c"
            ]
            .mean()
        )

        normal_precip = float(
            baseline[
                "season_total_precipitation_mm"
            ]
            .mean()
        )

        mask = (
            result[
                "season"
            ]
            ==
            season
        )

        result.loc[
            mask,
            "temperature_anomaly_c",
        ] = (
            result.loc[
                mask,
                "season_avg_temp_c",
            ]
            -
            normal_temp
        )

        result.loc[
            mask,
            "precipitation_anomaly_mm",
        ] = (
            result.loc[
                mask,
                "season_total_precipitation_mm",
            ]
            -
            normal_precip
        )

        result.loc[
            mask,
            "precipitation_anomaly_percent",
        ] = (
            result.loc[
                mask,
                "precipitation_anomaly_mm",
            ]
            /
            normal_precip
            *
            100.0
        )

    return result


def calculate_linear_trend(
    years: pd.Series,
    values: pd.Series,
) -> dict:

    x = (
        years
        .astype(float)
        .to_numpy()
    )

    y = (
        values
        .astype(float)
        .to_numpy()
    )

    if len(x) < 3:
        raise ValueError(
            "A lineáris regresszióhoz "
            "legalább 3 megfigyelés szükséges."
        )

    regression = stats.linregress(
        x,
        y,
    )

    slope = float(
        regression.slope
    )

    standard_error = float(
        regression.stderr
    )

    r_squared = float(
        regression.rvalue ** 2
    )

    p_value = float(
        regression.pvalue
    )

    intercept = float(
        regression.intercept
    )

    degrees_of_freedom = (
        len(x)
        -
        2
    )

    t_critical = float(
        stats.t.ppf(
            0.975,
            degrees_of_freedom,
        )
    )

    ci95_lower_per_year = (
        slope
        -
        t_critical
        *
        standard_error
    )

    ci95_upper_per_year = (
        slope
        +
        t_critical
        *
        standard_error
    )

    start_year = float(
        np.min(x)
    )

    end_year = float(
        np.max(x)
    )

    return {
        "slope_per_year": (
            slope
        ),

        "slope_per_decade": (
            slope
            *
            10.0
        ),

        "fitted_change_period": (
            slope
            *
            (
                end_year
                -
                start_year
            )
        ),

        "r_squared": (
            r_squared
        ),

        "p_value": (
            p_value
        ),

        "standard_error_per_year": (
            standard_error
        ),

        "standard_error_per_decade": (
            standard_error
            *
            10.0
        ),

        "ci95_lower_per_year": (
            ci95_lower_per_year
        ),

        "ci95_upper_per_year": (
            ci95_upper_per_year
        ),

        "ci95_lower_per_decade": (
            ci95_lower_per_year
            *
            10.0
        ),

        "ci95_upper_per_decade": (
            ci95_upper_per_year
            *
            10.0
        ),

        "significant_95": (
            p_value
            <
            0.05
        ),

        "observations": int(
            len(x)
        ),

        "trend_start_year": int(
            start_year
        ),

        "trend_end_year": int(
            end_year
        ),

        "intercept": (
            intercept
        ),
    }


def create_trend_table(
    annual_df: pd.DataFrame,
    seasonal_df: pd.DataFrame,
) -> pd.DataFrame:

    rows = []

    annual_metrics = [
        (
            "regional_avg_temp_c",
            "Éves régiós átlaghőmérséklet",
            "°C",
        ),
        (
            "regional_min_temp_c",
            "Éves régiós minimumhőmérséklet",
            "°C",
        ),
        (
            "regional_max_temp_c",
            "Éves régiós maximumhőmérséklet",
            "°C",
        ),
        (
            "regional_annual_precipitation_mm",
            "Éves régiós csapadékösszeg",
            "mm",
        ),
        (
            "regional_avg_wind_speed_10m",
            "Éves régiós átlagos szélsebesség",
            "m/s",
        ),
        (
            "regional_avg_surface_pressure_pa",
            "Éves régiós átlagos felszíni légnyomás",
            "Pa",
        ),
    ]

    for (
        column,
        label,
        unit,
    ) in annual_metrics:

        rows.append(
            {
                "scope": "annual",
                "scope_label_hu": "éves",
                "season": None,
                "season_name_hu": None,
                "metric": column,
                "metric_label_hu": label,
                "unit": unit,

                **calculate_linear_trend(
                    annual_df[
                        "year"
                    ],
                    annual_df[
                        column
                    ],
                ),
            }
        )

    for season in [
        "DJF",
        "MAM",
        "JJA",
        "SON",
    ]:

        season_df = seasonal_df[
            seasonal_df[
                "season"
            ]
            ==
            season
        ]

        seasonal_metrics = [
            (
                "season_avg_temp_c",
                "Évszakos régiós átlaghőmérséklet",
                "°C",
            ),
            (
                "season_total_precipitation_mm",
                "Évszakos régiós csapadékösszeg",
                "mm",
            ),
        ]

        for (
            column,
            label,
            unit,
        ) in seasonal_metrics:

            rows.append(
                {
                    "scope": "seasonal",
                    "scope_label_hu": "évszakos",
                    "season": season,
                    "season_name_hu": (
                        SEASON_NAMES_HU[
                            season
                        ]
                    ),
                    "metric": column,
                    "metric_label_hu": label,
                    "unit": unit,

                    **calculate_linear_trend(
                        season_df[
                            "year"
                        ],
                        season_df[
                            column
                        ],
                    ),
                }
            )

    result = pd.DataFrame(
        rows
    )

    # A p_value szándékosan nincs kerekítve,
    # hogy a nagyon kis értékek se váljanak 0.0-vá.
    round_columns = [
        "slope_per_year",
        "slope_per_decade",
        "fitted_change_period",
        "r_squared",
        "standard_error_per_year",
        "standard_error_per_decade",
        "ci95_lower_per_year",
        "ci95_upper_per_year",
        "ci95_lower_per_decade",
        "ci95_upper_per_decade",
        "intercept",
    ]

    result[
        round_columns
    ] = (
        result[
            round_columns
        ]
        .round(6)
    )

    return result


def create_extremes_table(
    annual_df: pd.DataFrame,
    top_n: int = 5,
) -> pd.DataFrame:

    categories = [
        (
            "warmest",
            "Legmelegebb évek",
            "regional_avg_temp_c",
            False,
            "°C",
        ),
        (
            "coldest",
            "Leghidegebb évek",
            "regional_avg_temp_c",
            True,
            "°C",
        ),
        (
            "wettest",
            "Legcsapadékosabb évek",
            "regional_annual_precipitation_mm",
            False,
            "mm",
        ),
        (
            "driest",
            "Legszárazabb évek",
            "regional_annual_precipitation_mm",
            True,
            "mm",
        ),
    ]

    rows = []

    for (
        category,
        label,
        column,
        ascending,
        unit,
    ) in categories:

        ranked = (
            annual_df
            .sort_values(
                column,
                ascending=ascending,
            )
            .head(
                top_n
            )
            .reset_index(
                drop=True
            )
        )

        for rank, row in ranked.iterrows():

            rows.append(
                {
                    "category": category,
                    "category_label_hu": label,
                    "rank": (
                        rank
                        +
                        1
                    ),
                    "year": int(
                        row[
                            "year"
                        ]
                    ),
                    "value": float(
                        row[
                            column
                        ]
                    ),
                    "unit": unit,
                }
            )

    result = pd.DataFrame(
        rows
    )

    result[
        "value"
    ] = (
        result[
            "value"
        ]
        .round(3)
    )

    return result


def validate_outputs(
    annual_df: pd.DataFrame,
    seasonal_df: pd.DataFrame,
    start_year: int,
    end_year: int,
) -> None:

    expected_years = (
        end_year
        -
        start_year
        +
        1
    )

    if len(annual_df) != expected_years:
        raise ValueError(
            f"Hibás régiós éves rekordszám: "
            f"{len(annual_df)}; "
            f"várt: {expected_years}"
        )

    if not (
        annual_df[
            "grid_point_count"
        ]
        ==
        EXPECTED_GRID_POINTS
    ).all():
        raise ValueError(
            "Nem minden éves régiós eredmény "
            "50 rácspontból készült."
        )

    if (
        annual_df
        .isna()
        .sum()
        .sum()
        >
        0
    ):
        raise ValueError(
            "Hiányzó érték a régiós éves analitikában."
        )

    expected_seasons = (
        expected_years
        *
        4
        -
        1
    )

    if len(seasonal_df) != expected_seasons:
        raise ValueError(
            f"Hibás évszakos rekordszám: "
            f"{len(seasonal_df)}; "
            f"várt: {expected_seasons}"
        )

    if not (
        seasonal_df[
            "month_count"
        ]
        ==
        3
    ).all():
        raise ValueError(
            "Hiányos évszak maradt "
            "az Analytics datasetben."
        )

    if (
        seasonal_df
        .isna()
        .sum()
        .sum()
        >
        0
    ):
        raise ValueError(
            "Hiányzó érték az évszakos "
            "Analytics datasetben."
        )


def main() -> None:

    args = parse_arguments()

    start_year = (
        args.start_year
    )

    end_year = (
        args.end_year
    )

    baseline_start = (
        args.baseline_start
    )

    baseline_end = (
        args.baseline_end
    )

    if end_year < start_year:
        raise ValueError(
            "Az end-year nem lehet kisebb "
            "a start-year értékénél."
        )

    if (
        baseline_start < start_year
        or
        baseline_end > end_year
        or
        baseline_end < baseline_start
    ):
        raise ValueError(
            "A referencia-időszaknak "
            "a vizsgálati időszakon belül "
            "kell lennie."
        )

    print()

    print(
        "============================================"
    )

    print(
        "DOLOMITOK KLÍMAANALITIKA"
    )

    print(
        "============================================"
    )

    print(
        f"Vizsgált időszak: "
        f"{start_year}–{end_year}"
    )

    print(
        f"Referencia-időszak: "
        f"{baseline_start}–{baseline_end}"
    )

    print(
        "Régiós átlagolás: "
        "területarányos cos(latitude) súlyozás"
    )

    print(
        "============================================"
    )

    print()

    monthly_gold, annual_gold = load_gold(
        monthly_input(
            start_year,
            end_year,
        ),
        annual_input(
            start_year,
            end_year,
        ),
    )

    print()

    print(
        "Régiós éves klíma számítása..."
    )

    regional_annual = (
        create_regional_annual(
            annual_gold
        )
    )

    (
        regional_annual,
        normal_temperature,
        normal_precipitation,
    ) = add_annual_anomalies(
        regional_annual,
        baseline_start,
        baseline_end,
    )

    print(
        "Régiós havi klíma számítása..."
    )

    regional_monthly = (
        create_regional_monthly(
            monthly_gold
        )
    )

    print(
        "Régiós évszakos klíma számítása..."
    )

    regional_seasonal = (
        create_regional_seasonal(
            regional_monthly,
            start_year,
            end_year,
        )
    )

    regional_seasonal = (
        add_seasonal_anomalies(
            regional_seasonal,
            baseline_start,
            baseline_end,
        )
    )

    print(
        "Klímatrendek számítása..."
    )

    trends = (
        create_trend_table(
            regional_annual,
            regional_seasonal,
        )
    )

    print(
        "Szélsőséges évek rangsorolása..."
    )

    extremes = (
        create_extremes_table(
            regional_annual,
            top_n=5,
        )
    )

    print(
        "Analytics eredmények validálása..."
    )

    validate_outputs(
        regional_annual,
        regional_seasonal,
        start_year,
        end_year,
    )

    annual_numeric = (
        regional_annual
        .select_dtypes(
            include=[
                "float"
            ]
        )
        .columns
    )

    regional_annual[
        annual_numeric
    ] = (
        regional_annual[
            annual_numeric
        ]
        .round(4)
    )

    seasonal_numeric = (
        regional_seasonal
        .select_dtypes(
            include=[
                "float"
            ]
        )
        .columns
    )

    regional_seasonal[
        seasonal_numeric
    ] = (
        regional_seasonal[
            seasonal_numeric
        ]
        .round(4)
    )

    ANALYTICS_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    annual_parquet = (
        ANALYTICS_DIR
        /
        (
            "regional_annual_climate_"
            f"{start_year}_{end_year}.parquet"
        )
    )

    annual_csv = (
        ANALYTICS_DIR
        /
        (
            "regional_annual_climate_"
            f"{start_year}_{end_year}.csv"
        )
    )

    seasonal_parquet = (
        ANALYTICS_DIR
        /
        (
            "regional_seasonal_climate_"
            f"{start_year}_{end_year}.parquet"
        )
    )

    seasonal_csv = (
        ANALYTICS_DIR
        /
        (
            "regional_seasonal_climate_"
            f"{start_year}_{end_year}.csv"
        )
    )

    trends_csv = (
        ANALYTICS_DIR
        /
        (
            "climate_trends_"
            f"{start_year}_{end_year}.csv"
        )
    )

    extremes_csv = (
        ANALYTICS_DIR
        /
        (
            "climate_extremes_"
            f"{start_year}_{end_year}.csv"
        )
    )

    regional_annual.to_parquet(
        annual_parquet,
        index=False,
        compression="snappy",
    )

    regional_annual.to_csv(
        annual_csv,
        index=False,
    )

    regional_seasonal.to_parquet(
        seasonal_parquet,
        index=False,
        compression="snappy",
    )

    regional_seasonal.to_csv(
        seasonal_csv,
        index=False,
    )

    trends.to_csv(
        trends_csv,
        index=False,
    )

    extremes.to_csv(
        extremes_csv,
        index=False,
    )

    temperature_trend = (
        trends[
            (
                trends[
                    "scope"
                ]
                ==
                "annual"
            )
            &
            (
                trends[
                    "metric"
                ]
                ==
                "regional_avg_temp_c"
            )
        ]
        .iloc[0]
    )

    precipitation_trend = (
        trends[
            (
                trends[
                    "scope"
                ]
                ==
                "annual"
            )
            &
            (
                trends[
                    "metric"
                ]
                ==
                "regional_annual_precipitation_mm"
            )
        ]
        .iloc[0]
    )

    warmest = (
        extremes[
            extremes[
                "category"
            ]
            ==
            "warmest"
        ]
        .iloc[0]
    )

    coldest = (
        extremes[
            extremes[
                "category"
            ]
            ==
            "coldest"
        ]
        .iloc[0]
    )

    wettest = (
        extremes[
            extremes[
                "category"
            ]
            ==
            "wettest"
        ]
        .iloc[0]
    )

    driest = (
        extremes[
            extremes[
                "category"
            ]
            ==
            "driest"
        ]
        .iloc[0]
    )

    print()

    print(
        "============================================"
    )

    print(
        "KLÍMAANALITIKA ELKÉSZÜLT ✅"
    )

    print(
        "============================================"
    )

    print(
        f"Éves régiós rekordok száma: "
        f"{len(regional_annual):,}"
    )

    print(
        f"Évszakos régiós rekordok száma: "
        f"{len(regional_seasonal):,}"
    )

    print()

    print(
        f"{baseline_start}–{baseline_end} "
        "átlaghőmérsékleti normál:"
    )

    print(
        f"  "
        f"{normal_temperature:.3f} °C"
    )

    print(
        f"{baseline_start}–{baseline_end} "
        "éves csapadéknormál:"
    )

    print(
        f"  "
        f"{normal_precipitation:.3f} mm"
    )

    print()

    print(
        "Éves átlaghőmérséklet lineáris trendje:"
    )

    print(
        f"  "
        f"{temperature_trend['slope_per_decade']:+.3f} "
        "°C / évtized"
    )

    print(
        f"  95%-os konfidenciaintervallum: "
        f"{temperature_trend['ci95_lower_per_decade']:+.3f} "
        f"– "
        f"{temperature_trend['ci95_upper_per_decade']:+.3f} "
        "°C / évtized"
    )

    print(
        f"  R² = "
        f"{temperature_trend['r_squared']:.3f}"
    )

    print(
        f"  p-érték = "
        f"{temperature_trend['p_value']:.3e}"
    )

    print(
        "  Statisztikailag szignifikáns "
        "(p < 0,05): "
        f"{'igen' if temperature_trend['significant_95'] else 'nem'}"
    )

    print()

    print(
        "Éves csapadékösszeg lineáris trendje:"
    )

    print(
        f"  "
        f"{precipitation_trend['slope_per_decade']:+.3f} "
        "mm / évtized"
    )

    print(
        f"  95%-os konfidenciaintervallum: "
        f"{precipitation_trend['ci95_lower_per_decade']:+.3f} "
        f"– "
        f"{precipitation_trend['ci95_upper_per_decade']:+.3f} "
        "mm / évtized"
    )

    print(
        f"  R² = "
        f"{precipitation_trend['r_squared']:.3f}"
    )

    print(
        f"  p-érték = "
        f"{precipitation_trend['p_value']:.4f}"
    )

    print(
        "  Statisztikailag szignifikáns "
        "(p < 0,05): "
        f"{'igen' if precipitation_trend['significant_95'] else 'nem'}"
    )

    print()

    print(
        "Legmelegebb év:"
    )

    print(
        f"  "
        f"{int(warmest['year'])}: "
        f"{warmest['value']:.3f} °C"
    )

    print(
        "Leghidegebb év:"
    )

    print(
        f"  "
        f"{int(coldest['year'])}: "
        f"{coldest['value']:.3f} °C"
    )

    print(
        "Legcsapadékosabb év:"
    )

    print(
        f"  "
        f"{int(wettest['year'])}: "
        f"{wettest['value']:.3f} mm"
    )

    print(
        "Legszárazabb év:"
    )

    print(
        f"  "
        f"{int(driest['year'])}: "
        f"{driest['value']:.3f} mm"
    )

    print()

    print(
        "Kimenetek:"
    )

    print(
        f"  "
        f"{annual_parquet}"
    )

    print(
        f"  "
        f"{annual_csv}"
    )

    print(
        f"  "
        f"{seasonal_parquet}"
    )

    print(
        f"  "
        f"{seasonal_csv}"
    )

    print(
        f"  "
        f"{trends_csv}"
    )

    print(
        f"  "
        f"{extremes_csv}"
    )

    print(
        "============================================"
    )


if __name__ == "__main__":
    main()