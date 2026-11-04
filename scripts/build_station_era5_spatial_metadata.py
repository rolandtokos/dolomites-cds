
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ERA5 — A 12 REFERENCIAÁLLOMÁS TÉRINFORMATIKAI METAADATAI

Szakdolgozat:
A Dolomitok meteorológiai adatainak térbeli és időbeli elemzése.

A program feladata:
    1. A 12 referenciaállomás metaadatainak beolvasása.
    2. A négy régió validációs adatainak összekapcsolása.
    3. Az állomás- és ERA5-magasságadatok egységesítése.
    4. Az ERA5-rácsponttávolságok ellenőrzése.
    5. A magasságkülönbségek kiszámítása.
    6. Adatminőségi problémák azonosítása.
    7. CSV-, GeoJSON- és ellenőrzési jelentés készítése.

Fontos:
    A program kizárólag létező ERA5-adatokat használ.
    Nem generál mesterséges rácspontokat.
    A forrásállományokat nem módosítja.
"""

from __future__ import annotations

import json

from math import (
    asin,
    cos,
    isclose,
    radians,
    sin,
    sqrt,
)

from pathlib import Path

import pandas as pd


# ============================================================
# 1. PROJEKTBEÁLLÍTÁSOK
# ============================================================

PROJEKT = Path(__file__).resolve().parent.parent

KIMENET = (
    PROJEKT
    / "reports/geospatial/stations/validation_12"
)

ALLOMASOK = (
    KIMENET
    / "validated_station_metadata_12.csv"
)


# ============================================================
# 2. REGIONÁLIS VALIDÁCIÓS ADATFORRÁSOK
# ============================================================

FORRASOK = {

    "Trentino": (
        "data/processed/analytics/stations/meteotrentino/"
        "validation/era5_vs_meteotrentino_summary_2010_2025.csv"
    ),

    "Dél-Tirol": (
        "reports/validation/south_tyrol/"
        "south_tyrol_era5_elevation_mismatch.csv"
    ),

    "Friuli–Venezia Giulia": (
        "data/processed/stations/fvg/validation/"
        "fvg_era5_elevation_mismatch.csv"
    ),

    "Ausztria (Kelet-Tirol)": (
        "data/processed/stations/austria/validation/"
        "austria_era5_elevation_mismatch.csv"
    ),
}


# ============================================================
# 3. ELTÉRŐ OSZLOPNEVEK EGYSÉGESÍTÉSE
# ============================================================

MEZOK = {

    "station_elevation_m": [
        "station_elevation_m",
        "elevation_m",
        "altitude",
    ],

    "era5_elevation_m": [
        "era5_elevation_m",
    ],

    "reported_elevation_difference_m": [
        "elevation_difference_m",
    ],

    "reported_distance_km": [
        "distance_to_era5_grid_km",
        "era5_distance_km",
        "nearest_era5_distance_km",
    ],

    "era5_latitude": [
        "era5_latitude",
        "grid_latitude",
        "era5_lat",
        "grid_lat",
    ],

    "era5_longitude": [
        "era5_longitude",
        "grid_longitude",
        "era5_lon",
        "grid_lon",
    ],

    "source_station_latitude": [
        "station_latitude",
        "latitude",
        "lat",
    ],

    "source_station_longitude": [
        "station_longitude",
        "longitude",
        "lon",
    ],
}


# ============================================================
# 4. CSV-FÁJLOK BEOLVASÁSA
# ============================================================

def csv_olvasasa(fajl: Path) -> pd.DataFrame:
    """
    CSV-adatállomány beolvasása.

    Több karakterkódolást is támogat.
    Az állomásazonosítókat szövegként kezeli.
    """

    utolso_hiba = None

    for kodolas in (
        "utf-8-sig",
        "cp1252",
        "latin-1",
    ):

        try:

            return pd.read_csv(
                fajl,
                encoding=kodolas,
                dtype="string",
            )

        except (
            UnicodeError,
            pd.errors.ParserError,
        ) as hiba:

            utolso_hiba = hiba

    raise ValueError(
        f"Nem olvasható: {fajl}\n"
        f"Hiba: {utolso_hiba}"
    )


# ============================================================
# 5. NUMERIKUS ADATOK ÁTALAKÍTÁSA
# ============================================================

def valos_szam(ertek):
    """
    Egy érték átalakítása lebegőpontos számmá.

    A hiányzó vagy érvénytelen értékekből
    None típusú értéket készít.
    """

    if pd.isna(ertek):
        return None

    try:

        return float(
            str(ertek)
            .strip()
            .replace(",", ".")
        )

    except ValueError:
        return None


# ============================================================
# 6. FÖLDRAJZI TÁVOLSÁG — HAVERSINE-KÉPLET
# ============================================================

def haversine_km(lat1, lon1, lat2, lon2):
    """
    Két földrajzi koordináta légvonalbeli távolsága.

    Koordinátarendszer:
        WGS84

    Módszer:
        Haversine-képlet

    Eredmény:
        kilométer
    """

    a1 = radians(lat1)
    a2 = radians(lat2)

    szelesseg_elteres = a2 - a1

    hosszusag_elteres = radians(
        lon2 - lon1
    )

    a = (
        sin(szelesseg_elteres / 2) ** 2
        + cos(a1)
        * cos(a2)
        * sin(hosszusag_elteres / 2) ** 2
    )

    return (
        6371.0088
        * 2
        * asin(min(1, sqrt(a)))
    )


# ============================================================
# 7. ISMÉTLŐDŐ FORRÁSÉRTÉKEK ELLENŐRZÉSE
# ============================================================

def egyseges_ertek(
    sorok,
    oszlop,
    hibak,
    allomas_kod,
):
    """
    Az ismétlődő validációs rekordok ellenőrzése.

    Ha ugyanahhoz az állomáshoz egy mezőben
    eltérő értékek tartoznak, nem választunk
    önkényesen az adatok közül.

    Az eltérést külön jelezzük.
    """

    ertekek = [
        valos_szam(ertek)
        for ertek in sorok[oszlop]
    ]

    ertekek = [
        ertek
        for ertek in ertekek
        if ertek is not None
    ]

    if not ertekek:
        return None

    elso = ertekek[0]

    for ertek in ertekek[1:]:

        if not isclose(
            elso,
            ertek,
            rel_tol=0,
            abs_tol=1e-5,
        ):

            hibak.append(
                f"{allomas_kod}: eltérő "
                f"{oszlop} értékek a forrásban"
            )

            return None

    return elso


# ============================================================
# 8. REGIONÁLIS MEZŐK EGYSÉGESÍTÉSE
# ============================================================

def forras_mezok(sorok, hibak, allomas_kod):
    """
    A különböző regionális adatforrásokból
    egységes térinformatikai értékeket állít elő.
    """

    eredmeny = {}

    oszlopok = {
        oszlop.lower().strip(): oszlop
        for oszlop in sorok.columns
    }

    for celnev, lehetseges_nevek in MEZOK.items():

        talalt = next(
            (
                oszlopok[nev]
                for nev in lehetseges_nevek
                if nev in oszlopok
            ),
            None,
        )

        if talalt:

            eredmeny[celnev] = egyseges_ertek(
                sorok,
                talalt,
                hibak,
                allomas_kod,
            )

        else:

            eredmeny[celnev] = None

    return eredmeny


# ============================================================
# 9. TÉRINFORMATIKAI ADATOK ÖSSZEKAPCSOLÁSA
# ============================================================

def feldolgozas():
    """
    A 12 referenciaállomás összekapcsolása
    az ERA5-validáció térinformatikai adataival.
    """

    if not ALLOMASOK.exists():

        raise FileNotFoundError(
            f"Hiányzó állomási metaadat: {ALLOMASOK}"
        )

    allomasok = csv_olvasasa(
        ALLOMASOK
    )

    kotelezo = {
        "regio",
        "station_id",
        "latitude",
        "longitude",
    }

    hianyzok = (
        kotelezo
        - set(allomasok.columns)
    )

    if hianyzok:

        raise ValueError(
            f"Hiányzó oszlopok: {sorted(hianyzok)}"
        )

    # A bemeneti adatok teljességének ellenőrzése.
    if (
        len(allomasok) != 12
        or allomasok["regio"].nunique() != 4
    ):

        raise ValueError(
            "A bemenet nem pontosan "
            "12 állomást és 4 régiót tartalmaz."
        )

    if allomasok.duplicated(
        ["regio", "station_id"]
    ).any():

        raise ValueError(
            "Duplikált állomásazonosítók találhatók."
        )

    allomasok["station_id"] = (
        allomasok["station_id"].str.strip()
    )

    eredmenyek = []
    figyelmeztetesek = []

    # --------------------------------------------------------
    # 9.1. Régiónkénti feldolgozás
    # --------------------------------------------------------

    for regio, relativ_utvonal in FORRASOK.items():

        fajl = (
            PROJEKT
            / relativ_utvonal
        )

        if not fajl.exists():

            raise FileNotFoundError(
                f"Hiányzó validációs forrás: {fajl}"
            )

        forras = csv_olvasasa(fajl)

        azonosito = next(
            (
                oszlop
                for oszlop in (
                    "station_id",
                    "station_code",
                    "station_name",
                )
                if oszlop in forras.columns
            ),
            None,
        )

        if azonosito is None:

            raise ValueError(
                f"Nincs állomásazonosító: {fajl}"
            )

        forras[azonosito] = (
            forras[azonosito].str.strip()
        )

        regio_allomasai = allomasok[
            allomasok["regio"] == regio
        ]

        print(
            f"\n{regio}: "
            f"{len(regio_allomasai)} állomás"
        )

        # ----------------------------------------------------
        # 9.2. Állomásonkénti ellenőrzés
        # ----------------------------------------------------

        for _, allomas in regio_allomasai.iterrows():

            kod = str(
                allomas["station_id"]
            )

            hibak = []

            resz = forras[
                forras[azonosito] == kod
            ]

            if resz.empty:

                hibak.append(
                    "Nincs állomásazonosító-egyezés "
                    "a validációs forrásban."
                )

                adatok = {
                    mezo: None
                    for mezo in MEZOK
                }

            else:

                adatok = forras_mezok(
                    resz,
                    hibak,
                    kod,
                )

            # ------------------------------------------------
            # 9.3. Valódi állomáskoordináták
            # ------------------------------------------------

            lat = valos_szam(
                allomas["latitude"]
            )

            lon = valos_szam(
                allomas["longitude"]
            )

            if (
                lat is None
                or lon is None
                or not (-90 <= lat <= 90)
                or not (-180 <= lon <= 180)
            ):

                raise ValueError(
                    f"Hibás állomáskoordináták: "
                    f"{regio} / {kod}"
                )

            # A validációs forrásban szereplő
            # állomáskoordináták ellenőrzése.
            forras_lat = adatok[
                "source_station_latitude"
            ]

            forras_lon = adatok[
                "source_station_longitude"
            ]

            if (
                forras_lat is not None
                and forras_lon is not None
            ):

                elteres_km = haversine_km(
                    lat,
                    lon,
                    forras_lat,
                    forras_lon,
                )

                if elteres_km > 0.1:

                    hibak.append(
                        "Az állomáskoordináták eltérése "
                        "meghaladja a 100 métert."
                    )

            # ------------------------------------------------
            # 9.4. Tengerszint feletti magasság
            # ------------------------------------------------

            eredeti_magassag = valos_szam(
                allomas.get("elevation_m")
            )

            forras_magassag = adatok[
                "station_elevation_m"
            ]

            if (
                eredeti_magassag is not None
                and forras_magassag is not None
            ):

                if abs(
                    eredeti_magassag - forras_magassag
                ) > 1:

                    hibak.append(
                        "Az állomásmagasságok eltérése "
                        "meghaladja az 1 métert."
                    )

            magassag = (
                forras_magassag
                if forras_magassag is not None
                else eredeti_magassag
            )

            # ------------------------------------------------
            # 9.5. ERA5-rácspontok
            # ------------------------------------------------

            era5_lat = adatok[
                "era5_latitude"
            ]

            era5_lon = adatok[
                "era5_longitude"
            ]

            szamitott_tavolsag = None

            if (
                era5_lat is not None
                and era5_lon is not None
            ):

                if (
                    -90 <= era5_lat <= 90
                    and -180 <= era5_lon <= 180
                ):

                    szamitott_tavolsag = haversine_km(
                        lat,
                        lon,
                        era5_lat,
                        era5_lon,
                    )

                else:

                    hibak.append(
                        "Érvénytelen ERA5-koordináta."
                    )

                    era5_lat = None
                    era5_lon = None

            # A korábban közölt ERA5-távolság.
            kozolt_tavolsag = adatok[
                "reported_distance_km"
            ]

            if (
                kozolt_tavolsag is not None
                and kozolt_tavolsag < 0
            ):

                hibak.append(
                    "Negatív ERA5-rácsponttávolság."
                )

            # A közölt és újraszámított
            # távolságok összehasonlítása.
            if (
                szamitott_tavolsag is not None
                and kozolt_tavolsag is not None
            ):

                if abs(
                    szamitott_tavolsag
                    - kozolt_tavolsag
                ) > 0.5:

                    hibak.append(
                        "A közölt és újraszámított "
                        "távolság eltérése meghaladja "
                        "a 0,5 kilométert."
                    )

            # ------------------------------------------------
            # 9.6. Magasságkülönbség ellenőrzése
            # ------------------------------------------------

            era5_magassag = adatok[
                "era5_elevation_m"
            ]

            if (
                magassag is not None
                and era5_magassag is not None
            ):

                magassagkulonbseg = (
                    magassag - era5_magassag
                )

            else:

                magassagkulonbseg = None

            kozolt_magassagkulonbseg = adatok[
                "reported_elevation_difference_m"
            ]

            if (
                magassagkulonbseg is not None
                and kozolt_magassagkulonbseg is not None
            ):

                if abs(
                    abs(magassagkulonbseg)
                    - abs(kozolt_magassagkulonbseg)
                ) > 1:

                    hibak.append(
                        "Eltérő abszolút "
                        "magasságkülönbségek."
                    )

            # Az abszolút magasságkülönbség
            # független az előjelkonvenciótól.
            if magassagkulonbseg is not None:

                abszolut_elteres = abs(
                    magassagkulonbseg
                )

            elif kozolt_magassagkulonbseg is not None:

                abszolut_elteres = abs(
                    kozolt_magassagkulonbseg
                )

            else:

                abszolut_elteres = None

            # ------------------------------------------------
            # 9.7. Egységesített eredményrekord
            # ------------------------------------------------

            eredmenyek.append({

                "regio": regio,

                "station_id": kod,

                "station_name": str(
                    allomas.get("station_name", kod)
                ),

                "latitude": lat,

                "longitude": lon,

                "station_elevation_m": magassag,

                "era5_latitude": era5_lat,

                "era5_longitude": era5_lon,

                "era5_elevation_m": era5_magassag,

                "reported_distance_km": (
                    kozolt_tavolsag
                ),

                "computed_distance_km": (
                    szamitott_tavolsag
                ),

                "station_minus_era5_elevation_m": (
                    magassagkulonbseg
                ),

                "reported_elevation_difference_m": (
                    kozolt_magassagkulonbseg
                ),

                "absolute_elevation_difference_m": (
                    abszolut_elteres
                ),

                "validation_source": (
                    relativ_utvonal
                ),

                "quality_flags": (
                    " | ".join(hibak)
                ),
            })

            # Az állomási figyelmeztetések
            # hozzáadása az összesített jelentéshez.
            for hiba in hibak:

                figyelmeztetesek.append(
                    f"{regio} / {kod}: {hiba}"
                )

            print(
                f"  {kod}: "
                f"távolság={kozolt_tavolsag}, "
                f"ERA5-koordináta="
                f"{era5_lat is not None and era5_lon is not None}, "
                f"figyelmeztetések={len(hibak)}"
            )

    return (
        pd.DataFrame(eredmenyek),
        figyelmeztetesek,
    )


# ============================================================
# 10. GIS-KOMPATIBILIS GEOJSON LÉTREHOZÁSA
# ============================================================

def geojson_mentese(adat, cel):
    """
    A meteorológiai állomások GeoJSON-exportja.

    Koordinátarendszer:
        WGS84 — EPSG:4326

    Koordinátasorrend:
        [hosszúság, szélesség]
    """

    elemek = []

    for _, sor in adat.iterrows():

        tulajdonsagok = {}

        for oszlop, ertek in sor.items():

            if oszlop in (
                "latitude",
                "longitude",
            ):
                continue

            tulajdonsagok[oszlop] = (
                None
                if pd.isna(ertek)
                else ertek
            )

        elemek.append({

            "type": "Feature",

            "geometry": {

                "type": "Point",

                "coordinates": [
                    float(sor["longitude"]),
                    float(sor["latitude"]),
                ],
            },

            "properties": tulajdonsagok,
        })

    geojson = {

        "type": "FeatureCollection",

        "features": elemek,
    }

    cel.write_text(
        json.dumps(
            geojson,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )


# ============================================================
# 11. FŐPROGRAM ÉS EREDMÉNYEK MENTÉSE
# ============================================================

def main():

    print("=" * 85)
    print(
        "ERA5 — 12 ÁLLOMÁS TÉRINFORMATIKAI "
        "METAADATAINAK ÖSSZEKAPCSOLÁSA"
    )
    print("=" * 85)

    adat, figyelmeztetesek = feldolgozas()

    KIMENET.mkdir(
        parents=True,
        exist_ok=True,
    )

    # --------------------------------------------------------
    # 11.1. Kimeneti fájlnevek
    # --------------------------------------------------------

    csv = (
        KIMENET
        / "station_era5_spatial_metadata_12.csv"
    )

    geojson = (
        KIMENET
        / "station_era5_spatial_metadata_12.geojson"
    )

    jelent = (
        KIMENET
        / "station_era5_spatial_quality_report.txt"
    )

    # --------------------------------------------------------
    # 11.2. CSV-export
    # --------------------------------------------------------

    adat.to_csv(
        csv,
        index=False,
        encoding="utf-8-sig",
        float_format="%.6f",
    )

    # --------------------------------------------------------
    # 11.3. GeoJSON-export
    # --------------------------------------------------------

    geojson_mentese(
        adat,
        geojson,
    )

    # --------------------------------------------------------
    # 11.4. Adatminőségi összesítés
    # --------------------------------------------------------

    db_tavolsag = int(
        adat["reported_distance_km"]
        .notna()
        .sum()
    )

    db_racspont = int(
        adat[
            [
                "era5_latitude",
                "era5_longitude",
            ]
        ]
        .notna()
        .all(axis=1)
        .sum()
    )

    db_magassag = int(
        adat["absolute_elevation_difference_m"]
        .notna()
        .sum()
    )

    jelentessorok = [

        "ERA5 — TÉRINFORMATIKAI ADATMINŐSÉGI ELLENŐRZÉS",

        "=" * 72,

        f"Vizsgált állomások: {len(adat)}",

        f"Közölt rácsponttávolsággal: {db_tavolsag}",

        f"Tényleges ERA5-rácspontkoordinátával: {db_racspont}",

        f"Abszolút magasságkülönbséggel: {db_magassag}",

        f"Figyelmeztetések: {len(figyelmeztetesek)}",

        "",

        "A távolságok a validációs forrásokból származnak.",

        (
            "Az állomási validációs rács nem feltétlenül "
            "azonos az 50 pontos GEE-ráccsal."
        ),

        "",

        "FIGYELMEZTETÉSEK:",

        *(
            figyelmeztetesek
            or ["Nincs feltárt eltérés."]
        ),
    ]

    jelent.write_text(
        "\n".join(jelentessorok) + "\n",
        encoding="utf-8",
    )

    # --------------------------------------------------------
    # 11.5. Eredmények megjelenítése
    # --------------------------------------------------------

    print("\n" + "=" * 85)
    print("TÉRINFORMATIKAI ADATMINŐSÉGI ÖSSZESÍTÉS")
    print("=" * 85)

    for sor in jelentessorok[:7]:
        print(sor)

    print("\nElkészült állományok:")

    for fajl in (
        csv,
        geojson,
        jelent,
    ):

        print(f"  {fajl}")

    if figyelmeztetesek:

        print(
            "\nFIGYELEM: Egyes adatok további "
            "ellenőrzést igényelnek!"
        )

    print("\n" + "=" * 85)
    print("TÉRINFORMATIKAI METAADATOK ELKÉSZÜLTEK")
    print("=" * 85)


# ============================================================
# 12. PROGRAM INDÍTÁSA
# ============================================================

if __name__ == "__main__":
    main()
