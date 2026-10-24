from pathlib import Path
import argparse

import numpy as np
import pandas as pd
from scipy import stats


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------

DEFAULT_START_YEAR = 1976
DEFAULT_END_YEAR = 2025

DEFAULT_BASELINE_START = 1991
DEFAULT_BASELINE_END = 2020

EXPECTED_GRID_POINTS = 50

HISTORICAL_DIR = Path(
    "data/processed/historical"
)

ANALYTICS_DIR = Path(
    "data/processed/analytics"
)


# ------------------------------------------------------------
# 2. ARGUMENTUMOK
# ------------------------------------------------------------

def parse_arguments() -> argparse.Namespace:

    parser = argparse.ArgumentParser(
        description=(
            "ERA5 térbeli klímatrendek számítása "
            "a Dolomitok 50 rácspontjára."
        )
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


# ------------------------------------------------------------
# 3. INPUT ÚTVONAL
# ------------------------------------------------------------

def get_annual_input(
    start_year: int,
    end_year: int,
) -> Path:

    return (
        HISTORICAL_DIR
        /
        (
            "gold_era5_dolomites_annual_grid_"
            f"{start_year}_{end_year}.parquet"
        )
    )


# ------------------------------------------------------------
# 4. LINEÁRIS TREND SZÁMÍTÁSA
# ------------------------------------------------------------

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

    p_value = float(
        regression.pvalue
    )

    r_squared = float(
        regression.rvalue ** 2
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


    fitted_change_period = (
        slope
        *
        (
            end_year
            -
            start_year
        )
    )


    return {
        "slope_per_year": slope,

        "slope_per_decade": (
            slope
            *
            10.0
        ),

        "fitted_change_period": (
            fitted_change_period
        ),

        "r_squared": (
            r_squared
        ),

        "p_value": (
            p_value
        ),

        "standard_error_per_decade": (
            standard_error
            *
            10.0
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
    }


# ------------------------------------------------------------
# 5. INPUT VALIDÁLÁSA
# ------------------------------------------------------------

def validate_input(
    annual_df: pd.DataFrame,
    start_year: int,
    end_year: int,
) -> None:

    required_columns = {
        "year",
        "latitude",
        "longitude",
        "annual_avg_temp_c",
        "annual_total_precipitation_mm",
    }


    missing_columns = (
        required_columns
        -
        set(
            annual_df.columns
        )
    )


    if missing_columns:

        raise ValueError(
            "Hiányzó oszlopok az éves Gold datasetből: "
            f"{sorted(missing_columns)}"
        )


    expected_years = (
        end_year
        -
        start_year
        +
        1
    )


    actual_years = (
        annual_df[
            "year"
        ]
        .nunique()
    )


    if actual_years != expected_years:

        raise ValueError(
            "Hibás évszám a Gold datasetben. "
            f"Várt: {expected_years}; "
            f"kapott: {actual_years}"
        )


    grid_points = (
        annual_df[
            [
                "latitude",
                "longitude",
            ]
        ]
        .drop_duplicates()
    )


    if len(grid_points) != EXPECTED_GRID_POINTS:

        raise ValueError(
            "Hibás rácspontszám. "
            f"Várt: {EXPECTED_GRID_POINTS}; "
            f"kapott: {len(grid_points)}"
        )


    duplicates = (
        annual_df
        .duplicated(
            subset=[
                "year",
                "latitude",
                "longitude",
            ]
        )
        .sum()
    )


    if duplicates > 0:

        raise ValueError(
            "Duplikált év-rácspont rekordok: "
            f"{duplicates}"
        )


    rows_per_point = (
        annual_df
        .groupby(
            [
                "latitude",
                "longitude",
            ]
        )
        .size()
    )


    invalid_points = rows_per_point[
        rows_per_point
        !=
        expected_years
    ]


    if len(invalid_points) > 0:

        raise ValueError(
            "Nem minden rácspont rendelkezik "
            f"{expected_years} éves adatsorral."
        )


    if (
        annual_df[
            [
                "annual_avg_temp_c",
                "annual_total_precipitation_mm",
            ]
        ]
        .isna()
        .sum()
        .sum()
        >
        0
    ):

        raise ValueError(
            "Hiányzó meteorológiai érték található "
            "az éves Gold datasetben."
        )


# ------------------------------------------------------------
# 6. TÉRBELI KLÍMATRENDEK
# ------------------------------------------------------------

def create_spatial_trends(
    annual_df: pd.DataFrame,
    baseline_start: int,
    baseline_end: int,
) -> pd.DataFrame:

    rows = []


    grouped = annual_df.groupby(
        [
            "latitude",
            "longitude",
        ],
        sort=True,
    )


    for (
        latitude,
        longitude,
    ), group in grouped:

        group = (
            group
            .sort_values(
                "year"
            )
            .reset_index(
                drop=True
            )
        )


        # ----------------------------------------------------
        # REFERENCIA-IDŐSZAK
        # ----------------------------------------------------

        baseline = group[
            group[
                "year"
            ]
            .between(
                baseline_start,
                baseline_end,
            )
        ]


        expected_baseline_years = (
            baseline_end
            -
            baseline_start
            +
            1
        )


        if len(baseline) != expected_baseline_years:

            raise ValueError(
                "Hiányos referencia-időszak a rácsponton: "
                f"lat={latitude}, lon={longitude}"
            )


        temperature_normal = float(
            baseline[
                "annual_avg_temp_c"
            ]
            .mean()
        )


        precipitation_normal = float(
            baseline[
                "annual_total_precipitation_mm"
            ]
            .mean()
        )


        # ----------------------------------------------------
        # HŐMÉRSÉKLETI TREND
        # ----------------------------------------------------

        temperature_trend = (
            calculate_linear_trend(
                group[
                    "year"
                ],
                group[
                    "annual_avg_temp_c"
                ],
            )
        )


        # ----------------------------------------------------
        # CSAPADÉKTREND
        # ----------------------------------------------------

        precipitation_trend = (
            calculate_linear_trend(
                group[
                    "year"
                ],
                group[
                    "annual_total_precipitation_mm"
                ],
            )
        )


        rows.append(
            {
                "latitude": float(
                    latitude
                ),

                "longitude": float(
                    longitude
                ),

                "baseline_temperature_c": (
                    temperature_normal
                ),

                "baseline_precipitation_mm": (
                    precipitation_normal
                ),

                # Hőmérséklet
                "temperature_trend_c_per_decade": (
                    temperature_trend[
                        "slope_per_decade"
                    ]
                ),

                "temperature_change_fitted_period_c": (
                    temperature_trend[
                        "fitted_change_period"
                    ]
                ),

                "temperature_ci95_lower_c_per_decade": (
                    temperature_trend[
                        "ci95_lower_per_decade"
                    ]
                ),

                "temperature_ci95_upper_c_per_decade": (
                    temperature_trend[
                        "ci95_upper_per_decade"
                    ]
                ),

                "temperature_standard_error_c_per_decade": (
                    temperature_trend[
                        "standard_error_per_decade"
                    ]
                ),

                "temperature_r_squared": (
                    temperature_trend[
                        "r_squared"
                    ]
                ),

                "temperature_p_value": (
                    temperature_trend[
                        "p_value"
                    ]
                ),

                "temperature_significant_95": (
                    temperature_trend[
                        "significant_95"
                    ]
                ),

                # Csapadék
                "precipitation_trend_mm_per_decade": (
                    precipitation_trend[
                        "slope_per_decade"
                    ]
                ),

                "precipitation_change_fitted_period_mm": (
                    precipitation_trend[
                        "fitted_change_period"
                    ]
                ),

                "precipitation_ci95_lower_mm_per_decade": (
                    precipitation_trend[
                        "ci95_lower_per_decade"
                    ]
                ),

                "precipitation_ci95_upper_mm_per_decade": (
                    precipitation_trend[
                        "ci95_upper_per_decade"
                    ]
                ),

                "precipitation_standard_error_mm_per_decade": (
                    precipitation_trend[
                        "standard_error_per_decade"
                    ]
                ),

                "precipitation_r_squared": (
                    precipitation_trend[
                        "r_squared"
                    ]
                ),

                "precipitation_p_value": (
                    precipitation_trend[
                        "p_value"
                    ]
                ),

                "precipitation_significant_95": (
                    precipitation_trend[
                        "significant_95"
                    ]
                ),

                "observations": int(
                    temperature_trend[
                        "observations"
                    ]
                ),
            }
        )


    result = pd.DataFrame(
        rows
    )


    result = (
        result
        .sort_values(
            [
                "latitude",
                "longitude",
            ]
        )
        .reset_index(
            drop=True
        )
    )


    return result


# ------------------------------------------------------------
# 7. OUTPUT VALIDÁLÁSA
# ------------------------------------------------------------

def validate_output(
    spatial_df: pd.DataFrame,
    expected_years: int,
) -> None:

    if len(spatial_df) != EXPECTED_GRID_POINTS:

        raise ValueError(
            "Hibás térbeli trend rekordszám. "
            f"Várt: {EXPECTED_GRID_POINTS}; "
            f"kapott: {len(spatial_df)}"
        )


    if (
        spatial_df[
            [
                "latitude",
                "longitude",
            ]
        ]
        .duplicated()
        .any()
    ):

        raise ValueError(
            "Duplikált rácspont található "
            "a térbeli trend datasetben."
        )


    if not (
        spatial_df[
            "observations"
        ]
        ==
        expected_years
    ).all():

        raise ValueError(
            "Nem minden rácspont trendje "
            f"{expected_years} évből készült."
        )


    if (
        spatial_df
        .isna()
        .sum()
        .sum()
        >
        0
    ):

        raise ValueError(
            "Hiányzó érték található "
            "a térbeli trend datasetben."
        )


# ------------------------------------------------------------
# 8. FŐPROGRAM
# ------------------------------------------------------------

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
            "A záróév nem lehet kisebb "
            "a kezdőévnél."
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
            "a vizsgált időszakon belül "
            "kell lennie."
        )


    input_path = (
        get_annual_input(
            start_year,
            end_year,
        )
    )


    print()

    print(
        "============================================"
    )

    print(
        "DOLOMITOK TÉRBELI KLÍMATREND-ELEMZÉS"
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
        f"Elvárt rácspontok száma: "
        f"{EXPECTED_GRID_POINTS}"
    )

    print(
        "============================================"
    )

    print()


    if not input_path.exists():

        raise FileNotFoundError(
            f"Hiányzó éves Gold dataset: "
            f"{input_path}"
        )


    print(
        f"Éves Gold dataset beolvasása: "
        f"{input_path}"
    )


    annual_df = pd.read_parquet(
        input_path
    )


    print(
        f"Rekordok száma: "
        f"{len(annual_df):,}"
    )


    print(
        "Bemeneti adatok validálása..."
    )


    validate_input(
        annual_df,
        start_year,
        end_year,
    )


    print(
        "Térbeli trendek számítása..."
    )


    spatial_df = (
        create_spatial_trends(
            annual_df,
            baseline_start,
            baseline_end,
        )
    )


    expected_years = (
        end_year
        -
        start_year
        +
        1
    )


    print(
        "Térbeli trendek validálása..."
    )


    validate_output(
        spatial_df,
        expected_years,
    )


    # --------------------------------------------------------
    # KEREKÍTÉS
    # --------------------------------------------------------

    columns_to_round = [
        "baseline_temperature_c",
        "baseline_precipitation_mm",

        "temperature_trend_c_per_decade",
        "temperature_change_fitted_period_c",
        "temperature_ci95_lower_c_per_decade",
        "temperature_ci95_upper_c_per_decade",
        "temperature_standard_error_c_per_decade",
        "temperature_r_squared",

        "precipitation_trend_mm_per_decade",
        "precipitation_change_fitted_period_mm",
        "precipitation_ci95_lower_mm_per_decade",
        "precipitation_ci95_upper_mm_per_decade",
        "precipitation_standard_error_mm_per_decade",
        "precipitation_r_squared",
    ]


    spatial_df[
        columns_to_round
    ] = (
        spatial_df[
            columns_to_round
        ]
        .round(6)
    )


    # --------------------------------------------------------
    # MENTÉS
    # --------------------------------------------------------

    ANALYTICS_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    parquet_output = (
        ANALYTICS_DIR
        /
        (
            "spatial_climate_trends_"
            f"{start_year}_{end_year}.parquet"
        )
    )


    csv_output = (
        ANALYTICS_DIR
        /
        (
            "spatial_climate_trends_"
            f"{start_year}_{end_year}.csv"
        )
    )


    spatial_df.to_parquet(
        parquet_output,
        index=False,
        compression="snappy",
    )


    spatial_df.to_csv(
        csv_output,
        index=False,
    )


    # --------------------------------------------------------
    # ÖSSZEFOGLALÓ EREDMÉNYEK
    # --------------------------------------------------------

    temperature_significant_count = int(
        spatial_df[
            "temperature_significant_95"
        ]
        .sum()
    )


    precipitation_significant_count = int(
        spatial_df[
            "precipitation_significant_95"
        ]
        .sum()
    )


    min_temperature_trend = float(
        spatial_df[
            "temperature_trend_c_per_decade"
        ]
        .min()
    )


    max_temperature_trend = float(
        spatial_df[
            "temperature_trend_c_per_decade"
        ]
        .max()
    )


    mean_temperature_trend = float(
        spatial_df[
            "temperature_trend_c_per_decade"
        ]
        .mean()
    )


    min_precipitation_trend = float(
        spatial_df[
            "precipitation_trend_mm_per_decade"
        ]
        .min()
    )


    max_precipitation_trend = float(
        spatial_df[
            "precipitation_trend_mm_per_decade"
        ]
        .max()
    )


    mean_precipitation_trend = float(
        spatial_df[
            "precipitation_trend_mm_per_decade"
        ]
        .mean()
    )


    fastest_warming = (
        spatial_df
        .sort_values(
            "temperature_trend_c_per_decade",
            ascending=False,
        )
        .iloc[0]
    )


    slowest_warming = (
        spatial_df
        .sort_values(
            "temperature_trend_c_per_decade",
            ascending=True,
        )
        .iloc[0]
    )


    print()

    print(
        "============================================"
    )

    print(
        "TÉRBELI KLÍMATREND-ELEMZÉS ELKÉSZÜLT ✅"
    )

    print(
        "============================================"
    )


    print(
        f"Elemzett rácspontok száma: "
        f"{len(spatial_df)}"
    )


    print()

    print(
        "Hőmérsékleti trend:"
    )

    print(
        f"  Átlagos trend a rácspontok között: "
        f"{mean_temperature_trend:+.3f} °C / évtized"
    )

    print(
        f"  Legkisebb trend: "
        f"{min_temperature_trend:+.3f} °C / évtized"
    )

    print(
        f"  Legnagyobb trend: "
        f"{max_temperature_trend:+.3f} °C / évtized"
    )

    print(
        f"  Szignifikáns rácspontok: "
        f"{temperature_significant_count}/"
        f"{EXPECTED_GRID_POINTS}"
    )


    print()

    print(
        "Leggyorsabban melegedő rácspont:"
    )

    print(
        f"  szélesség: "
        f"{fastest_warming['latitude']:.2f}°"
    )

    print(
        f"  hosszúság: "
        f"{fastest_warming['longitude']:.2f}°"
    )

    print(
        f"  trend: "
        f"{fastest_warming['temperature_trend_c_per_decade']:+.3f} "
        "°C / évtized"
    )


    print()

    print(
        "Leglassabban melegedő rácspont:"
    )

    print(
        f"  szélesség: "
        f"{slowest_warming['latitude']:.2f}°"
    )

    print(
        f"  hosszúság: "
        f"{slowest_warming['longitude']:.2f}°"
    )

    print(
        f"  trend: "
        f"{slowest_warming['temperature_trend_c_per_decade']:+.3f} "
        "°C / évtized"
    )


    print()

    print(
        "Csapadéktrend:"
    )

    print(
        f"  Átlagos trend a rácspontok között: "
        f"{mean_precipitation_trend:+.3f} mm / évtized"
    )

    print(
        f"  Legkisebb trend: "
        f"{min_precipitation_trend:+.3f} mm / évtized"
    )

    print(
        f"  Legnagyobb trend: "
        f"{max_precipitation_trend:+.3f} mm / évtized"
    )

    print(
        f"  Szignifikáns rácspontok: "
        f"{precipitation_significant_count}/"
        f"{EXPECTED_GRID_POINTS}"
    )


    print()

    print(
        "Kimenetek:"
    )

    print(
        f"  {parquet_output}"
    )

    print(
        f"  {csv_output}"
    )


    print(
        "============================================"
    )


if __name__ == "__main__":
    main()