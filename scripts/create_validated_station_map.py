
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ERA5 — 12 VALIDÁCIÓS ÁLLOMÁS TÉRINFORMATIKAI TÉRKÉPE

Szakdolgozat:
A Dolomitok meteorológiai adatainak térbeli és időbeli elemzése.

A program feladata:
    1. A korábban azonosított állomásadatok betöltése.
    2. A validációs fájlokban szereplő 12 állomás kiválasztása.
    3. Az állomások koordinátáinak ellenőrzése.
    4. GIS-kompatibilis GeoJSON-adatállomány készítése.
    5. Interaktív domborzati térkép létrehozása.
    6. Nagy felbontású, statikus ellenőrző ábra készítése.

Fontos:
    Ez egy 12 állomásos ellenőrző munkaváltozat.
    A végleges 10 elsődleges állomást külön ellenőrizzük.

    A program nem módosítja a station_selection.csv fájlt.
    Nem generál mesterséges ERA5-rácspontokat.
"""

import json

from html import escape
from math import cos, radians
from pathlib import Path

import folium
import matplotlib.pyplot as plt
import pandas as pd


# ============================================================
# 1. PROJEKTBEÁLLÍTÁSOK
# ============================================================

PROJEKT_GYOKER = Path(__file__).resolve().parent.parent

# A korábbi térinformatikai script által létrehozott fájl.
FORRAS = (
    PROJEKT_GYOKER
    / "reports/geospatial/stations/station_selection.csv"
)

# A 12 állomás külön kimeneti könyvtárat kap.
KIMENET = (
    PROJEKT_GYOKER
    / "reports/geospatial/stations/validation_12"
)


# ============================================================
# 2. VALIDÁCIÓS ÁLLOMÁSOK
# ============================================================

# Ezek az állomásazonosítók a korábban elkészült
# állomási validációs eredményfájlokból származnak.

VALIDACIOS_ALLOMASOK = {
    "Trentino": [
        "T0032",
        "T0103",
        "T0179",
    ],

    "Dél-Tirol": [
        "11400MS",
        "22210MS",
        "41000MS",
    ],

    "Friuli–Venezia Giulia": [
        "ENE",
        "FSP",
        "PIA",
    ],

    "Ausztria (Kelet-Tirol)": [
        "55",
        "130",
        "185",
    ],
}

# A négy régió egységes térképszínei.
REGIO_SZINEK = {
    "Trentino": "#d95f02",
    "Dél-Tirol": "#1f78b4",
    "Friuli–Venezia Giulia": "#6a3d9a",
    "Ausztria (Kelet-Tirol)": "#238b45",
}


# ============================================================
# 3. ÁLLOMÁSADATOK BETÖLTÉSE ÉS ELLENŐRZÉSE
# ============================================================

def allomasok_betoltese():
    """
    Betölti a korábban létrehozott állomás-metaadatokat.

    Ellenőrzések:
        - állomásazonosítók megléte,
        - régiónként három állomás,
        - érvényes földrajzi koordináták,
        - ismétlődő azonosítók kiszűrése.
    """

    if not FORRAS.exists():

        raise FileNotFoundError(
            f"Nem található a kijelölő tábla: {FORRAS}\n"
            "Előbb futtasd a térinformatikai előkészítő scriptet!"
        )

    adat = pd.read_csv(
        FORRAS,
        dtype={"station_id": "string"},
    )

    kotelezo = {
        "regio",
        "station_id",
        "latitude",
        "longitude",
    }

    hianyzok = kotelezo - set(adat.columns)

    if hianyzok:

        raise ValueError(
            f"Hiányzó oszlopok: {', '.join(sorted(hianyzok))}"
        )

    # Az állomásazonosítók egységesítése.
    adat["station_id"] = (
        adat["station_id"]
        .astype("string")
        .str.strip()
        .str.replace(r"\.0$", "", regex=True)
    )

    adat["regio"] = (
        adat["regio"]
        .astype("string")
        .str.strip()
    )

    # Hiányzó opcionális oszlopok pótlása.
    if "station_name" not in adat.columns:
        adat["station_name"] = adat["station_id"]

    if "elevation_m" not in adat.columns:
        adat["elevation_m"] = float("nan")

    # Numerikus koordináták biztosítása.
    for oszlop in (
        "latitude",
        "longitude",
        "elevation_m",
    ):

        adat[oszlop] = pd.to_numeric(
            adat[oszlop],
            errors="coerce",
        )

    # Az ismétlődő állomásazonosítók ellenőrzése.
    if adat.duplicated(
        ["regio", "station_id"]
    ).any():

        raise ValueError(
            "Ismétlődő állomásazonosító található!"
        )

    reszek = []

    # --------------------------------------------------------
    # 3.1. A 12 állomás kiválasztása
    # --------------------------------------------------------

    for regio, kodok in VALIDACIOS_ALLOMASOK.items():

        resz = adat.loc[
            (adat["regio"] == regio)
            & adat["station_id"].isin(kodok)
        ].copy()

        tenyleges = set(
            resz["station_id"].dropna().tolist()
        )

        hianyzok = set(kodok) - tenyleges

        if hianyzok:

            raise ValueError(
                f"{regio}: hiányzó állomások: "
                f"{', '.join(sorted(hianyzok))}"
            )

        if resz[
            ["latitude", "longitude"]
        ].isna().any().any():

            raise ValueError(
                f"{regio}: hiányzó földrajzi koordináta!"
            )

        # Érvényes földrajzi koordinátatartományok.
        if (
            not resz["latitude"].between(-90, 90).all()
            or not resz["longitude"].between(-180, 180).all()
        ):

            raise ValueError(
                f"{regio}: érvénytelen koordináta!"
            )

        # Az állomások rendezése az előre megadott
        # validációs lista sorrendjében.
        resz["station_id"] = pd.Categorical(
            resz["station_id"],
            categories=kodok,
            ordered=True,
        )

        resz = resz.sort_values("station_id")

        resz["station_id"] = (
            resz["station_id"].astype("string")
        )

        reszek.append(resz)

        print(
            f"{regio}: {len(resz)} azonosított állomás"
        )

    eredmeny = pd.concat(
        reszek,
        ignore_index=True,
    )

    if len(eredmeny) != 12:

        raise ValueError(
            "A kiválasztott állomások száma nem 12!"
        )

    return eredmeny


# ============================================================
# 4. GEOJSON ADATÁLLOMÁNY LÉTREHOZÁSA
# ============================================================

def geojson_mentese(adat, cel):
    """
    GIS-kompatibilis pontadatok előállítása.

    Koordinátarendszer:
        WGS84 (EPSG:4326)

    Koordinátasorrend:
        [hosszúság, szélesség]
    """

    elemek = []

    for _, sor in adat.iterrows():

        magassag = (
            None
            if pd.isna(sor["elevation_m"])
            else float(sor["elevation_m"])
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

            "properties": {
                "regio": str(sor["regio"]),

                "station_id": str(sor["station_id"]),

                "station_name": str(sor["station_name"]),

                "elevation_m": magassag,

                "megjegyzes": (
                    "Validációs fájlban azonosított állomás; "
                    "a végleges 10-es lista még ellenőrizendő"
                ),
            },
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
        ),
        encoding="utf-8",
    )


# ============================================================
# 5. INTERAKTÍV DOMBORZATI TÉRKÉP
# ============================================================

def html_terkep_mentese(adat, cel):
    """
    Folium-alapú interaktív domborzati térkép.

    Funkciók:
        - domborzati háttér,
        - utcai háttértérkép,
        - négy kapcsolható régióréteg,
        - kattintható meteorológiai állomások,
        - koordináták és magasság megjelenítése.
    """

    terkep = folium.Map(
        location=[
            adat["latitude"].mean(),
            adat["longitude"].mean(),
        ],
        tiles=None,
        zoom_start=8,
        control_scale=True,
    )

    # Utcai háttértérkép.
    folium.TileLayer(
        "OpenStreetMap",
        name="Utcai térkép",
        show=False,
    ).add_to(terkep)

    # Domborzati háttértérkép.
    folium.TileLayer(
        (
            "https://server.arcgisonline.com/ArcGIS/"
            "rest/services/World_Shaded_Relief/"
            "MapServer/tile/{z}/{y}/{x}"
        ),
        name="Domborzati térkép",
        attr="Esri, USGS, NOAA",
    ).add_to(terkep)

    # --------------------------------------------------------
    # 5.1. Állomások régiónként
    # --------------------------------------------------------

    for regio, resz in adat.groupby(
        "regio",
        sort=False,
    ):

        reteg = folium.FeatureGroup(
            name=regio
        )

        for _, sor in resz.iterrows():

            magassag = (
                "nincs adat"
                if pd.isna(sor["elevation_m"])
                else f"{sor['elevation_m']:.0f} m"
            )

            # Az állomáshoz tartozó információs ablak.
            tartalom = (
                f"<b>{escape(str(sor['station_name']))}</b><br>"
                f"Azonosító: {escape(str(sor['station_id']))}<br>"
                f"Régió: {escape(regio)}<br>"
                f"Magasság: {magassag}<br>"
                f"Szélesség: {sor['latitude']:.5f}<br>"
                f"Hosszúság: {sor['longitude']:.5f}"
            )

            folium.CircleMarker(
                location=[
                    float(sor["latitude"]),
                    float(sor["longitude"]),
                ],

                radius=7,

                color="white",
                weight=2,

                fill=True,
                fill_color=REGIO_SZINEK[regio],
                fill_opacity=1,

                tooltip=(
                    f"{sor['station_id']} — {regio}"
                ),

                popup=folium.Popup(
                    tartalom,
                    max_width=320,
                ),
            ).add_to(reteg)

        reteg.add_to(terkep)

    # --------------------------------------------------------
    # 5.2. Térképkivágat és rétegvezérlés
    # --------------------------------------------------------

    terkep.fit_bounds([
        [
            adat["latitude"].min(),
            adat["longitude"].min(),
        ],
        [
            adat["latitude"].max(),
            adat["longitude"].max(),
        ],
    ])

    folium.LayerControl(
        collapsed=False
    ).add_to(terkep)

    terkep.save(str(cel))


# ============================================================
# 6. STATIKUS ELLENŐRZŐ TÉRKÉP
# ============================================================

def png_terkep_mentese(adat, cel):
    """
    Nagy felbontású PNG-térkép készítése.

    Ez egy egyszerű állomás-eloszlási térkép.
    Domborzati háttért nem tartalmaz.

    A végleges dolgozati domborzati térképet
    külön térinformatikai feldolgozással készítjük.
    """

    abra, tengely = plt.subplots(
        figsize=(12, 7)
    )

    for regio, resz in adat.groupby(
        "regio",
        sort=False,
    ):

        tengely.scatter(
            resz["longitude"],
            resz["latitude"],

            s=90,
            color=REGIO_SZINEK[regio],

            edgecolors="white",
            label=regio,
        )

        # Állomásazonosítók feltüntetése.
        for _, sor in resz.iterrows():

            tengely.annotate(
                str(sor["station_id"]),

                (
                    sor["longitude"],
                    sor["latitude"],
                ),

                xytext=(5, 5),
                textcoords="offset points",
                fontsize=9,
            )

    tengely.set_title(
        "A validációs fájlokban azonosított "
        "12 meteorológiai állomás"
    )

    tengely.set_xlabel(
        "Földrajzi hosszúság (°)"
    )

    tengely.set_ylabel(
        "Földrajzi szélesség (°)"
    )

    # A földrajzi koordináták arányának korrigálása.
    tengely.set_aspect(
        1 / cos(
            radians(
                float(adat["latitude"].mean())
            )
        )
    )

    tengely.grid(alpha=0.3)
    tengely.legend(loc="best")

    abra.tight_layout()

    abra.savefig(
        cel,
        dpi=250,
        bbox_inches="tight",
    )

    plt.close(abra)


# ============================================================
# 7. FŐPROGRAM
# ============================================================

def main():
    """
    A 12 állomás térinformatikai
    ellenőrző állományainak létrehozása.
    """

    print("=" * 90)
    print("ERA5 — 12 ÁLLOMÁS TÉRINFORMATIKAI ELLENŐRZÉSE")
    print("=" * 90)

    # --------------------------------------------------------
    # 7.1. Adatok betöltése
    # --------------------------------------------------------

    adat = allomasok_betoltese()

    KIMENET.mkdir(
        parents=True,
        exist_ok=True,
    )

    # --------------------------------------------------------
    # 7.2. Kimeneti fájlok
    # --------------------------------------------------------

    csv = (
        KIMENET
        / "validated_station_metadata_12.csv"
    )

    geojson = (
        KIMENET
        / "validated_station_points_12.geojson"
    )

    html = (
        KIMENET
        / "validated_station_map_12.html"
    )

    png = (
        KIMENET
        / "validated_station_map_12.png"
    )

    # --------------------------------------------------------
    # 7.3. Térinformatikai állományok elkészítése
    # --------------------------------------------------------

    adat.to_csv(
        csv,
        index=False,
        encoding="utf-8-sig",
    )

    geojson_mentese(
        adat,
        geojson,
    )

    html_terkep_mentese(
        adat,
        html,
    )

    png_terkep_mentese(
        adat,
        png,
    )

    # --------------------------------------------------------
    # 7.4. Összesítés
    # --------------------------------------------------------

    print("\nElkészült állományok:")

    for cel in (csv, geojson, html, png):
        print(f"  {cel}")

    print(
        "\nA station_selection.csv fájlt nem módosítottuk."
    )

    print(
        "A 10 elsődleges referenciaállomás "
        "listáját külön egyeztetjük."
    )


# ============================================================
# 8. PROGRAM INDÍTÁSA
# ============================================================

if __name__ == "__main__":
    main()
