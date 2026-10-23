# ------------------------------------------------------------
# ERA5 ÉVES TÉRBELI ÖSSZEFOGLALÓ
# TELJES DOLOMITOK RÉGIÓ – PARAMÉTEREZHETŐ ÉV
# ------------------------------------------------------------
#
# Példa:
#
#   python scripts/create_dolomites_yearly_spatial_summary.py --year 1976
#
# Bemenet:
#
#   data/processed/yearly/
#       gold_era5_dolomites_daily_grid_1976.parquet
#
# Kimenetek:
#
#   data/processed/yearly/
#       gold_era5_dolomites_spatial_summary_1976.parquet
#
#   data/processed/yearly/
#       gold_era5_dolomites_spatial_summary_1976.csv
#
# Az éves spatial summary:
#
#   1 év
#   × 50 ERA5 rácspont
#
#   = 50 rekord
#
# Minden rekord egy ERA5 rácspont teljes éves
# meteorológiai összefoglalóját tartalmazza.
# ------------------------------------------------------------

from pathlib import Path
import argparse
import calendar

import pandas as pd


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------

YEARLY_DIR = Path(
    "data/processed/yearly"
)


# A jelenlegi Dolomitok bounding box:
# 5 latitude × 10 longitude = 50 rácspont.
EXPECTED_GRID_POINTS = 50


# ------------------------------------------------------------
# 2. PARANCSSORI ARGUMENTUMOK
# ------------------------------------------------------------

def parse_arguments() -> argparse.Namespace:
    """
    Feldolgozza a parancssori argumentumokat.

    Kötelező argumentum:

        --year

    Példa:

        python scripts/create_dolomites_yearly_spatial_summary.py --year 1976
    """

    parser = argparse.ArgumentParser(
        description="ERA5 Dolomitok éves térbeli összefoglaló készítése"
    )

    parser.add_argument(
        "--year",
        type=int,
        required=True,
        help="A feldolgozandó év, például: 1976",
    )

    return parser.parse_args()


# ------------------------------------------------------------
# 3. ÚTVONALAK
# ------------------------------------------------------------

def get_gold_grid_input(
    year: int,
) -> Path:
    """
    Visszaadja az adott év napi Gold Grid
    datasetjének útvonalát.
    """

    return (
        YEARLY_DIR
        / f"gold_era5_dolomites_daily_grid_{year}.parquet"
    )


def get_spatial_summary_parquet(
    year: int,
) -> Path:
    """
    Visszaadja az adott év spatial summary
    Parquet kimeneti útvonalát.
    """

    return (
        YEARLY_DIR
        / f"gold_era5_dolomites_spatial_summary_{year}.parquet"
    )


def get_spatial_summary_csv(
    year: int,
) -> Path:
    """
    Visszaadja az adott év spatial summary
    CSV kimeneti útvonalát.
    """

    return (
        YEARLY_DIR
        / f"gold_era5_dolomites_spatial_summary_{year}.csv"
    )


# ------------------------------------------------------------
# 4. GOLD GRID BETÖLTÉSE
# ------------------------------------------------------------

def load_gold_grid(
    gold_grid_input: Path,
) -> pd.DataFrame:
    """
    Beolvassa a teljes Dolomitok
    napi rácspontos Gold datasetjét.
    """

    if not gold_grid_input.exists():

        raise FileNotFoundError(
            f"Hiányzó Gold Grid dataset: "
            f"{gold_grid_input}"
        )


    print(
        f"Gold Grid dataset beolvasása: "
        f"{gold_grid_input}"
    )


    df = pd.read_parquet(
        gold_grid_input
    )


    print(
        f"Gold Grid sorok száma: "
        f"{len(df):,}"
    )


    return df


# ------------------------------------------------------------
# 5. ÉVES TÉRBELI ÖSSZEFOGLALÓ KÉSZÍTÉSE
# ------------------------------------------------------------

def create_spatial_summary(
    gold_grid_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    A napi rácspontos Gold datasetből
    rácspontonként egyetlen éves
    meteorológiai összefoglaló rekordot készít.
    """

    spatial_summary_df = (
        gold_grid_df
        .groupby(
            [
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


    # --------------------------------------------------------
    # Rendezés
    # --------------------------------------------------------

    spatial_summary_df = (
        spatial_summary_df
        .sort_values(
            by=[
                "latitude",
                "longitude",
            ]
        )
        .reset_index(
            drop=True
        )
    )


    # --------------------------------------------------------
    # Kerekítés
    # --------------------------------------------------------

    numeric_columns = [
        "annual_avg_temp_c",
        "annual_min_temp_c",
        "annual_max_temp_c",
        "annual_total_precipitation_mm",
        "max_daily_precipitation_mm",
        "annual_avg_wind_speed_10m",
        "annual_max_wind_speed_10m",
        "annual_avg_surface_pressure_pa",
    ]


    spatial_summary_df[numeric_columns] = (
        spatial_summary_df[
            numeric_columns
        ]
        .round(3)
    )


    return spatial_summary_df


# ------------------------------------------------------------
# 6. SPATIAL SUMMARY VALIDÁLÁSA
# ------------------------------------------------------------

def validate_spatial_summary(
    spatial_summary_df: pd.DataFrame,
    year: int,
) -> None:
    """
    Ellenőrzi az éves térbeli összefoglaló datasetet.

    Vizsgáljuk:

      - rácspontok számát
      - teljes rekordszámot
      - napok számát minden rácspontnál
      - hiányzó értékeket
      - duplikált koordinátákat
      - negatív csapadékot
    """

    # --------------------------------------------------------
    # Várt napok száma
    # --------------------------------------------------------

    expected_days = (
        366
        if calendar.isleap(year)
        else 365
    )


    # --------------------------------------------------------
    # Teljes rekordszám
    # --------------------------------------------------------

    if len(spatial_summary_df) != EXPECTED_GRID_POINTS:

        raise ValueError(
            f"Hibás spatial summary rekordszám: "
            f"{len(spatial_summary_df):,} "
            f"(várt: {EXPECTED_GRID_POINTS:,})"
        )


    # --------------------------------------------------------
    # Egyedi rácspontok
    # --------------------------------------------------------

    unique_grid_points = (
        spatial_summary_df[
            [
                "latitude",
                "longitude",
            ]
        ]
        .drop_duplicates()
        .shape[0]
    )


    if unique_grid_points != EXPECTED_GRID_POINTS:

        raise ValueError(
            f"Hibás egyedi rácspontszám: "
            f"{unique_grid_points} "
            f"(várt: {EXPECTED_GRID_POINTS})"
        )


    # --------------------------------------------------------
    # Napok száma rácspontonként
    # --------------------------------------------------------

    invalid_day_counts = (
        spatial_summary_df[
            spatial_summary_df["day_count"]
            != expected_days
        ]
    )


    if not invalid_day_counts.empty:

        print()
        print(
            "Nem teljes éves rácspontok:"
        )

        print(
            invalid_day_counts[
                [
                    "latitude",
                    "longitude",
                    "day_count",
                ]
            ]
        )

        raise ValueError(
            "Nem minden rácspont tartalmazza "
            f"mind a {expected_days} napot."
        )


    # --------------------------------------------------------
    # Hiányzó értékek
    # --------------------------------------------------------

    missing_values = (
        spatial_summary_df
        .isna()
        .sum()
        .sum()
    )


    if missing_values > 0:

        raise ValueError(
            f"A spatial summary dataset "
            f"{missing_values} "
            f"hiányzó értéket tartalmaz."
        )


    # --------------------------------------------------------
    # Duplikált rácspontok
    # --------------------------------------------------------

    duplicate_grid_points = (
        spatial_summary_df
        .duplicated(
            subset=[
                "latitude",
                "longitude",
            ]
        )
        .sum()
    )


    if duplicate_grid_points > 0:

        raise ValueError(
            f"Duplikált térbeli rácspontok száma: "
            f"{duplicate_grid_points}"
        )


    # --------------------------------------------------------
    # Negatív éves csapadék
    # --------------------------------------------------------

    negative_precipitation = (
        spatial_summary_df[
            "annual_total_precipitation_mm"
        ]
        < 0
    ).sum()


    if negative_precipitation > 0:

        raise ValueError(
            f"{negative_precipitation} rácspontnál "
            f"negatív éves csapadék található."
        )


# ------------------------------------------------------------
# 7. MAIN
# ------------------------------------------------------------

def main() -> None:
    """
    A kiválasztott év teljes Dolomitok
    éves térbeli összefoglaló pipeline-jának futtatása.
    """

    # --------------------------------------------------------
    # Argumentumok
    # --------------------------------------------------------

    args = parse_arguments()

    year = args.year


    # --------------------------------------------------------
    # Útvonalak
    # --------------------------------------------------------

    gold_grid_input = get_gold_grid_input(
        year
    )

    spatial_summary_parquet = (
        get_spatial_summary_parquet(
            year
        )
    )

    spatial_summary_csv = (
        get_spatial_summary_csv(
            year
        )
    )


    # --------------------------------------------------------
    # Fejléc
    # --------------------------------------------------------

    print()
    print("============================================")
    print(
        f"ERA5 DOLOMITOK ÉVES SPATIAL SUMMARY – {year}"
    )
    print("============================================")
    print()


    # --------------------------------------------------------
    # Gold Grid betöltése
    # --------------------------------------------------------

    gold_grid_df = load_gold_grid(
        gold_grid_input
    )


    # --------------------------------------------------------
    # Spatial Summary elkészítése
    # --------------------------------------------------------

    spatial_summary_df = create_spatial_summary(
        gold_grid_df
    )


    # --------------------------------------------------------
    # Validáció
    # --------------------------------------------------------

    validate_spatial_summary(
        spatial_summary_df,
        year,
    )


    # --------------------------------------------------------
    # Kimeneti mappa
    # --------------------------------------------------------

    YEARLY_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # Parquet mentés
    # --------------------------------------------------------

    spatial_summary_df.to_parquet(
        spatial_summary_parquet,
        index=False,
    )


    # --------------------------------------------------------
    # CSV mentés
    # --------------------------------------------------------

    spatial_summary_df.to_csv(
        spatial_summary_csv,
        index=False,
    )


    # --------------------------------------------------------
    # Összefoglaló statisztikák
    # --------------------------------------------------------

    grid_points = (
        spatial_summary_df[
            [
                "latitude",
                "longitude",
            ]
        ]
        .drop_duplicates()
        .shape[0]
    )


    # --------------------------------------------------------
    # Eredmények
    # --------------------------------------------------------

    print()
    print("============================================")
    print("DOLOMITOK ÉVES SPATIAL SUMMARY ELKÉSZÜLT")
    print("============================================")


    print(
        f"Év: "
        f"{year}"
    )


    print(
        f"Rácspontok száma: "
        f"{grid_points:,}"
    )


    print(
        f"Spatial summary sorok száma: "
        f"{len(spatial_summary_df):,}"
    )


    print(
        f"Napok száma rácspontonként: "
        f"{spatial_summary_df['day_count'].min()}"
    )


    print()


    # --------------------------------------------------------
    # Hőmérséklet
    # --------------------------------------------------------

    print(
        f"Éves átlaghőmérséklet minimum "
        f"a rácspontok között: "
        f"{spatial_summary_df['annual_avg_temp_c'].min():.3f} °C"
    )


    print(
        f"Éves átlaghőmérséklet maximum "
        f"a rácspontok között: "
        f"{spatial_summary_df['annual_avg_temp_c'].max():.3f} °C"
    )


    # --------------------------------------------------------
    # Csapadék
    # --------------------------------------------------------

    print(
        f"Éves csapadék minimum "
        f"a rácspontok között: "
        f"{spatial_summary_df['annual_total_precipitation_mm'].min():.3f} mm"
    )


    print(
        f"Éves csapadék maximum "
        f"a rácspontok között: "
        f"{spatial_summary_df['annual_total_precipitation_mm'].max():.3f} mm"
    )


    print(
        f"Legnagyobb napi csapadék "
        f"a teljes munkaterületen: "
        f"{spatial_summary_df['max_daily_precipitation_mm'].max():.3f} mm"
    )


    print()


    # --------------------------------------------------------
    # Kimenetek
    # --------------------------------------------------------

    print(
        f"Parquet kimenet: "
        f"{spatial_summary_parquet}"
    )


    print(
        f"CSV kimenet: "
        f"{spatial_summary_csv}"
    )


    print("============================================")
    print()


# ------------------------------------------------------------
# 8. SCRIPT BELÉPÉSI PONT
# ------------------------------------------------------------

if __name__ == "__main__":
    main()