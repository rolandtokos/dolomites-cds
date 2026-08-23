# ------------------------------------------------------------
# ERA5 ÉVES NAPI RÁCSPONTOS GOLD DATASET
# TELJES DOLOMITOK RÉGIÓ – 2025
# ------------------------------------------------------------
#
# Ez a script a teljes Dolomitok régió
# órás Silver datasetjéből napi,
# rácspontonként aggregált Gold datasetet készít.
#
#
# Bemenet:
#
#   data/processed/yearly/
#       silver_era5_dolomites_hourly_grid_2025.parquet
#
#
# Kimenet:
#
#   data/processed/yearly/
#       gold_era5_dolomites_daily_grid_2025.parquet
#
#
# Bemeneti struktúra:
#
#   365 nap
#   × 24 óra
#   × 50 ERA5 rácspont
#
#   = 438 000 Silver rekord
#
#
# Kimeneti struktúra:
#
#   365 nap
#   × 50 ERA5 rácspont
#
#   = 18 250 Gold Grid rekord
#
#
# Egy Gold Grid rekord:
#
#   date
#   latitude
#   longitude
#   + napi meteorológiai aggregátumok
#
#
# FONTOS CSAPADÉKLOGIKA:
#
# Az órás tp_mm értékeket minden egyes
# rácsponton NAPI ÖSSZEGGÉ alakítjuk:
#
#   24 órás tp_mm
#       ↓ SUM
#   daily_precipitation_mm
#
#
# A hőmérsékletnél:
#
#   mean
#   min
#   max
#
# A szélnél:
#
#   mean
#   max
#
# A felszíni légnyomásnál:
#
#   mean
#
# ------------------------------------------------------------


# ------------------------------------------------------------
# IMPORTOK
# ------------------------------------------------------------

# Pathlib:
# Fájl- és mappaútvonalak kezelésére.
from pathlib import Path

# Calendar:
# Szökőévek automatikus kezelésére.
import calendar

# Pandas:
# Parquet beolvasásra,
# aggregációra és mentésre.
import pandas as pd


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------

# Feldolgozandó év.
YEAR = 2025


# Éves feldolgozott adatok mappája.
YEARLY_DIR = Path(
    "data/processed/yearly"
)


# Teljes Dolomitok Silver bemenet.
SILVER_INPUT = (
    YEARLY_DIR
    / f"silver_era5_dolomites_hourly_grid_{YEAR}.parquet"
)


# Teljes Dolomitok napi Gold Grid kimenet.
GOLD_GRID_OUTPUT = (
    YEARLY_DIR
    / f"gold_era5_dolomites_daily_grid_{YEAR}.parquet"
)


# ------------------------------------------------------------
# 2. SILVER DATASET BEOLVASÁSA
# ------------------------------------------------------------

def load_silver() -> pd.DataFrame:
    """
    Beolvassa a teljes Dolomitok
    éves órás Silver datasetjét.
    """

    # Ellenőrizzük,
    # hogy a bemeneti fájl létezik-e.
    if not SILVER_INPUT.exists():

        raise FileNotFoundError(
            f"Hiányzó Silver dataset: "
            f"{SILVER_INPUT}"
        )


    print(
        f"Silver dataset beolvasása: "
        f"{SILVER_INPUT}"
    )


    # Parquet beolvasása.
    df = pd.read_parquet(
        SILVER_INPUT
    )


    print(
        f"Silver sorok száma: "
        f"{len(df):,}"
    )


    # --------------------------------------------------------
    # valid_time típus biztosítása
    # --------------------------------------------------------

    # Normál esetben már UTC datetime,
    # de biztonsági ellenőrzést végzünk.
    if not pd.api.types.is_datetime64_any_dtype(
        df["valid_time"]
    ):

        df["valid_time"] = pd.to_datetime(
            df["valid_time"],
            utc=True,
        )


    return df


# ------------------------------------------------------------
# 3. NAPI RÁCSPONTOS GOLD LÉTREHOZÁSA
# ------------------------------------------------------------

def create_gold_grid(
    silver_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Az órás Silver datasetből napi,
    rácspontonként aggregált Gold datasetet készít.

    GroupBy kulcs:

        date
        latitude
        longitude

    Így minden nap minden ERA5 rácspontjához
    pontosan egy Gold rekord készül.
    """


    # Az eredeti DataFrame-et nem módosítjuk.
    df = silver_df.copy()


    # --------------------------------------------------------
    # Dátumoszlop létrehozása
    # --------------------------------------------------------

    df["date"] = (
        df["valid_time"]
        .dt.date
    )


    # --------------------------------------------------------
    # NAPI AGGREGÁCIÓ
    # --------------------------------------------------------

    gold_grid_df = (
        df
        .groupby(
            [
                "date",
                "latitude",
                "longitude",
            ],
            as_index=False,
        )
        .agg(

            # ------------------------------------------------
            # HŐMÉRSÉKLET
            # ------------------------------------------------

            # Napi átlaghőmérséklet.
            avg_temp_c=(
                "t2m_c",
                "mean",
            ),

            # Napi minimum.
            min_temp_c=(
                "t2m_c",
                "min",
            ),

            # Napi maximum.
            max_temp_c=(
                "t2m_c",
                "max",
            ),


            # ------------------------------------------------
            # CSAPADÉK
            # ------------------------------------------------

            # A 24 órás csapadékérték összege.
            #
            # Ez az adott rácspont
            # teljes napi csapadékösszege.
            daily_precipitation_mm=(
                "tp_mm",
                "sum",
            ),


            # ------------------------------------------------
            # SZÉLSEBESSÉG
            # ------------------------------------------------

            # Napi átlagos szélsebesség.
            avg_wind_speed_10m=(
                "wind_speed_10m",
                "mean",
            ),

            # Napi maximum szélsebesség.
            max_wind_speed_10m=(
                "wind_speed_10m",
                "max",
            ),


            # ------------------------------------------------
            # SZÉLKOMPONENSEK
            # ------------------------------------------------

            # Napi átlagos U komponens.
            avg_u10=(
                "u10",
                "mean",
            ),

            # Napi átlagos V komponens.
            avg_v10=(
                "v10",
                "mean",
            ),


            # ------------------------------------------------
            # FELSZÍNI LÉGNYOMÁS
            # ------------------------------------------------

            # Napi átlagos felszíni légnyomás.
            avg_surface_pressure_pa=(
                "sp",
                "mean",
            ),


            # ------------------------------------------------
            # VALIDÁCIÓ
            # ------------------------------------------------

            # Minden nap/rácspont kombinációhoz
            # pontosan 24 Silver rekordot várunk.
            hour_count=(
                "valid_time",
                "count",
            ),
        )
    )


    # --------------------------------------------------------
    # RENDEZÉS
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
    # KEREKÍTÉS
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
# 4. GOLD GRID VALIDÁLÁSA
# ------------------------------------------------------------

def validate_gold_grid(
    gold_grid_df: pd.DataFrame,
    silver_df: pd.DataFrame,
) -> None:
    """
    Ellenőrzi a teljes Dolomitok
    napi rácspontos Gold datasetjét.

    Vizsgáljuk:
      - napok számát,
      - rácspontok számát,
      - teljes rekordszámot,
      - napi 24 órás teljességet,
      - hiányzó értékeket,
      - duplikált date/lat/lon rekordokat.
    """


    # --------------------------------------------------------
    # Napok száma
    # --------------------------------------------------------

    expected_days = (
        366
        if calendar.isleap(YEAR)
        else 365
    )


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

    # Dinamikusan számoljuk a Silverből.
    grid_points = (
        silver_df[
            [
                "latitude",
                "longitude",
            ]
        ]
        .drop_duplicates()
        .shape[0]
    )


    # A jelenlegi Dolomitok bounding boxnál
    # pontosan 50 rácspontot várunk.
    expected_grid_points = 50


    if grid_points != expected_grid_points:

        raise ValueError(
            f"Hibás Silver rácspontszám: "
            f"{grid_points} "
            f"(várt: {expected_grid_points})"
        )


    # --------------------------------------------------------
    # Várt teljes Gold rekordszám
    # --------------------------------------------------------

    expected_rows = (
        expected_days
        * expected_grid_points
    )


    if len(gold_grid_df) != expected_rows:

        raise ValueError(
            f"Hibás Gold Grid rekordszám: "
            f"{len(gold_grid_df):,} "
            f"(várt: {expected_rows:,})"
        )


    # --------------------------------------------------------
    # 24 órás teljesség
    # --------------------------------------------------------

    invalid_hour_counts = gold_grid_df[
        gold_grid_df["hour_count"] != 24
    ]


    if not invalid_hour_counts.empty:

        print()
        print(
            "Nem teljes rácspont-napok:"
        )

        print(
            invalid_hour_counts[
                [
                    "date",
                    "latitude",
                    "longitude",
                    "hour_count",
                ]
            ]
        )

        raise ValueError(
            "Nem minden napi rácspontos "
            "Gold rekord készült 24 órás adatból."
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


# ------------------------------------------------------------
# 5. MAIN
# ------------------------------------------------------------

def main() -> None:
    """
    A teljes Dolomitok 2025-ös
    napi Gold Grid pipeline futtatása.
    """


    print()
    print("============================================")
    print(
        f"ERA5 DOLOMITOK NAPI GOLD GRID – {YEAR}"
    )
    print("============================================")
    print()


    # --------------------------------------------------------
    # Silver betöltése
    # --------------------------------------------------------

    silver_df = load_silver()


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
    )


    # --------------------------------------------------------
    # Kimeneti mappa biztosítása
    # --------------------------------------------------------

    YEARLY_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # Parquet mentése
    # --------------------------------------------------------

    gold_grid_df.to_parquet(
        GOLD_GRID_OUTPUT,
        index=False,
    )


    # --------------------------------------------------------
    # ÖSSZEFOGLALÓ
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
        f"{YEAR}"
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
        f"{GOLD_GRID_OUTPUT}"
    )


    print("============================================")
    print()


# ------------------------------------------------------------
# 6. SCRIPT BELÉPÉSI PONT
# ------------------------------------------------------------

if __name__ == "__main__":
    main()