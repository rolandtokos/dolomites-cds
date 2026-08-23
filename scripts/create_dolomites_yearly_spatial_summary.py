# ------------------------------------------------------------
# ERA5 ÉVES TÉRBELI ÖSSZEFOGLALÓ
# TELJES DOLOMITOK RÉGIÓ – 2025
# ------------------------------------------------------------
#
# Ez a script a teljes Dolomitok régió
# napi rácspontos Gold datasetjéből
# éves térbeli összefoglaló datasetet készít.
#
#
# Bemenet:
#
#   data/processed/yearly/
#       gold_era5_dolomites_daily_grid_2025.parquet
#
#
# Kimenetek:
#
#   data/processed/yearly/
#       gold_era5_dolomites_spatial_summary_2025.parquet
#
#   data/processed/yearly/
#       gold_era5_dolomites_spatial_summary_2025.csv
#
#
# A bemeneti Gold Grid:
#
#   365 nap
#   × 50 ERA5 rácspont
#
#   = 18 250 rekord
#
#
# Az éves spatial summary:
#
#   1 év
#   × 50 ERA5 rácspont
#
#   = 50 rekord
#
#
# Minden rekord egy ERA5 rácspont teljes
# 2025-ös meteorológiai összefoglalóját tartalmazza.
#
#
# Például:
#
#   latitude
#   longitude
#   annual_avg_temp_c
#   annual_min_temp_c
#   annual_max_temp_c
#   annual_total_precipitation_mm
#   max_daily_precipitation_mm
#   annual_avg_wind_speed_10m
#   annual_max_wind_speed_10m
#   annual_avg_surface_pressure_pa
#   day_count
#
#
# Ez a dataset lesz különösen hasznos:
#
#   - éves hőmérsékleti térképhez,
#   - éves csapadéktérképhez,
#   - térbeli összehasonlításhoz,
#   - későbbi GIS / GEE vizualizációhoz,
#   - többéves trendvizsgálathoz.
#
#
# FONTOS:
#
# Az annual_total_precipitation_mm
# a napi csapadékösszegek ÉVES ÖSSZEGE.
#
# Tehát:
#
#   órás tp_mm
#       ↓ SUM
#   napi csapadék
#       ↓ SUM
#   éves csapadék
#
# ------------------------------------------------------------


# ------------------------------------------------------------
# IMPORTOK
# ------------------------------------------------------------


# Pathlib:
# Fájl- és mappaútvonalak kezelésére használjuk.
from pathlib import Path


# Calendar:
# Az adott év várható napszámának
# automatikus meghatározására használjuk.
import calendar


# Pandas:
# A Gold Grid Parquet beolvasására,
# aggregációra,
# validációra
# és Parquet / CSV mentésre használjuk.
import pandas as pd


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------


# Feldolgozandó év.
YEAR = 2025


# ------------------------------------------------------------
# Feldolgozott éves adatok mappája
# ------------------------------------------------------------

YEARLY_DIR = Path(
    "data/processed/yearly"
)


# ------------------------------------------------------------
# Bemeneti napi Gold Grid
# ------------------------------------------------------------

GOLD_GRID_INPUT = (
    YEARLY_DIR
    / f"gold_era5_dolomites_daily_grid_{YEAR}.parquet"
)


# ------------------------------------------------------------
# Kimeneti Parquet
# ------------------------------------------------------------

SPATIAL_SUMMARY_PARQUET = (
    YEARLY_DIR
    / f"gold_era5_dolomites_spatial_summary_{YEAR}.parquet"
)


# ------------------------------------------------------------
# Kimeneti CSV
# ------------------------------------------------------------

# CSV-t is készítünk,
# mert ezt később egyszerűen meg lehet nyitni:
#
#   - Excelben,
#   - LibreOffice Calcban,
#   - GIS programokban,
#   - illetve könnyen megvizsgálható kézzel is.
SPATIAL_SUMMARY_CSV = (
    YEARLY_DIR
    / f"gold_era5_dolomites_spatial_summary_{YEAR}.csv"
)


# ------------------------------------------------------------
# 2. GOLD GRID BETÖLTÉSE
# ------------------------------------------------------------

def load_gold_grid() -> pd.DataFrame:
    """
    Beolvassa a teljes Dolomitok
    napi rácspontos Gold datasetjét.
    """


    # --------------------------------------------------------
    # Fájl meglétének ellenőrzése
    # --------------------------------------------------------

    if not GOLD_GRID_INPUT.exists():

        raise FileNotFoundError(
            f"Hiányzó Gold Grid dataset: "
            f"{GOLD_GRID_INPUT}"
        )


    print(
        f"Gold Grid dataset beolvasása: "
        f"{GOLD_GRID_INPUT}"
    )


    # --------------------------------------------------------
    # Parquet beolvasása
    # --------------------------------------------------------

    df = pd.read_parquet(
        GOLD_GRID_INPUT
    )


    print(
        f"Gold Grid sorok száma: "
        f"{len(df):,}"
    )


    return df


# ------------------------------------------------------------
# 3. ÉVES TÉRBELI ÖSSZEFOGLALÓ KÉSZÍTÉSE
# ------------------------------------------------------------

def create_spatial_summary(
    gold_grid_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    A napi rácspontos Gold datasetből
    rácspontonként egyetlen éves
    meteorológiai összefoglaló rekordot készít.

    GroupBy kulcs:

        latitude
        longitude

    Így minden ERA5 rácsponthoz
    pontosan egy éves rekord keletkezik.
    """


    # --------------------------------------------------------
    # RÁCSPONTONKÉNTI ÉVES AGGREGÁCIÓ
    # --------------------------------------------------------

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

            # ------------------------------------------------
            # ÉVES ÁTLAGHŐMÉRSÉKLET
            # ------------------------------------------------
            #
            # A napi átlaghőmérsékletek éves átlaga.
            annual_avg_temp_c=(
                "avg_temp_c",
                "mean",
            ),


            # ------------------------------------------------
            # ÉVES ABSZOLÚT MINIMUM HŐMÉRSÉKLET
            # ------------------------------------------------
            #
            # A napi minimumok közül
            # kiválasztjuk az év legalacsonyabb értékét.
            annual_min_temp_c=(
                "min_temp_c",
                "min",
            ),


            # ------------------------------------------------
            # ÉVES ABSZOLÚT MAXIMUM HŐMÉRSÉKLET
            # ------------------------------------------------
            #
            # A napi maximumok közül
            # kiválasztjuk az év legmagasabb értékét.
            annual_max_temp_c=(
                "max_temp_c",
                "max",
            ),


            # ------------------------------------------------
            # ÉVES TELJES CSAPADÉK
            # ------------------------------------------------
            #
            # A napi csapadékösszegeket összeadjuk:
            #
            #   daily_precipitation_mm
            #       ↓ SUM
            #   annual_total_precipitation_mm
            #
            # Ez adja az adott ERA5 rácspont
            # teljes 2025-ös csapadékösszegét.
            annual_total_precipitation_mm=(
                "daily_precipitation_mm",
                "sum",
            ),


            # ------------------------------------------------
            # LEGNAGYOBB NAPI CSAPADÉK
            # ------------------------------------------------
            #
            # Megkeressük az év legcsapadékosabb napját
            # az adott rácsponton.
            max_daily_precipitation_mm=(
                "daily_precipitation_mm",
                "max",
            ),


            # ------------------------------------------------
            # ÉVES ÁTLAGOS SZÉLSEBESSÉG
            # ------------------------------------------------
            #
            # A napi átlagos szélsebességek
            # éves átlagát számítjuk.
            annual_avg_wind_speed_10m=(
                "avg_wind_speed_10m",
                "mean",
            ),


            # ------------------------------------------------
            # ÉVES MAXIMUM SZÉLSEBESSÉG
            # ------------------------------------------------
            #
            # A napi maximum szélsebességek
            # legnagyobb éves értéke.
            annual_max_wind_speed_10m=(
                "max_wind_speed_10m",
                "max",
            ),


            # ------------------------------------------------
            # ÉVES ÁTLAGOS FELSZÍNI LÉGNYOMÁS
            # ------------------------------------------------
            #
            # A napi átlagos felszíni légnyomások
            # éves átlaga.
            annual_avg_surface_pressure_pa=(
                "avg_surface_pressure_pa",
                "mean",
            ),


            # ------------------------------------------------
            # NAPOK SZÁMA
            # ------------------------------------------------
            #
            # Validációs mező.
            #
            # 2025-ben minden rácspontnál
            # 365 rekordot várunk.
            day_count=(
                "date",
                "count",
            ),
        )
    )


    # --------------------------------------------------------
    # RENDEZÉS
    # --------------------------------------------------------

    # A datasetet koordináták szerint rendezzük,
    # hogy determinisztikus és könnyen olvasható legyen.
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
    # KEREKÍTÉS
    # --------------------------------------------------------

    # A meteorológiai mezőket
    # három tizedesjegyre kerekítjük.
    #
    # Ez megfelelő pontosságot tart meg,
    # miközben az output átláthatóbb lesz.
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
# 4. SPATIAL SUMMARY VALIDÁLÁSA
# ------------------------------------------------------------

def validate_spatial_summary(
    spatial_summary_df: pd.DataFrame,
) -> None:
    """
    Ellenőrzi az éves térbeli összefoglaló datasetet.

    Vizsgáljuk:
      - rácspontok számát,
      - teljes rekordszámot,
      - napok számát minden rácspontnál,
      - hiányzó értékeket,
      - duplikált koordinátákat.
    """


    # --------------------------------------------------------
    # Várt napok száma
    # --------------------------------------------------------

    # 2025 esetén 365,
    # szökőév esetén automatikusan 366.
    expected_days = (
        366
        if calendar.isleap(YEAR)
        else 365
    )


    # --------------------------------------------------------
    # Várt rácspontszám
    # --------------------------------------------------------

    # A jelenlegi Dolomitok bounding box:
    #
    #   latitude:
    #
    #       45.75
    #       46.00
    #       46.25
    #       46.50
    #       46.75
    #
    #   = 5 latitude érték
    #
    #
    # longitude:
    #
    #       10.75
    #       ...
    #       13.00
    #
    #   = 10 longitude érték
    #
    #
    # 5 × 10 = 50 ERA5 rácspont.
    expected_grid_points = 50


    # --------------------------------------------------------
    # Teljes rekordszám
    # --------------------------------------------------------

    if len(spatial_summary_df) != expected_grid_points:

        raise ValueError(
            f"Hibás spatial summary rekordszám: "
            f"{len(spatial_summary_df):,} "
            f"(várt: {expected_grid_points:,})"
        )


    # --------------------------------------------------------
    # Egyedi rácspontok száma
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


    if unique_grid_points != expected_grid_points:

        raise ValueError(
            f"Hibás egyedi rácspontszám: "
            f"{unique_grid_points} "
            f"(várt: {expected_grid_points})"
        )


    # --------------------------------------------------------
    # Napok számának ellenőrzése
    # --------------------------------------------------------

    # Minden rácspontnak
    # 365 napi Gold rekordból kell készülnie.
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
    # HIÁNYZÓ ÉRTÉKEK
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
    # DUPLIKÁLT RÁCSPONTOK
    # --------------------------------------------------------

    # Minden latitude/longitude kombináció
    # csak egyszer szerepelhet.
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
    # CSAPADÉK ALAPVETŐ SANITY CHECK
    # --------------------------------------------------------

    # Negatív éves csapadék fizikailag értelmetlen lenne.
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
# 5. MAIN
# ------------------------------------------------------------

def main() -> None:
    """
    A teljes Dolomitok 2025-ös
    éves térbeli összefoglaló pipeline futtatása.
    """


    print()
    print("============================================")
    print(
        f"ERA5 DOLOMITOK ÉVES SPATIAL SUMMARY – {YEAR}"
    )
    print("============================================")
    print()


    # --------------------------------------------------------
    # Gold Grid betöltése
    # --------------------------------------------------------

    gold_grid_df = load_gold_grid()


    # --------------------------------------------------------
    # Spatial summary elkészítése
    # --------------------------------------------------------

    spatial_summary_df = create_spatial_summary(
        gold_grid_df
    )


    # --------------------------------------------------------
    # Validáció
    # --------------------------------------------------------

    validate_spatial_summary(
        spatial_summary_df
    )


    # --------------------------------------------------------
    # Kimeneti mappa biztosítása
    # --------------------------------------------------------

    YEARLY_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # PARQUET MENTÉS
    # --------------------------------------------------------

    spatial_summary_df.to_parquet(
        SPATIAL_SUMMARY_PARQUET,
        index=False,
    )


    # --------------------------------------------------------
    # CSV MENTÉS
    # --------------------------------------------------------

    spatial_summary_df.to_csv(
        SPATIAL_SUMMARY_CSV,
        index=False,
    )


    # --------------------------------------------------------
    # ÖSSZEFOGLALÓ STATISZTIKÁK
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
    # EREDMÉNYEK KIÍRÁSA
    # --------------------------------------------------------

    print()
    print("============================================")
    print("DOLOMITOK ÉVES SPATIAL SUMMARY ELKÉSZÜLT")
    print("============================================")


    print(
        f"Év: "
        f"{YEAR}"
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
    # HŐMÉRSÉKLET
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
    # CSAPADÉK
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
    # KIMENETEK
    # --------------------------------------------------------

    print(
        f"Parquet kimenet: "
        f"{SPATIAL_SUMMARY_PARQUET}"
    )


    print(
        f"CSV kimenet: "
        f"{SPATIAL_SUMMARY_CSV}"
    )


    print("============================================")
    print()


# ------------------------------------------------------------
# 6. SCRIPT BELÉPÉSI PONT
# ------------------------------------------------------------

# A main() csak akkor indul el,
# ha ezt a Python fájlt közvetlenül futtatjuk.
if __name__ == "__main__":
    main()