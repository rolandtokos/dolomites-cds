
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ERA5 — ÁLLOMÁSI VALIDÁCIÓS ÉS TÉRINFORMATIKAI FORRÁSOK ELLENŐRZÉSE

Szakdolgozat:
A Dolomitok meteorológiai adatainak térbeli és időbeli elemzése.

Feladatok:
    1. A 12 azonosított referenciaállomás beolvasása.
    2. A négy alpesi régió validációs forrásainak ellenőrzése.
    3. A valódi ERA5-rácspont-koordináták keresése.
    4. A magassági és távolsági mezők azonosítása.
    5. A végleges dolgozati eredménytáblák keresése.
    6. Az ellenőrzés eredményeinek mentése CSV-be.

Fontos:
    A program nem módosítja a meglévő állomási adatokat.
    Nem becsül vagy generál ERA5-rácspont-koordinátákat.
"""

from pathlib import Path
import pandas as pd


# ============================================================
# 1. PROJEKTBEÁLLÍTÁSOK
# ============================================================

PROJEKT_GYOKER = Path(__file__).resolve().parent.parent

KIMENET = (
    PROJEKT_GYOKER
    / "reports/geospatial/stations/validation_12"
)

ALLOMAS_FAJL = KIMENET / "validated_station_metadata_12.csv"


# ============================================================
# 2. ELLENŐRIZENDŐ VALIDÁCIÓS ADATFORRÁSOK
# ============================================================

FORRASOK = {
    "Trentino": [
        "data/processed/analytics/stations/meteotrentino/"
        "validation/era5_vs_meteotrentino_summary_2010_2025.csv",

        "data/processed/analytics/stations/meteotrentino/"
        "validation/era5_vs_meteotrentino_yearly_metrics_2010_2025.csv",
    ],

    "Dél-Tirol": [
        "reports/validation/south_tyrol/"
        "south_tyrol_temperature_validation_summary_2010_2025.csv",

        "reports/validation/south_tyrol/"
        "south_tyrol_era5_elevation_mismatch.csv",
    ],

    "Friuli–Venezia Giulia": [
        "data/processed/stations/fvg/"
        "fvg_selected_daily_summary_2010_2025.csv",

        "data/processed/stations/fvg/validation/"
        "fvg_era5_elevation_mismatch.csv",
    ],

    "Ausztria (Kelet-Tirol)": [
        "data/processed/stations/austria/"
        "geosphere_selected_daily_summary_2010_2025.csv",

        "data/processed/stations/austria/validation/"
        "austria_era5_elevation_mismatch.csv",
    ],
}


# ============================================================
# 3. OSZLOPOK FELISMERÉSE
# ============================================================

AZONOSITO_NEVEK = [
    "station_id",
    "station_code",
    "station_name",
    "station",
]

TERBELI_KULCSSZAVAK = [
    "latitude",
    "longitude",
    "grid_lat",
    "grid_lon",
    "era5_lat",
    "era5_lon",
    "elevation",
    "altitude",
    "height",
    "distance",
    "mismatch",
]


def azonosito_oszlop(adat):
    """
    Megkeresi az állomásazonosítót tartalmazó oszlopot.
    """

    oszlopok = {
        str(c).lower().strip(): c
        for c in adat.columns
    }

    for nev in AZONOSITO_NEVEK:
        if nev in oszlopok:
            return oszlopok[nev]

    return None


def terbeli_oszlopok(adat):
    """
    Kiválasztja a térinformatikai szempontból
    fontos koordináta-, magasság- és távolságmezőket.
    """

    return [
        c for c in adat.columns
        if any(
            szo in str(c).lower()
            for szo in TERBELI_KULCSSZAVAK
        )
    ]


# ============================================================
# 4. CSV-FÁJLOK BIZTONSÁGOS BEOLVASÁSA
# ============================================================

def csv_beolvasasa(fajl):
    """
    Különböző karakterkódolások támogatása.

    A vizsgálat legfeljebb az első 50 000 rekordra terjed ki.
    """

    utolso_hiba = None

    for kodolas in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return pd.read_csv(
                fajl,
                encoding=kodolas,
                sep=None,
                engine="python",
                nrows=50000,
            )

        except (UnicodeError, pd.errors.ParserError) as hiba:
            utolso_hiba = hiba

    raise ValueError(
        f"Nem olvasható a fájl: {fajl}. "
        f"Utolsó hiba: {utolso_hiba}"
    )


# ============================================================
# 5. VALIDÁCIÓS ADATFORRÁSOK VIZSGÁLATA
# ============================================================

def validacios_forrasok_ellenorzese(allomasok):
    """
    Régiónként ellenőrzi a korábbi validációs fájlokat.

    Az állomásazonosítók egyezését és a térbeli
    adatokhoz használható oszlopokat gyűjti össze.
    """

    eredmenyek = []

    for regio, utvonalak in FORRASOK.items():

        print("\n" + "=" * 90)
        print(f"RÉGIÓ: {regio}")
        print("=" * 90)

        regio_allomasai = allomasok.loc[
            allomasok["regio"] == regio,
            "station_id"
        ].astype(str).tolist()

        print(
            "Referenciaállomások: "
            + ", ".join(regio_allomasai)
        )

        for utvonal in utvonalak:

            fajl = PROJEKT_GYOKER / utvonal

            print("\n" + "-" * 90)
            print(f"Adatforrás: {utvonal}")

            if not fajl.exists():
                print("HIÁNYZIK: a fájl nem található.")
                continue

            try:
                adat = csv_beolvasasa(fajl)

            except Exception as hiba:
                print(f"Beolvasási hiba: {hiba}")
                continue

            azonosito = azonosito_oszlop(adat)
            oszlopok = terbeli_oszlopok(adat)

            megtalalt = []

            if azonosito:

                kodok = set(
                    adat[azonosito]
                    .dropna()
                    .astype(str)
                    .str.strip()
                    .str.replace(r"\.0$", "", regex=True)
                )

                megtalalt = [
                    kod for kod in regio_allomasai
                    if kod in kodok
                ]

            print(f"Vizsgált rekordok: {len(adat)}")

            print(
                "Azonosított referenciaállomások: "
                + (
                    ", ".join(megtalalt)
                    if megtalalt
                    else "nincs közvetlen egyezés"
                )
            )

            print("\nTérinformatikai oszlopok:")

            if oszlopok:
                for oszlop in oszlopok:
                    print(f"  - {oszlop}")
            else:
                print("  Nem található ismert térbeli mező.")

            # Az összes oszlop megőrzése segíti
            # az eltérő elnevezések későbbi felismerését.
            eredmenyek.append({
                "regio": regio,
                "forras": utvonal,
                "rekordok": len(adat),
                "azonosito_oszlop": azonosito or "",
                "megtalalt_allomasok": ", ".join(megtalalt),
                "terbeli_oszlopok": ", ".join(oszlopok),
                "osszes_oszlop": ", ".join(map(str, adat.columns)),
            })

    return pd.DataFrame(eredmenyek)


# ============================================================
# 6. DOLGOZATI EREDMÉNYTÁBLÁK FELKUTATÁSA
# ============================================================

def dolgozati_tablak_keresese():
    """
    Megkeresi a reports könyvtárban a potenciális
    végleges dolgozati CSV-eredménytáblákat.

    A találatok csak jelöltek; a végleges státuszt
    később a tényleges tartalom alapján ellenőrizzük.
    """

    reports = PROJEKT_GYOKER / "reports"

    if not reports.exists():
        return

    kulcsszavak = [
        "thesis",
        "dolgozat",
        "magyar",
        "hungarian",
        "tablazat",
        "table",
        "final",
        "summary",
        "osszesitett",
    ]

    talalatok = []

    for fajl in reports.rglob("*.csv"):

        relativ = fajl.relative_to(PROJEKT_GYOKER)

        nev = fajl.stem.lower()

        pontszam = sum(
            1 for szo in kulcsszavak
            if szo in nev
        )

        if pontszam > 0:
            talalatok.append(
                (pontszam, str(relativ))
            )

    talalatok.sort(
        key=lambda elem: (-elem[0], elem[1])
    )

    print("\n" + "=" * 90)
    print("LEHETSÉGES DOLGOZATI EREDMÉNYTÁBLÁK")
    print("=" * 90)

    print(
        f"Talált lehetséges CSV-fájlok: {len(talalatok)}"
    )

    for pontszam, fajl in talalatok[:35]:
        print(f"[{pontszam}] {fajl}")


# ============================================================
# 7. FŐPROGRAM
# ============================================================

def main():

    print("=" * 90)
    print("ERA5 — TÉRINFORMATIKAI VALIDÁCIÓS FORRÁSOK AUDITJA")
    print("=" * 90)

    if not ALLOMAS_FAJL.exists():
        raise FileNotFoundError(
            f"Hiányzik a 12 állomás metaadatfájlja: "
            f"{ALLOMAS_FAJL}"
        )

    allomasok = pd.read_csv(
        ALLOMAS_FAJL,
        dtype={"station_id": "string"},
    )

    kotelezo = {"regio", "station_id"}

    if not kotelezo.issubset(allomasok.columns):
        raise ValueError(
            "Hiányoznak a régió- vagy állomásazonosítók."
        )

    print(f"\nÁllomások száma: {len(allomasok)}")

    # Korábbi validációs fájlok ellenőrzése.
    eredmeny = validacios_forrasok_ellenorzese(
        allomasok
    )

    # Az ellenőrzés eredményének mentése.
    KIMENET.mkdir(
        parents=True,
        exist_ok=True,
    )

    cel = KIMENET / "station_validation_source_audit.csv"

    eredmeny.to_csv(
        cel,
        index=False,
        encoding="utf-8-sig",
    )

    # Végleges dolgozati táblák keresése.
    dolgozati_tablak_keresese()

    print("\n" + "=" * 90)
    print("ELLENŐRZÉS BEFEJEZVE")
    print("=" * 90)

    print(f"Mentett ellenőrzési tábla: {cel}")

    print(
        "\nKövetkező feladat: a megfelelő ERA5-rácspontok "
        "azonosítása és a térbeli távolságok számítása."
    )


# ============================================================
# 8. PROGRAM INDÍTÁSA
# ============================================================

if __name__ == "__main__":
    main()
