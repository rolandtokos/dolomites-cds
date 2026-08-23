# ------------------------------------------------------------
# ERA5 ÉVES SILVER DATASET KÉSZÍTÉSE
# TELJES DOLOMITOK RÉGIÓ – 2025
# ------------------------------------------------------------
#
# Ez a script a teljes Dolomitok régió
# havi ERA5 NetCDF fájljaiból
# egyetlen éves Silver Parquet datasetet készít.
#
#
# Bemeneti adatok:
#
#   era5_monthly_dolomites/
#       2025_01/
#           data_stream-oper_stepType-instant.nc
#           data_stream-oper_stepType-accum.nc
#
#       2025_02/
#           ...
#
#       ...
#
#       2025_12/
#
#
# Kimenet:
#
#   data/processed/yearly/
#       silver_era5_dolomites_hourly_grid_2025.parquet
#
#
# Várt struktúra:
#
#   365 nap
#   × 24 óra
#   × 50 ERA5 rácspont
#
#   = 438 000 rekord
#
#
# Egy Silver rekord jelentése:
#
#   egy adott időpont
#   + latitude
#   + longitude
#   + meteorológiai változók
#
#
# Változók:
#
#   t2m_c
#       2 méteres hőmérséklet Celsius-fokban
#
#   sp
#       felszíni légnyomás Pascalban
#
#   u10
#       10 méteres szél U komponense
#
#   v10
#       10 méteres szél V komponense
#
#   wind_speed_10m
#       számított 10 méteres szélsebesség
#
#   tp_mm
#       órás csapadék milliméterben
#
#
# FONTOS:
#
# Ez a fájl NEM írja felül a korábbi,
# kisebb 25 pontos tesztterület Silver datasetjét.
#
# A teljes Dolomitok dataset külön néven kerül mentésre.
#
# ------------------------------------------------------------


# ------------------------------------------------------------
# IMPORTOK
# ------------------------------------------------------------


# Pathlib:
# Fájl- és mappaútvonalak kezelésére használjuk.
from pathlib import Path


# Calendar:
# Az év napjainak számához használjuk.
import calendar


# Pandas:
# DataFrame kezeléshez,
# összefűzéshez és Parquet mentéshez használjuk.
import pandas as pd


# Xarray:
# ERA5 NetCDF fájlok beolvasására használjuk.
import xarray as xr


# NumPy:
# A szélsebesség kiszámításához használjuk.
import numpy as np


# tqdm:
# A havi feldolgozás progress kijelzésére használjuk.
from tqdm import tqdm


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------


# Feldolgozandó év.
YEAR = 2025


# A teljes Dolomitok havi NetCDF adatainak gyökérmappája.
MONTHLY_DIR = Path(
    "era5_monthly_dolomites"
)


# Feldolgozott éves adatok célmappája.
YEARLY_OUTPUT_DIR = Path(
    "data/processed/yearly"
)


# A teljes Dolomitok éves Silver Parquet kimenete.
SILVER_OUTPUT = (
    YEARLY_OUTPUT_DIR
    / f"silver_era5_dolomites_hourly_grid_{YEAR}.parquet"
)


# ------------------------------------------------------------
# 2. HAVI ERA5 ADAT FELDOLGOZÁSA
# ------------------------------------------------------------

def process_month(
    month: int,
) -> pd.DataFrame:
    """
    Beolvassa és Silver formátumra alakítja
    az adott hónap ERA5 NetCDF adatait.

    Az instant és accumulated NetCDF fájlokat
    valid_time / latitude / longitude koordináták mentén
    összeilleszti.

    Ezután:
      - Kelvin -> Celsius konverzió történik,
      - méter -> milliméter csapadékkonverzió,
      - kiszámítjuk a szélsebességet,
      - pandas DataFrame készül.
    """


    # --------------------------------------------------------
    # Havi mappa
    # --------------------------------------------------------

    # Példa:
    #
    #   era5_monthly_dolomites/2025_01/
    month_dir = (
        MONTHLY_DIR
        / f"{YEAR}_{month:02d}"
    )


    # --------------------------------------------------------
    # Instant NetCDF
    # --------------------------------------------------------

    instant_file = (
        month_dir
        / "data_stream-oper_stepType-instant.nc"
    )


    # --------------------------------------------------------
    # Accumulated NetCDF
    # --------------------------------------------------------

    accum_file = (
        month_dir
        / "data_stream-oper_stepType-accum.nc"
    )


    # --------------------------------------------------------
    # Fájlok meglétének ellenőrzése
    # --------------------------------------------------------

    if not instant_file.exists():

        raise FileNotFoundError(
            f"Hiányzó instant NetCDF: "
            f"{instant_file}"
        )


    if not accum_file.exists():

        raise FileNotFoundError(
            f"Hiányzó accumulated NetCDF: "
            f"{accum_file}"
        )


    # --------------------------------------------------------
    # NetCDF fájlok megnyitása
    # --------------------------------------------------------

    # Instant változók:
    #
    #   t2m
    #   sp
    #   u10
    #   v10
    instant_ds = xr.open_dataset(
        instant_file,
        engine="netcdf4",
    )


    # Accumulated változó:
    #
    #   tp
    accum_ds = xr.open_dataset(
        accum_file,
        engine="netcdf4",
    )


    # --------------------------------------------------------
    # Datasetek összeillesztése
    # --------------------------------------------------------

    # A két dataset azonos:
    #
    #   valid_time
    #   latitude
    #   longitude
    #
    # rácson található,
    # ezért xarray merge használható.
    merged_ds = xr.merge(
        [
            instant_ds,
            accum_ds,
        ],
        compat="override",
    )


    # --------------------------------------------------------
    # DataFrame konverzió
    # --------------------------------------------------------

    # Az xarray tér-idő rácsot
    # táblázatos pandas formára alakítjuk.
    df = (
        merged_ds
        .to_dataframe()
        .reset_index()
    )


    # --------------------------------------------------------
    # Hőmérséklet konverzió
    # --------------------------------------------------------

    # ERA5 t2m egység:
    #
    #   Kelvin
    #
    # Celsius:
    #
    #   °C = K - 273.15
    df["t2m_c"] = (
        df["t2m"]
        - 273.15
    )


    # --------------------------------------------------------
    # Csapadék konverzió
    # --------------------------------------------------------

    # ERA5 total precipitation alapegysége:
    #
    #   méter vízoszlop
    #
    # Milliméter:
    #
    #   1 m = 1000 mm
    df["tp_mm"] = (
        df["tp"]
        * 1000.0
    )


    # --------------------------------------------------------
    # Szélsebesség számítása
    # --------------------------------------------------------

    # A 10 méteres szélsebességet
    # az U és V komponensekből számítjuk:
    #
    #   sqrt(u^2 + v^2)
    df["wind_speed_10m"] = np.sqrt(
        df["u10"] ** 2
        + df["v10"] ** 2
    )


    # --------------------------------------------------------
    # Időbélyeg normalizálása
    # --------------------------------------------------------

    # A valid_time oszlopot
    # egységes UTC datetime formátumra alakítjuk.
    df["valid_time"] = pd.to_datetime(
        df["valid_time"],
        utc=True,
    )


    # --------------------------------------------------------
    # Csak a szükséges Silver oszlopokat tartjuk meg
    # --------------------------------------------------------

    silver_columns = [
        "valid_time",
        "latitude",
        "longitude",
        "t2m_c",
        "sp",
        "u10",
        "v10",
        "wind_speed_10m",
        "tp_mm",
    ]


    df = df[
        silver_columns
    ]


    # --------------------------------------------------------
    # Rendezés
    # --------------------------------------------------------

    # Stabil sorrend:
    #
    #   idő
    #   latitude
    #   longitude
    df = (
        df
        .sort_values(
            by=[
                "valid_time",
                "latitude",
                "longitude",
            ]
        )
        .reset_index(
            drop=True
        )
    )


    # --------------------------------------------------------
    # NetCDF fájlok lezárása
    # --------------------------------------------------------

    # Fontos, hogy minden hónap után
    # felszabadítsuk a fájlhandle-öket és memóriát.
    merged_ds.close()
    instant_ds.close()
    accum_ds.close()


    return df


# ------------------------------------------------------------
# 3. TELJES ÉVES SILVER DATASET KÉSZÍTÉSE
# ------------------------------------------------------------

def create_yearly_silver() -> pd.DataFrame:
    """
    Feldolgozza mind a 12 hónapot,
    majd egyetlen éves Silver DataFrame-be
    fűzi össze őket.
    """


    # Minden havi DataFrame
    # ebbe a listába kerül.
    monthly_frames = []


    # --------------------------------------------------------
    # 12 hónap feldolgozása
    # --------------------------------------------------------

    for month in tqdm(
        range(1, 13),
        desc=f"ERA5 Dolomitok Silver feldolgozás – {YEAR}",
        unit="hónap",
    ):

        # Aktuális hónap feldolgozása.
        month_df = process_month(
            month
        )


        # A havi Silver datasetet
        # hozzáadjuk a listához.
        monthly_frames.append(
            month_df
        )


    # --------------------------------------------------------
    # Havi adatok összefűzése
    # --------------------------------------------------------

    yearly_df = pd.concat(
        monthly_frames,
        ignore_index=True,
    )


    # --------------------------------------------------------
    # Végső rendezés
    # --------------------------------------------------------

    yearly_df = (
        yearly_df
        .sort_values(
            by=[
                "valid_time",
                "latitude",
                "longitude",
            ]
        )
        .reset_index(
            drop=True
        )
    )


    return yearly_df


# ------------------------------------------------------------
# 4. ÉVES SILVER DATASET VALIDÁLÁSA
# ------------------------------------------------------------

def validate_yearly_silver(
    df: pd.DataFrame,
) -> None:
    """
    Ellenőrzi a teljes éves Dolomitok Silver datasetet.

    Vizsgáljuk:
      - napok számát,
      - rácspontok számát,
      - teljes rekordszámot,
      - időintervallumot,
      - hiányzó értékeket,
      - duplikált tér-idő rekordokat.
    """


    # --------------------------------------------------------
    # Várt napok száma
    # --------------------------------------------------------

    expected_days = (
        366
        if calendar.isleap(YEAR)
        else 365
    )


    # --------------------------------------------------------
    # Egyedi napok
    # --------------------------------------------------------

    unique_days = (
        df["valid_time"]
        .dt.date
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
        df[
            [
                "latitude",
                "longitude",
            ]
        ]
        .drop_duplicates()
        .shape[0]
    )


    # A jelenlegi teljes Dolomitok bounding box esetén
    # 5 latitude × 10 longitude = 50 pontot várunk.
    expected_grid_points = 50


    if grid_points != expected_grid_points:

        raise ValueError(
            f"Hibás rácspontszám: "
            f"{grid_points} "
            f"(várt: {expected_grid_points})"
        )


    # --------------------------------------------------------
    # Várt teljes rekordszám
    # --------------------------------------------------------

    expected_rows = (
        expected_days
        * 24
        * expected_grid_points
    )


    if len(df) != expected_rows:

        raise ValueError(
            f"Hibás Silver rekordszám: "
            f"{len(df):,} "
            f"(várt: {expected_rows:,})"
        )


    # --------------------------------------------------------
    # Hiányzó értékek
    # --------------------------------------------------------

    missing_values = (
        df
        .isna()
        .sum()
        .sum()
    )


    if missing_values > 0:

        raise ValueError(
            f"A Silver dataset "
            f"{missing_values} "
            f"hiányzó értéket tartalmaz."
        )


    # --------------------------------------------------------
    # Duplikált tér-idő rekordok
    # --------------------------------------------------------

    duplicate_rows = (
        df
        .duplicated(
            subset=[
                "valid_time",
                "latitude",
                "longitude",
            ]
        )
        .sum()
    )


    if duplicate_rows > 0:

        raise ValueError(
            f"Duplikált Silver rekordok száma: "
            f"{duplicate_rows}"
        )


# ------------------------------------------------------------
# 5. MAIN
# ------------------------------------------------------------

def main() -> None:
    """
    A teljes 2025-ös Dolomitok
    éves Silver pipeline futtatása.
    """


    print()
    print("============================================")
    print(
        f"ERA5 DOLOMITOK ÉVES SILVER – {YEAR}"
    )
    print("============================================")
    print()


    # --------------------------------------------------------
    # Éves dataset elkészítése
    # --------------------------------------------------------

    yearly_df = create_yearly_silver()


    # --------------------------------------------------------
    # Validáció
    # --------------------------------------------------------

    validate_yearly_silver(
        yearly_df
    )


    # --------------------------------------------------------
    # Kimeneti mappa biztosítása
    # --------------------------------------------------------

    YEARLY_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # Parquet mentése
    # --------------------------------------------------------

    yearly_df.to_parquet(
        SILVER_OUTPUT,
        index=False,
    )


    # --------------------------------------------------------
    # Összefoglaló statisztikák
    # --------------------------------------------------------

    unique_days = (
        yearly_df["valid_time"]
        .dt.date
        .nunique()
    )


    grid_points = (
        yearly_df[
            [
                "latitude",
                "longitude",
            ]
        ]
        .drop_duplicates()
        .shape[0]
    )


    # --------------------------------------------------------
    # Kimenet
    # --------------------------------------------------------

    print()
    print("============================================")
    print("DOLOMITOK ÉVES SILVER DATASET ELKÉSZÜLT")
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
        f"Silver sorok száma: "
        f"{len(yearly_df):,}"
    )


    print(
        f"Első időpont: "
        f"{yearly_df['valid_time'].min()}"
    )


    print(
        f"Utolsó időpont: "
        f"{yearly_df['valid_time'].max()}"
    )


    print(
        f"Kimenet: "
        f"{SILVER_OUTPUT}"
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