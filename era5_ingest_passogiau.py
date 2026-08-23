# ------------------------------------------------------------
# ERA5 HÓNAPONKÉNTI LETÖLTŐ SCRIPT – TELJES DOLOMITOK RÉGIÓ
# ------------------------------------------------------------
#
# Ez a script a Copernicus Climate Data Store API segítségével
# ERA5 single-level meteorológiai adatokat tölt le.
#
# A cél most már nem csak a korábbi Passo Giau körüli
# kisebb tesztterület, hanem a tágabb Dolomitok régió.
#
#
# FONTOS:
#
# A korábbi tesztadatokat NEM írjuk felül.
#
# Régi tesztadatok:
#
#   downloads/
#   era5_monthly/
#
# Új teljes Dolomitok adatok:
#
#   downloads_dolomites/
#   era5_monthly_dolomites/
#
#
# A letöltés havi bontásban történik azért, hogy:
#
#   - ne legyen túl nagy egyetlen CDS API kérés,
#   - elkerüljük a "cost limits exceeded" hibát,
#   - a letöltések könnyebben újrafuttathatók legyenek,
#   - megszakadás után ne kelljen az egész évet újrakezdeni,
#   - később több év feldolgozása is egyszerűbb legyen.
#
#
# Minden hónap külön ZIP fájlba kerül,
# majd a script automatikusan kicsomagolja
# a NetCDF fájlokat.
#
#
# Példa letöltött ZIP:
#
#   downloads_dolomites/
#       era5_dolomites_2025_01.zip
#
#
# Példa kicsomagolt havi mappa:
#
#   era5_monthly_dolomites/
#       2025_01/
#           data_stream-oper_stepType-instant.nc
#           data_stream-oper_stepType-accum.nc
#
#
# A tqdm kétféle előrehaladást mutat:
#
#   1. havi progress:
#      hány kiválasztott hónap készült már el
#
#   2. aktuális CDS kérés:
#      mennyi ideje fut az aktuális havi
#      Copernicus feldolgozás
#
#
# FONTOS:
#
# A CDS API nem ad megbízható százalékos készültséget
# egy futó requesthez.
#
# Ezért az aktuális havi feldolgozásnál
# valódi eltelt időt mutatunk,
# nem kitalált százalékos progress értéket.
#
#
# TESZTÜZEM:
#
# Egyelőre csak 2025 JANUÁRJÁT töltjük le:
#
#   MONTHS = [1]
#
# Ha ez sikeresen letöltődik és validáljuk,
# később ezt egyszerűen átállítjuk:
#
#   MONTHS = list(range(1, 13))
#
# és ezzel letölthető lesz a teljes 2025-ös év.
#
# ------------------------------------------------------------


# ------------------------------------------------------------
# IMPORTOK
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
# A blokkoló CDS letöltést külön háttérszálban futtatjuk.
#
# Erre azért van szükség,
# hogy közben a fő program tovább tudja
# frissíteni a tqdm elapsed-time kijelzését.
from concurrent.futures import ThreadPoolExecutor


# Time:
# Az aktuális CDS request futása közben
# rövid várakozásokat végzünk.
#
# Így másodpercenként frissíthetjük
# az elapsed-time kijelzést.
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

# A Copernicus / ECMWF kliens normál esetben
# például ilyen sorokat írhat ki:
#
#   status has been updated to accepted
#   status has been updated to running
#   status has been updated to successful
#
# Ezek hasznosak lehetnek,
# de a tqdm progress bart vizuálisan szétszedik.
#
# Ezért az INFO szintű ECMWF/CDS logokat
# megpróbáljuk kikapcsolni.
logging.getLogger(
    "ecmwf"
).setLevel(
    logging.WARNING
)

logging.getLogger(
    "ecmwf.datastores"
).setLevel(
    logging.WARNING
)

logging.getLogger(
    "cdsapi"
).setLevel(
    logging.WARNING
)


# ------------------------------------------------------------
# 2. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------


# ------------------------------------------------------------
# Feldolgozandó év
# ------------------------------------------------------------

YEAR = 2025


# ------------------------------------------------------------
# Letöltendő hónapok
# ------------------------------------------------------------

# TESZTÜZEM:
#
# Egyelőre csak januárt töltjük le.
#
# Így ellenőrizni tudjuk:
#
#   - elfogadja-e a CDS az új bounding boxot,
#   - mekkora fájlokat kapunk,
#   - hány ERA5 rácspont keletkezik,
#   - működik-e vele a jelenlegi pipeline.
#
# Ha minden rendben van,
# később ezt módosítjuk:
#
MONTHS = list(range(1, 13))
#
# és akkor mind a 12 hónap letöltődik.
#MONTHS = [
#    1,
#]


# ------------------------------------------------------------
# CDS dataset
# ------------------------------------------------------------

# Copernicus ERA5 Single Levels dataset.
#
# FONTOS:
#
# Ez továbbra is ERA5,
# NEM ERA5-Land.
DATASET = (
    "reanalysis-era5-single-levels"
)


# ------------------------------------------------------------
# Régió azonosító
# ------------------------------------------------------------

# A fájlnevekben használható rövid régiónév.
REGION_SLUG = (
    "dolomites"
)


# ------------------------------------------------------------
# LETÖLTÉSI MAPPÁK
# ------------------------------------------------------------

# Az új teljes Dolomitok lekérdezésekhez
# KÜLÖN letöltési mappát használunk.
#
# Így a korábbi:
#
#   downloads/
#
# tartalma érintetlen marad.
DOWNLOAD_DIR = Path(
    "downloads_dolomites"
)


# A kicsomagolt teljes Dolomitok NetCDF fájlokhoz
# szintén külön gyökérmappát használunk.
#
# Így a korábbi:
#
#   era5_monthly/
#
# tesztadatok nem keverednek az új adatokkal.
MONTHLY_DIR = Path(
    "era5_monthly_dolomites"
)


# ------------------------------------------------------------
# 3. MAPPÁK LÉTREHOZÁSA
# ------------------------------------------------------------


# Letöltési mappa létrehozása,
# ha még nem létezik.
DOWNLOAD_DIR.mkdir(
    parents=True,
    exist_ok=True,
)


# Havi NetCDF mappa létrehozása,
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
# amelyeket a jelenlegi Silver / Gold pipeline
# már kezel.
VARIABLES = [

    # --------------------------------------------------------
    # 2 méteres levegőhőmérséklet
    # --------------------------------------------------------

    "2m_temperature",


    # --------------------------------------------------------
    # Teljes csapadékmennyiség
    # --------------------------------------------------------

    "total_precipitation",


    # --------------------------------------------------------
    # Felszíni légnyomás
    # --------------------------------------------------------

    "surface_pressure",


    # --------------------------------------------------------
    # 10 méteres szél U komponense
    # --------------------------------------------------------

    "10m_u_component_of_wind",


    # --------------------------------------------------------
    # 10 méteres szél V komponense
    # --------------------------------------------------------

    "10m_v_component_of_wind",
]


# ------------------------------------------------------------
# 6. VIZSGÁLT FÖLDRAJZI TERÜLET
# ------------------------------------------------------------

# ERA5 bounding box formátuma:
#
#   [North, West, South, East]
#
#
# A jelenlegi munkaterület:
#
#   North = 46.75
#   West  = 10.75
#   South = 45.75
#   East  = 13.00
#
#
# Ez egy téglalap alakú munkaterület,
# amely a tágabb Dolomitok régió
# feldolgozására szolgál.
#
# FONTOS:
#
# A bounding box teljes területe természetesen
# nem egyenlő a Dolomitok pontos földrajzi határával.
#
# Később GIS / GEE feldolgozás során
# lehetőségünk lesz pontosabb poligon segítségével
# maszkolni a tényleges vizsgálati területet.
AREA = [
    46.75,   # North
    10.75,   # West
    45.75,   # South
    13.00,   # East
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
#   02:00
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

    A havi mappában tipikusan két NetCDF állomány
    keletkezik:

      - data_stream-oper_stepType-instant.nc
      - data_stream-oper_stepType-accum.nc
    """


    # --------------------------------------------------------
    # Havi célmappa biztosítása
    # --------------------------------------------------------

    month_dir.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # ZIP archívum megnyitása
    # --------------------------------------------------------

    with ZipFile(
        zip_file,
        "r",
    ) as zip_ref:


        # ----------------------------------------------------
        # Összes fájl kicsomagolása
        # ----------------------------------------------------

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
    Elindítja a CDS API letöltést külön háttérszálban.

    Amíg a Copernicus feldolgozza a requestet,
    a fő szál másodpercenként frissít egy tqdm sort.

    Példa:

        2025-01 | Copernicus feldolgozás
        | eltelt idő: 00:02:14

    FONTOS:

    Ez NEM százalékos készültség.

    A CDS API nem ad pontos progress százalékot
    az accepted/running requesthez.

    Ezért a tényleges eltelt időt mutatjuk.
    """


    # --------------------------------------------------------
    # Háttérszál létrehozása
    # --------------------------------------------------------

    # Egyetlen háttérszálat használunk,
    # mert egyszerre csak egy havi requestet futtatunk.
    with ThreadPoolExecutor(
        max_workers=1
    ) as executor:


        # ----------------------------------------------------
        # CDS request elindítása
        # ----------------------------------------------------

        # A blokkoló client.retrieve() hívást
        # háttérszálban indítjuk el.
        future = executor.submit(
            client.retrieve,
            dataset,
            request,
            str(output_file),
        )


        # ----------------------------------------------------
        # Elapsed-time progress kijelzés
        # ----------------------------------------------------

        # total=None:
        #
        # nincs értelmes százalékos maximum,
        # mert a CDS nem közli előre,
        # hogy pontosan mennyi ideig tart a feldolgozás.
        #
        #
        # bar_format:
        #
        # csak az aktuális hónapot
        # és az eltelt időt jelenítjük meg.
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


            # ------------------------------------------------
            # Várakozás a CDS request befejezésére
            # ------------------------------------------------

            while not future.done():


                # Egy másodperc várakozás.
                time.sleep(1)


                # A tqdm frissítése.
                #
                # A kijelzett elapsed time
                # így másodpercenként változik.
                request_progress.update(1)


        # ----------------------------------------------------
        # Háttérszál eredményének ellenőrzése
        # ----------------------------------------------------

        # Ha a CDS request hibával állt le,
        # future.result() itt újra feldobja a kivételt.
        #
        # Ha sikeres volt,
        # egyszerűen továbblépünk.
        future.result()


# ------------------------------------------------------------
# 10. HÓNAPONKÉNTI LETÖLTÉS
# ------------------------------------------------------------

# A külső tqdm progress bar
# a MONTHS listában található hónapokon megy végig.
#
# Jelenleg:
#
#   MONTHS = [1]
#
# ezért pontosan EGY hónapot,
# 2025 januárját fogjuk feldolgozni.
#
#
# Később:
#
#   MONTHS = list(range(1, 13))
#
# esetén mind a 12 hónapon végigmegy.
for month in tqdm(
    MONTHS,
    desc=f"ERA5 {YEAR} Dolomitok letöltés",
    unit="hónap",
    position=0,
):


    # --------------------------------------------------------
    # 10.1. AKTUÁLIS HÓNAP UTOLSÓ NAPJA
    # --------------------------------------------------------

    # calendar.monthrange() visszaadja:
    #
    #   (
    #       a hónap első napjának weekday-je,
    #       a hónap napjainak száma,
    #   )
    #
    # Minket a második érték érdekel.
    last_day = calendar.monthrange(
        YEAR,
        month,
    )[1]


    # --------------------------------------------------------
    # 10.2. DÁTUMTARTOMÁNY ELKÉSZÍTÉSE
    # --------------------------------------------------------

    # Példa januárra:
    #
    #   2025-01-01/2025-01-31
    date_range = (
        f"{YEAR}-{month:02d}-01/"
        f"{YEAR}-{month:02d}-{last_day:02d}"
    )


    # --------------------------------------------------------
    # 10.3. KIMENETI ZIP FÁJL
    # --------------------------------------------------------

    # Példa:
    #
    #   downloads_dolomites/
    #       era5_dolomites_2025_01.zip
    zip_file = DOWNLOAD_DIR / (
        f"era5_{REGION_SLUG}_"
        f"{YEAR}_{month:02d}.zip"
    )


    # --------------------------------------------------------
    # 10.4. HAVI KICSOMAGOLÁSI MAPPA
    # --------------------------------------------------------

    # Példa:
    #
    #   era5_monthly_dolomites/
    #       2025_01/
    month_dir = MONTHLY_DIR / (
        f"{YEAR}_{month:02d}"
    )


    # --------------------------------------------------------
    # 10.5. ELVÁRT NETCDF FÁJLOK
    # --------------------------------------------------------


    # --------------------------------------------------------
    # Instant típusú változók
    # --------------------------------------------------------
    #
    # Tipikusan:
    #
    #   t2m
    #   sp
    #   u10
    #   v10
    instant_file = (
        month_dir
        / "data_stream-oper_stepType-instant.nc"
    )


    # --------------------------------------------------------
    # Accumulated típusú változók
    # --------------------------------------------------------
    #
    # Tipikusan:
    #
    #   tp
    accum_file = (
        month_dir
        / "data_stream-oper_stepType-accum.nc"
    )


    # --------------------------------------------------------
    # 10.6. ELLENŐRZÉS:
    # A HÓNAP MÁR TELJESEN KI VAN-E CSOMAGOLVA
    # --------------------------------------------------------

    # Ha mindkét NetCDF fájl már létezik,
    # akkor az adott hónapot teljesen késznek tekintjük.
    if (
        instant_file.exists()
        and accum_file.exists()
    ):

        tqdm.write(
            f"[SKIP] {YEAR}-{month:02d} "
            f"már ki van csomagolva: "
            f"{month_dir}"
        )

        continue


    # --------------------------------------------------------
    # 10.7. ELLENŐRZÉS:
    # ZIP MÁR MEGVAN, DE MÉG NINCS KICSOMAGOLVA
    # --------------------------------------------------------

    if zip_file.exists():

        tqdm.write(
            f"[EXTRACT] Már letöltve: "
            f"{zip_file}"
        )


        # Meglévő ZIP kicsomagolása.
        extract_month(
            zip_file,
            month_dir,
        )


        # ----------------------------------------------------
        # Kicsomagolás ellenőrzése
        # ----------------------------------------------------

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


        tqdm.write(
            f"[READY] {YEAR}-{month:02d} "
            f"feldolgozásra kész: "
            f"{month_dir}"
        )


        continue


    # --------------------------------------------------------
    # 10.8. CDS API REQUEST ÖSSZEÁLLÍTÁSA
    # --------------------------------------------------------

    request = {


        # ----------------------------------------------------
        # ERA5 reanalysis terméktípus
        # ----------------------------------------------------

        "product_type": (
            "reanalysis"
        ),


        # ----------------------------------------------------
        # Meteorológiai változók
        # ----------------------------------------------------

        "variable": (
            VARIABLES
        ),


        # ----------------------------------------------------
        # Aktuális hónap teljes dátumtartománya
        # ----------------------------------------------------

        "date": (
            date_range
        ),


        # ----------------------------------------------------
        # Minden nap minden órája
        # ----------------------------------------------------

        "time": (
            TIMES
        ),


        # ----------------------------------------------------
        # Dolomitok bounding box
        # ----------------------------------------------------

        "area": (
            AREA
        ),


        # ----------------------------------------------------
        # NetCDF formátum
        # ----------------------------------------------------

        "data_format": (
            "netcdf"
        ),
    }


    # --------------------------------------------------------
    # 10.9. LETÖLTÉS INDÍTÁSA
    # --------------------------------------------------------

    tqdm.write(
        f"[START] {YEAR}-{month:02d}"
    )


    tqdm.write(
        f"        Régió: "
        f"teljes Dolomitok munkaterület"
    )


    tqdm.write(
        f"        Bounding box: "
        f"{AREA}"
    )


    tqdm.write(
        f"        Dátumtartomány: "
        f"{date_range}"
    )


    tqdm.write(
        f"        Kimenet: "
        f"{zip_file}"
    )


    # --------------------------------------------------------
    # 10.10. CDS REQUEST FUTTATÁSA
    # --------------------------------------------------------

    retrieve_with_progress(
        DATASET,
        request,
        zip_file,
        YEAR,
        month,
    )


    # --------------------------------------------------------
    # 10.11. SIKERES LETÖLTÉS
    # --------------------------------------------------------

    tqdm.write(
        f"[OK] {YEAR}-{month:02d} "
        f"letöltve: "
        f"{zip_file}"
    )


    # --------------------------------------------------------
    # 10.12. ZIP AUTOMATIKUS KICSOMAGOLÁSA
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
    # 10.13. KICSOMAGOLÁS ELLENŐRZÉSE
    # --------------------------------------------------------

    # Ellenőrizzük,
    # hogy a pipeline számára szükséges
    # mindkét NetCDF fájl létrejött-e.


    # Instant NetCDF ellenőrzése.
    if not instant_file.exists():

        raise FileNotFoundError(
            f"Kicsomagolás után hiányzik: "
            f"{instant_file}"
        )


    # Accumulated NetCDF ellenőrzése.
    if not accum_file.exists():

        raise FileNotFoundError(
            f"Kicsomagolás után hiányzik: "
            f"{accum_file}"
        )


    # --------------------------------------------------------
    # 10.14. HAVI FOLYAMAT SIKERES
    # --------------------------------------------------------

    tqdm.write(
        f"[READY] {YEAR}-{month:02d} "
        f"feldolgozásra kész: "
        f"{month_dir}"
    )


# ------------------------------------------------------------
# 11. LETÖLTÉSI FOLYAMAT VÉGE
# ------------------------------------------------------------

print()

print(
    "============================================"
)

print(
    f"ERA5 Dolomitok letöltés befejezve – "
    f"{YEAR}"
)

print(
    f"Feldolgozott hónapok: "
    f"{MONTHS}"
)

print(
    f"Bounding box: "
    f"{AREA}"
)

print(
    f"Letöltött ZIP mappa: "
    f"{DOWNLOAD_DIR}"
)

print(
    f"Havi NetCDF mappák: "
    f"{MONTHLY_DIR}"
)

print(
    "============================================"
)