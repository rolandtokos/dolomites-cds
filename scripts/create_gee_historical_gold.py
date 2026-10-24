# ------------------------------------------------------------
# GEE ERA5 – HISTORIKUS GOLD DATASETEK
# DOLOMITOK, 1976–2025
# ------------------------------------------------------------
#
# BEMENET:
#
#   data/processed/historical/
#       silver_era5_dolomites_daily_1976_2025.parquet
#
# KIMENETEK:
#
#   data/processed/historical/
#       gold_era5_dolomites_monthly_grid_1976_2025.parquet
#
#       gold_era5_dolomites_annual_grid_1976_2025.parquet
#
# GOLD MONTHLY:
#
#   50 év
#   × 12 hónap
#   × 50 rácspont
#
#   = 30 000 rekord
#
# GOLD ANNUAL:
#
#   50 év
#   × 50 rácspont
#
#   = 2 500 rekord
#
# ------------------------------------------------------------

from pathlib import Path

import argparse
import calendar

import pandas as pd


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------

DEFAULT_START_YEAR = 1976
DEFAULT_END_YEAR = 2025

EXPECTED_GRID_POINTS = 50

HISTORICAL_DIR = Path(
    "data/processed/historical"
)


# ------------------------------------------------------------
# 2. ARGUMENTUMOK
# ------------------------------------------------------------

def parse_arguments() -> argparse.Namespace:

    parser = argparse.ArgumentParser(
        description=(
            "GEE ERA5 historikus Monthly és Annual "
            "Gold datasetek készítése."
        )
    )

    parser.add_argument(
        "--start-year",
        type=int,
        default=DEFAULT_START_YEAR,
        help="Első év. Alapértelmezés: 1976",
    )

    parser.add_argument(
        "--end-year",
        type=int,
        default=DEFAULT_END_YEAR,
        help="Utolsó év. Alapértelmezés: 2025",
    )

    return parser.parse_args()


# ------------------------------------------------------------
# 3. ÚTVONALAK
# ------------------------------------------------------------

def get_silver_input(
    start_year: int,
    end_year: int,
) -> Path:

    return (
        HISTORICAL_DIR
        /
        (
            "silver_era5_dolomites_daily_"
            f"{start_year}_{end_year}.parquet"
        )
    )


def get_monthly_output(
    start_year: int,
    end_year: int,
) -> Path:

    return (
        HISTORICAL_DIR
        /
        (
            "gold_era5_dolomites_monthly_grid_"
            f"{start_year}_{end_year}.parquet"
        )
    )


def get_annual_output(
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
# 4. SILVER BETÖLTÉSE
# ------------------------------------------------------------

def load_silver(
    input_path: Path,
) -> pd.DataFrame:

    if not input_path.exists():

        raise FileNotFoundError(
            f"Hiányzó Silver dataset: "
            f"{input_path}"
        )


    print(
        f"Silver dataset beolvasása: "
        f"{input_path}"
    )


    df = pd.read_parquet(
        input_path
    )


    df["date"] = pd.to_datetime(
        df["date"],
        errors="raise",
    )


    print(
        f"Silver rekordok: "
        f"{len(df):,}"
    )


    return df


# ------------------------------------------------------------
# 5. MONTHLY GOLD
# ------------------------------------------------------------

def create_monthly_gold(
    silver_df: pd.DataFrame,
) -> pd.DataFrame:

    print()

    print(
        "Monthly Gold készítése..."
    )


    monthly_df = (
        silver_df
        .groupby(
            [
                "year",
                "month",
                "latitude",
                "longitude",
            ],
            as_index=False,
        )
        .agg(

            monthly_avg_temp_c=(
                "avg_temp_c",
                "mean",
            ),

            monthly_min_temp_c=(
                "min_temp_c",
                "min",
            ),

            monthly_max_temp_c=(
                "max_temp_c",
                "max",
            ),

            monthly_total_precipitation_mm=(
                "daily_precipitation_mm",
                "sum",
            ),

            max_daily_precipitation_mm=(
                "daily_precipitation_mm",
                "max",
            ),

            monthly_avg_wind_speed_10m=(
                "avg_wind_speed_10m",
                "mean",
            ),

            monthly_max_wind_speed_10m=(
                "max_wind_speed_10m",
                "max",
            ),

            monthly_avg_u10=(
                "avg_u10",
                "mean",
            ),

            monthly_avg_v10=(
                "avg_v10",
                "mean",
            ),

            monthly_avg_surface_pressure_pa=(
                "avg_surface_pressure_pa",
                "mean",
            ),

            day_count=(
                "date",
                "count",
            ),
        )
    )


    numeric_columns = [
        "monthly_avg_temp_c",
        "monthly_min_temp_c",
        "monthly_max_temp_c",
        "monthly_total_precipitation_mm",
        "max_daily_precipitation_mm",
        "monthly_avg_wind_speed_10m",
        "monthly_max_wind_speed_10m",
        "monthly_avg_u10",
        "monthly_avg_v10",
        "monthly_avg_surface_pressure_pa",
    ]


    monthly_df[numeric_columns] = (
        monthly_df[
            numeric_columns
        ]
        .round(3)
    )


    monthly_df = (
        monthly_df
        .sort_values(
            by=[
                "year",
                "month",
                "latitude",
                "longitude",
            ]
        )
        .reset_index(
            drop=True
        )
    )


    return monthly_df


# ------------------------------------------------------------
# 6. ANNUAL GOLD
# ------------------------------------------------------------

def create_annual_gold(
    silver_df: pd.DataFrame,
) -> pd.DataFrame:

    print(
        "Annual Gold készítése..."
    )


    annual_df = (
        silver_df
        .groupby(
            [
                "year",
                "latitude",
                "longitude",
            ],
            as_index=False,
        )
        .agg(

            annual_avg_temp_c=(
                "avg_temp_c",
                "mean",
            ),

            annual_min_temp_c=(
                "min_temp_c",
                "min",
            ),

            annual_max_temp_c=(
                "max_temp_c",
                "max",
            ),

            annual_total_precipitation_mm=(
                "daily_precipitation_mm",
                "sum",
            ),

            max_daily_precipitation_mm=(
                "daily_precipitation_mm",
                "max",
            ),

            annual_avg_wind_speed_10m=(
                "avg_wind_speed_10m",
                "mean",
            ),

            annual_max_wind_speed_10m=(
                "max_wind_speed_10m",
                "max",
            ),

            annual_avg_u10=(
                "avg_u10",
                "mean",
            ),

            annual_avg_v10=(
                "avg_v10",
                "mean",
            ),

            annual_avg_surface_pressure_pa=(
                "avg_surface_pressure_pa",
                "mean",
            ),

            day_count=(
                "date",
                "count",
            ),
        )
    )


    numeric_columns = [
        "annual_avg_temp_c",
        "annual_min_temp_c",
        "annual_max_temp_c",
        "annual_total_precipitation_mm",
        "max_daily_precipitation_mm",
        "annual_avg_wind_speed_10m",
        "annual_max_wind_speed_10m",
        "annual_avg_u10",
        "annual_avg_v10",
        "annual_avg_surface_pressure_pa",
    ]


    annual_df[numeric_columns] = (
        annual_df[
            numeric_columns
        ]
        .round(3)
    )


    annual_df = (
        annual_df
        .sort_values(
            by=[
                "year",
                "latitude",
                "longitude",
            ]
        )
        .reset_index(
            drop=True
        )
    )


    return annual_df


# ------------------------------------------------------------
# 7. MONTHLY VALIDÁCIÓ
# ------------------------------------------------------------

def validate_monthly_gold(
    monthly_df: pd.DataFrame,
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


    expected_rows = (
        expected_years
        *
        12
        *
        EXPECTED_GRID_POINTS
    )


    if len(monthly_df) != expected_rows:

        raise ValueError(
            "Hibás Monthly Gold rekordszám: "
            f"{len(monthly_df):,}; "
            f"várt: {expected_rows:,}"
        )


    if (
        monthly_df[
            [
                "year",
                "month",
                "latitude",
                "longitude",
            ]
        ]
        .duplicated()
        .any()
    ):

        raise ValueError(
            "Duplikált Monthly Gold rekord."
        )


    if (
        monthly_df
        .isna()
        .sum()
        .sum()
        > 0
    ):

        raise ValueError(
            "Hiányzó érték található "
            "a Monthly Gold datasetben."
        )


    if (
        monthly_df[
            "monthly_total_precipitation_mm"
        ]
        < 0
    ).any():

        raise ValueError(
            "Negatív havi csapadék "
            "a Monthly Gold datasetben."
        )


    # --------------------------------------------------------
    # HÓNAPOK NAPJAINAK ELLENŐRZÉSE
    # --------------------------------------------------------

    for row in (
        monthly_df[
            [
                "year",
                "month",
                "day_count",
            ]
        ]
        .drop_duplicates()
        .itertuples(
            index=False
        )
    ):

        expected_days = (
            calendar.monthrange(
                int(row.year),
                int(row.month),
            )[1]
        )


        if row.day_count != expected_days:

            raise ValueError(
                f"Hibás day_count: "
                f"{row.year}-{row.month:02d}; "
                f"{row.day_count}; "
                f"várt: {expected_days}"
            )


# ------------------------------------------------------------
# 8. ANNUAL VALIDÁCIÓ
# ------------------------------------------------------------

def validate_annual_gold(
    annual_df: pd.DataFrame,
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


    expected_rows = (
        expected_years
        *
        EXPECTED_GRID_POINTS
    )


    if len(annual_df) != expected_rows:

        raise ValueError(
            "Hibás Annual Gold rekordszám: "
            f"{len(annual_df):,}; "
            f"várt: {expected_rows:,}"
        )


    if (
        annual_df[
            [
                "year",
                "latitude",
                "longitude",
            ]
        ]
        .duplicated()
        .any()
    ):

        raise ValueError(
            "Duplikált Annual Gold rekord."
        )


    if (
        annual_df
        .isna()
        .sum()
        .sum()
        > 0
    ):

        raise ValueError(
            "Hiányzó érték található "
            "az Annual Gold datasetben."
        )


    if (
        annual_df[
            "annual_total_precipitation_mm"
        ]
        < 0
    ).any():

        raise ValueError(
            "Negatív éves csapadék "
            "az Annual Gold datasetben."
        )


    # --------------------------------------------------------
    # 365 / 366 NAP
    # --------------------------------------------------------

    for row in (
        annual_df[
            [
                "year",
                "day_count",
            ]
        ]
        .drop_duplicates()
        .itertuples(
            index=False
        )
    ):

        expected_days = (
            366
            if calendar.isleap(
                int(row.year)
            )
            else 365
        )


        if row.day_count != expected_days:

            raise ValueError(
                f"Hibás annual day_count: "
                f"{row.year}; "
                f"{row.day_count}; "
                f"várt: {expected_days}"
            )


# ------------------------------------------------------------
# 9. MAIN
# ------------------------------------------------------------

def main() -> None:

    args = parse_arguments()

    start_year = args.start_year
    end_year = args.end_year


    if end_year < start_year:

        raise ValueError(
            "Az end-year nem lehet kisebb "
            "a start-year értékénél."
        )


    silver_input = (
        get_silver_input(
            start_year,
            end_year,
        )
    )


    monthly_output = (
        get_monthly_output(
            start_year,
            end_year,
        )
    )


    annual_output = (
        get_annual_output(
            start_year,
            end_year,
        )
    )


    print()

    print(
        "============================================"
    )

    print(
        "GEE ERA5 HISTORIKUS GOLD PIPELINE"
    )

    print(
        "============================================"
    )

    print(
        f"Időszak: "
        f"{start_year}–{end_year}"
    )


    # --------------------------------------------------------
    # SILVER
    # --------------------------------------------------------

    silver_df = load_silver(
        silver_input
    )


    # --------------------------------------------------------
    # MONTHLY
    # --------------------------------------------------------

    monthly_df = create_monthly_gold(
        silver_df
    )


    validate_monthly_gold(
        monthly_df,
        start_year,
        end_year,
    )


    # --------------------------------------------------------
    # ANNUAL
    # --------------------------------------------------------

    annual_df = create_annual_gold(
        silver_df
    )


    validate_annual_gold(
        annual_df,
        start_year,
        end_year,
    )


    # --------------------------------------------------------
    # MENTÉS
    # --------------------------------------------------------

    HISTORICAL_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    monthly_df.to_parquet(
        monthly_output,
        index=False,
        compression="snappy",
    )


    annual_df.to_parquet(
        annual_output,
        index=False,
        compression="snappy",
    )


        # --------------------------------------------------------
    # EREDMÉNY
    # --------------------------------------------------------

    print()

    print(
        "============================================"
    )

    print(
        "HISTORIKUS GOLD DATASETEK ELKÉSZÜLTEK ✅"
    )

    print(
        "============================================"
    )


    print(
        f"Havi Gold rekordok száma: "
        f"{len(monthly_df):,}"
    )

    print(
        f"Éves Gold rekordok száma: "
        f"{len(annual_df):,}"
    )


    print()

    print(
        f"Havi Gold kimenet: "
        f"{monthly_output}"
    )

    print(
        f"Éves Gold kimenet: "
        f"{annual_output}"
    )


    print()

    print(
        "Havi átlaghőmérséklet tartománya "
        "a rácspontok között:"
    )

    print(
        f"  "
        f"{monthly_df['monthly_avg_temp_c'].min():.3f} "
        f"– "
        f"{monthly_df['monthly_avg_temp_c'].max():.3f} °C"
    )


    print()

    print(
        "Éves átlaghőmérséklet tartománya "
        "a rácspontok között:"
    )

    print(
        f"  "
        f"{annual_df['annual_avg_temp_c'].min():.3f} "
        f"– "
        f"{annual_df['annual_avg_temp_c'].max():.3f} °C"
    )


    print()

    print(
        "Éves csapadékösszeg tartománya "
        "a rácspontok között:"
    )

    print(
        f"  "
        f"{annual_df['annual_total_precipitation_mm'].min():.3f} "
        f"– "
        f"{annual_df['annual_total_precipitation_mm'].max():.3f} mm"
    )


    print(
        "============================================"
    )


# ------------------------------------------------------------
# 10. INDÍTÁS
# ------------------------------------------------------------

if __name__ == "__main__":
    main()