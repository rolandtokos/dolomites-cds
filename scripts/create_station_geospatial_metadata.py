
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ERA5 — METEOROLÓGIAI ÁLLOMÁSOK TÉRINFORMATIKAI FELDOLGOZÁSA

Szakdolgozat: Dolomitok meteorológiai és klímaelemzése

A program feladatai:
    1. A négy vizsgált alpesi régió állomásadatainak beolvasása.
    2. Az állomások koordinátáinak egységesítése.
    3. Az állomásjelöltek interaktív térképes megjelenítése.
    4. A tíz referenciaállomás kiválasztásának támogatása.
    5. GIS-kompatibilis GeoJSON-adatállományok létrehozása.
    6. A végleges állomástérképek elkészítése.
    7. Opcionálisan az ERA5-rácspontok hozzárendelése.

A program nem módosítja az eredeti meteorológiai adatokat.
"""

import argparse
import json

from html import escape
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

import folium
import matplotlib.pyplot as plt
import pandas as pd


# ============================================================
# 1. PROJEKTBEÁLLÍTÁSOK
# ============================================================

PROJEKT_GYOKER = Path(__file__).resolve().parent.parent

KIMENET = (
    PROJEKT_GYOKER
    / "reports/geospatial/stations"
)

KIJELOLO_FAJL = KIMENET / "station_selection.csv"


# ============================================================
# 2. A NÉGY VIZSGÁLT RÉGIÓ ADATFORRÁSAI
# ============================================================

FORRASOK = {
    "Trentino": (
        "data/processed/analytics/stations/"
        "meteotrentino/station_coverage_summary_2010_2025.csv"
    ),

    "Dél-Tirol": (
        "data/processed/stations/south_tyrol/"
        "corrected_daily/"
        "south_tyrol_corrected_daily_coverage_summary_2010_2025.csv"
    ),

    "Friuli–Venezia Giulia": (
        "data/processed/stations/fvg/"
        "fvg_selected_daily_summary_2010_2025.csv"
    ),

    "Ausztria (Kelet-Tirol)": (
        "data/processed/stations/austria/"
        "geosphere_selected_daily_summary_2010_2025.csv"
    ),
}


# Kiegészítő állomási metaadatforrások.
METAADAT_FORRASOK = {
    "Trentino": (
        "data/processed/analytics/stations/"
        "meteotrentino_station_candidates_enriched.csv"
    ),

    "Dél-Tirol": (
        "data/processed/stations/south_tyrol/"
        "south_tyrol_station_metadata.csv"
    ),

    "Friuli–Venezia Giulia": (
        "data/processed/stations/fvg/"
        "fvg_osmer_archive_station_catalog.csv"
    ),

    "Ausztria (Kelet-Tirol)": (
        "data/processed/stations/austria/"
        "geosphere_hourly_canonical_stations.csv"
    ),
}


# Az egyes régiók egységes térképszínei.
REGIO_SZINEK = {
    "Trentino": "#d95f02",
    "Dél-Tirol": "#1f78b4",
    "Friuli–Venezia Giulia": "#6a3d9a",
    "Ausztria (Kelet-Tirol)": "#238b45",
}


# ============================================================
# 3. CSV- ÉS PARQUET-FÁJLOK BEOLVASÁSA
# ============================================================

def adat_beolvasasa(fajl):
    """
    Beolvassa a megadott adatállományt.

    Támogatott formátumok:
        - CSV
        - Parquet

    CSV esetén több karakterkódolást is kipróbál.
    """

    if fajl.suffix.lower() == ".parquet":
        return pd.read_parquet(fajl)

    for kodolas in ("utf-8-sig", "cp1252", "latin-1"):

        try:
            return pd.read_csv(
                fajl,
                encoding=kodolas,
                sep=None,
                engine="python",
            )

        except UnicodeError:
            continue

    raise ValueError(
        f"Nem sikerült beolvasni: {fajl}"
    )


# ============================================================
# 4. OSZLOPNEVEK FELISMERÉSE
# ============================================================

def oszlop_keresese(adat, lehetseges_nevek):
    """
    Azonos jelentésű oszlopok felismerése.

    Például:
        latitude / lat / station_latitude
        longitude / lon / station_longitude
    """

    oszlop_szotar = {
        str(oszlop).strip().lower(): oszlop
        for oszlop in adat.columns
    }

    for nev in lehetseges_nevek:

        if nev in oszlop_szotar:
            return oszlop_szotar[nev]

    return None


# ============================================================
# 5. ÁLLOMÁSI ADATOK EGYSÉGESÍTÉSE
# ============================================================

def allomasok_egysegesitese(adat, regio):
    """
    Egységes állomási metaadattáblát készít.

    Kimeneti mezők:
        regio
        station_id
        station_name
        latitude
        longitude
        elevation_m

    A koordináták WGS84 földrajzi koordináták.
    """

    azonosito = oszlop_keresese(
        adat,
        ["station_id", "station_code", "id", "name"],
    )

    szelesseg = oszlop_keresese(
        adat,
        [
            "station_latitude",
            "latitude",
            "lat",
            "latitudine",
        ],
    )

    hosszusag = oszlop_keresese(
        adat,
        [
            "station_longitude",
            "longitude",
            "lon",
            "lng",
            "longitudine",
        ],
    )

    allomasnev = oszlop_keresese(
        adat,
        ["station_name", "name", "denominazione"],
    )

    magassag = oszlop_keresese(
        adat,
        [
            "elevation_m",
            "elevation",
            "altitude_m",
            "altitude",
            "height_m",
            "quota",
        ],
    )

    if not all([azonosito, szelesseg, hosszusag]):

        raise ValueError(
            f"Hiányzó állomási koordináta: {regio}"
        )

    eredmeny = pd.DataFrame({
        "regio": regio,

        "station_id": (
            adat[azonosito]
            .astype("string")
            .str.strip()
            .str.replace(r"\.0$", "", regex=True)
        ),

        "station_name": (
            adat[allomasnev].astype("string")
            if allomasnev
            else adat[azonosito].astype("string")
        ),

        "latitude": pd.to_numeric(
            adat[szelesseg],
            errors="coerce",
        ),

        "longitude": pd.to_numeric(
            adat[hosszusag],
            errors="coerce",
        ),

        "elevation_m": (
            pd.to_numeric(adat[magassag], errors="coerce")
            if magassag
            else float("nan")
        ),
    })

    eredmeny = eredmeny.dropna(
        subset=[
            "station_id",
            "latitude",
            "longitude",
        ]
    )

    return (
        eredmeny
        .drop_duplicates(["regio", "station_id"])
        .reset_index(drop=True)
    )


# ============================================================
# 6. FÖLDRAJZI TÁVOLSÁG SZÁMÍTÁSA
# ============================================================

def tavolsag_km(lat1, lon1, lat2, lon2):
    """
    Két földrajzi koordináta közötti távolság.

    Módszer:
        Haversine-képlet

    Eredmény:
        kilométer

    A módszer légvonalbeli földrajzi távolságot számol.
    """

    lat1, lon1, lat2, lon2 = map(
        radians,
        (lat1, lon1, lat2, lon2),
    )

    a = (
        sin((lat2 - lat1) / 2) ** 2
        + cos(lat1)
        * cos(lat2)
        * sin((lon2 - lon1) / 2) ** 2
    )

    return 12742.0176 * asin(
        min(1.0, sqrt(a))
    )


# ============================================================
# 7. ÁLLOMÁSJELÖLTEK ÖSSZEGYŰJTÉSE
# ============================================================

def allomasjeloltek_betoltese():
    """
    A négy vizsgált régió állomásjelöltjeinek
    összegyűjtése és kiegészítése metaadatokkal.

    Amennyiben lehetséges, hozzárendeli:
        - az állomás nevét,
        - a tengerszint feletti magasságot.
    """

    regio_adatok = []

    for regio, utvonal in FORRASOK.items():

        fajl = PROJEKT_GYOKER / utvonal

        if not fajl.exists():

            raise FileNotFoundError(
                f"Hiányzó állomásadat: {fajl}"
            )

        alap = allomasok_egysegesitese(
            adat_beolvasasa(fajl),
            regio,
        )

        meta_fajl = (
            PROJEKT_GYOKER
            / METAADAT_FORRASOK[regio]
        )

        if meta_fajl.exists():

            meta = allomasok_egysegesitese(
                adat_beolvasasa(meta_fajl),
                regio,
            )

            for index, sor in alap.iterrows():

                talalat = meta[
                    meta["station_id"] == sor["station_id"]
                ]

                # Ha az állomásazonosító eltér,
                # megpróbáljuk koordináta alapján
                # azonosítani ugyanazt az állomást.
                if talalat.empty:

                    tavolsagok = meta.apply(
                        lambda m: tavolsag_km(
                            sor["latitude"],
                            sor["longitude"],
                            m["latitude"],
                            m["longitude"],
                        ),
                        axis=1,
                    )

                    # 50 méteren belüli egyezést fogadunk el.
                    if (
                        not tavolsagok.empty
                        and tavolsagok.min() <= 0.05
                    ):

                        talalat = meta.loc[
                            [tavolsagok.idxmin()]
                        ]

                if not talalat.empty:

                    m = talalat.iloc[0]

                    if (
                        pd.isna(sor["elevation_m"])
                        and pd.notna(m["elevation_m"])
                    ):

                        alap.at[
                            index,
                            "elevation_m"
                        ] = m["elevation_m"]

                    if (
                        str(sor["station_name"])
                        == str(sor["station_id"])
                    ):

                        alap.at[
                            index,
                            "station_name"
                        ] = m["station_name"]

        alap["koordinata_forrasa"] = utvonal

        print(
            f"{regio}: {len(alap)} állomásjelölt"
        )

        regio_adatok.append(alap)

    return pd.concat(
        regio_adatok,
        ignore_index=True,
    )


# ============================================================
# 8. A VÉGLEGES ÁLLOMÁSOK KIVÁLASZTÁSA
# ============================================================

def allomasok_kivalasztasa(jeloltek):
    """
    A végleges referenciaállomások kiválasztása.

    A kijelölés a station_selection.csv
    fájl 'kivalasztva' oszlopában történik.

    Elfogadott értékek:
        1, igen, true, x

    Más értékek esetén az állomás nem kiválasztott.
    """

    if not KIJELOLO_FAJL.exists():

        sablon = jeloltek.copy()

        # Az FVG és az osztrák kiválasztott
        # napi táblák három-három állomást tartalmaznak.
        #
        # Trentino és Dél-Tirol végleges állomásait
        # a validációs eredmények alapján ellenőrizzük.

        sablon["kivalasztva"] = (
            sablon["regio"].isin([
                "Friuli–Venezia Giulia",
                "Ausztria (Kelet-Tirol)",
            ])
            .astype(int)
        )

        sablon.to_csv(
            KIJELOLO_FAJL,
            index=False,
            encoding="utf-8-sig",
        )

        print(
            f"\nKijelölő CSV létrehozva: {KIJELOLO_FAJL}"
        )

    kijeloles = adat_beolvasasa(KIJELOLO_FAJL)

    kijeloles["station_id"] = (
        kijeloles["station_id"]
        .astype("string")
        .str.strip()
        .str.replace(r"\.0$", "", regex=True)
    )

    kivalasztva = (
        kijeloles["kivalasztva"]
        .astype("string")
        .str.strip()
        .str.lower()
        .isin(["1", "igen", "true", "x"])
    )

    kijelolt = kijeloles.loc[
        kivalasztva,
        ["regio", "station_id"],
    ]

    if kijelolt.duplicated().any():

        raise ValueError(
            "Duplikált állomás szerepel a kijelölésben!"
        )

    vegleges = kijelolt.merge(
        jeloltek,
        on=["regio", "station_id"],
        how="left",
        indicator=True,
    )

    if (vegleges["_merge"] != "both").any():

        raise ValueError(
            "Ismeretlen állomás a kijelölő CSV-ben!"
        )

    return vegleges.drop(columns="_merge")


# ============================================================
# 9. ERA5-RÁCSPONTOK TÉRBELI HOZZÁRENDELÉSE
# ============================================================

def era5_racs_hozzarendelese(adat, fajl):
    """
    Minden meteorológiai állomáshoz megkeresi
    a legközelebbi ERA5-rácspontot.

    A rácspontokat valódi CSV/Parquet
    adatállományból olvassuk be.

    Nem generálunk mesterséges rácspontokat.
    """

    racs = adat_beolvasasa(fajl)

    lat = oszlop_keresese(
        racs,
        [
            "era5_lat",
            "grid_lat",
            "grid_latitude",
            "latitude",
            "lat",
        ],
    )

    lon = oszlop_keresese(
        racs,
        [
            "era5_lon",
            "grid_lon",
            "grid_longitude",
            "longitude",
            "lon",
        ],
    )

    if not lat or not lon:

        raise ValueError(
            "Hiányoznak az ERA5-rácspontok koordinátái!"
        )

    racs = (
        racs[[lat, lon]]
        .apply(pd.to_numeric, errors="coerce")
        .dropna()
        .drop_duplicates()
    )

    if racs.empty:

        raise ValueError(
            "Nem található érvényes ERA5-rácspont!"
        )

    print(
        f"ERA5-rácspontok száma: {len(racs)}"
    )

    hozzarendelesek = []

    for _, allomas in adat.iterrows():

        tavolsagok = racs.apply(
            lambda pont: tavolsag_km(
                allomas["latitude"],
                allomas["longitude"],
                pont[lat],
                pont[lon],
            ),
            axis=1,
        )

        legkozelebbi = racs.loc[
            tavolsagok.idxmin()
        ]

        hozzarendelesek.append({
            "era5_latitude": legkozelebbi[lat],
            "era5_longitude": legkozelebbi[lon],
            "era5_distance_km": round(
                float(tavolsagok.min()),
                3,
            ),
        })

    return pd.concat(
        [
            adat.reset_index(drop=True),
            pd.DataFrame(hozzarendelesek),
        ],
        axis=1,
    )


# ============================================================
# 10. GEOJSON ÁLLOMÁNY LÉTREHOZÁSA
# ============================================================

def geojson_mentese(adat, fajl):
    """
    GeoJSON térinformatikai adatállomány készítése.

    Koordinátarendszer:
        WGS84 — EPSG:4326

    GeoJSON koordinátasorrend:
        [hosszúság, szélesség]
    """

    elemek = []

    for _, sor in adat.iterrows():

        tulajdonsagok = {}

        for kulcs, ertek in sor.items():

            if pd.isna(ertek):
                tulajdonsagok[kulcs] = None

            elif hasattr(ertek, "item"):
                tulajdonsagok[kulcs] = ertek.item()

            else:
                tulajdonsagok[kulcs] = ertek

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

    fajl.write_text(
        json.dumps(
            geojson,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


# ============================================================
# 11. INTERAKTÍV DOMBORZATI TÉRKÉP
# ============================================================

def interaktiv_terkep(adat, fajl):
    """
    Folium-alapú interaktív állomástérkép.

    Funkciók:
        - domborzati háttértérkép,
        - régiónként eltérő színezés,
        - kattintható állomásjelölők,
        - koordináták és magasságok,
        - opcionális ERA5-rácspontok,
        - ki- és bekapcsolható régiórétegek.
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

    # Domborzati háttér.
    folium.TileLayer(
        (
            "https://server.arcgisonline.com/ArcGIS/"
            "rest/services/World_Shaded_Relief/"
            "MapServer/tile/{z}/{y}/{x}"
        ),
        name="Domborzati térkép",
        attr="Esri, USGS, NOAA",
    ).add_to(terkep)

    for regio, resz in adat.groupby(
        "regio",
        sort=False,
    ):

        reteg = folium.FeatureGroup(
            name=regio
        )

        for _, allomas in resz.iterrows():

            magassag = (
                "Nincs adat"
                if pd.isna(allomas["elevation_m"])
                else f"{allomas['elevation_m']:.0f} m"
            )

            leiras = (
                f"<b>{escape(str(allomas['station_name']))}</b><br>"
                f"Azonosító: {escape(str(allomas['station_id']))}<br>"
                f"Régió: {escape(regio)}<br>"
                f"Magasság: {magassag}<br>"
                f"Szélesség: {allomas['latitude']:.5f}<br>"
                f"Hosszúság: {allomas['longitude']:.5f}"
            )

            # Az ERA5-rácspont csak akkor jelenik meg,
            # ha tényleges koordinátákkal rendelkezünk.
            if (
                "era5_distance_km" in adat.columns
                and pd.notna(allomas["era5_distance_km"])
            ):

                leiras += (
                    f"<br>ERA5-távolság: "
                    f"{allomas['era5_distance_km']:.2f} km"
                )

                folium.PolyLine(
                    locations=[
                        [
                            allomas["latitude"],
                            allomas["longitude"],
                        ],
                        [
                            allomas["era5_latitude"],
                            allomas["era5_longitude"],
                        ],
                    ],
                    color=REGIO_SZINEK[regio],
                    weight=2,
                    dash_array="5,5",
                ).add_to(reteg)

                folium.CircleMarker(
                    location=[
                        allomas["era5_latitude"],
                        allomas["era5_longitude"],
                    ],
                    radius=3,
                    color="black",
                    fill=True,
                ).add_to(reteg)

            # A meteorológiai állomás megjelenítése.
            folium.CircleMarker(
                location=[
                    allomas["latitude"],
                    allomas["longitude"],
                ],
                radius=7,
                color="white",
                weight=2,
                fill=True,
                fill_color=REGIO_SZINEK[regio],
                fill_opacity=1,
                tooltip=(
                    f"{allomas['station_id']} — {regio}"
                ),
                popup=folium.Popup(
                    leiras,
                    max_width=320,
                ),
            ).add_to(reteg)

        reteg.add_to(terkep)

    # A térkép automatikus igazítása az állomásokhoz.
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

    terkep.save(str(fajl))

    print(f"Interaktív térkép: {fajl}")


# ============================================================
# 12. STATIKUS TUDOMÁNYOS ÁLLOMÁSTÉRKÉP
# ============================================================

def statikus_terkep(adat, fajl):
    """
    Nagy felbontású PNG-térkép létrehozása.

    A térkép az állomások földrajzi eloszlását mutatja,
    de önmagában nem tartalmaz domborzati háttérréteget.
    """

    abra, tengely = plt.subplots(
        figsize=(11, 7)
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

        for _, allomas in resz.iterrows():

            tengely.annotate(
                str(allomas["station_id"]),
                (
                    allomas["longitude"],
                    allomas["latitude"],
                ),
                xytext=(5, 5),
                textcoords="offset points",
                fontsize=9,
            )

    tengely.set_title(
        "Meteorológiai referenciaállomások"
    )

    tengely.set_xlabel(
        "Földrajzi hosszúság (°)"
    )

    tengely.set_ylabel(
        "Földrajzi szélesség (°)"
    )

    # A földrajzi koordináták torzulásának mérséklése.
    tengely.set_aspect(
        1 / cos(radians(adat["latitude"].mean()))
    )

    tengely.grid(alpha=0.25)
    tengely.legend()

    abra.tight_layout()

    abra.savefig(
        fajl,
        dpi=250,
        bbox_inches="tight",
    )

    plt.close(abra)

    print(f"Statikus térkép: {fajl}")


# ============================================================
# 13. FŐPROGRAM
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description=(
            "ERA5 referenciaállomások "
            "térinformatikai feldolgozása"
        )
    )

    parser.add_argument(
        "--era5-grid",
        type=Path,
        default=None,
        help=(
            "Az ERA5-rácspontokat tartalmazó "
            "CSV- vagy Parquet-fájl"
        ),
    )

    args = parser.parse_args()

    KIMENET.mkdir(
        parents=True,
        exist_ok=True,
    )

    print("=" * 95)
    print("ERA5 — REFERENCIAÁLLOMÁSOK TÉRINFORMATIKAI ELEMZÉSE")
    print("=" * 95)

    # --------------------------------------------------------
    # 13.1. Állomásjelöltek betöltése
    # --------------------------------------------------------

    jeloltek = allomasjeloltek_betoltese()

    jeloltek.to_csv(
        KIMENET / "station_candidates.csv",
        index=False,
        encoding="utf-8-sig",
    )

    geojson_mentese(
        jeloltek,
        KIMENET / "station_candidates.geojson",
    )

    interaktiv_terkep(
        jeloltek,
        KIMENET / "station_candidates_map.html",
    )

    # --------------------------------------------------------
    # 13.2. Végleges referenciaállomások kijelölése
    # --------------------------------------------------------

    vegleges = allomasok_kivalasztasa(
        jeloltek
    )

    print(
        f"\nKiválasztott állomások: {len(vegleges)}/10"
    )

    if (
        len(vegleges) != 10
        or vegleges["regio"].nunique() != 4
    ):

        print(
            "\nA végleges térképhez pontosan "
            "10 igazolt referenciaállomás szükséges."
        )

        print(
            f"Kijelölő fájl: {KIJELOLO_FAJL}"
        )

        return

    # --------------------------------------------------------
    # 13.3. ERA5-rácspontok opcionális hozzárendelése
    # --------------------------------------------------------

    if args.era5_grid:

        vegleges = era5_racs_hozzarendelese(
            vegleges,
            args.era5_grid.expanduser().resolve(),
        )

    else:

        for mezo in (
            "era5_latitude",
            "era5_longitude",
            "era5_distance_km",
        ):

            vegleges[mezo] = float("nan")

        print(
            "\nERA5-rácsfájl nincs megadva. "
            "A rácsponttávolságok egyelőre üresek."
        )

    # --------------------------------------------------------
    # 13.4. Végleges térinformatikai állományok
    # --------------------------------------------------------

    vegleges.to_csv(
        KIMENET / "station_metadata_10.csv",
        index=False,
        encoding="utf-8-sig",
    )

    geojson_mentese(
        vegleges,
        KIMENET / "station_points_10.geojson",
    )

    interaktiv_terkep(
        vegleges,
        KIMENET / "station_map_10.html",
    )

    statikus_terkep(
        vegleges,
        KIMENET / "station_map_10.png",
    )

    print("\n" + "=" * 95)

    print(
        "A referenciaállomások térinformatikai "
        "feldolgozása elkészült!"
    )

    print(f"Kimeneti könyvtár: {KIMENET}")

    print("=" * 95)


# ============================================================
# 14. PROGRAM INDÍTÁSA
# ============================================================

if __name__ == "__main__":
    main()
