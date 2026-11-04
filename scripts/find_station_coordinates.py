
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ERA5 — METEOROLÓGIAI REFERENCIAÁLLOMÁSOK KOORDINÁTÁINAK KERESÉSE

Szakdolgozat:
A Dolomitok meteorológiai adatainak feldolgozása és elemzése
Google Earth Engine és Google Cloud Platform segítségével.

A program feladata:
    1. A projekt állomási CSV- és Parquet-fájljainak felkutatása.
    2. A földrajzi koordinátákat tartalmazó oszlopok azonosítása.
    3. A meteorológiai állomások azonosítóinak megjelenítése.
    4. Az állomások koordinátáinak ellenőrzése.
    5. A későbbi állomástérkép előkészítése.

Fontos:
    A tényleges meteorológiai állomások koordinátáit keressük,
    nem az ERA5-rácspontok koordinátáit.

A program kizárólag olvasási műveleteket végez.
"""

from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq


# ============================================================
# 1. PROJEKTKÖNYVTÁR ÉS ADATFORRÁSOK
# ============================================================

PROJEKT_GYOKER = Path(__file__).resolve().parent.parent

KERESENDO_KONYVTARAK = [
    PROJEKT_GYOKER / "data/processed/stations",
    PROJEKT_GYOKER / "data/processed/analytics/stations",
    PROJEKT_GYOKER / "reports/validation/south_tyrol",
    PROJEKT_GYOKER / "data/raw/stations",
]


# ============================================================
# 2. LEHETSÉGES OSZLOPNEVEK
# ============================================================

SZELESSEG_OSZLOPOK = [
    "latitude",
    "lat",
    "station_latitude",
    "station_lat",
    "latitudine",
]

HOSSZUSAG_OSZLOPOK = [
    "longitude",
    "lon",
    "lng",
    "station_longitude",
    "station_lon",
    "longitudine",
]

AZONOSITO_OSZLOPOK = [
    "station_code",
    "station_id",
    "station_name",
    "station",
    "name",
]

MAGASSAG_OSZLOPOK = [
    "elevation",
    "altitude",
    "station_elevation",
    "station_altitude",
    "height",
    "quota",
]


# ============================================================
# 3. OSZLOPOK AZONOSÍTÁSA
# ============================================================

def oszlop_keresese(oszlopok, lehetseges_nevek):
    """
    Megkeresi az első megfelelő oszlopnevet.

    Nem tesz különbséget kis- és nagybetűk között,
    és figyelmen kívül hagyja a felesleges szóközöket.
    """

    oszlop_szotar = {
        str(oszlop).strip().lower(): oszlop
        for oszlop in oszlopok
    }

    for nev in lehetseges_nevek:
        if nev.lower() in oszlop_szotar:
            return oszlop_szotar[nev.lower()]

    return None


# ============================================================
# 4. ÁLLOMÁSI ADATOK BEOLVASÁSA
# ============================================================

def allomas_minta_beolvasasa(fajl, oszlopok):
    """
    Beolvassa a szükséges állomási adatokat.

    CSV esetén az első 10 000 rekordot vizsgálja.

    Parquet esetén kötegenként dolgozik,
    így nem szükséges a teljes adatállományt
    egyszerre a memóriába tölteni.

    Legfeljebb 15 különböző rekordot jelenítünk meg.
    """

    if fajl.suffix.lower() == ".csv":

        adat = pd.read_csv(
            fajl,
            usecols=oszlopok,
            nrows=10000,
        )

    else:

        parquet_fajl = pq.ParquetFile(fajl)

        mintak = []
        egyedi_rekordok = pd.DataFrame(columns=oszlopok)

        # A Parquet-fájl feldolgozása kötegenként.
        for koteg in parquet_fajl.iter_batches(
            batch_size=10000,
            columns=oszlopok,
        ):

            resz_adat = koteg.to_pandas()

            resz_adat = (
                resz_adat
                .dropna()
                .drop_duplicates()
            )

            if not resz_adat.empty:

                mintak.append(resz_adat)

                egyedi_rekordok = (
                    pd.concat(
                        [egyedi_rekordok, resz_adat],
                        ignore_index=True,
                    )
                    .drop_duplicates()
                )

            # Elegendő számú különböző rekord esetén
            # nincs szükség a további kötegek olvasására.
            if len(egyedi_rekordok) >= 15:
                break

        if not mintak:
            return pd.DataFrame(columns=oszlopok)

        adat = pd.concat(
            mintak,
            ignore_index=True,
        )

    # Hiányzó és ismétlődő rekordok eltávolítása.
    adat = (
        adat
        .dropna()
        .drop_duplicates()
        .head(15)
    )

    return adat


# ============================================================
# 5. KOORDINÁTAFORRÁSOK FELKUTATÁSA
# ============================================================

def koordinatak_keresese():
    """
    Átvizsgálja a megadott projektkönyvtárakat.

    Megjeleníti:
        - a megtalált adatforrás elérési útját,
        - az állomásazonosító oszlopát,
        - a földrajzi koordinátákat,
        - az elérhető magassági adatokat,
        - a különböző állomásrekordok mintáját.
    """

    print("=" * 95)
    print("ERA5 — METEOROLÓGIAI ÁLLOMÁSOK KOORDINÁTAFORRÁSAI")
    print("=" * 95)

    print(f"\nProjektkönyvtár: {PROJEKT_GYOKER}")

    talalatok_szama = 0
    feldolgozott_fajlok = set()

    for konyvtar in KERESENDO_KONYVTARAK:

        print("\n" + "-" * 95)
        print(f"Könyvtár vizsgálata: {konyvtar}")
        print("-" * 95)

        if not konyvtar.exists():
            print("A könyvtár nem található.")
            continue

        for fajl in sorted(konyvtar.rglob("*")):

            # Csak CSV- és Parquet-fájlokat vizsgálunk.
            if not fajl.is_file():
                continue

            if fajl.suffix.lower() not in {".csv", ".parquet"}:
                continue

            if fajl in feldolgozott_fajlok:
                continue

            feldolgozott_fajlok.add(fajl)

            try:

                # Az oszlopnevek meghatározása.
                if fajl.suffix.lower() == ".parquet":

                    oszlopok = (
                        pq.ParquetFile(fajl)
                        .schema.names
                    )

                else:

                    oszlopok = pd.read_csv(
                        fajl,
                        nrows=0,
                    ).columns.tolist()

                # Állomásazonosító megkeresése.
                azonosito = oszlop_keresese(
                    oszlopok,
                    AZONOSITO_OSZLOPOK,
                )

                # Földrajzi szélesség megkeresése.
                szelesseg = oszlop_keresese(
                    oszlopok,
                    SZELESSEG_OSZLOPOK,
                )

                # Földrajzi hosszúság megkeresése.
                hosszusag = oszlop_keresese(
                    oszlopok,
                    HOSSZUSAG_OSZLOPOK,
                )

                # Tengerszint feletti magasság megkeresése.
                magassag = oszlop_keresese(
                    oszlopok,
                    MAGASSAG_OSZLOPOK,
                )

                # A három alapvető oszlop kötelező.
                if not all([azonosito, szelesseg, hosszusag]):
                    continue

                print(f"\nMEGTALÁLT ADATFORRÁS: {fajl}")

                print(f"Állomásazonosító: {azonosito}")
                print(f"Földrajzi szélesség: {szelesseg}")
                print(f"Földrajzi hosszúság: {hosszusag}")

                if magassag:
                    print(f"Tengerszint feletti magasság: {magassag}")

                # A beolvasandó oszlopok összeállítása.
                kivalasztott_oszlopok = [
                    azonosito,
                    szelesseg,
                    hosszusag,
                ]

                if magassag:
                    kivalasztott_oszlopok.append(magassag)

                # Az ismétlődő oszlopnevek kiszűrése.
                kivalasztott_oszlopok = list(
                    dict.fromkeys(kivalasztott_oszlopok)
                )

                # Állomási mintarekordok beolvasása.
                minta = allomas_minta_beolvasasa(
                    fajl,
                    kivalasztott_oszlopok,
                )

                if minta.empty:

                    print(
                        "Nem található teljes "
                        "állomási koordinátarekord."
                    )

                else:

                    print("\nÁllomások és koordináták:")
                    print(minta.to_string(index=False))

                talalatok_szama += 1

            except Exception as hiba:

                print(
                    f"\nNem sikerült beolvasni: {fajl.name}"
                )

                print(f"Hiba: {hiba}")

    # ========================================================
    # 6. KERESÉSI EREDMÉNYEK ÖSSZESÍTÉSE
    # ========================================================

    print("\n" + "=" * 95)
    print("KOORDINÁTAKERESÉS ÖSSZESÍTÉSE")
    print("=" * 95)

    print(
        f"Átvizsgált CSV- és Parquet-fájlok: "
        f"{len(feldolgozott_fajlok)}"
    )

    print(
        f"Koordinátaoszlopokat tartalmazó adatforrások: "
        f"{talalatok_szama}"
    )

    if talalatok_szama == 0:

        print(
            "\nNem találtunk megfelelő állomási "
            "koordinátaforrást a vizsgált könyvtárakban."
        )

        print(
            "További projektmappákat vagy külső "
            "állomás-metaadatokat kell megvizsgálnunk."
        )

    else:

        print(
            "\nTaláltunk lehetséges koordinátaforrásokat."
        )

        print(
            "A következő lépésben ellenőriznünk kell, "
            "hogy ezek tényleges állomáskoordináták-e, "
            "és lefedik-e mind a 10 referenciaállomást."
        )

    print("=" * 95)


# ============================================================
# 7. PROGRAM INDÍTÁSA
# ============================================================

if __name__ == "__main__":
    koordinatak_keresese()
