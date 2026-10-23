# ------------------------------------------------------------
# ERA5 NAPI GOLD GRID DATASET KÉSZÍTÉSE
# TELJES DOLOMITOK RÉGIÓ – PARAMÉTEREZHETŐ ÉV
# ------------------------------------------------------------
#
# Példa:
#
#   python scripts/create_dolomites_yearly_gold_grid.py --year 1976
#
# Bemenet:
#
#   data/processed/yearly/
#       silver_era5_dolomites_hourly_grid_1976.parquet
#
# Kimenet:
#
#   data/processed/yearly/
#       gold_era5_dolomites_daily_grid_1976.parquet
#
# A Silver dataset:
#
#   365/366 nap
#   × 24 óra
#   × 50 ERA5 rácspont
#
# A Gold Grid:
#
#   365/366 nap
#   × 50 ERA5 rácspont
#
# Minden rekord egy adott nap és ERA5 rácspont
# napi meteorológiai összefoglalóját tartalmazza.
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
# 5 latitude × 10 longitude = 50 ERA5 rácspont.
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

        python scripts/create_dolomites_yearly_gold_grid.py --year 1976
    """

    parser = argparse.ArgumentParser(
        description="ERA5 Dolomitok napi Gold Grid dataset készítése"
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

def get_silver_input(
    year: int,
) -> Path:
    """
    Visszaadja az adott év Silver datasetjének útvonalát.
    """

    return (
        YEARLY_DIR
        / f"silver_era5_dolomites_hourly_grid_{year}.parquet"
    )


def get_gold_output(
    year: int,
) -> Path:
    """
    Visszaadja az adott év Gold Grid kimeneti útvonalát.
    """

    return (
        YEARLY_DIR
        / f"gold_era5_dolomites_daily_grid_{year}.parquet"
    )


# ------------------------------------------------------------
# 4. SILVER DATASET BETÖLTÉSE
# ------------------------------------------------------------

def load_silver(
    silver_input: Path,
) -> pd.DataFrame:
    """
    Beolvassa az éves Silver Parquet datasetet.
    """

    if not silver_input.exists():

        raise FileNotFoundError(
            f"Hiányzó Silver dataset: "
            f"{silver_input}"
        )


    print(
        f"Silver dataset beolvasása: "
        f"{silver_input}"
    )


    df = pd.read_parquet(
        silver_input
    )


    print(
        f"Silver sorok száma: "
        f"{len(df):,}"
    )


    # Biztosítjuk az UTC datetime típust.
    df["valid_time"] = pd.to_datetime(
        df["valid_time"],
        utc=True,
    )


    return df


# ------------------------------------------------------------
# 5. NAPI GOLD GRID KÉSZÍTÉSE
# ------------------------------------------------------------

def create_gold_grid(
    silver_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Az órás Silver datasetből napi,
    rácspontos Gold datasetet készít.

    GroupBy kulcs:

        date
        latitude
        longitude
    """

    # --------------------------------------------------------
    # Dátum oszlop
    # --------------------------------------------------------

    working_df = silver_df.copy()

    working_df["date"] = (
        working_df["valid_time"]
        .dt.date
    )


    # --------------------------------------------------------
    # Napi aggregáció
    # --------------------------------------------------------

    gold_grid_df = (
        working_df
        .groupby(
            [
                "date",
                "latitude",
                "longitude",
            ],
            as_index=False,
        )
        .agg(

            # Napi átlaghőmérséklet
            avg_temp_c=(
                "t2m_c",
                "mean",
            ),

            # Napi minimum hőmérséklet
            min_temp_c=(
                "t2m_c",
                "min",
            ),

            # Napi maximum hőmérséklet
            max_temp_c=(
                "t2m_c",
                "max",
            ),

            # Napi teljes csapadék
            daily_precipitation_mm=(
                "tp_mm",
                "sum",
            ),

            # Napi átlagos szélsebesség
            avg_wind_speed_10m=(
                "wind_speed_10m",
                "mean",
            ),

            # Napi maximum szélsebesség
            max_wind_speed_10m=(
                "wind_speed_10m",
                "max",
            ),

            # Napi átlagos U szélkomponens
            avg_u10=(
                "u10",
                "mean",
            ),

            # Napi átlagos V szélkomponens
            avg_v10=(
                "v10",
                "mean",
            ),

            # Napi átlagos felszíni légnyomás
            avg_surface_pressure_pa=(
                "sp",
                "mean",
            ),
        )
    )


     # --------------------------------------------------------
    # Rendezés
    # --------------------------------------------------------

    gold_grid_df = (
        gold_grid_df
        .sort_values(
            by=[
                "date",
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
        "avg_temp_c",
        "min_temp_c",
        "max_temp_c",
        "daily_precipitation_mm",
        "avg_wind_speed_10m",
        "max_wind_speed_10m",
        "avg_u10",
        "avg_v10",
        "avg_surface_pressure_pa",
    ]


    gold_grid_df[numeric_columns] = (
        gold_grid_df[numeric_columns]
        .round(3)
    )


    return gold_grid_df


# ------------------------------------------------------------
# 6. GOLD GRID VALIDÁLÁSA
# ------------------------------------------------------------

def validate_gold_grid(
    gold_grid_df: pd.DataFrame,
    silver_df: pd.DataFrame,
    year: int,
) -> None:
    """
    Ellenőrzi az éves napi Gold Grid datasetet.

    Vizsgáljuk:

      - napok számát
      - rácspontok számát
      - Gold rekordok számát
      - Silver -> Gold konzisztenciát
      - első és utolsó napot
      - hiányzó értékeket
      - duplikált rekordokat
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
    # Egyedi napok
    # --------------------------------------------------------

    unique_days = (
        gold_grid_df["date"]
        .nunique()
    )


    if unique_days != expected_days:

        raise ValueError(
            f"Hibás napszám: "
            f"{unique_days} "
            f"(várt: {expected_days})"
        )


    # --------------------------------------------------------
    # Rácspontok száma
    # --------------------------------------------------------

    grid_points = (
        gold_grid_df[
            [
                "latitude",
                "longitude",
            ]
        ]
        .drop_duplicates()
        .shape[0]
    )


    if grid_points != EXPECTED_GRID_POINTS:

        raise ValueError(
            f"Hibás rácspontszám: "
            f"{grid_points} "
            f"(várt: {EXPECTED_GRID_POINTS})"
        )


    # --------------------------------------------------------
    # Várt Gold rekordszám
    # --------------------------------------------------------

    expected_gold_rows = (
        expected_days
        * EXPECTED_GRID_POINTS
    )


    if len(gold_grid_df) != expected_gold_rows:

        raise ValueError(
            f"Hibás Gold Grid rekordszám: "
            f"{len(gold_grid_df):,} "
            f"(várt: {expected_gold_rows:,})"
        )


    # --------------------------------------------------------
    # Silver rekordszám konzisztencia
    # --------------------------------------------------------

    expected_silver_rows = (
        expected_days
        * 24
        * EXPECTED_GRID_POINTS
    )


    if len(silver_df) != expected_silver_rows:

        raise ValueError(
            f"Hibás bemeneti Silver rekordszám: "
            f"{len(silver_df):,} "
            f"(várt: {expected_silver_rows:,})"
        )


    # --------------------------------------------------------
    # Első nap
    # --------------------------------------------------------

    expected_start = pd.Timestamp(
        f"{year}-01-01"
    ).date()


    actual_start = (
        gold_grid_df["date"]
        .min()
    )


    if actual_start != expected_start:

        raise ValueError(
            f"Hibás első nap: "
            f"{actual_start} "
            f"(várt: {expected_start})"
        )


    # --------------------------------------------------------
    # Utolsó nap
    # --------------------------------------------------------

    expected_end = pd.Timestamp(
        f"{year}-12-31"
    ).date()


    actual_end = (
        gold_grid_df["date"]
        .max()
    )


    if actual_end != expected_end:

        raise ValueError(
            f"Hibás utolsó nap: "
            f"{actual_end} "
            f"(várt: {expected_end})"
        )


    # --------------------------------------------------------
    # Hiányzó értékek
    # --------------------------------------------------------

    missing_values = (
        gold_grid_df
        .isna()
        .sum()
        .sum()
    )


    if missing_values > 0:

        raise ValueError(
            f"A Gold Grid dataset "
            f"{missing_values} "
            f"hiányzó értéket tartalmaz."
        )


    # --------------------------------------------------------
    # Duplikáció
    # --------------------------------------------------------

    duplicate_rows = (
        gold_grid_df
        .duplicated(
            subset=[
                "date",
                "latitude",
                "longitude",
            ]
        )
        .sum()
    )


    if duplicate_rows > 0:

        raise ValueError(
            f"Duplikált Gold Grid rekordok száma: "
            f"{duplicate_rows}"
        )


    # --------------------------------------------------------
    # Negatív csapadék sanity check
    # --------------------------------------------------------

    negative_precipitation = (
        gold_grid_df[
            "daily_precipitation_mm"
        ]
        < 0
    ).sum()


    if negative_precipitation > 0:

        raise ValueError(
            f"{negative_precipitation} Gold rekordnál "
            f"negatív napi csapadék található."
        )


# ------------------------------------------------------------
# 7. MAIN
# ------------------------------------------------------------

def main() -> None:
    """
    A kiválasztott év teljes Dolomitok
    napi Gold Grid pipeline-jának futtatása.
    """

    # --------------------------------------------------------
    # Argumentumok
    # --------------------------------------------------------

    args = parse_arguments()

    year = args.year


    # --------------------------------------------------------
    # Útvonalak
    # --------------------------------------------------------

    silver_input = get_silver_input(
        year
    )

    gold_output = get_gold_output(
        year
    )


    # --------------------------------------------------------
    # Fejléc
    # --------------------------------------------------------

    print()
    print("============================================")
    print(
        f"ERA5 DOLOMITOK NAPI GOLD GRID – {year}"
    )
    print("============================================")
    print()


    # --------------------------------------------------------
    # Silver betöltése
    # --------------------------------------------------------

    silver_df = load_silver(
        silver_input
    )


    # --------------------------------------------------------
    # Gold Grid készítése
    # --------------------------------------------------------

    gold_grid_df = create_gold_grid(
        silver_df
    )


    # --------------------------------------------------------
    # Validáció
    # --------------------------------------------------------

    validate_gold_grid(
        gold_grid_df,
        silver_df,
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
    # Parquet mentése
    # --------------------------------------------------------

    gold_grid_df.to_parquet(
        gold_output,
        index=False,
    )


    # --------------------------------------------------------
    # Összefoglaló
    # --------------------------------------------------------

    unique_days = (
        gold_grid_df["date"]
        .nunique()
    )


    grid_points = (
        gold_grid_df[
            [
                "latitude",
                "longitude",
            ]
        ]
        .drop_duplicates()
        .shape[0]
    )


    print()
    print("============================================")
    print("DOLOMITOK NAPI GOLD GRID ELKÉSZÜLT")
    print("============================================")


    print(
        f"Év: "
        f"{year}"
    )


    print(
        f"Napok száma: "
        f"{unique_days:,}"
    )


    print(
        f"Rácspontok száma: "
        f"{grid_points:,}"
    )


    print(
        f"Gold Grid sorok száma: "
        f"{len(gold_grid_df):,}"
    )


    print(
        f"Első nap: "
        f"{gold_grid_df['date'].min()}"
    )


    print(
        f"Utolsó nap: "
        f"{gold_grid_df['date'].max()}"
    )


    print(
        f"Maximum napi rácsponti csapadék: "
        f"{gold_grid_df['daily_precipitation_mm'].max():.3f} mm"
    )


    print(
        f"Kimenet: "
        f"{gold_output}"
    )


    print("============================================")
    print()


# ------------------------------------------------------------
# 8. SCRIPT BELÉPÉSI PONT
# ------------------------------------------------------------

if __name__ == "__main__":
    main()