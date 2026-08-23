# ------------------------------------------------------------
# ERA5 ÉVES NAPI RÁCSPONTOS GOLD DATASET KÉSZÍTÉSE
# PASSO GIAU / DOLOMITOK
# ------------------------------------------------------------
#
# Ez a script a teljes éves órás Silver Parquet datasetből
# napi, rácspontonként aggregált Gold adatréteget készít.
#
# Bemenet:
#
#   data/processed/yearly/
#       silver_era5_hourly_grid_2025.parquet
#
# Kimenet:
#
#   data/processed/yearly/
#       gold_era5_daily_grid_2025.parquet
#
#
# A Silver dataset szerkezete:
#
#   365 nap
#   × 24 óra
#   × 25 ERA5 rácspont
#   = 219 000 rekord
#
#
# A napi rácspontos Gold dataset szerkezete:
#
#   365 nap
#   × 25 ERA5 rácspont
#   = 9 125 rekord
#
#
# Egy Gold rekord jelentése:
#
#   egy adott nap
#   + egy adott latitude/longitude rácspont
#   + az adott pont napi meteorológiai aggregátumai
#
#
# FONTOS:
#
# A csapadék esetén az órás tp_mm értékeket
# NAPI ÖSSZEGGÉ alakítjuk:
#
#   24 órás tp_mm
#       ↓ SUM
#   daily_precipitation_mm
#
#
# A többi meteorológiai változó esetén
# napi átlagot, minimumot vagy maximumot számítunk.
#
# ------------------------------------------------------------


# Pathlib:
# Modern fájl- és mappaútvonal-kezeléshez használjuk.
from pathlib import Path

# Calendar:
# Az adott év napjainak számához használjuk,
# így a script szökőév esetén is működik.
import calendar

# Pandas:
# Parquet beolvasáshoz,
# aggregációhoz és mentéshez használjuk.
import pandas as pd


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------

# Feldolgozandó év.
YEAR = 2025


# Az éves feldolgozott adatok mappája.
YEARLY_DIR = Path(
    "data/processed/yearly"
)


# A bemeneti Silver Parquet.
SILVER_INPUT = (
    YEARLY_DIR
    / f"silver_era5_hourly_grid_{YEAR}.parquet"
)


# A kimeneti napi rácspontos Gold Parquet.
GOLD_GRID_OUTPUT = (
    YEARLY_DIR
    / f"gold_era5_daily_grid_{YEAR}.parquet"
)


# ------------------------------------------------------------
# 2. SILVER DATASET BEOLVASÁSA
# ------------------------------------------------------------

def load_silver() -> pd.DataFrame:
    """
    Beolvassa a teljes éves órás Silver datasetet.

    Minden Silver rekord egy:

        időpont
        + latitude
        + longitude

    kombinációhoz tartozik.
    """

    # Ellenőrizzük,
    # hogy a bemeneti Silver fájl létezik-e.
    if not SILVER_INPUT.exists():
        raise FileNotFoundError(
            f"Hiányzó Silver dataset: {SILVER_INPUT}"
        )


    print(
        f"Silver dataset beolvasása: "
        f"{SILVER_INPUT}"
    )


    # Parquet fájl beolvasása.
    df = pd.read_parquet(
        SILVER_INPUT
    )


    print(
        f"Silver sorok száma: "
        f"{len(df):,}"
    )


    # --------------------------------------------------------
    # valid_time ellenőrzése
    # --------------------------------------------------------

    # Normál esetben már UTC datetime típusú.
    #
    # Ha valamilyen okból nem datetime,
    # itt egységesen UTC időbélyeggé alakítjuk.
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

def create_daily_grid_gold(
    silver_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Az órás Silver datasetből napi,
    rácspontonként aggregált Gold datasetet készít.

    GroupBy kulcsok:

        date
        latitude
        longitude

    Így minden nap minden rácspontjához
    pontosan egy Gold rekord készül.
    """

    # Másolat készítése,
    # hogy az eredeti DataFrame-et ne módosítsuk.
    df = silver_df.copy()


    # --------------------------------------------------------
    # Dátumoszlop létrehozása
    # --------------------------------------------------------

    # Az órás valid_time időbélyegből
    # napi dátumot készítünk.
    df["date"] = (
        df["valid_time"]
        .dt.date
    )


    # --------------------------------------------------------
    # NAPI RÁCSPONTOS AGGREGÁCIÓ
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

            # Napi átlaghőmérséklet
            # az adott ERA5 rácsponton.
            avg_temp_c=(
                "t2m_c",
                "mean",
            ),

            # Napi minimum hőmérséklet
            # az adott rácsponton.
            min_temp_c=(
                "t2m_c",
                "min",
            ),

            # Napi maximum hőmérséklet
            # az adott rácsponton.
            max_temp_c=(
                "t2m_c",
                "max",
            ),


            # ------------------------------------------------
            # CSAPADÉK
            # ------------------------------------------------

            # Az órás csapadékértékeket
            # összeadjuk.
            #
            # Így kapjuk meg az adott
            # rácspont napi csapadékösszegét.
            daily_precipitation_mm=(
                "tp_mm",
                "sum",
            ),


            # ------------------------------------------------
            # SZÉL
            # ------------------------------------------------

            # Napi átlagos 10 méteres
            # szélsebesség.
            avg_wind_speed_10m=(
                "wind_speed_10m",
                "mean",
            ),

            # Napi maximum 10 méteres
            # szélsebesség.
            max_wind_speed_10m=(
                "wind_speed_10m",
                "max",
            ),


            # ------------------------------------------------
            # U/V SZÉLKOMPONENSEK
            # ------------------------------------------------

            # Napi átlagos kelet-nyugati
            # szélkomponens.
            avg_u10=(
                "u10",
                "mean",
            ),

            # Napi átlagos észak-déli
            # szélkomponens.
            avg_v10=(
                "v10",
                "mean",
            ),


            # ------------------------------------------------
            # FELSZÍNI LÉGNYOMÁS
            # ------------------------------------------------

            # Napi átlagos felszíni légnyomás
            # az adott rácsponton.
            avg_surface_pressure_pa=(
                "sp",
                "mean",
            ),


            # ------------------------------------------------
            # VALIDÁCIÓS REKORDSZÁM
            # ------------------------------------------------

            # Minden nap/rácspont kombinációhoz
            # 24 órás Silver rekordot várunk.
            hour_count=(
                "valid_time",
                "count",
            ),
        )
    )


    # --------------------------------------------------------
    # RENDEZÉS
    # --------------------------------------------------------

    # Idő, majd koordináták szerint rendezünk.
    #
    # Így az adatszerkezet determinisztikus,
    # könnyen olvasható és később BigQuery/GEE
    # feldolgozásnál is kényelmes.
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
    # NUMERIKUS ÉRTÉKEK KEREKÍTÉSE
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


    # Három tizedesjegyre kerekítjük
    # a meteorológiai mutatókat.
    gold_grid_df[numeric_columns] = (
        gold_grid_df[
            numeric_columns
        ]
        .round(3)
    )


    return gold_grid_df


# ------------------------------------------------------------
# 4. GOLD GRID DATASET VALIDÁLÁSA
# ------------------------------------------------------------

def validate_gold_grid(
    gold_grid_df: pd.DataFrame,
    silver_df: pd.DataFrame,
) -> None:
    """
    Ellenőrzi az elkészült napi
    rácspontos Gold datasetet.

    Vizsgáljuk:

      - várható napok száma
      - rácspontok száma
      - várható teljes rekordszám
      - 24 óra / nap / rácspont
      - hiányzó értékek
      - duplikált rekordok
    """


    # --------------------------------------------------------
    # Napok száma
    # --------------------------------------------------------

    # Szökőév esetén 366,
    # normál évben 365 napot várunk.
    expected_days = (
        366
        if calendar.isleap(YEAR)
        else 365
    )


    # --------------------------------------------------------
    # Rácspontok száma
    # --------------------------------------------------------

    # A koordináták alapján dinamikusan
    # meghatározzuk a rácspontok számát.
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


    # --------------------------------------------------------
    # Várt Gold rekordszám
    # --------------------------------------------------------

    # 2025 esetén:
    #
    #   365 × 25
    #   = 9 125 rekord
    expected_rows = (
        expected_days
        * grid_points
    )


    # Ellenőrizzük a teljes rekordszámot.
    if len(gold_grid_df) != expected_rows:

        raise ValueError(
            f"Hibás Gold Grid rekordszám: "
            f"{len(gold_grid_df):,} "
            f"(várt: {expected_rows:,})"
        )


    # --------------------------------------------------------
    # 24 órás teljesség ellenőrzése
    # --------------------------------------------------------

    # Minden nap/rácspont kombinációhoz
    # pontosan 24 órás rekordot várunk.
    invalid_hour_counts = gold_grid_df[
        gold_grid_df["hour_count"] != 24
    ]


    if not invalid_hour_counts.empty:

        print()
        print(
            "Nem teljes napi rácspontok:"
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
            "Nem minden napi rácspont "
            "készült 24 órás Silver adatból."
        )


    # --------------------------------------------------------
    # Duplikált rekordok ellenőrzése
    # --------------------------------------------------------

    # Egy:
    #
    #   date
    #   + latitude
    #   + longitude
    #
    # kombináció csak egyszer szerepelhet.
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
            f"Duplikált napi rácspontos rekordok: "
            f"{duplicate_rows}"
        )


    # --------------------------------------------------------
    # Hiányzó értékek ellenőrzése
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
            f"{missing_values} hiányzó értéket tartalmaz."
        )


# ------------------------------------------------------------
# 5. MAIN
# ------------------------------------------------------------

def main() -> None:
    """
    A teljes éves napi rácspontos
    Gold pipeline futtatása.
    """


    print()
    print("============================================")
    print(
        f"ERA5 ÉVES NAPI RÁCSPONTOS GOLD – {YEAR}"
    )
    print("============================================")
    print()


    # --------------------------------------------------------
    # Silver dataset beolvasása
    # --------------------------------------------------------

    silver_df = load_silver()


    # --------------------------------------------------------
    # Gold Grid elkészítése
    # --------------------------------------------------------

    gold_grid_df = (
        create_daily_grid_gold(
            silver_df
        )
    )


    # --------------------------------------------------------
    # Validálás
    # --------------------------------------------------------

    validate_gold_grid(
        gold_grid_df,
        silver_df,
    )


    # --------------------------------------------------------
    # Output mappa létrehozása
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


    unique_days = (
        gold_grid_df["date"]
        .nunique()
    )


    print()
    print("============================================")
    print("NAPI RÁCSPONTOS GOLD DATASET ELKÉSZÜLT")
    print("============================================")


    print(
        f"Év: {YEAR}"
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

# A main() csak akkor fut le,
# ha ezt a fájlt közvetlenül indítjuk.
if __name__ == "__main__":
    main()