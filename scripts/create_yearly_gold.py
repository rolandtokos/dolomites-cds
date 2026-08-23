# ------------------------------------------------------------
# ERA5 ÉVES GOLD DATASET KÉSZÍTÉSE – PASSO GIAU / DOLOMITOK
# ------------------------------------------------------------
#
# Ez a script a teljes éves Silver Parquet adatkészletből
# napi aggregált Gold adatréteget készít.
#
# Bemenet:
#
#   data/processed/yearly/
#       silver_era5_hourly_grid_2025.parquet
#
# Kimenet:
#
#   data/processed/yearly/
#       gold_era5_daily_weather_2025.parquet
#
# A Gold réteg napi szintű meteorológiai mutatókat tartalmaz:
#
#   - napi átlaghőmérséklet
#   - napi minimum hőmérséklet
#   - napi maximum hőmérséklet
#   - napi átlagos felszíni légnyomás
#   - napi átlagos szélsebesség
#   - napi maximum szélsebesség
#   - napi átlagos csapadékösszeg a vizsgált rácsterületen
#   - napi maximum csapadékösszeg egy rácsponton
#
# FONTOS CSAPADÉK-AGGREGÁCIÓ:
#
# A csapadékot nem szabad egyszerűen az összes órás-rácspontos
# rekord átlagaként napi értékké alakítani.
#
# Helyes feldolgozás:
#
#   órás tp_mm
#       ↓
#   napi SUM minden rácsponton
#       ↓
#   25 napi rácsponti csapadékösszeg
#       ↓
#   térbeli MEAN és MAX
#
# Így a napi csapadékérték valóban napi csapadékösszeget jelent.
#
# ------------------------------------------------------------


# Pathlib:
# Modern fájl- és mappaútvonal-kezeléshez használjuk.
from pathlib import Path

# Calendar:
# Segítségével automatikusan eldöntjük,
# hogy az adott év 365 vagy 366 napos.
import calendar

# Pandas:
# A Silver Parquet beolvasására,
# napi aggregációra és Gold Parquet mentésére használjuk.
import pandas as pd


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------

# A feldolgozandó év.
YEAR = 2025

# Feldolgozott éves adatok mappája.
YEARLY_DIR = Path("data/processed/yearly")

# Éves Silver bemenet.
SILVER_INPUT = (
    YEARLY_DIR
    / f"silver_era5_hourly_grid_{YEAR}.parquet"
)

# Éves Gold kimenet.
GOLD_OUTPUT = (
    YEARLY_DIR
    / f"gold_era5_daily_weather_{YEAR}.parquet"
)


# ------------------------------------------------------------
# 2. SILVER DATASET BEOLVASÁSA
# ------------------------------------------------------------

def load_silver() -> pd.DataFrame:
    """
    Beolvassa a teljes éves Silver Parquet fájlt.

    A Silver réteg órás és rácspontos adatokat tartalmaz.

    Egy rekord jelentése:

        valid_time
        + latitude
        + longitude
        + meteorológiai változók
    """

    # Ellenőrizzük, hogy a Silver fájl létezik-e.
    if not SILVER_INPUT.exists():
        raise FileNotFoundError(
            f"Hiányzó Silver dataset: {SILVER_INPUT}"
        )

    print(
        f"Silver dataset beolvasása: {SILVER_INPUT}"
    )

    # Parquet fájl beolvasása.
    df = pd.read_parquet(
        SILVER_INPUT
    )

    print(
        f"Silver sorok száma: {len(df):,}"
    )

    # Ellenőrizzük, hogy a valid_time oszlop
    # valóban datetime típusú-e.
    #
    # Ha valamilyen okból nem az,
    # egységesen UTC datetime formátummá alakítjuk.
    if not pd.api.types.is_datetime64_any_dtype(
        df["valid_time"]
    ):
        df["valid_time"] = pd.to_datetime(
            df["valid_time"],
            utc=True,
        )

    return df


# ------------------------------------------------------------
# 3. NAPI RÁCSPONTI CSAPADÉKÖSSZEG KÉSZÍTÉSE
# ------------------------------------------------------------

def create_daily_grid_precipitation(
    silver_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Az órás Silver csapadékadatokból
    napi csapadékösszeget készít minden rácsponton.

    Példa:

        2025-01-02
        latitude = 46.50
        longitude = 12.00

        24 órás tp_mm érték
            ↓ SUM
        napi csapadékösszeg

    Egy nap után így 25 rekordot kapunk,
    ha 25 ERA5 rácsponttal dolgozunk.
    """

    # Csak a csapadék aggregációhoz szükséges
    # oszlopokról készítünk másolatot.
    precip_df = silver_df[
        [
            "valid_time",
            "latitude",
            "longitude",
            "tp_mm",
        ]
    ].copy()

    # A valid_time időbélyegből
    # külön napi dátumot készítünk.
    precip_df["date"] = (
        precip_df["valid_time"]
        .dt.date
    )

    # --------------------------------------------------------
    # Első aggregációs szint:
    # órás értékek -> napi összeg rácspontonként
    # --------------------------------------------------------

    # Minden:
    #
    #   date
    #   + latitude
    #   + longitude
    #
    # kombinációhoz összeadjuk
    # a 24 órás csapadékértékeket.
    daily_grid_precip = (
        precip_df
        .groupby(
            [
                "date",
                "latitude",
                "longitude",
            ],
            as_index=False,
        )
        .agg(

            # Napi teljes csapadékösszeg
            # az adott ERA5 rácsponton.
            daily_precipitation_mm=(
                "tp_mm",
                "sum",
            ),

            # Ellenőrzésként eltároljuk,
            # hogy hány órás rekordból készült
            # az adott napi rácsponti összeg.
            precipitation_hour_count=(
                "tp_mm",
                "count",
            ),
        )
    )

    return daily_grid_precip


# ------------------------------------------------------------
# 4. NAPI RÁCSPONTI CSAPADÉK VALIDÁLÁSA
# ------------------------------------------------------------

def validate_daily_grid_precipitation(
    daily_grid_precip: pd.DataFrame,
) -> None:
    """
    Ellenőrzi, hogy minden napi rácsponti
    csapadékösszeg 24 órás adatból készült-e.
    """

    # Egy teljes naphoz 24 órás rekordot várunk
    # minden rácsponton.
    expected_hours = 24

    # Megkeressük azokat a rácspont-nap kombinációkat,
    # amelyek nem 24 órából készültek.
    invalid_grid_days = daily_grid_precip[
        daily_grid_precip["precipitation_hour_count"]
        != expected_hours
    ]

    # Ha találunk hibás rekordot,
    # a pipeline leáll.
    if not invalid_grid_days.empty:

        print()
        print(
            "Nem teljes csapadékos rácspont-napok:"
        )

        print(
            invalid_grid_days[
                [
                    "date",
                    "latitude",
                    "longitude",
                    "precipitation_hour_count",
                ]
            ]
        )

        raise ValueError(
            "Nem minden napi rácsponti csapadékösszeg "
            "készült 24 órás rekordból."
        )


# ------------------------------------------------------------
# 5. GOLD NAPI AGGREGÁCIÓ
# ------------------------------------------------------------

def create_gold(
    silver_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Napi aggregált Gold adatréteget készít
    az órás Silver adatokból.

    A csapadékot külön kétlépcsős aggregációval kezeljük:

        órás tp_mm
            ↓
        napi SUM rácspontonként
            ↓
        térbeli MEAN / MAX

    A többi meteorológiai változó
    közvetlenül napi szintre aggregálható.
    """

    # Másolat készítése,
    # hogy az eredeti Silver DataFrame-et ne módosítsuk.
    df = silver_df.copy()


    # --------------------------------------------------------
    # Dátumoszlop létrehozása
    # --------------------------------------------------------

    # A valid_time UTC datetime időbélyegből
    # napi aggregációhoz használható date oszlopot készítünk.
    df["date"] = (
        df["valid_time"]
        .dt.date
    )


    # --------------------------------------------------------
    # Hőmérséklet, légnyomás és szél napi aggregációja
    # --------------------------------------------------------

    # Egy nap minden órájának és minden rácspontjának
    # adataiból elkészítjük a napi meteorológiai mutatókat.
    weather_daily = (
        df.groupby(
            "date",
            as_index=False,
        )
        .agg(

            # Napi átlaghőmérséklet
            # a teljes vizsgált rácsterületen.
            avg_temp_c=(
                "t2m_c",
                "mean",
            ),

            # A napi legalacsonyabb hőmérséklet
            # a teljes vizsgált rácsterületen.
            min_temp_c=(
                "t2m_c",
                "min",
            ),

            # A napi legmagasabb hőmérséklet
            # a teljes vizsgált rácsterületen.
            max_temp_c=(
                "t2m_c",
                "max",
            ),

            # Napi átlagos felszíni légnyomás.
            avg_surface_pressure_pa=(
                "sp",
                "mean",
            ),

            # Napi átlagos 10 méteres szélsebesség.
            avg_wind_speed_10m=(
                "wind_speed_10m",
                "mean",
            ),

            # Napi maximum 10 méteres szélsebesség.
            max_wind_speed_10m=(
                "wind_speed_10m",
                "max",
            ),

            # A napi Gold aggregációhoz
            # felhasznált Silver rekordok száma.
            row_count=(
                "valid_time",
                "count",
            ),
        )
    )


    # --------------------------------------------------------
    # Csapadék napi aggregációja – 1. lépés
    # --------------------------------------------------------

    # Először kiszámítjuk minden rácspont
    # napi teljes csapadékösszegét.
    daily_grid_precip = (
        create_daily_grid_precipitation(
            silver_df
        )
    )

    # Ellenőrizzük,
    # hogy minden rácsponti napi csapadékösszeg
    # teljes 24 órából készült-e.
    validate_daily_grid_precipitation(
        daily_grid_precip
    )


    # --------------------------------------------------------
    # Csapadék napi aggregációja – 2. lépés
    # --------------------------------------------------------

    # A napi rácsponti csapadékösszegekből
    # térbeli napi mutatókat készítünk.
    precipitation_daily = (
        daily_grid_precip
        .groupby(
            "date",
            as_index=False,
        )
        .agg(

            # A 25 rácspont napi csapadékösszegének átlaga.
            #
            # Ez a vizsgált régió átlagos napi
            # csapadékösszegét reprezentálja.
            avg_daily_precipitation_mm=(
                "daily_precipitation_mm",
                "mean",
            ),

            # A legnagyobb napi csapadékösszeg
            # az egyes rácspontok között.
            #
            # Ez megmutatja, hogy az adott napon
            # melyik rácsponti maximum volt a legmagasabb.
            max_daily_precipitation_mm=(
                "daily_precipitation_mm",
                "max",
            ),
        )
    )


    # --------------------------------------------------------
    # Időjárási és csapadék aggregációk összekapcsolása
    # --------------------------------------------------------

    # A két napi táblát a date oszlop alapján
    # egyetlen Gold DataFrame-be kapcsoljuk.
    gold_df = weather_daily.merge(
        precipitation_daily,
        on="date",
        how="inner",
        validate="one_to_one",
    )


    # --------------------------------------------------------
    # Oszlopsorrend beállítása
    # --------------------------------------------------------

    # Logikus sorrendbe rendezzük
    # a Gold dataset oszlopait.
    gold_columns = [
        "date",
        "avg_temp_c",
        "min_temp_c",
        "max_temp_c",
        "avg_surface_pressure_pa",
        "avg_wind_speed_10m",
        "max_wind_speed_10m",
        "avg_daily_precipitation_mm",
        "max_daily_precipitation_mm",
        "row_count",
    ]

    gold_df = gold_df[
        gold_columns
    ]


    # --------------------------------------------------------
    # Numerikus értékek kerekítése
    # --------------------------------------------------------

    numeric_columns = [
        "avg_temp_c",
        "min_temp_c",
        "max_temp_c",
        "avg_surface_pressure_pa",
        "avg_wind_speed_10m",
        "max_wind_speed_10m",
        "avg_daily_precipitation_mm",
        "max_daily_precipitation_mm",
    ]

    # Három tizedesjegyre kerekítés.
    gold_df[numeric_columns] = (
        gold_df[numeric_columns]
        .round(3)
    )

    return gold_df


# ------------------------------------------------------------
# 6. GOLD DATASET VALIDÁLÁSA
# ------------------------------------------------------------

def validate_gold(
    gold_df: pd.DataFrame,
    silver_df: pd.DataFrame,
) -> None:
    """
    Ellenőrzéseket végez
    az elkészült éves Gold dataseten.

    Vizsgáljuk:

      - az év napjainak számát,
      - a napi Silver rekordszámot,
      - a duplikált napokat,
      - a hiányzó értékeket.
    """

    # --------------------------------------------------------
    # Várt napok száma
    # --------------------------------------------------------

    # Szökőév esetén 366,
    # egyébként 365 napot várunk.
    expected_days = (
        366
        if calendar.isleap(YEAR)
        else 365
    )

    # Ellenőrizzük a napi Gold rekordok számát.
    if len(gold_df) != expected_days:

        raise ValueError(
            f"Hibás Gold rekordszám: "
            f"{len(gold_df)} "
            f"(várt: {expected_days})"
        )


    # --------------------------------------------------------
    # Rácspontok számának meghatározása
    # --------------------------------------------------------

    # Nem hardcode-oljuk a 25 rácspontot,
    # hanem a Silver datasetből számítjuk ki.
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

    # Egy teljes nap várható Silver rekordszáma:
    #
    # 24 óra × rácspontok száma.
    expected_rows_per_day = (
        24 * grid_points
    )


    # --------------------------------------------------------
    # Napi Silver rekordszám ellenőrzése
    # --------------------------------------------------------

    # Megkeressük azokat a napokat,
    # amelyek nem a várt számú Silver rekordból készültek.
    invalid_days = gold_df[
        gold_df["row_count"]
        != expected_rows_per_day
    ]

    # Ha találunk ilyet,
    # hibával leállunk.
    if not invalid_days.empty:

        print()
        print(
            "Hibás napi rekordmennyiségek:"
        )

        print(
            invalid_days[
                [
                    "date",
                    "row_count",
                ]
            ]
        )

        raise ValueError(
            "Nem minden Gold nap készült "
            f"{expected_rows_per_day} Silver rekordból."
        )


    # --------------------------------------------------------
    # Duplikált napok ellenőrzése
    # --------------------------------------------------------

    duplicate_days = gold_df.duplicated(
        subset=["date"]
    ).sum()

    if duplicate_days > 0:

        raise ValueError(
            f"Duplikált Gold napok száma: "
            f"{duplicate_days}"
        )


    # --------------------------------------------------------
    # Hiányzó értékek ellenőrzése
    # --------------------------------------------------------

    missing_values = (
        gold_df
        .isna()
        .sum()
        .sum()
    )

    if missing_values > 0:

        raise ValueError(
            f"A Gold dataset "
            f"{missing_values} hiányzó értéket tartalmaz."
        )


# ------------------------------------------------------------
# 7. MAIN
# ------------------------------------------------------------

def main() -> None:
    """
    A teljes éves Gold pipeline futtatása.
    """

    print()
    print("============================================")
    print(
        f"ERA5 éves Gold feldolgozás – {YEAR}"
    )
    print("============================================")
    print()


    # --------------------------------------------------------
    # Silver réteg beolvasása
    # --------------------------------------------------------

    silver_df = load_silver()


    # --------------------------------------------------------
    # Gold napi aggregáció elkészítése
    # --------------------------------------------------------

    gold_df = create_gold(
        silver_df
    )


    # --------------------------------------------------------
    # Gold dataset validálása
    # --------------------------------------------------------

    validate_gold(
        gold_df,
        silver_df,
    )


    # --------------------------------------------------------
    # Output mappa biztosítása
    # --------------------------------------------------------

    YEARLY_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # Gold Parquet mentése
    # --------------------------------------------------------

    gold_df.to_parquet(
        GOLD_OUTPUT,
        index=False,
    )


    # --------------------------------------------------------
    # Futási eredmény
    # --------------------------------------------------------

    print()
    print("============================================")
    print("ÉVES GOLD DATASET ELKÉSZÜLT")
    print("============================================")

    print(
        f"Gold napi rekordok száma: "
        f"{len(gold_df):,}"
    )

    print(
        f"Első nap: "
        f"{gold_df['date'].min()}"
    )

    print(
        f"Utolsó nap: "
        f"{gold_df['date'].max()}"
    )

    print(
        f"Minimum napi átlaghőmérséklet: "
        f"{gold_df['avg_temp_c'].min():.2f} °C"
    )

    print(
        f"Maximum napi átlaghőmérséklet: "
        f"{gold_df['avg_temp_c'].max():.2f} °C"
    )

    print(
        f"Maximum régiós napi átlagos csapadék: "
        f"{gold_df['avg_daily_precipitation_mm'].max():.2f} mm"
    )

    print(
        f"Maximum napi rácsponti csapadék: "
        f"{gold_df['max_daily_precipitation_mm'].max():.2f} mm"
    )

    print(
        f"Kimenet: {GOLD_OUTPUT}"
    )

    print("============================================")
    print()


# ------------------------------------------------------------
# 8. SCRIPT BELÉPÉSI PONT
# ------------------------------------------------------------

# A main() csak akkor fut le,
# ha ezt a fájlt közvetlenül indítjuk.
if __name__ == "__main__":
    main()