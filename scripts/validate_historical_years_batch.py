# ------------------------------------------------------------
# HISTORIKUS VALIDÁCIÓS ÉVEK BATCH CDS ↔ GEE ELLENŐRZÉSE
# ------------------------------------------------------------
#
# CÉL
# ------------------------------------------------------------
#
# A szakdolgozat teljes historikus időszaka:
#
#     1976–2025
#
# A GEE historical pipeline-t több, időben jól elosztott
# teljes évvel validáljuk.
#
# A teljes validációs minta:
#
#     1976   ✅ már validálva
#     1986   ← most
#     1996   ← most
#     2006   ← most
#     2016   ← most
#     2025   ✅ már validálva
#
#
# MIÉRT BATCH?
# ------------------------------------------------------------
#
# Ahelyett, hogy kézzel futtatnánk ezt négyszer:
#
#     validate_gee_year_against_fresh_cds.py
#
# ez a script automatikusan végigmegy a négy éven.
#
#
# FONTOS
# ------------------------------------------------------------
#
# Ez a script NEM tartalmaz meteorológiai
# feldolgozási logikát.
#
# A már tesztelt és 1976-ra sikeresen lefuttatott:
#
#     scripts/validate_gee_year_against_fresh_cds.py
#
# scriptet hívja meg.
#
# Ez azért jó, mert minden validációs év pontosan
# ugyanazzal a módszertannal kerül feldolgozásra.
#
#
# MINDEN ÉVHEZ:
# ------------------------------------------------------------
#
# 1. CDS-ből havonta letöltjük az órás ERA5 adatokat
#
# 2. CDS órás → napi aggregáció
#
# 3. teljes éves CDS napi dataset
#
# 4. összevetés a GEE historical napi exporttal
#
# 5. MAE / RMSE / bias / max eltérés / korreláció
#
# 6. napi hibametrikák mentése
#
#
# HA HIBA TÖRTÉNIK
# ------------------------------------------------------------
#
# A batch az adott évnél megáll.
#
# Nem lépünk tovább automatikusan egy hibás vagy
# hiányos validáció után.
# ------------------------------------------------------------


import subprocess

from pathlib import Path


# ------------------------------------------------------------
# 1. VALIDÁLANDÓ ÉVEK
# ------------------------------------------------------------
#
# 1976 és 2025 már validálva van.
#
# Ezért itt csak a négy köztes év szerepel.
# ------------------------------------------------------------

VALIDATION_YEARS = [
    1986,
    1996,
    2006,
    2016,
]


# ------------------------------------------------------------
# 2. AZ ÉVES VALIDÁCIÓS SCRIPT
# ------------------------------------------------------------

VALIDATION_SCRIPT = Path(
    "scripts/"
    "validate_gee_year_against_fresh_cds.py"
)


# ------------------------------------------------------------
# 3. EGY PARANCS FUTTATÁSA
# ------------------------------------------------------------

def run_command(
    command,
):
    """
    Lefuttat egy külső parancsot.

    check=True miatt:

    ha az éves validáció hibával áll le,
    ez a batch script is azonnal megáll.

    Ez szándékos adatminőségi védelem.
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
            for part in command
        )
    )


    subprocess.run(
        command,
        check=True,
    )


# ------------------------------------------------------------
# 4. EGY ÉV VALIDÁCIÓJA
# ------------------------------------------------------------

def validate_year(
    year,
):
    """
    Lefuttatja a teljes éves friss CDS ↔ GEE
    validációt egy adott évre.

    Például 1986 esetén:

        python scripts/
        validate_gee_year_against_fresh_cds.py \
            --year 1986
    """

    print()

    print(
        "############################################"
    )

    print(
        f"TELJES ÉVES VALIDÁCIÓ INDUL: {year}"
    )

    print(
        "############################################"
    )


    command = [
        "python",
        str(
            VALIDATION_SCRIPT
        ),
        "--year",
        str(
            year
        ),
    ]


    run_command(
        command
    )


    print()

    print(
        "============================================"
    )

    print(
        f"{year}: CDS ↔ GEE VALIDÁCIÓ SIKERES"
    )

    print(
        "============================================"
    )


# ------------------------------------------------------------
# 5. EREDMÉNYEK ELLENŐRZÉSE
# ------------------------------------------------------------

def check_outputs(
    year,
):
    """
    Ellenőrzi, hogy az éves validáció után
    létrejöttek-e a fontos output fájlok.

    Elvárt fájlok:

        full comparison
        yearly summary
        daily metrics
    """

    report_dir = Path(
        "reports/validation/"
        "historical_yearly"
    )


    expected_files = [

        report_dir
        /
        f"fresh_cds_vs_gee_{year}_full.csv",

        report_dir
        /
        f"fresh_cds_vs_gee_{year}_summary.csv",

        report_dir
        /
        f"fresh_cds_vs_gee_{year}_daily_metrics.csv",
    ]


    print()

    print(
        f"{year} output fájlok ellenőrzése:"
    )


    for file in expected_files:

        if not file.exists():

            raise FileNotFoundError(
                f"Hiányzó validációs output:\n"
                f"{file}"
            )


        size_mb = (
            file.stat().st_size
            /
            1024
            /
            1024
        )


        print(
            f"  OK: {file} "
            f"({size_mb:.2f} MB)"
        )


# ------------------------------------------------------------
# 6. MAIN
# ------------------------------------------------------------

def main():
    """
    Sorban végigfuttatja a négy teljes éves
    historikus CDS ↔ GEE validációt.
    """

    # --------------------------------------------------------
    # BIZTONSÁGI ELLENŐRZÉS
    # --------------------------------------------------------

    if not VALIDATION_SCRIPT.exists():

        raise FileNotFoundError(
            "Nem található az éves validációs script:\n"
            f"{VALIDATION_SCRIPT}"
        )


    print(
        "============================================"
    )

    print(
        "HISTORIKUS ÉVES CDS ↔ GEE BATCH VALIDÁCIÓ"
    )

    print(
        "============================================"
    )


    print()

    print(
        "Validálandó évek:"
    )


    for year in VALIDATION_YEARS:

        print(
            f"  - {year}"
        )


    print()

    print(
        f"Összesen: "
        f"{len(VALIDATION_YEARS)} teljes év"
    )


    # --------------------------------------------------------
    # ÉVEK SOROZATOS FELDOLGOZÁSA
    # --------------------------------------------------------
    #
    # Szándékosan nem futtatjuk párhuzamosan.
    #
    # A CDS API-val stabilabb és könnyebben
    # követhető az egymás utáni feldolgozás.
    # --------------------------------------------------------

    for year in VALIDATION_YEARS:

        validate_year(
            year
        )


        check_outputs(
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
        "MINDEN KÖZTES ÉV VALIDÁCIÓJA BEFEJEZŐDÖTT"
    )

    print(
        "############################################"
    )


    print()

    print(
        "Validációs éves minta:"
    )


    for year in [
        1976,
        1986,
        1996,
        2006,
        2016,
        2025,
    ]:

        if year in VALIDATION_YEARS:

            status = "✅ most validálva"

        else:

            status = "✅ korábban validálva"


        print(
            f"  {year}: {status}"
        )


# ------------------------------------------------------------
# 7. PROGRAM INDÍTÁSA
# ------------------------------------------------------------

if __name__ == "__main__":

    main()