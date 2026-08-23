# ------------------------------------------------------------
# ERA5 ÉVES TÉRBELI ÖSSZESÍTÉS
# PASSO GIAU / DOLOMITOK – 2025
# ------------------------------------------------------------
#
# Ez a script a napi rácspontos Gold datasetből
# éves térbeli összesítést készít.
#
# Bemenet:
#
#   data/processed/yearly/
#       gold_era5_daily_grid_2025.parquet
#
# Kimenet:
#
#   data/processed/yearly/
#       gold_era5_spatial_summary_2025.parquet
#
#   data/processed/yearly/
#       gold_era5_spatial_summary_2025.csv
#
#
# A bemeneti dataset:
#
#   365 nap × 25 ERA5 rácspont
#   = 9 125 rekord
#
#
# A kimeneti dataset:
#
#   25 ERA5 rácspont
#   = 25 rekord
#
#
# Egy rekord jelentése:
#
#   latitude
#   + longitude
#   + az adott rácspont teljes 2025-ös
#     meteorológiai összesítése
#
#
# Ez lesz az első olyan adatréteg,
# amelyet közvetlenül térképre tudunk tenni.
#
# ------------------------------------------------------------


# Pathlib:
# Fájl- és mappaútvonalak kezelésére használjuk.
from pathlib import Path

# Pandas:
# A Gold Grid Parquet beolvasására,
# aggregációra és mentésre használjuk.
import pandas as pd


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------

# Feldolgozandó év.
YEAR = 2025


# Feldolgozott éves adatok mappája.
YEARLY_DIR = Path(
    "data/processed/yearly"
)


# Bemeneti napi rácspontos Gold dataset.
GOLD_GRID_INPUT = (
    YEARLY_DIR
    / f"gold_era5_daily_grid_{YEAR}.parquet"
)


# Parquet kimenet.
SPATIAL_PARQUET_OUTPUT = (
    YEARLY_DIR
    / f"gold_era5_spatial_summary_{YEAR}.parquet"
)


# CSV kimenet.
#
# A CSV később különösen kényelmes lesz
# térképezéshez és gyors ellenőrzéshez.
SPATIAL_CSV_OUTPUT = (
    YEARLY_DIR
    / f"gold_era5_spatial_summary_{YEAR}.csv"
)


# ------------------------------------------------------------
# 2. GOLD GRID DATASET BEOLVASÁSA
# ------------------------------------------------------------

def load_gold_grid() -> pd.DataFrame:
    """
    Beolvassa a teljes éves napi rácspontos
    Gold datasetet.
    """

    # Ellenőrizzük, hogy létezik-e a bemeneti fájl.
    if not GOLD_GRID_INPUT.exists():

        raise FileNotFoundError(
            f"Hiányzó Gold Grid dataset: "
            f"{GOLD_GRID_INPUT}"
        )


    print(
        f"Gold Grid dataset beolvasása: "
        f"{GOLD_GRID_INPUT}"
    )


    # Parquet beolvasása.
    df = pd.read_parquet(
        GOLD_GRID_INPUT
    )


    print(
        f"Gold Grid sorok száma: "
        f"{len(df):,}"
    )


    return df


# ------------------------------------------------------------
# 3. ÉVES TÉRBELI ÖSSZESÍTÉS
# ------------------------------------------------------------

def create_spatial_summary(
    gold_grid_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    A napi rácspontos Gold datasetből
    éves összesítést készít minden ERA5 rácspontra.

    GroupBy kulcs:

        latitude
        longitude

    Így minden rácspontból pontosan
    egy éves rekord készül.
    """


    spatial_df = (
        gold_grid_df
        .groupby(
            [
                "latitude",
                "longitude",
            ],
            as_index=False,
        )
        .agg(

            # ------------------------------------------------
            # HŐMÉRSÉKLET
            # ------------------------------------------------

            # Az adott rácspont
            # éves átlaghőmérséklete.
            annual_avg_temp_c=(
                "avg_temp_c",
                "mean",
            ),

            # Az év legalacsonyabb hőmérséklete
            # az adott rácsponton.
            annual_min_temp_c=(
                "min_temp_c",
                "min",
            ),

            # Az év legmagasabb hőmérséklete
            # az adott rácsponton.
            annual_max_temp_c=(
                "max_temp_c",
                "max",
            ),


            # ------------------------------------------------
            # CSAPADÉK
            # ------------------------------------------------

            # Az összes napi csapadékösszeg összege.
            #
            # Ez adja az adott rácspont
            # teljes éves csapadékmennyiségét.
            annual_total_precipitation_mm=(
                "daily_precipitation_mm",
                "sum",
            ),

            # A legcsapadékosabb nap
            # csapadékösszege az adott rácsponton.
            max_daily_precipitation_mm=(
                "daily_precipitation_mm",
                "max",
            ),


            # ------------------------------------------------
            # SZÉL
            # ------------------------------------------------

            # Éves átlagos 10 méteres szélsebesség.
            annual_avg_wind_speed_10m=(
                "avg_wind_speed_10m",
                "mean",
            ),

            # Az év során mért legnagyobb
            # napi maximum szélsebesség.
            annual_max_wind_speed_10m=(
                "max_wind_speed_10m",
                "max",
            ),


            # ------------------------------------------------
            # LÉGNYOMÁS
            # ------------------------------------------------

            # Éves átlagos felszíni légnyomás.
            annual_avg_surface_pressure_pa=(
                "avg_surface_pressure_pa",
                "mean",
            ),


            # ------------------------------------------------
            # VALIDÁCIÓ
            # ------------------------------------------------

            # Megszámoljuk,
            # hány napi rekord tartozik
            # az adott rácsponthoz.
            day_count=(
                "date",
                "count",
            ),
        )
    )


    # --------------------------------------------------------
    # RENDEZÉS
    # --------------------------------------------------------

    # Koordináták szerint rendezzük a datasetet.
    spatial_df = (
        spatial_df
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
    # KEREKÍTÉS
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


    spatial_df[numeric_columns] = (
        spatial_df[numeric_columns]
        .round(3)
    )


    return spatial_df


# ------------------------------------------------------------
# 4. VALIDÁCIÓ
# ------------------------------------------------------------

def validate_spatial_summary(
    spatial_df: pd.DataFrame,
) -> None:
    """
    Ellenőrzi az éves térbeli összesítést.
    """


    # A jelenlegi tesztterületen
    # 25 ERA5 rácspontot várunk.
    expected_grid_points = 25


    # --------------------------------------------------------
    # Rácspontok száma
    # --------------------------------------------------------

    if len(spatial_df) != expected_grid_points:

        raise ValueError(
            f"Hibás rácspontszám: "
            f"{len(spatial_df)} "
            f"(várt: {expected_grid_points})"
        )


    # --------------------------------------------------------
    # Napok száma
    # --------------------------------------------------------

    # 2025-ben minden egyes rácspontnak
    # pontosan 365 napi rekordból kell készülnie.
    invalid_day_counts = spatial_df[
        spatial_df["day_count"] != 365
    ]


    if not invalid_day_counts.empty:

        raise ValueError(
            "Nem minden rácspont "
            "365 napi rekordból készült."
        )


    # --------------------------------------------------------
    # Hiányzó értékek
    # --------------------------------------------------------

    missing_values = (
        spatial_df
        .isna()
        .sum()
        .sum()
    )


    if missing_values > 0:

        raise ValueError(
            f"A térbeli összesítés "
            f"{missing_values} hiányzó értéket tartalmaz."
        )


    # --------------------------------------------------------
    # Koordináta-duplikációk
    # --------------------------------------------------------

    duplicate_points = (
        spatial_df
        .duplicated(
            subset=[
                "latitude",
                "longitude",
            ]
        )
        .sum()
    )


    if duplicate_points > 0:

        raise ValueError(
            f"Duplikált rácspontok száma: "
            f"{duplicate_points}"
        )


# ------------------------------------------------------------
# 5. MAIN
# ------------------------------------------------------------

def main() -> None:
    """
    Elkészíti és elmenti a teljes éves
    térbeli ERA5 összesítést.
    """


    print()
    print("============================================")
    print(
        f"ERA5 ÉVES TÉRBELI ÖSSZESÍTÉS – {YEAR}"
    )
    print("============================================")
    print()


    # Gold Grid dataset beolvasása.
    gold_grid_df = load_gold_grid()


    # Éves térbeli összesítés elkészítése.
    spatial_df = create_spatial_summary(
        gold_grid_df
    )


    # Validálás.
    validate_spatial_summary(
        spatial_df
    )


    # --------------------------------------------------------
    # KIMENETEK MENTÉSE
    # --------------------------------------------------------

    YEARLY_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # Parquet mentése.
    spatial_df.to_parquet(
        SPATIAL_PARQUET_OUTPUT,
        index=False,
    )


    # CSV mentése.
    spatial_df.to_csv(
        SPATIAL_CSV_OUTPUT,
        index=False,
    )


    # --------------------------------------------------------
    # ÖSSZEFOGLALÓ
    # --------------------------------------------------------

    print()
    print("============================================")
    print("ÉVES TÉRBELI ÖSSZESÍTÉS ELKÉSZÜLT")
    print("============================================")


    print(
        f"Rácspontok száma: "
        f"{len(spatial_df):,}"
    )


    print(
        f"Minimum éves átlaghőmérséklet: "
        f"{spatial_df['annual_avg_temp_c'].min():.3f} °C"
    )


    print(
        f"Maximum éves átlaghőmérséklet: "
        f"{spatial_df['annual_avg_temp_c'].max():.3f} °C"
    )


    print(
        f"Minimum éves csapadék: "
        f"{spatial_df['annual_total_precipitation_mm'].min():.3f} mm"
    )


    print(
        f"Maximum éves csapadék: "
        f"{spatial_df['annual_total_precipitation_mm'].max():.3f} mm"
    )


    print(
        f"Parquet: "
        f"{SPATIAL_PARQUET_OUTPUT}"
    )


    print(
        f"CSV: "
        f"{SPATIAL_CSV_OUTPUT}"
    )


    print("============================================")
    print()


# ------------------------------------------------------------
# 6. SCRIPT BELÉPÉSI PONT
# ------------------------------------------------------------

if __name__ == "__main__":
    main()