# ------------------------------------------------------------
# ERA5 ÉVES SILVER DATASET KÉSZÍTÉSE – PASSO GIAU / DOLOMITOK
# ------------------------------------------------------------
#
# Ez a script a korábban hónaponként letöltött ERA5 NetCDF
# állományokat egyetlen éves Silver adatkészletté egyesíti.
#
# Bemeneti struktúra:
#
#   era5_monthly/
#       2025_01/
#           data_stream-oper_stepType-instant.nc
#           data_stream-oper_stepType-accum.nc
#       2025_02/
#           ...
#       ...
#       2025_12/
#
# Kimenet:
#
#   data/processed/yearly/
#       silver_era5_hourly_grid_2025.parquet
#
# A várható 2025-ös méret:
#
#   365 nap
#   × 24 óra
#   × 25 ERA5 rácspont
#   = 219 000 Silver rekord
#
# ------------------------------------------------------------


# Pathlib:
# Modern fájl- és mappaútvonal-kezeléshez használjuk.
from pathlib import Path

# Pandas:
# Táblás adatok kezelésére és az éves dataset összeállítására használjuk.
import pandas as pd

# Xarray:
# A többdimenziós ERA5 NetCDF állományok beolvasására használjuk.
import xarray as xr

# tqdm:
# A 12 hónapos feldolgozás előrehaladását mutatja.
from tqdm import tqdm


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------

# A feldolgozandó év.
YEAR = 2025

# A havi ERA5 NetCDF könyvtárak gyökérmappája.
MONTHLY_DIR = Path("era5_monthly")

# Az éves feldolgozott adatok célmappája.
OUTPUT_DIR = Path("data/processed/yearly")

# Az éves Silver Parquet fájl neve.
SILVER_OUTPUT = (
    OUTPUT_DIR
    / f"silver_era5_hourly_grid_{YEAR}.parquet"
)


# ------------------------------------------------------------
# 2. EGY HÓNAP FELDOLGOZÁSA
# ------------------------------------------------------------

def process_month(month: int) -> pd.DataFrame:
    """
    Egyetlen hónap ERA5 NetCDF fájljait dolgozza fel.

    A függvény:

      1. Megkeresi az instant NetCDF fájlt.
      2. Megkeresi az accumulated NetCDF fájlt.
      3. Beolvassa őket xarray segítségével.
      4. Egyesíti a két datasetet.
      5. Táblás pandas DataFrame-et készít.
      6. Elvégzi az alapvető feature engineeringet.
      7. Visszaadja a havi Silver DataFrame-et.

    A függvény itt még nem ment fájlt.
    Az éves script később fűzi össze a 12 havi eredményt.
    """

    # --------------------------------------------------------
    # Havi mappa meghatározása
    # --------------------------------------------------------

    # Példa:
    #
    #   era5_monthly/2025_01
    month_dir = (
        MONTHLY_DIR
        / f"{YEAR}_{month:02d}"
    )


    # --------------------------------------------------------
    # Bemeneti NetCDF fájlok
    # --------------------------------------------------------

    # Instant típusú ERA5 állomány.
    #
    # Többek között:
    #   - t2m
    #   - sp
    #   - u10
    #   - v10
    instant_file = (
        month_dir
        / "data_stream-oper_stepType-instant.nc"
    )

    # Accumulated típusú ERA5 állomány.
    #
    # Jelenleg:
    #   - tp
    accum_file = (
        month_dir
        / "data_stream-oper_stepType-accum.nc"
    )


    # --------------------------------------------------------
    # Bemeneti fájlok ellenőrzése
    # --------------------------------------------------------

    # Ha az instant fájl hiányzik,
    # a feldolgozást azonnal leállítjuk.
    if not instant_file.exists():
        raise FileNotFoundError(
            f"Hiányzó instant fájl: {instant_file}"
        )

    # Ha az accumulated fájl hiányzik,
    # a feldolgozást szintén leállítjuk.
    if not accum_file.exists():
        raise FileNotFoundError(
            f"Hiányzó accumulated fájl: {accum_file}"
        )


    # --------------------------------------------------------
    # NetCDF fájlok beolvasása
    # --------------------------------------------------------

    # Instant ERA5 dataset megnyitása.
    ds_instant = xr.open_dataset(
        instant_file,
        engine="netcdf4",
    )

    # Accumulated ERA5 dataset megnyitása.
    ds_accum = xr.open_dataset(
        accum_file,
        engine="netcdf4",
    )


    # --------------------------------------------------------
    # Datasetek egyesítése
    # --------------------------------------------------------

    # Az instant és accumulated változókat
    # egyetlen közös xarray Dataset objektumba hozzuk.
    #
    # compat="override":
    # megengedi az olyan kisebb metadata eltéréseket,
    # amelyek a tényleges koordináták és adatok szempontjából
    # nem okoznak problémát.
    ds = xr.merge(
        [
            ds_instant,
            ds_accum,
        ],
        compat="override",
    )


    # --------------------------------------------------------
    # Xarray -> pandas DataFrame
    # --------------------------------------------------------

    # Az ERA5 többdimenziós struktúrája:
    #
    #   idő × latitude × longitude
    #
    # Ezt táblás formára alakítjuk,
    # ahol minden idő-rácspont kombináció külön sor.
    df = (
        ds
        .to_dataframe()
        .reset_index()
    )


    # --------------------------------------------------------
    # Feature engineering: hőmérséklet
    # --------------------------------------------------------

    # Az ERA5 t2m Kelvinben van.
    #
    # Celsius = Kelvin - 273.15
    df["t2m_c"] = (
        df["t2m"] - 273.15
    )


    # --------------------------------------------------------
    # Feature engineering: csapadék
    # --------------------------------------------------------

    # Az ERA5 total precipitation méterben van.
    #
    # Milliméter = méter × 1000
    df["tp_mm"] = (
        df["tp"] * 1000.0
    )


    # --------------------------------------------------------
    # Feature engineering: szélsebesség
    # --------------------------------------------------------

    # Az ERA5 külön tárolja:
    #
    #   u10 = kelet-nyugati szélkomponens
    #   v10 = észak-déli szélkomponens
    #
    # A tényleges szélsebesség:
    #
    #   sqrt(u10² + v10²)
    df["wind_speed_10m"] = (
        df["u10"] ** 2
        + df["v10"] ** 2
    ) ** 0.5


    # --------------------------------------------------------
    # Időoszlop egységesítése
    # --------------------------------------------------------

    # Az ERA5 jelenlegi fájljainkban
    # valid_time időkoordinátát használ.
    #
    # UTC pandas datetime formátummá alakítjuk.
    df["valid_time"] = pd.to_datetime(
        df["valid_time"],
        utc=True,
    )


    # --------------------------------------------------------
    # Silver oszlopok kiválasztása
    # --------------------------------------------------------

    # Csak azokat az oszlopokat tartjuk meg,
    # amelyek a későbbi analitika,
    # BigQuery és ML szempontjából fontosak.
    keep_columns = [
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

    # Oszlopok kiválasztása és sorbarendezés.
    df = (
        df[keep_columns]
        .sort_values(
            [
                "valid_time",
                "latitude",
                "longitude",
            ]
        )
        .reset_index(drop=True)
    )


    # --------------------------------------------------------
    # NetCDF fájlok bezárása
    # --------------------------------------------------------

    # Explicit módon bezárjuk a dataseteket,
    # hogy hosszabb, többhónapos futásnál
    # ne maradjanak feleslegesen nyitott fájlok.
    ds_instant.close()
    ds_accum.close()


    # A havi Silver DataFrame visszaadása.
    return df


# ------------------------------------------------------------
# 3. TELJES ÉV FELDOLGOZÁSA
# ------------------------------------------------------------

def main() -> None:
    """
    Feldolgozza az év mind a 12 hónapját,
    majd egyetlen éves Silver datasetet készít.
    """

    print()
    print("============================================")
    print(f"ERA5 éves Silver feldolgozás – {YEAR}")
    print("============================================")
    print()


    # --------------------------------------------------------
    # Havi DataFrame-ek tárolása
    # --------------------------------------------------------

    # Ebbe a listába kerül a 12 havi Silver DataFrame.
    monthly_frames = []


    # --------------------------------------------------------
    # Január -> december feldolgozás
    # --------------------------------------------------------

    # A tqdm progress bar megmutatja,
    # hogy a 12 hónapból hol tartunk.
    for month in tqdm(
        range(1, 13),
        desc=f"ERA5 {YEAR} feldolgozás",
        unit="hónap",
    ):

        # Az aktuális hónap feldolgozása.
        month_df = process_month(
            month
        )

        # A havi DataFrame hozzáadása
        # az éves listához.
        monthly_frames.append(
            month_df
        )


    # --------------------------------------------------------
    # 12 havi dataset összefűzése
    # --------------------------------------------------------

    # A havi DataFrame-eket
    # egyetlen éves DataFrame-é fűzzük.
    yearly_df = pd.concat(
        monthly_frames,
        ignore_index=True,
    )


    # --------------------------------------------------------
    # Éves adatok rendezése
    # --------------------------------------------------------

    # Biztonság kedvéért az egész éves datasetet
    # újra idő és rácspont szerint rendezzük.
    yearly_df = (
        yearly_df
        .sort_values(
            [
                "valid_time",
                "latitude",
                "longitude",
            ]
        )
        .reset_index(drop=True)
    )


    # --------------------------------------------------------
    # Output mappa létrehozása
    # --------------------------------------------------------

    # Ha még nem létezik a yearly mappa,
    # automatikusan létrehozzuk.
    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # Éves Silver Parquet mentése
    # --------------------------------------------------------

    # A Parquet formátum előnye a CSV-hez képest:
    #
    #   - kisebb fájlméret,
    #   - gyorsabb olvasás,
    #   - megőrzi az adattípusokat,
    #   - BigQuery / Data Engineering környezetben
    #     sokkal természetesebb formátum.
    yearly_df.to_parquet(
        SILVER_OUTPUT,
        index=False,
    )


    # --------------------------------------------------------
    # Ellenőrző statisztikák
    # --------------------------------------------------------

    # Egyedi napok száma.
    unique_days = (
        yearly_df["valid_time"]
        .dt.date
        .nunique()
    )

    # Egyedi rácspontok száma.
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
    # Futási eredmény kiírása
    # --------------------------------------------------------

    print()
    print("============================================")
    print("ÉVES SILVER DATASET ELKÉSZÜLT")
    print("============================================")

    print(
        f"Év: {YEAR}"
    )

    print(
        f"Napok száma: {unique_days}"
    )

    print(
        f"Rácspontok száma: {grid_points}"
    )

    print(
        f"Silver sorok száma: {len(yearly_df):,}"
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
        f"Kimenet: {SILVER_OUTPUT}"
    )

    print("============================================")
    print()


# ------------------------------------------------------------
# 4. SCRIPT BELÉPÉSI PONT
# ------------------------------------------------------------

# A main() csak akkor fut le,
# ha ezt a scriptet közvetlenül indítjuk.
if __name__ == "__main__":
    main()