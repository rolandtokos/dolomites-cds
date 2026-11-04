"""
FVG állomásmagasság ↔ ERA5 modellmagasság diagnosztika
=======================================================

Cél
---
A kiválasztott ARPA FVG / OSMER referenciaállomások tényleges
tengerszint feletti magasságának összehasonlítása a hozzájuk rendelt
ERA5 gridcella modell-orográfiájával.

Vizsgált állomások
------------------
Elsődleges validáció:

    ENE  Enemonzo
    PIA  Piancavallo

Érzékenységi állomás:

    FSP  Forni di Sopra

Miért fontos?
-------------
Az ERA5 körülbelül 0,25° térbeli felbontású reanalízis.

Hegyvidéki térségben az ERA5 gridcella reprezentatív modellfelszíne
jelentősen eltérhet egy konkrét meteorológiai állomás valódi
tengerszint feletti magasságától.

Ez szisztematikus hőmérsékleti bias egyik fontos lehetséges oka.

A jelenlegi FVG baseline validációban például a napi középhőmérséklet
biasok nagyon eltérő előjelűek:

    Enemonzo:
        ERA5 hidegebb az állomásnál.

    Forni di Sopra:
        ERA5 hidegebb az állomásnál.

    Piancavallo:
        ERA5 melegebb az állomásnál.

A modellmagasság vizsgálata segít ellenőrizni, hogy ezek az eltérések
összhangban vannak-e az ERA5 grid-orográfia és az állomásmagasság
különbségével.

ERA5 modellmagasság
-------------------
Az ECMWF/ERA5/HOURLY Earth Engine dataset tartalmazza a felszíni:

    geopotential

mezőt.

A modellmagasságot a következőképpen számítjuk:

    elevation_m = geopotential / 9.80665

ahol:

    9.80665 m/s²

a standard gravitációs gyorsulás.

A felszíni geopotential mező időben állandó modell-orográfiai mező,
ezért egyetlen ERA5 időpont mintavétele elegendő.

Magasságkülönbség definíciója
-----------------------------
A scriptben:

    elevation_difference_m
        =
    ERA5 elevation
        -
    station elevation

Értelmezés:

    pozitív érték:
        az ERA5 modellfelszín magasabban helyezkedik el,
        mint a meteorológiai állomás;

    negatív érték:
        az ERA5 modellfelszín alacsonyabban helyezkedik el,
        mint a meteorológiai állomás.

Bias definíció
--------------
A korábbi FVG temperature validation szerint:

    bias = ERA5 - station

Tehát:

    negatív bias:
        ERA5 hidegebb az állomásnál;

    pozitív bias:
        ERA5 melegebb az állomásnál.

FONTOS
------
Ez a script csak diagnosztikai vizsgálat.

A script:

    - meghatározza az ERA5 modellmagasságot;
    - kiszámolja a station ↔ ERA5 elevation mismatch-et;
    - melléteszi a már elkészült Tmin / Tmean / Tmax biasokat;
    - kiszámol egy 6,5 °C/km-es elméleti diagnosztikai bias-t;
    - NEM korrigálja még az ERA5 hőmérsékleteket;
    - NEM állítja, hogy a bias kizárólag magasságkülönbségből származik.

A tényleges lapse-rate sensitivity vizsgálat külön scriptben következik.

Bemenetek
---------
Állomás-metaadatok:

    data/processed/stations/fvg/
        fvg_selected_daily_summary_2010_2025.csv

Baseline hőmérsékleti validáció:

    data/processed/stations/fvg/validation/
        fvg_era5_temperature_metrics_2010_2025.csv

Kimenet
-------
    data/processed/stations/fvg/validation/
        fvg_era5_elevation_mismatch.csv
"""

from __future__ import annotations


# ============================================================================
# 1. IMPORTOK
# ============================================================================

from pathlib import Path

import ee
import pandas as pd


# ============================================================================
# 2. GOOGLE EARTH ENGINE KONFIGURÁCIÓ
# ============================================================================

GCP_PROJEKT = "dolomites-weather-thesis-2026"

ERA5_GEE_DATASET = "ECMWF/ERA5/HOURLY"

# Standard gravitációs gyorsulás [m/s²].
GRAVITACIO = 9.80665


# ============================================================================
# 3. DIAGNOSZTIKAI LAPSE RATE
# ============================================================================
#
# Ez NEM a később meghatározandó "legjobb" lapse rate.
#
# Itt kizárólag arra használjuk, hogy nagyságrendileg megmutassuk,
# mekkora hőmérsékleti bias lenne várható pusztán a station ↔ ERA5
# magasságkülönbség alapján egy klasszikus 6,5 °C/km gradiens esetén.

DIAGNOSZTIKAI_LAPSE_RATE_C_PER_KM = 6.5


# ============================================================================
# 4. KIVÁLASZTOTT FVG ÁLLOMÁSOK
# ============================================================================

KIVALASZTOTT_ALLOMASOK = [
    "ENE",
    "PIA",
    "FSP",
]


# ============================================================================
# 5. BEMENETI FÁJLOK
# ============================================================================

ALLOMAS_METAADAT_FAJL = Path(
    "data/processed/stations/fvg/"
    "fvg_selected_daily_summary_2010_2025.csv"
)

HOMERSEKLET_VALIDACIO_FAJL = Path(
    "data/processed/stations/fvg/validation/"
    "fvg_era5_temperature_metrics_2010_2025.csv"
)


# ============================================================================
# 6. KIMENETI FÁJL
# ============================================================================

KIMENET_FAJL = Path(
    "data/processed/stations/fvg/validation/"
    "fvg_era5_elevation_mismatch.csv"
)


# ============================================================================
# 7. EARTH ENGINE INICIALIZÁLÁS
# ============================================================================


def earth_engine_inicializalasa() -> None:
    """
    Inicializálja a Google Earth Engine kapcsolatot.

    Ugyanazt a GCP projektet használjuk, amelyre a teljes
    Dolomitok ERA5 pipeline épül.
    """

    print(
        "Google Earth Engine inicializálása..."
    )

    print(
        f"GCP projekt: {GCP_PROJEKT}"
    )

    ee.Initialize(
        project=GCP_PROJEKT
    )


# ============================================================================
# 8. ERA5 GEOPOTENTIAL IMAGE
# ============================================================================


def geopotential_image_lekerese() -> ee.Image:
    """
    Lekér egy ERA5 hourly image-et, majd kiválasztja belőle
    a felszíni geopotential mezőt.

    A geopotential modell-orográfiai mező időben állandó.

    Ezért nem szükséges több év vagy több időpont átlagolása:
    egyetlen ERA5 image elegendő a modellfelszín magasságának
    meghatározásához.
    """

    image = (
        ee.ImageCollection(
            ERA5_GEE_DATASET
        )
        .filterDate(
            "2025-01-01",
            "2025-01-02",
        )
        .first()
    )

    if image is None:

        raise RuntimeError(
            "Nem sikerült ERA5 image-et lekérni "
            "a Google Earth Engine-ből."
        )

    return image.select(
        "geopotential"
    )


# ============================================================================
# 9. ÁLLOMÁS-METAADATOK BETÖLTÉSE
# ============================================================================


def allomas_metaadatok_betoltese() -> pd.DataFrame:
    """
    Betölti az FVG kiválasztott állomásainak metaadatait.

    A fájl az export_fvg_selected_daily.py során készült,
    ezért ugyanazokat a station/grid hozzárendeléseket használjuk,
    amelyekkel a baseline validáció is készült.
    """

    if not ALLOMAS_METAADAT_FAJL.exists():

        raise FileNotFoundError(
            "Nem található az FVG állomás-metaadat fájl:\n"
            f"{ALLOMAS_METAADAT_FAJL}"
        )

    metaadat = pd.read_csv(
        ALLOMAS_METAADAT_FAJL
    )

    szukseges_oszlopok = {
        "station_code",
        "station_name",
        "validation_role",
        "latitude",
        "longitude",
        "elevation_m",
        "nearest_era5_grid_id",
        "nearest_era5_distance_km",
    }

    hianyzo_oszlopok = (
        szukseges_oszlopok
        - set(metaadat.columns)
    )

    if hianyzo_oszlopok:

        raise RuntimeError(
            "Hiányzó metaadat-oszlopok: "
            f"{sorted(hianyzo_oszlopok)}"
        )

    metaadat = metaadat[
        metaadat[
            "station_code"
        ].isin(
            KIVALASZTOTT_ALLOMASOK
        )
    ].copy()

    megtalalt_kodok = set(
        metaadat["station_code"]
    )

    vart_kodok = set(
        KIVALASZTOTT_ALLOMASOK
    )

    hianyzo_allomasok = (
        vart_kodok
        - megtalalt_kodok
    )

    if hianyzo_allomasok:

        raise RuntimeError(
            "Nem található minden kiválasztott FVG állomás. "
            f"Hiányzik: {sorted(hianyzo_allomasok)}"
        )

    if metaadat[
        "station_code"
    ].duplicated().any():

        raise RuntimeError(
            "Duplikált station_code található "
            "az FVG metaadatban."
        )

    return (
        metaadat
        .sort_values(
            "station_code"
        )
        .reset_index(
            drop=True
        )
    )


# ============================================================================
# 10. ERA5 GRID ID FELDOLGOZÁSA
# ============================================================================


def grid_id_feldolgozasa(
    grid_id: str,
) -> tuple[float, float]:
    """
    ERA5 grid ID-ből latitude és longitude értéket készít.

    Példa
    -----
    Bemenet:

        46.50_12.75

    Kimenet:

        latitude  = 46.50
        longitude = 12.75
    """

    reszek = str(
        grid_id
    ).split(
        "_"
    )

    if len(reszek) != 2:

        raise ValueError(
            f"Érvénytelen ERA5 grid ID: {grid_id}"
        )

    try:

        latitude = float(
            reszek[0]
        )

        longitude = float(
            reszek[1]
        )

    except ValueError as hiba:

        raise ValueError(
            "Nem sikerült numerikus koordinátává alakítani "
            f"az ERA5 grid ID-t: {grid_id}"
        ) from hiba

    return (
        latitude,
        longitude,
    )


# ============================================================================
# 11. EARTH ENGINE GRID FEATURE-ÖK LÉTREHOZÁSA
# ============================================================================


def grid_feature_collection_letrehozasa(
    metaadat: pd.DataFrame,
) -> ee.FeatureCollection:
    """
    A kiválasztott állomások hozzárendelt ERA5 gridközéppontjaiból
    Earth Engine FeatureCollectiont készít.

    Fontos:
    --------
    Nem az állomás tényleges koordinátáján mintavételezzük az ERA5
    modellmagasságot.

    Pontosan azon az ERA5 gridközépponton mintavételezünk,
    amelynek meteorológiai idősorát a validáció során használtuk.

    Ez biztosítja a két elemzés konzisztenciáját.
    """

    feature_lista = []

    for _, sor in metaadat.iterrows():

        grid_latitude, grid_longitude = (
            grid_id_feldolgozasa(
                sor[
                    "nearest_era5_grid_id"
                ]
            )
        )

        geometria = ee.Geometry.Point(
            [
                grid_longitude,
                grid_latitude,
            ]
        )

        feature = ee.Feature(
            geometria,
            {
                "station_code": str(
                    sor["station_code"]
                ),
                "station_name": str(
                    sor["station_name"]
                ),
                "validation_role": str(
                    sor["validation_role"]
                ),
                "era5_grid_id": str(
                    sor[
                        "nearest_era5_grid_id"
                    ]
                ),
                "grid_latitude": (
                    grid_latitude
                ),
                "grid_longitude": (
                    grid_longitude
                ),
            },
        )

        feature_lista.append(
            feature
        )

    return ee.FeatureCollection(
        feature_lista
    )


# ============================================================================
# 12. ERA5 MODELLMAGASSÁG MINTAVÉTELEZÉSE
# ============================================================================


def era5_modellmagassag_mintavetelezese(
    metaadat: pd.DataFrame,
) -> dict[str, float]:
    """
    Mintavételezi az ERA5 geopotential mezőt a kiválasztott
    ERA5 gridközéppontokon.

    Visszatérési érték
    ------------------
    dict

        station_code -> ERA5 model elevation [m]
    """

    geopotential = (
        geopotential_image_lekerese()
    )

    projection = (
        geopotential
        .projection()
    )

    scale = (
        projection
        .nominalScale()
    )

    feature_collection = (
        grid_feature_collection_letrehozasa(
            metaadat
        )
    )

    sampled = (
        geopotential
        .sampleRegions(
            collection=feature_collection,

            properties=[
                "station_code",
                "station_name",
                "validation_role",
                "era5_grid_id",
                "grid_latitude",
                "grid_longitude",
            ],

            scale=scale,

            projection=projection,

            geometries=True,
        )
        .getInfo()
    )

    eredmenyek: dict[str, float] = {}

    for feature in sampled[
        "features"
    ]:

        tulajdonsagok = feature[
            "properties"
        ]

        station_code = str(
            tulajdonsagok[
                "station_code"
            ]
        )

        if (
            "geopotential"
            not in tulajdonsagok
        ):

            raise RuntimeError(
                "Nem érkezett geopotential érték "
                f"ehhez az állomáshoz: {station_code}"
            )

        geopotential_ertek = float(
            tulajdonsagok[
                "geopotential"
            ]
        )

        modellmagassag_m = (
            geopotential_ertek
            / GRAVITACIO
        )

        eredmenyek[
            station_code
        ] = modellmagassag_m

    hianyzo = (
        set(
            KIVALASZTOTT_ALLOMASOK
        )
        - set(
            eredmenyek
        )
    )

    if hianyzo:

        raise RuntimeError(
            "Nem sikerült minden FVG állomás ERA5 "
            "modellmagasságát mintavételezni. "
            f"Hiányzik: {sorted(hianyzo)}"
        )

    return eredmenyek


# ============================================================================
# 13. BASELINE HŐMÉRSÉKLETI BIASOK BETÖLTÉSE
# ============================================================================


def homersekleti_biasok_betoltese() -> pd.DataFrame:
    """
    Betölti a már elkészült ERA5 ↔ FVG hőmérsékleti validációt.

    A station-szintű:

        Tmin
        Tmean
        Tmax

    bias értékeket külön oszlopokba pivotáljuk.
    """

    if not HOMERSEKLET_VALIDACIO_FAJL.exists():

        raise FileNotFoundError(
            "Nem található az FVG temperature validation fájl:\n"
            f"{HOMERSEKLET_VALIDACIO_FAJL}"
        )

    validacio = pd.read_csv(
        HOMERSEKLET_VALIDACIO_FAJL
    )

    szukseges_oszlopok = {
        "scope",
        "station_code",
        "variable",
        "bias",
    }

    hianyzo_oszlopok = (
        szukseges_oszlopok
        - set(validacio.columns)
    )

    if hianyzo_oszlopok:

        raise RuntimeError(
            "Hiányzó temperature validation oszlopok: "
            f"{sorted(hianyzo_oszlopok)}"
        )

    # Csak az egyedi állomásokat használjuk.
    # A pooled ALL sort itt szándékosan kizárjuk.
    validacio = validacio[
        (
            validacio["scope"]
            == "station"
        )
        & validacio[
            "station_code"
        ].isin(
            KIVALASZTOTT_ALLOMASOK
        )
    ].copy()

    bias_tabla = (
        validacio
        .pivot(
            index="station_code",
            columns="variable",
            values="bias",
        )
        .reset_index()
    )

    bias_tabla.columns.name = None

    bias_tabla = bias_tabla.rename(
        columns={
            "tmin": "tmin_bias_c",
            "tmean": "tmean_bias_c",
            "tmax": "tmax_bias_c",
        }
    )

    elvart_bias_oszlopok = {
        "station_code",
        "tmin_bias_c",
        "tmean_bias_c",
        "tmax_bias_c",
    }

    hianyzo_bias = (
        elvart_bias_oszlopok
        - set(
            bias_tabla.columns
        )
    )

    if hianyzo_bias:

        raise RuntimeError(
            "Nem található minden szükséges "
            "hőmérsékleti bias: "
            f"{sorted(hianyzo_bias)}"
        )

    return bias_tabla


# ============================================================================
# 14. STATION ↔ ERA5 MAGASSÁGI ÖSSZEHASONLÍTÁS
# ============================================================================


def osszehasonlito_tabla_keszitese(
    metaadat: pd.DataFrame,
    era5_magassagok: dict[str, float],
    homersekleti_biasok: pd.DataFrame,
) -> pd.DataFrame:
    """
    Elkészíti a station ↔ ERA5 elevation mismatch táblát.

    elevation_difference_m:

        ERA5 elevation - station elevation

    Pozitív:
        ERA5 modellfelszín magasabban van.

    Negatív:
        ERA5 modellfelszín alacsonyabban van.
    """

    bias_lookup = (
        homersekleti_biasok
        .set_index(
            "station_code"
        )
        .to_dict(
            orient="index"
        )
    )

    rekordok = []

    for _, allomas in (
        metaadat.iterrows()
    ):

        station_code = str(
            allomas[
                "station_code"
            ]
        )

        if (
            station_code
            not in era5_magassagok
        ):

            raise RuntimeError(
                "Nincs ERA5 modellmagasság "
                f"ehhez az állomáshoz: {station_code}"
            )

        station_magassag = float(
            allomas[
                "elevation_m"
            ]
        )

        era5_magassag = float(
            era5_magassagok[
                station_code
            ]
        )

        magassagkulonbseg = (
            era5_magassag
            - station_magassag
        )

        # ------------------------------------------------------------------
        # Diagnosztikai, elméleti bias.
        #
        # Ha az ERA5 modellfelszín magasabban van, akkor egy pozitív
        # környezeti lapse rate mellett az ERA5 várhatóan hidegebb lesz.
        #
        # Emiatt a NYERS bias várható előjele:
        #
        #     - lapse_rate * elevation_difference
        #
        # Ez még NEM korrekció, csak összehasonlító diagnosztika.
        # ------------------------------------------------------------------

        elmeleti_bias_6_5 = (
            -DIAGNOSZTIKAI_LAPSE_RATE_C_PER_KM
            * magassagkulonbseg
            / 1000.0
        )

        biasok = bias_lookup.get(
            station_code,
            {},
        )

        rekordok.append(
            {
                "station_code": (
                    station_code
                ),

                "station_name": (
                    allomas[
                        "station_name"
                    ]
                ),

                "validation_role": (
                    allomas[
                        "validation_role"
                    ]
                ),

                "station_latitude": (
                    float(
                        allomas[
                            "latitude"
                        ]
                    )
                ),

                "station_longitude": (
                    float(
                        allomas[
                            "longitude"
                        ]
                    )
                ),

                "station_elevation_m": (
                    station_magassag
                ),

                "era5_grid_id": (
                    allomas[
                        "nearest_era5_grid_id"
                    ]
                ),

                "distance_to_era5_grid_km": (
                    float(
                        allomas[
                            "nearest_era5_distance_km"
                        ]
                    )
                ),

                "era5_elevation_m": (
                    era5_magassag
                ),

                "elevation_difference_m": (
                    magassagkulonbseg
                ),

                "theoretical_bias_6_5_c": (
                    elmeleti_bias_6_5
                ),

                "tmin_bias_c": (
                    biasok.get(
                        "tmin_bias_c"
                    )
                ),

                "tmean_bias_c": (
                    biasok.get(
                        "tmean_bias_c"
                    )
                ),

                "tmax_bias_c": (
                    biasok.get(
                        "tmax_bias_c"
                    )
                ),
            }
        )

    eredmeny = pd.DataFrame(
        rekordok
    )

    return (
        eredmeny
        .sort_values(
            [
                "validation_role",
                "station_code",
            ]
        )
        .reset_index(
            drop=True
        )
    )


# ============================================================================
# 15. EREDMÉNYEK KIÍRÁSA
# ============================================================================


def eredmenyek_kiirasa(
    eredmeny: pd.DataFrame,
) -> None:
    """
    A legfontosabb station ↔ ERA5 elevation eredményeket kiírja.
    """

    print()

    print("=" * 110)

    print(
        "FVG STATION ↔ ERA5 ELEVATION MISMATCH"
    )

    print("=" * 110)

    megjelenitendo_oszlopok = [
        "station_code",
        "station_name",
        "validation_role",
        "station_elevation_m",
        "era5_grid_id",
        "era5_elevation_m",
        "elevation_difference_m",
        "tmin_bias_c",
        "tmean_bias_c",
        "tmax_bias_c",
        "theoretical_bias_6_5_c",
    ]

    print(
        eredmeny[
            megjelenitendo_oszlopok
        ].to_string(
            index=False,
        )
    )

    print()

    print(
        "Értelmezés:"
    )

    print(
        "  elevation_difference_m = "
        "ERA5 elevation - station elevation"
    )

    print()

    print(
        "  elevation_difference_m > 0:"
    )

    print(
        "      az ERA5 modellfelszín magasabban van, "
        "ezért önmagában az orográfia hidegebb "
        "ERA5-hőmérséklet irányába hathat."
    )

    print()

    print(
        "  elevation_difference_m < 0:"
    )

    print(
        "      az ERA5 modellfelszín alacsonyabban van, "
        "ezért önmagában az orográfia melegebb "
        "ERA5-hőmérséklet irányába hathat."
    )

    print()

    print(
        "  theoretical_bias_6_5_c:"
    )

    print(
        "      kizárólag diagnosztikai érték "
        "6,5 °C/km gradiens mellett."
    )

    print(
        "      Nem tekintendő fizikai magyarázatnak vagy "
        "végleges hőmérséklet-korrekciónak."
    )


# ============================================================================
# 16. FŐPROGRAM
# ============================================================================


def main() -> None:
    """
    Lefuttatja a teljes FVG station ↔ ERA5 elevation diagnosztikát.
    """

    print("=" * 110)

    print(
        "FVG ÁLLOMÁSMAGASSÁG ↔ ERA5 MODELLMAGASSÁG VIZSGÁLAT"
    )

    print("=" * 110)

    print()

    print(
        "FVG állomás-metaadatok betöltése..."
    )

    metaadat = (
        allomas_metaadatok_betoltese()
    )

    print(
        f"Kiválasztott állomások: {len(metaadat)}"
    )

    print()

    print(
        metaadat[
            [
                "station_code",
                "station_name",
                "validation_role",
                "elevation_m",
                "nearest_era5_grid_id",
                "nearest_era5_distance_km",
            ]
        ].to_string(
            index=False
        )
    )

    print()

    earth_engine_inicializalasa()

    print()

    print(
        "ERA5 felszíni geopotential mintavételezése..."
    )

    era5_magassagok = (
        era5_modellmagassag_mintavetelezese(
            metaadat
        )
    )

    print(
        "ERA5 modellmagasságok lekérése sikeres."
    )

    print()

    print(
        "Baseline hőmérsékleti biasok betöltése..."
    )

    homersekleti_biasok = (
        homersekleti_biasok_betoltese()
    )

    eredmeny = (
        osszehasonlito_tabla_keszitese(
            metaadat=metaadat,
            era5_magassagok=(
                era5_magassagok
            ),
            homersekleti_biasok=(
                homersekleti_biasok
            ),
        )
    )

    KIMENET_FAJL.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    eredmeny.to_csv(
        KIMENET_FAJL,
        index=False,
    )

    eredmenyek_kiirasa(
        eredmeny
    )

    print()

    print(
        "Kimenet mentve:"
    )

    print(
        KIMENET_FAJL
    )

    print()

    print(
        "FVG ELEVATION MISMATCH VIZSGÁLAT BEFEJEZVE ✅"
    )


if __name__ == "__main__":
    main()