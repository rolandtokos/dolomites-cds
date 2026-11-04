
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ERA5 — VÉGLEGES REFERENCIAÁLLOMÁSOK AZONOSÍTÁSA

Szakdolgozat:
Dolomitok meteorológiai adatainak térbeli és időbeli elemzése.

A program feladata:
    1. A korábban összegyűjtött állomásjelöltek beolvasása.
    2. A Trentino és Dél-Tirol régiók állomásainak vizsgálata.
    3. A korábbi validációs eredményfájlok felkutatása.
    4. Az állomásazonosítók keresése az eredményekben.
    5. A lehetséges végleges állomások ellenőrzésének segítése.

Fontos:
    A találat önmagában nem bizonyítja, hogy az állomás
    a végleges tízes listába tartozik.

    A program nem változtatja meg a kijelölési CSV-t.
"""

from pathlib import Path
import re

import pandas as pd


# ============================================================
# 1. PROJEKTBEÁLLÍTÁSOK
# ============================================================

PROJEKT_GYOKER = Path(__file__).resolve().parent.parent

KIJELOLES = (
    PROJEKT_GYOKER
    / "reports/geospatial/stations/station_selection.csv"
)

# Az eredményeket és korábbi validációkat itt keressük.
KERESENDO_KONYVTARAK = [
    PROJEKT_GYOKER / "reports",

    PROJEKT_GYOKER / "data/processed/analytics/stations",

    PROJEKT_GYOKER
    / "data/processed/stations/south_tyrol/validation",

    PROJEKT_GYOKER
    / "data/processed/stations/meteotrentino/validation",
]

# A kereséshez használható szöveges fájlformátumok.
KITERJESZTESEK = {
    ".csv",
    ".tsv",
    ".txt",
    ".json",
    ".md",
    ".tex",
}

# Egyszerre legfeljebb 5 MB-os fájlokat vizsgálunk.
MAX_FAJLMERET = 5 * 1024 * 1024

# A jelöltlisták nem tekinthetők végleges validációnak.
KIHAGYANDO = (
    "candidate",
    "coverage",
    "metadata",
    "catalog",
    "station_selection",
    "station_candidates",
    "download",
    "raw_",
    "errors",
)


# ============================================================
# 2. EREDMÉNYFÁJLOK RANGSOROLÁSA
# ============================================================

def forras_pontszam(utvonal):
    """
    Előre sorolja a statisztikai validációhoz
    kapcsolódó eredményállományokat.

    A pontszám kizárólag keresési prioritás,
    nem a meteorológiai validáció eredménye.
    """

    nev = utvonal.lower()
    pontszam = 0

    kulcsszavak = [
        "validation",
        "validacio",
        "metric",
        "rmse",
        "mae",
        "csi",
        "pearson",
        "bias",
        "eredmeny",
        "result",
        "final",
        "evaluation",
    ]

    for kulcsszo in kulcsszavak:
        if kulcsszo in nev:
            pontszam += 2

    if "reports/" in nev:
        pontszam += 1

    return pontszam


# ============================================================
# 3. A VÉGLEGES ÁLLOMÁSOK KERESÉSE
# ============================================================

def main():

    print("=" * 90)
    print("ERA5 — VÉGLEGES REFERENCIAÁLLOMÁSOK AZONOSÍTÁSA")
    print("=" * 90)

    # --------------------------------------------------------
    # 3.1. A korábbi állomásjelöltek betöltése
    # --------------------------------------------------------

    if not KIJELOLES.exists():

        raise FileNotFoundError(
            f"Hiányzó kijelölési fájl: {KIJELOLES}\n"
            "Előbb futtasd a térinformatikai scriptet!"
        )

    jeloltek = pd.read_csv(
        KIJELOLES,
        dtype={"station_id": "string"},
    )

    jeloltek["station_id"] = (
        jeloltek["station_id"]
        .str.strip()
    )

    # --------------------------------------------------------
    # 3.2. A két még ellenőrizendő régió
    # --------------------------------------------------------

    vizsgalando = jeloltek[
        jeloltek["regio"].isin([
            "Trentino",
            "Dél-Tirol",
        ])
    ].copy()

    if vizsgalando.empty:

        print("Nem találhatók megfelelő állomásjelöltek.")
        return

    azonositok = (
        vizsgalando["station_id"]
        .dropna()
        .tolist()
    )

    # Az állomásazonosítókat pontos szövegegyezéssel
    # keressük, hogy elkerüljük a részleges találatokat.
    mintak = {
        kod: re.compile(
            rf"(?<![A-Za-z0-9])"
            rf"{re.escape(kod)}"
            rf"(?![A-Za-z0-9])",
            re.IGNORECASE,
        )
        for kod in azonositok
    }

    # --------------------------------------------------------
    # 3.3. A korábbi eredményfájlok vizsgálata
    # --------------------------------------------------------

    feldolgozott_fajlok = set()
    talalatok = []

    for konyvtar in KERESENDO_KONYVTARAK:

        if not konyvtar.exists():
            continue

        for fajl in konyvtar.rglob("*"):

            if not fajl.is_file():
                continue

            if fajl.suffix.lower() not in KITERJESZTESEK:
                continue

            if fajl.resolve() in feldolgozott_fajlok:
                continue

            feldolgozott_fajlok.add(fajl.resolve())

            # Jelöltlisták és segédfájlok kihagyása.
            if any(
                szo in fajl.name.lower()
                for szo in KIHAGYANDO
            ):
                continue

            if fajl.stat().st_size > MAX_FAJLMERET:
                continue

            # Szöveges tartalom biztonságos beolvasása.
            try:

                tartalom = fajl.read_text(
                    encoding="utf-8-sig",
                    errors="replace",
                )

            except OSError as hiba:

                print(
                    f"Nem olvasható: {fajl.name} — {hiba}"
                )
                continue

            # Az állomásazonosítók előfordulásai.
            jelenlevok = sorted([
                kod
                for kod, minta in mintak.items()
                if minta.search(tartalom)
            ])

            if not jelenlevok:
                continue

            relativ_utvonal = (
                fajl.relative_to(PROJEKT_GYOKER)
                .as_posix()
            )

            pontszam = forras_pontszam(
                relativ_utvonal
            )

            talalatok.append((
                pontszam,
                relativ_utvonal,
                jelenlevok,
            ))

    # ========================================================
    # 4. EREDMÉNYEK MEGJELENÍTÉSE
    # ========================================================

    print("\n" + "-" * 90)
    print("KERESÉSI ÖSSZESÍTÉS")
    print("-" * 90)

    print(
        f"Vizsgálandó állomásjelöltek: "
        f"{len(vizsgalando)}"
    )

    print(
        f"Felismert szöveges fájlok: "
        f"{len(feldolgozott_fajlok)}"
    )

    print(
        f"Azonosítókat tartalmazó eredményfájlok: "
        f"{len(talalatok)}"
    )

    # --------------------------------------------------------
    # 4.1. A legfontosabb validációs fájlok
    # --------------------------------------------------------

    print("\n" + "-" * 90)
    print("LEHETSÉGES VALIDÁCIÓS EREDMÉNYFÁJLOK")
    print("-" * 90)

    rendezett = sorted(
        talalatok,
        key=lambda elem: (-elem[0], elem[1]),
    )

    for pontszam, fajl, kodok in rendezett[:35]:

        print(f"\n[{pontszam} pont] {fajl}")

        print(
            "Állomásazonosítók: "
            + ", ".join(kodok)
        )

    # --------------------------------------------------------
    # 4.2. Állomásonkénti összesítés
    # --------------------------------------------------------

    print("\n" + "-" * 90)
    print("TR E N T I N O   É S   D É L - T I R O L")
    print("-" * 90)

    for _, allomas in vizsgalando.iterrows():

        kod = allomas["station_id"]

        relevans_fajlok = [
            fajl
            for pontszam, fajl, kodok in talalatok
            if kod in kodok and pontszam >= 2
        ]

        print(
            f"{allomas['regio']:12s} | "
            f"{kod:9s} | "
            f"Lehetséges validációs források: "
            f"{len(relevans_fajlok)}"
        )

    # ========================================================
    # 5. VÉGSŐ TÁJÉKOZTATÁS
    # ========================================================

    print("\n" + "=" * 90)

    print(
        "Az eredmények alapján ellenőrizhetjük, "
        "mely állomások szerepelnek a végleges "
        "statisztikai eredménytáblákban."
    )

    print(
        "\nA station_selection.csv fájlt "
        "a program nem módosította."
    )

    print("=" * 90)


# ============================================================
# 6. PROGRAM INDÍTÁSA
# ============================================================

if __name__ == "__main__":
    main()
