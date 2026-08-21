# ------------------------------------------------------------
# ERA5 LOKÁLIS NAPI PIPELINE
# ------------------------------------------------------------
# Ez a script a szakdolgozati adatpipeline első működő prototípusa.
#
# Feladata:
#   1. Beolvassa a data/raw mappában lévő ERA5 NetCDF fájlokat.
#   2. Egyesíti az instant és accumulated típusú meteorológiai változókat.
#   3. Táblásított, órás rácspontos Silver adatréteget készít.
#   4. Napi aggregált Gold adatréteget készít.
#   5. Egyszerű grafikonokat generál.
#   6. Markdown futási összefoglalót készít.
#
# Ez még lokális pipeline, de úgy van felépítve, hogy később
# Cloud Storage / BigQuery / Cloud Run irányba bővíthető legyen.
# ------------------------------------------------------------


# Pathlib:
# Modern, objektumorientált fájl- és mappaútvonal-kezelés Pythonban.
from pathlib import Path

# Datetime:
# A log üzenetekhez és időbélyegekhez használjuk.
from datetime import datetime

# Pandas:
# Táblás adatok kezelésére, CSV mentésre és aggregációkra használjuk.
import pandas as pd

# Xarray:
# NetCDF fájlok és többdimenziós meteorológiai adatok kezelésére használjuk.
import xarray as xr

# Matplotlib:
# Egyszerű ellenőrző grafikonok készítésére használjuk.
import matplotlib.pyplot as plt


# ------------------------------------------------------------
# 1. PROJEKT ÚTVONALAK BEÁLLÍTÁSA
# ------------------------------------------------------------

# A BASE_DIR mindig a projekt gyökérmappája lesz.
# Mivel ez a script a scripts/ mappában található,
# a parents[1] eggyel feljebb lép a projekt gyökerébe.
#
# Példa:
#   /home/rolandt/dolomites-cds/scripts/run_daily_pipeline.py
#   BASE_DIR = /home/rolandt/dolomites-cds
BASE_DIR = Path(__file__).resolve().parents[1]

# Nyers bemeneti adatok mappája.
# Ide kerülnek az ERA5 NetCDF fájlok.
RAW_DIR = BASE_DIR / "data" / "raw"

# Feldolgozott adatok mappája.
# Ide kerülnek a Silver és Gold CSV-k.
PROCESSED_DIR = BASE_DIR / "data" / "processed"

# Riportok mappája.
# Ide kerül a futási összefoglaló markdown fájl.
REPORTS_DIR = BASE_DIR / "reports"

# Ábrák mappája.
# Ide kerülnek a PNG grafikonok.
FIGURES_DIR = REPORTS_DIR / "figures"

# Az instant típusú ERA5 NetCDF fájl.
# Ez tartalmazza például:
#   - 2m temperature
#   - surface pressure
#   - 10m u wind component
#   - 10m v wind component
INSTANT_FILE = RAW_DIR / "data_stream-oper_stepType-instant.nc"

# Az accumulated típusú ERA5 NetCDF fájl.
# Ez tartalmazza például:
#   - total precipitation
ACCUM_FILE = RAW_DIR / "data_stream-oper_stepType-accum.nc"

# Silver réteg kimenete:
# órás, rácspontos, táblásított adatok.
SILVER_OUTPUT = PROCESSED_DIR / "silver_era5_hourly_grid.csv"

# Gold réteg kimenete:
# napi szintű aggregált időjárási mutatók.
GOLD_OUTPUT = PROCESSED_DIR / "gold_era5_daily_weather.csv"

# Markdown összefoglaló kimenete.
SUMMARY_OUTPUT = REPORTS_DIR / "pipeline_run_summary.md"


# ------------------------------------------------------------
# 2. LOGOLÓ SEGÉDFÜGGVÉNY
# ------------------------------------------------------------

def log(message: str) -> None:
    """
    Egyszerű logoló függvény.

    Minden pipeline lépésnél kiírjuk, hogy éppen mi történik.
    Ez azért hasznos, mert futás közben jól látható,
    hol tart a pipeline, és hiba esetén könnyebb megtalálni,
    melyik lépésnél állt meg.

    Példa kimenet:
        [16:05:22] 1/6 Bemeneti NetCDF fájlok ellenőrzése...
    """

    # Aktuális helyi idő lekérése óra:perc:másodperc formában.
    now = datetime.now().strftime("%H:%M:%S")

    # flush=True azért kell, hogy a log azonnal megjelenjen,
    # ne csak később, bufferelés után.
    print(f"[{now}] {message}", flush=True)


# ------------------------------------------------------------
# 3. BEMENETI FÁJLOK ELLENŐRZÉSE
# ------------------------------------------------------------

def validate_inputs() -> None:
    """
    Ellenőrzi, hogy a pipeline futásához szükséges nyers
    NetCDF fájlok léteznek-e.

    Ez egy klasszikus pipeline validációs lépés:
    előbb ellenőrizzük a bemenetet, és csak utána kezdünk
    drágább vagy hosszabb feldolgozásba.
    """

    log("1/6 Bemeneti NetCDF fájlok ellenőrzése...")

    # Ellenőrizzük, hogy az instant fájl létezik-e.
    # Ha nem, a pipeline hibával leáll.
    if not INSTANT_FILE.exists():
        raise FileNotFoundError(f"Hiányzó fájl: {INSTANT_FILE}")

    # Ellenőrizzük, hogy az accumulated fájl létezik-e.
    # Ha nem, a pipeline hibával leáll.
    if not ACCUM_FILE.exists():
        raise FileNotFoundError(f"Hiányzó fájl: {ACCUM_FILE}")

    # Ha mindkét fájl megvan, visszajelzést adunk.
    log(f"Instant fájl megvan: {INSTANT_FILE}")
    log(f"Accum fájl megvan: {ACCUM_FILE}")


# ------------------------------------------------------------
# 4. NETCDF FÁJLOK BEOLVASÁSA ÉS EGYESÍTÉSE
# ------------------------------------------------------------

def read_and_merge_netcdf() -> xr.Dataset:
    """
    Beolvassa az instant és accumulated ERA5 NetCDF fájlokat,
    majd egyetlen xarray Dataset objektummá egyesíti őket.

    Miért kell két fájl?
    Az ERA5 export bizonyos változókat külön streamben adhat:
      - instant: adott időpillanathoz tartozó változók
      - accumulated: időszak alatt felhalmozott változók

    Példa:
      - hőmérséklet: instant
      - csapadék: accumulated
    """

    log("2/6 NetCDF fájlok beolvasása xarray segítségével...")

    # Instant NetCDF fájl megnyitása.
    # engine="netcdf4" explicit módon megmondja az xarray-nek,
    # milyen backenddel olvassa a fájlt.
    ds_instant = xr.open_dataset(INSTANT_FILE, engine="netcdf4")

    # Accumulated NetCDF fájl megnyitása.
    ds_accum = xr.open_dataset(ACCUM_FILE, engine="netcdf4")

    # Kiírjuk, milyen meteorológiai változók vannak az instant fájlban.
    # Ez hasznos ellenőrzés és bemutató szempontból is.
    log(f"Instant változók: {list(ds_instant.data_vars)}")

    # Kiírjuk, milyen változók vannak az accumulated fájlban.
    log(f"Accum változók: {list(ds_accum.data_vars)}")

    # Az instant és accumulated datasetek egyesítése.
    #
    # compat="override":
    # Ha vannak azonos koordináták vagy metadata különbségek,
    # akkor az xarray ne akadjon el túl szigorú összevetésen.
    #
    # A mi célunk itt az, hogy a közös idő/lat/lon rácson
    # egy táblába tudjuk hozni a változókat.
    ds = xr.merge([ds_instant, ds_accum], compat="override")

    # Ellenőrzésképp kiírjuk, milyen változók kerültek az egyesített datasetbe.
    log(f"Egyesített változók: {list(ds.data_vars)}")

    return ds


# ------------------------------------------------------------
# 5. SILVER RÉTEG KÉSZÍTÉSE
# ------------------------------------------------------------

def create_silver_hourly_grid(ds: xr.Dataset) -> pd.DataFrame:
    """
    Silver réteg előállítása.

    A Silver réteg célja:
      - a nyers NetCDF adatokat táblás formára alakítani,
      - egységes oszlopneveket és mértékegységeket használni,
      - előállítani az alapvető származtatott meteorológiai változókat.

    Kimenet:
      data/processed/silver_era5_hourly_grid.csv

    Ez órás, rácspontos adatot jelent:
      valid_time + latitude + longitude szinten egy sor.
    """

    log("3/6 Silver réteg készítése: rácspontos órás adatok táblásítása...")

    # Az xarray Dataset többdimenziós szerkezetű:
    # idő x latitude x longitude.
    #
    # A to_dataframe().reset_index() ezt táblává alakítja,
    # ahol minden idő-rácspont kombináció külön sor lesz.
    df = ds.to_dataframe().reset_index()

    # --------------------------------------------------------
    # Feature engineering: hőmérséklet Celsiusban
    # --------------------------------------------------------
    # ERA5-ben a 2m hőmérséklet Kelvinben van.
    # Celsius = Kelvin - 273.15
    df["t2m_c"] = df["t2m"] - 273.15

    # --------------------------------------------------------
    # Feature engineering: csapadék milliméterben
    # --------------------------------------------------------
    # ERA5 total precipitation általában méterben szerepel.
    # Milliméter = méter * 1000
    df["tp_mm"] = df["tp"] * 1000.0

    # --------------------------------------------------------
    # Feature engineering: 10 méteres szélsebesség
    # --------------------------------------------------------
    # Az ERA5 külön adja az U és V szélkomponenst.
    #
    # u10: kelet-nyugati komponens
    # v10: észak-déli komponens
    #
    # A tényleges szélsebesség Pitagorasz alapján:
    # sqrt(u10^2 + v10^2)
    df["wind_speed_10m"] = (df["u10"] ** 2 + df["v10"] ** 2) ** 0.5

    # --------------------------------------------------------
    # Időoszlop egységesítése
    # --------------------------------------------------------
    # Az ERA5 / xarray verziótól függően az időoszlop neve lehet:
    #   - valid_time
    #   - time
    #
    # Itt egységesen valid_time oszlopot akarunk.
    if "valid_time" in df.columns:
        df["valid_time"] = pd.to_datetime(df["valid_time"], utc=True)
    elif "time" in df.columns:
        df["valid_time"] = pd.to_datetime(df["time"], utc=True)
    else:
        raise ValueError("Nem található időoszlop: valid_time vagy time")

    # --------------------------------------------------------
    # Csak a szakmailag fontos oszlopokat tartjuk meg
    # --------------------------------------------------------
    # Így a Silver tábla átláthatóbb lesz,
    # és később könnyebb BigQuery-be tölteni.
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

    # Sorbarendezés:
    # idő szerint, majd rácspont szerint.
    df = df[keep_columns].sort_values(
        ["valid_time", "latitude", "longitude"]
    ).reset_index(drop=True)

    # Biztosítjuk, hogy a processed mappa létezzen.
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    # Silver tábla mentése CSV formátumban.
    # Később ezt töltjük majd Cloud Storage-ba / BigQuery-be.
    df.to_csv(SILVER_OUTPUT, index=False)

    log(f"Silver tábla mentve: {SILVER_OUTPUT}")
    log(f"Silver sorok száma: {len(df):,}")

    return df


# ------------------------------------------------------------
# 6. GOLD RÉTEG KÉSZÍTÉSE
# ------------------------------------------------------------

def create_gold_daily_weather(silver_df: pd.DataFrame) -> pd.DataFrame:
    """
    Gold réteg előállítása.

    A Gold réteg célja:
      - üzleti / elemzési szempontból hasznos aggregált tábla készítése,
      - Looker Studio dashboardhoz könnyen használható adatforma előállítása,
      - későbbi ML feature tábla alapjainak előkészítése.

    Itt napi szintre aggregáljuk az órás, rácspontos adatokat.
    """

    log("4/6 Gold réteg készítése: napi aggregált időjárási mutatók...")

    # Másolatot készítünk, hogy az eredeti Silver DataFrame-et ne módosítsuk.
    df = silver_df.copy()

    # A valid_time időbélyegből külön dátum oszlopot készítünk.
    # Ez lesz a napi aggregáció kulcsa.
    df["date"] = df["valid_time"].dt.date

    # Napi aggregációk:
    # minden napra kiszámoljuk a legfontosabb időjárási mutatókat.
    daily = (
        df.groupby("date", as_index=False)
        .agg(
            # Napi átlaghőmérséklet
            avg_temp_c=("t2m_c", "mean"),

            # Napi minimum hőmérséklet
            min_temp_c=("t2m_c", "min"),

            # Napi maximum hőmérséklet
            max_temp_c=("t2m_c", "max"),

            # Napi átlagos szélsebesség
            avg_wind_speed_10m=("wind_speed_10m", "mean"),

            # Napi maximum szélsebesség
            max_wind_speed_10m=("wind_speed_10m", "max"),

            # Napi átlagos csapadék rácsponti átlag alapján
            avg_precipitation_mm=("tp_mm", "mean"),

            # Napi maximum rácsponti csapadék
            max_precipitation_mm=("tp_mm", "max"),

            # Hány rekordból készült az adott napi aggregáció
            row_count=("valid_time", "count"),
        )
    )

    # Ezeket a numerikus oszlopokat kerekítjük,
    # hogy a CSV, a riport és a dashboard is szebben nézzen ki.
    numeric_cols = [
        "avg_temp_c",
        "min_temp_c",
        "max_temp_c",
        "avg_wind_speed_10m",
        "max_wind_speed_10m",
        "avg_precipitation_mm",
        "max_precipitation_mm",
    ]

    daily[numeric_cols] = daily[numeric_cols].round(3)

    # Gold napi tábla mentése CSV-be.
    daily.to_csv(GOLD_OUTPUT, index=False)

    log(f"Gold tábla mentve: {GOLD_OUTPUT}")
    log(f"Gold napi rekordok száma: {len(daily):,}")

    return daily


# ------------------------------------------------------------
# 7. GRAFIKONOK GENERÁLÁSA
# ------------------------------------------------------------

def generate_figures(daily_df: pd.DataFrame) -> None:
    """
    Egyszerű ellenőrző grafikonokat készít a Gold táblából.

    Ezeket holnap már meg lehet mutatni PPT-ben is,
    később pedig Looker Studio dashboardon ugyanezeket
    BigQuery adatforrásból lehet újraépíteni.
    """

    log("5/6 Grafikonok generálása...")

    # Biztosítjuk, hogy az ábrák mappája létezzen.
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    # Másolatot készítünk, és a date oszlopot datetime típussá alakítjuk,
    # hogy a matplotlib szépen tudja kezelni az idősor tengelyt.
    daily_df = daily_df.copy()
    daily_df["date"] = pd.to_datetime(daily_df["date"])

    # --------------------------------------------------------
    # 1. grafikon: napi átlaghőmérséklet
    # --------------------------------------------------------
    plt.figure(figsize=(10, 5))
    plt.plot(daily_df["date"], daily_df["avg_temp_c"], marker="o")
    plt.title("Napi átlaghőmérséklet – ERA5 Passo Giau demo")
    plt.xlabel("Dátum")
    plt.ylabel("Átlaghőmérséklet (°C)")
    plt.xticks(rotation=35, ha="right")
    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "daily_avg_temperature.png", dpi=160)
    plt.close()

    # --------------------------------------------------------
    # 2. grafikon: napi átlagos csapadék
    # --------------------------------------------------------
    plt.figure(figsize=(10, 5))
    plt.bar(daily_df["date"], daily_df["avg_precipitation_mm"])
    plt.title("Napi átlagos csapadék – ERA5 Passo Giau demo")
    plt.xlabel("Dátum")
    plt.ylabel("Átlagos csapadék (mm)")
    plt.xticks(rotation=35, ha="right")
    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "daily_avg_precipitation.png", dpi=160)
    plt.close()

    # --------------------------------------------------------
    # 3. grafikon: napi átlagos szélsebesség
    # --------------------------------------------------------
    plt.figure(figsize=(10, 5))
    plt.plot(daily_df["date"], daily_df["avg_wind_speed_10m"], marker="o")
    plt.title("Napi átlagos 10m szélsebesség – ERA5 Passo Giau demo")
    plt.xlabel("Dátum")
    plt.ylabel("Szélsebesség (m/s)")
    plt.xticks(rotation=35, ha="right")
    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "daily_avg_wind_speed.png", dpi=160)
    plt.close()

    log(f"Grafikonok mentve ide: {FIGURES_DIR}")


# ------------------------------------------------------------
# 8. FUTÁSI ÖSSZEFOGLALÓ KÉSZÍTÉSE
# ------------------------------------------------------------

def write_summary_report(silver_df: pd.DataFrame, gold_df: pd.DataFrame) -> None:
    """
    Markdown formátumú pipeline futási összefoglalót készít.

    Ez azért hasznos, mert:
      - dokumentálja, mit csinált a pipeline,
      - tartalmazza a fő eredménymutatókat,
      - könnyen bemutatható a konzulensnek / PPT-ben,
      - később akár automatikus futási riportként is használható.
    """

    log("6/6 Pipeline futási összefoglaló készítése...")

    # A teljes feldolgozott időintervallum kezdete.
    min_time = silver_df["valid_time"].min()

    # A teljes feldolgozott időintervallum vége.
    max_time = silver_df["valid_time"].max()

    # Egyedi rácspontok száma.
    # Ez latitude + longitude kombinációkból számolódik.
    grid_points = silver_df[["latitude", "longitude"]].drop_duplicates().shape[0]

    # Markdown riport tartalma.
    # Ez egy sima szöveges .md fájl lesz.
    summary = f"""# ERA5 lokális napi pipeline – futási összefoglaló

## Pipeline célja

Ez a prototípus azt demonstrálja, hogy az ERA5 NetCDF forrásadatokból
automatikusan előállítható egy elemzésre és későbbi BigQuery / ML feldolgozásra alkalmas adatkészlet.

## Pipeline lépések

1. Bemeneti NetCDF fájlok ellenőrzése
2. Instant és accumulated ERA5 változók beolvasása
3. Silver órás rácspontos tábla előállítása
4. Gold napi aggregált időjárási tábla előállítása
5. Grafikonok generálása
6. Futási összefoglaló készítése

## Fő eredmények

| Mutató | Érték |
|---|---:|
| Időintervallum kezdete | {min_time} |
| Időintervallum vége | {max_time} |
| Rácspontok száma | {grid_points} |
| Silver sorok száma | {len(silver_df)} |
| Gold napi rekordok száma | {len(gold_df)} |
| Átlaghőmérséklet minimuma | {gold_df["avg_temp_c"].min():.2f} °C |
| Átlaghőmérséklet maximuma | {gold_df["avg_temp_c"].max():.2f} °C |
| Legnagyobb napi átlagos szélsebesség | {gold_df["avg_wind_speed_10m"].max():.2f} m/s |
| Legnagyobb napi átlagos csapadék | {gold_df["avg_precipitation_mm"].max():.3f} mm |

## Kimeneti fájlok

- `data/processed/silver_era5_hourly_grid.csv`
- `data/processed/gold_era5_daily_weather.csv`
- `reports/figures/daily_avg_temperature.png`
- `reports/figures/daily_avg_precipitation.png`
- `reports/figures/daily_avg_wind_speed.png`

## Következő lépés

A következő fejlesztési lépés a Gold és Silver táblák feltöltése Google Cloud Storage-ba,
majd BigQuery-be. Ezzel a lokális prototípusból GCP-alapú adatpipeline lesz.
"""

    # Biztosítjuk, hogy a reports mappa létezik.
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    # A markdown riport mentése.
    SUMMARY_OUTPUT.write_text(summary, encoding="utf-8")

    log(f"Futási összefoglaló mentve: {SUMMARY_OUTPUT}")


# ------------------------------------------------------------
# 9. MAIN PIPELINE ORCHESTRÁCIÓ
# ------------------------------------------------------------

def main() -> None:
    """
    A teljes pipeline futását vezérlő főfüggvény.

    Itt látszik a pipeline logikai sorrendje:
      1. input validáció
      2. NetCDF beolvasás
      3. Silver réteg
      4. Gold réteg
      5. grafikonok
      6. riport
    """

    log("ERA5 lokális napi pipeline indítása...")

    # 1. Ellenőrizzük, hogy megvannak-e a bemeneti fájlok.
    validate_inputs()

    # 2. Beolvassuk és egyesítjük az ERA5 NetCDF állományokat.
    ds = read_and_merge_netcdf()

    # 3. Elkészítjük a Silver órás, rácspontos táblát.
    silver_df = create_silver_hourly_grid(ds)

    # 4. Elkészítjük a Gold napi aggregált táblát.
    gold_df = create_gold_daily_weather(silver_df)

    # 5. Elkészítjük a bemutatható ellenőrző grafikonokat.
    generate_figures(gold_df)

    # 6. Elkészítjük a markdown futási összefoglalót.
    write_summary_report(silver_df, gold_df)

    log("Pipeline sikeresen lefutott.")


# ------------------------------------------------------------
# 10. SCRIPT BELÉPÉSI PONT
# ------------------------------------------------------------

# Ez biztosítja, hogy a main() csak akkor fusson le,
# ha közvetlenül ezt a fájlt indítjuk:
#
#   python scripts/run_daily_pipeline.py
#
# Ha később importálnánk ezt a fájlt másik modulból,
# akkor a main() nem indulna el automatikusan.
if __name__ == "__main__":
    main()