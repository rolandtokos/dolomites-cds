# ------------------------------------------------------------
# ERA5 HÓNAPONKÉNTI LETÖLTŐ SCRIPT – PASSO GIAU / DOLOMITOK
# ------------------------------------------------------------
#
# Ez a script a Copernicus Climate Data Store API segítségével
# ERA5 single-level meteorológiai adatokat tölt le.
#
# A letöltés havi bontásban történik azért, hogy:
#   - ne legyen túl nagy egyetlen CDS API kérés,
#   - elkerüljük a "cost limits exceeded" hibát,
#   - a letöltések könnyebben újrafuttathatók legyenek,
#   - később több év feldolgozása is egyszerűbb legyen.
#
# Minden hónap külön ZIP fájlba kerül, majd a script
# automatikusan kicsomagolja a NetCDF fájlokat.
#
# Példa letöltött ZIP:
#
#   downloads/era5_passogiau_2025_01.zip
#
# Példa kicsomagolt havi mappa:
#
#   era5_monthly/2025_01/
#       data_stream-oper_stepType-instant.nc
#       data_stream-oper_stepType-accum.nc
#
# A tqdm kétféle előrehaladást mutat:
#
#   1. teljes éves progress:
#      hány hónap készült már el a 12-ből
#
#   2. aktuális CDS kérés:
#      mennyi ideje fut az aktuális havi Copernicus feldolgozás
#
# FONTOS:
# A CDS API nem ad megbízható százalékos készültséget
# egy futó requesthez, ezért a havi feldolgozásnál
# valódi eltelt időt mutatunk, nem becsült százalékot.
#
# ------------------------------------------------------------


# cdsapi:
# A Copernicus Climate Data Store API Python klienskönyvtára.
import cdsapi

# Calendar:
# Segítségével meghatározzuk,
# hogy egy adott hónap hány napos.
import calendar

# Pathlib:
# Modern fájl- és mappaútvonal-kezeléshez használjuk.
from pathlib import Path

# ZipFile:
# A Copernicus által visszaadott ZIP archívumok
# automatikus kicsomagolásához használjuk.
from zipfile import ZipFile

# ThreadPoolExecutor:
# A blokkoló CDS letöltést külön szálban futtatjuk.
#
# Erre azért van szükség, hogy közben a fő program
# tovább tudja frissíteni a tqdm elapsed-time kijelzését.
from concurrent.futures import ThreadPoolExecutor

# Time:
# Az aktuális request futása közben rövid várakozásokat végzünk,
# hogy másodpercenként frissíthessük az elapsed-time kijelzést.
import time

# Logging:
# A CDS kliens saját INFO üzeneteit lecsendesítjük,
# hogy ne törjék szét a tqdm progress bart.
#
# A valódi hibák ettől még kivételként megjelennek.
import logging

# tqdm:
# Progress bar és futási állapot megjelenítésére használjuk.
from tqdm import tqdm


# ------------------------------------------------------------
# 1. LOGOLÁS BEÁLLÍTÁSA
# ------------------------------------------------------------

# A Copernicus / ECMWF kliens normál esetben ilyen sorokat ír ki:
#
#   status has been updated to accepted
#   status has been updated to running
#   status has been updated to successful
#
# Ezek hasznosak, de a tqdm progress bart vizuálisan szétszedik.
#
# Ezért az INFO szintű ECMWF/CDS logokat kikapcsoljuk.
logging.getLogger("ecmwf").setLevel(logging.WARNING)
logging.getLogger("ecmwf.datastores").setLevel(logging.WARNING)
logging.getLogger("cdsapi").setLevel(logging.WARNING)


# ------------------------------------------------------------
# 2. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------

# A letöltendő év.
YEAR = 2025

# A Copernicus ERA5 single-level dataset neve.
DATASET = "reanalysis-era5-single-levels"

# A letöltött ZIP fájlok mappája.
#
# Ha a mappa még nem létezik,
# a script automatikusan létrehozza.
DOWNLOAD_DIR = Path("downloads")

# A kicsomagolt havi NetCDF fájlok gyökérmappája.
#
# Minden hónap külön alkönyvtárat kap:
#
#   era5_monthly/2025_01/
#   era5_monthly/2025_02/
#   ...
MONTHLY_DIR = Path("era5_monthly")


# ------------------------------------------------------------
# 3. MAPPÁK LÉTREHOZÁSA
# ------------------------------------------------------------

# A letöltési mappa létrehozása,
# ha még nem létezik.
DOWNLOAD_DIR.mkdir(
    parents=True,
    exist_ok=True,
)

# A havi NetCDF mappa létrehozása,
# ha még nem létezik.
MONTHLY_DIR.mkdir(
    parents=True,
    exist_ok=True,
)


# ------------------------------------------------------------
# 4. CDS API KLIENS LÉTREHOZÁSA
# ------------------------------------------------------------

# CDS API kliens példány létrehozása.
#
# Ez a ~/.cdsapirc konfiguráció alapján
# automatikusan hitelesíti a felhasználót.
client = cdsapi.Client()


# ------------------------------------------------------------
# 5. LETÖLTENDŐ METEOROLÓGIAI VÁLTOZÓK
# ------------------------------------------------------------

# Ezek ugyanazok a változók,
# amelyeket a jelenlegi Silver / Gold pipeline már kezel.
VARIABLES = [

    # 2 méteres levegőhőmérséklet.
    "2m_temperature",

    # Teljes csapadékmennyiség.
    "total_precipitation",

    # Felszíni légnyomás.
    "surface_pressure",

    # 10 méteres szél U komponense.
    "10m_u_component_of_wind",

    # 10 méteres szél V komponense.
    "10m_v_component_of_wind",
]


# ------------------------------------------------------------
# 6. VIZSGÁLT FÖLDRAJZI TERÜLET
# ------------------------------------------------------------

# ERA5 bounding box:
#
# [North, West, South, East]
#
# Ez a Passo Giau / Dolomitok körüli terület.
AREA = [
    47.0,   # North
    11.5,   # West
    46.0,   # South
    12.7,   # East
]


# ------------------------------------------------------------
# 7. ÓRÁS IDŐPONTOK
# ------------------------------------------------------------

# Minden nap mind a 24 óráját lekérjük.
#
# Eredmény:
#
#   00:00
#   01:00
#   ...
#   23:00
TIMES = [
    f"{hour:02d}:00"
    for hour in range(24)
]


# ------------------------------------------------------------
# 8. ZIP KICSOMAGOLÓ SEGÉDFÜGGVÉNY
# ------------------------------------------------------------

def extract_month(
    zip_file: Path,
    month_dir: Path,
) -> None:
    """
    Kicsomagolja az adott havi Copernicus ZIP fájlt.

    A havi mappában tipikusan két NetCDF állomány keletkezik:

      - data_stream-oper_stepType-instant.nc
      - data_stream-oper_stepType-accum.nc
    """

    # A havi célmappa létrehozása,
    # ha még nem létezik.
    month_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    # ZIP archívum megnyitása olvasásra.
    with ZipFile(
        zip_file,
        "r",
    ) as zip_ref:

        # Az összes fájl kicsomagolása
        # az adott havi könyvtárba.
        zip_ref.extractall(
            month_dir
        )


# ------------------------------------------------------------
# 9. CDS LETÖLTÉS ELAPSED-TIME KIJELZÉSSEL
# ------------------------------------------------------------

def retrieve_with_progress(
    dataset: str,
    request: dict,
    output_file: Path,
    year: int,
    month: int,
) -> None:
    """
    Elindítja a CDS API letöltést külön szálban.

    Amíg a Copernicus feldolgozza a requestet,
    a fő szál másodpercenként frissít egy tqdm sort.

    Ez például így néz ki:

        2025-02 | Copernicus feldolgozás | eltelt idő: 00:01:42

    FONTOS:
    ez nem százalékos készültség.

    A CDS API jelenleg nem ad pontos progress százalékot
    az accepted/running requesthez.

    Ezért a tényleges eltelt időt mutatjuk.
    """

    # Egyetlen háttérszálat használunk,
    # mert egyszerre csak egy havi request fut.
    with ThreadPoolExecutor(
        max_workers=1
    ) as executor:

        # A blokkoló client.retrieve() hívást
        # háttérszálban indítjuk el.
        future = executor.submit(
            client.retrieve,
            dataset,
            request,
            str(output_file),
        )

        # Belső tqdm kijelző létrehozása.
        #
        # total=None:
        # nincs értelmes százalékos maximum,
        # mert a CDS nem közli a teljes munka mennyiségét.
        #
        # bar_format:
        # csak az aktuális hónapot és az eltelt időt mutatjuk.
        with tqdm(
            total=None,
            desc=(
                f"{year}-{month:02d} "
                f"| Copernicus feldolgozás"
            ),
            bar_format=(
                "{desc} | "
                "eltelt idő: {elapsed}"
            ),
            position=1,
            leave=False,
        ) as request_progress:

            # Amíg a háttérben futó CDS request nem készült el,
            # másodpercenként frissítjük az elapsed-time kijelzést.
            while not future.done():

                # Egy másodperc várakozás.
                time.sleep(1)

                # A tqdm update hatására
                # frissül az eltelt idő kijelzése.
                request_progress.update(1)

        # Ha a háttérszál hibával állt le,
        # future.result() itt újra feldobja a kivételt.
        #
        # Ha minden rendben volt,
        # egyszerűen továbblépünk.
        future.result()


# ------------------------------------------------------------
# 10. HÓNAPONKÉNTI LETÖLTÉS
# ------------------------------------------------------------

# A külső tqdm progress bar megmutatja,
# hogy a teljes év 12 hónapjából mennyi készült már el.
#
# Példa:
#
# ERA5 2025 letöltés: 42% | 5/12 hónap
for month in tqdm(
    range(1, 13),
    desc=f"ERA5 {YEAR} letöltés",
    unit="hónap",
    position=0,
):

    # --------------------------------------------------------
    # Az aktuális hónap utolsó napjának meghatározása
    # --------------------------------------------------------

    # calendar.monthrange() visszaadja:
    #
    #   (a hónap első napjának weekday-je, napok száma)
    #
    # Minket a második érték érdekel.
    last_day = calendar.monthrange(
        YEAR,
        month,
    )[1]


    # --------------------------------------------------------
    # Dátumtartomány elkészítése
    # --------------------------------------------------------

    # Példa januárra:
    #
    #   2025-01-01/2025-01-31
    date_range = (
        f"{YEAR}-{month:02d}-01/"
        f"{YEAR}-{month:02d}-{last_day:02d}"
    )


    # --------------------------------------------------------
    # Kimeneti ZIP fájl neve
    # --------------------------------------------------------

    # Példa:
    #
    #   downloads/era5_passogiau_2025_01.zip
    zip_file = DOWNLOAD_DIR / (
        f"era5_passogiau_{YEAR}_{month:02d}.zip"
    )


    # --------------------------------------------------------
    # Havi kicsomagolási mappa
    # --------------------------------------------------------

    # Példa:
    #
    #   era5_monthly/2025_01/
    month_dir = MONTHLY_DIR / (
        f"{YEAR}_{month:02d}"
    )


    # --------------------------------------------------------
    # Elvárt havi NetCDF fájlok
    # --------------------------------------------------------

    # Instant típusú ERA5 változók:
    #
    #   t2m
    #   sp
    #   u10
    #   v10
    instant_file = (
        month_dir
        / "data_stream-oper_stepType-instant.nc"
    )

    # Accumulated típusú ERA5 változók:
    #
    #   tp
    accum_file = (
        month_dir
        / "data_stream-oper_stepType-accum.nc"
    )


    # --------------------------------------------------------
    # Ellenőrzés:
    # a hónap már teljesen ki van-e csomagolva
    # --------------------------------------------------------

    # Ha mindkét NetCDF fájl már létezik,
    # akkor az adott hónapot teljesen késznek tekintjük.
    if (
        instant_file.exists()
        and accum_file.exists()
    ):

        tqdm.write(
            f"[SKIP] {YEAR}-{month:02d} "
            f"már ki van csomagolva."
        )

        continue


    # --------------------------------------------------------
    # Ellenőrzés:
    # ZIP már megvan, de még nincs kicsomagolva
    # --------------------------------------------------------

    if zip_file.exists():

        tqdm.write(
            f"[EXTRACT] Már letöltve: {zip_file}"
        )

        # A meglévő ZIP kicsomagolása.
        extract_month(
            zip_file,
            month_dir,
        )

        tqdm.write(
            f"[OK] {YEAR}-{month:02d} "
            f"kicsomagolva: {month_dir}"
        )

        continue


    # --------------------------------------------------------
    # CDS API request összeállítása
    # --------------------------------------------------------

    request = {

        # ERA5 reanalysis terméktípus.
        "product_type": "reanalysis",

        # Letöltendő meteorológiai változók.
        "variable": VARIABLES,

        # Aktuális hónap teljes dátumtartománya.
        "date": date_range,

        # Minden nap minden órája.
        "time": TIMES,

        # Passo Giau / Dolomitok bounding box.
        "area": AREA,

        # NetCDF adatformátumot kérünk.
        "data_format": "netcdf",
    }


    # --------------------------------------------------------
    # Letöltés indítása
    # --------------------------------------------------------

    tqdm.write(
        f"[START] {YEAR}-{month:02d}"
    )

    tqdm.write(
        f"        Dátumtartomány: {date_range}"
    )

    tqdm.write(
        f"        Kimenet: {zip_file}"
    )


    # --------------------------------------------------------
    # CDS request futtatása elapsed-time kijelzéssel
    # --------------------------------------------------------

    retrieve_with_progress(
        DATASET,
        request,
        zip_file,
        YEAR,
        month,
    )


    # --------------------------------------------------------
    # Sikeres letöltés visszajelzés
    # --------------------------------------------------------

    tqdm.write(
        f"[OK] {YEAR}-{month:02d} "
        f"letöltve: {zip_file}"
    )


    # --------------------------------------------------------
    # ZIP automatikus kicsomagolása
    # --------------------------------------------------------

    tqdm.write(
        f"[EXTRACT] {YEAR}-{month:02d} "
        f"kicsomagolása..."
    )

    extract_month(
        zip_file,
        month_dir,
    )


    # --------------------------------------------------------
    # Kicsomagolás ellenőrzése
    # --------------------------------------------------------

    # Ellenőrizzük,
    # hogy a pipeline számára szükséges mindkét fájl létrejött-e.
    if not instant_file.exists():

        raise FileNotFoundError(
            f"Kicsomagolás után hiányzik: "
            f"{instant_file}"
        )

    if not accum_file.exists():

        raise FileNotFoundError(
            f"Kicsomagolás után hiányzik: "
            f"{accum_file}"
        )


    # --------------------------------------------------------
    # Havi folyamat sikeres
    # --------------------------------------------------------

    tqdm.write(
        f"[READY] {YEAR}-{month:02d} "
        f"feldolgozásra kész: {month_dir}"
    )


# ------------------------------------------------------------
# 11. TELJES ÉVES LETÖLTÉS VÉGE
# ------------------------------------------------------------

print()

print("============================================")

print(
    f"ERA5 havi letöltések befejezve – {YEAR}"
)

print(
    f"Havi NetCDF mappák: {MONTHLY_DIR}"
)

print("============================================")