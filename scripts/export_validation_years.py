# ------------------------------------------------------------
# VALIDÁCIÓS ÉVEK BATCH GEE EXPORTJA
# ------------------------------------------------------------
#
# CÉL
# ------------------------------------------------------------
#
# A szakdolgozat 50 éves vizsgálati időszaka:
#
#     1976–2025
#
# A Google Earth Engine historical pipeline-t már
# teljes évre validáltuk:
#
#     1976 ✅
#     2025 ✅
#
# Most a köztes évtizedekből is teljes éveket választunk:
#
#     1986
#     1996
#     2006
#     2016
#
# Így a validációs minta végül:
#
#     1976
#     1986
#     1996
#     2006
#     2016
#     2025
#
#
# MIÉRT TELJES ÉVEK?
# ------------------------------------------------------------
#
# Nem egyedi napokat szeretnénk tovább ellenőrizni,
# hanem azt vizsgáljuk, hogy a GEE ↔ CDS konzisztencia
# több évtizeden keresztül is fennáll-e.
#
#
# MIT CSINÁL EZ A SCRIPT?
# ------------------------------------------------------------
#
# Minden kiválasztott évre:
#
# 1. meghívja a már validált:
#
#       scripts/export_gee_era5_daily_period.py
#
#    scriptet;
#
# 2. elindítja az egész éves GEE daily exportot;
#
# 3. megvárja az Earth Engine export végét (--wait);
#
# 4. létrehozza a helyi könyvtárat:
#
#       data/processed/gee_historical/<év>/
#
# 5. letölti a kész CSV-t Google Cloud Storage-ből;
#
# 6. ellenőrzi, hogy a fájl valóban létrejött-e.
#
#
# FONTOS
# ------------------------------------------------------------
#
# Ez a script NEM készít új meteorológiai logikát.
#
# A már validált historical exporterünket hívja meg,
# ezért ugyanazt a feldolgozást használjuk minden évre.
#
# Ez fontos a reprodukálhatóság miatt.
# ------------------------------------------------------------


import subprocess

from pathlib import Path


# ------------------------------------------------------------
# 1. VALIDÁCIÓS ÉVEK
# ------------------------------------------------------------
#
# 1976 és 2025 már elkészült és validálva van.
#
# Ezért itt csak a még hiányzó köztes évek szerepelnek.
# ------------------------------------------------------------

VALIDATION_YEARS = [
    1986,
    1996,
    2006,
    2016,
]


# ------------------------------------------------------------
# 2. GCS BUCKET
# ------------------------------------------------------------

GCS_BUCKET = (
    "dolomites-weather-thesis-2026-data"
)


# ------------------------------------------------------------
# 3. EXPORTER SCRIPT
# ------------------------------------------------------------

EXPORT_SCRIPT = Path(
    "scripts/export_gee_era5_daily_period.py"
)


# ------------------------------------------------------------
# 4. PARANCS FUTTATÁSI SEGÉDFÜGGVÉNY
# ------------------------------------------------------------

def run_command(
    command,
):
    """
    Egy külső parancsot futtat.

    Miért külön függvény?

    Így minden subprocess hívás ugyanúgy működik,
    és ha egy parancs hibával áll le, a teljes batch
    azonnal megáll.

    check=True:
        nem engedi, hogy egy hibás export után
        csendben folytassuk a következő évvel.
    """

    print()

    print(
        "Futtatás:"
    )

    print(
        "  "
        +
        " ".join(
            str(part)
            for part
            in command
        )
    )

    subprocess.run(
        command,
        check=True,
    )


# ------------------------------------------------------------
# 5. EGY ÉV EXPORTJA
# ------------------------------------------------------------

def export_year(
    year,
):
    """
    Lefuttatja a GEE historical exportot
    egy teljes naptári évre.

    Példa 1986 esetén:

        start = 1986-01-01
        end   = 1987-01-01

    Az end dátum kizáró, ugyanúgy, mint a már
    validált export scriptünkben.
    """

    start_date = (
        f"{year}-01-01"
    )

    end_date = (
        f"{year + 1}-01-01"
    )


    print()

    print(
        "============================================"
    )

    print(
        f"GEE EXPORT: {year}"
    )

    print(
        "============================================"
    )


    command = [
        "python",
        str(
            EXPORT_SCRIPT
        ),
        "--start-date",
        start_date,
        "--end-date",
        end_date,
        "--wait",
    ]


    run_command(
        command
    )


# ------------------------------------------------------------
# 6. EGY ÉV LETÖLTÉSE GCS-BŐL
# ------------------------------------------------------------

def download_year(
    year,
):
    """
    Letölti az Earth Engine által elkészített
    éves CSV exportot a Google Cloud Storage-ből.

    A helyi struktúra:

        data/
          processed/
            gee_historical/
              1986/
              1996/
              ...
    """

    local_dir = (
        Path(
            "data/processed/"
            "gee_historical"
        )
        /
        str(year)
    )


    local_dir.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # GCS FÁJLMINTA
    # --------------------------------------------------------
    #
    # Például:
    #
    # era5_dolomites_daily_
    # 1986_01_01_to_1987_01_01*.csv
    #
    # A wildcard azért marad benne, mert az Earth Engine
    # szükség esetén több részre is darabolhat exportot.
    # --------------------------------------------------------

    gcs_pattern = (
        f"gs://{GCS_BUCKET}/"
        f"historical/era5/daily/"
        f"era5_dolomites_daily_"
        f"{year}_01_01_to_"
        f"{year + 1}_01_01*.csv"
    )


    print()

    print(
        "--------------------------------------------"
    )

    print(
        f"GCS → LOCAL LETÖLTÉS: {year}"
    )

    print(
        "--------------------------------------------"
    )


    command = [
        "gcloud",
        "storage",
        "cp",
        gcs_pattern,
        str(
            local_dir
        )
        + "/",
    ]


    run_command(
        command
    )


    # --------------------------------------------------------
    # LETÖLTÉS UTÁNI ELLENŐRZÉS
    # --------------------------------------------------------

    local_pattern = (
        f"era5_dolomites_daily_"
        f"{year}_01_01_to_"
        f"{year + 1}_01_01*.csv"
    )


    files = sorted(
        local_dir.glob(
            local_pattern
        )
    )


    if not files:

        raise FileNotFoundError(
            f"A {year}-es export után "
            "nem található helyi CSV."
        )


    print()

    print(
        f"{year}: "
        f"{len(files)} CSV fájl letöltve."
    )


    for file in files:

        size_mb = (
            file.stat().st_size
            /
            1024
            /
            1024
        )


        print(
            f"  {file} "
            f"({size_mb:.2f} MB)"
        )


# ------------------------------------------------------------
# 7. EGY ÉV TELJES FOLYAMATA
# ------------------------------------------------------------

def process_year(
    year,
):
    """
    Egy év teljes batch folyamata:

        GEE export
            ↓
        export befejeződésének megvárása
            ↓
        GCS → local download
            ↓
        fájl ellenőrzése
    """

    print()

    print(
        "############################################"
    )

    print(
        f"VALIDÁCIÓS ÉV FELDOLGOZÁSA: {year}"
    )

    print(
        "############################################"
    )


    export_year(
        year
    )


    download_year(
        year
    )


    print()

    print(
        "============================================"
    )

    print(
        f"{year}: EXPORT ÉS LETÖLTÉS SIKERES"
    )

    print(
        "============================================"
    )


# ------------------------------------------------------------
# 8. MAIN
# ------------------------------------------------------------

def main():
    """
    A négy hiányzó validációs évet
    egymás után feldolgozza.

    Ha bármelyik évnél hiba történik,
    a program megáll.

    Ez szándékos:
    nem szeretnénk úgy továbblépni,
    hogy valamelyik év hiányos vagy hibás.
    """

    print(
        "============================================"
    )

    print(
        "GEE VALIDÁCIÓS ÉVEK BATCH EXPORT"
    )

    print(
        "============================================"
    )

    print(
        "Feldolgozandó évek:"
    )


    for year in VALIDATION_YEARS:

        print(
            f"  - {year}"
        )


    print()

    print(
        f"Összesen: "
        f"{len(VALIDATION_YEARS)} év"
    )


    # --------------------------------------------------------
    # ÉVEK SOROZATOS FELDOLGOZÁSA
    # --------------------------------------------------------
    #
    # Nem indítjuk párhuzamosan a GEE taskokat.
    #
    # Miért?
    #
    # Ebben a validációs fázisban fontosabb a
    # kiszámítható és könnyen hibakereshető működés,
    # mint a maximális sebesség.
    # --------------------------------------------------------

    for year in VALIDATION_YEARS:

        process_year(
            year
        )


    # --------------------------------------------------------
    # VÉGSŐ ÖSSZEFOGLALÓ
    # --------------------------------------------------------

    print()

    print(
        "############################################"
    )

    print(
        "MINDEN VALIDÁCIÓS ÉV EXPORTJA ELKÉSZÜLT"
    )

    print(
        "############################################"
    )


    print()

    print(
        "Elkészült köztes évek:"
    )


    for year in VALIDATION_YEARS:

        print(
            f"  {year} ✅"
        )


    print()

    print(
        "A teljes validációs éves minta:"
    )


    for year in [
        1976,
        1986,
        1996,
        2006,
        2016,
        2025,
    ]:

        print(
            f"  {year}"
        )


# ------------------------------------------------------------
# 9. PROGRAM INDÍTÁSA
# ------------------------------------------------------------

if __name__ == "__main__":

    main()