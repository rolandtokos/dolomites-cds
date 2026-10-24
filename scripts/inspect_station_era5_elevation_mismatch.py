"""
MeteoTrentino állomásmagasság ↔ ERA5 modellmagasság vizsgálat
===============================================================

Cél
---
A három kiválasztott MeteoTrentino referenciaállomás tényleges
tengerszint feletti magasságát összehasonlítjuk a hozzájuk rendelt
ERA5 rácscella modell-orográfiájával.

Miért fontos?
-------------
Az ERA5 kb. 0.25° térbeli felbontású reanalízis.

Hegyvidéken egy ERA5 cella átlagolt modellfelszíne jelentősen
eltérhet egy konkrét meteorológiai állomás valódi magasságától.

Ez jelentős szisztematikus hőmérsékleti bias forrása lehet.

ERA5 modellmagasság
-------------------
Az ECMWF/ERA5/HOURLY dataset tartalmazza a:

    geopotential

mezőt [m²/s²].

A felszíni geopotenciális magasság:

    elevation_m = geopotential / 9.80665

A geopotential időben állandó, ezért elegendő egyetlen
ERA5 image-et mintavételezni.

A script csak diagnosztika:
még NEM korrigálja az ERA5 hőmérsékletet.
"""

import ee
import pandas as pd


# ============================================================
# 1. ALAPBEÁLLÍTÁSOK
# ============================================================

GCP_PROJECT = "dolomites-weather-thesis-2026"

GEE_DATASET = "ECMWF/ERA5/HOURLY"

GRAVITY = 9.80665


# ============================================================
# 2. KIVÁLASZTOTT ÁLLOMÁSOK
# ============================================================

STATIONS = [
    {
        "station_id": "T0179",
        "station_name": "Tione",
        "station_elevation_m": 533.0,
        "era5_latitude": 46.00,
        "era5_longitude": 10.75,
        "temperature_bias_c": -2.7902,
    },
    {
        "station_id": "T0032",
        "station_name": "Lavarone",
        "station_elevation_m": 1155.0,
        "era5_latitude": 46.00,
        "era5_longitude": 11.25,
        "temperature_bias_c": 1.5625,
    },
    {
        "station_id": "T0103",
        "station_name": "Passo Rolle",
        "station_elevation_m": 2012.0,
        "era5_latitude": 46.25,
        "era5_longitude": 11.75,
        "temperature_bias_c": 1.7228,
    },
]


# ============================================================
# 3. EARTH ENGINE INICIALIZÁLÁSA
# ============================================================

def initialize_earth_engine() -> None:
    """Inicializálja a Google Earth Engine kapcsolatot."""

    print(
        "Google Earth Engine inicializálása..."
    )

    ee.Initialize(
        project=GCP_PROJECT
    )

    print(
        "Google Earth Engine kapcsolat: OK"
    )


# ============================================================
# 4. ERA5 GEOPOTENTIAL IMAGE
# ============================================================

def get_geopotential_image() -> ee.Image:
    """
    Lekér egy ERA5 image-et és kiválasztja a felszíni
    geopotential mezőt.

    A geopotential felszíni orográfiai mező időben állandó,
    ezért nincs szükség teljes idősorra.
    """

    image = (
        ee.ImageCollection(
            GEE_DATASET
        )
        .filterDate(
            "2025-01-01",
            "2025-01-02",
        )
        .first()
    )


    return image.select(
        "geopotential"
    )


# ============================================================
# 5. ÁLLOMÁS FEATURECOLLECTION
# ============================================================

def create_station_features() -> ee.FeatureCollection:
    """
    Earth Engine FeatureCollectiont készít a három
    hozzárendelt ERA5 rácspont koordinátájából.
    """

    features = []


    for station in STATIONS:

        geometry = ee.Geometry.Point(
            [
                station[
                    "era5_longitude"
                ],
                station[
                    "era5_latitude"
                ],
            ]
        )


        feature = ee.Feature(
            geometry,
            {
                "station_id": (
                    station[
                        "station_id"
                    ]
                ),

                "station_name": (
                    station[
                        "station_name"
                    ]
                ),
            },
        )


        features.append(
            feature
        )


    return ee.FeatureCollection(
        features
    )


# ============================================================
# 6. ERA5 MODELLMAGASSÁG LEKÉRÉSE
# ============================================================

def sample_era5_elevation() -> dict:
    """
    Mintavételezi az ERA5 geopotential mezőt a három
    kiválasztott rácsponton.

    Visszatérés:
        station_id -> ERA5 elevation [m]
    """

    geopotential = get_geopotential_image()


    projection = geopotential.projection()


    stations = create_station_features()


    sampled = geopotential.sampleRegions(
        collection=stations,
        properties=[
            "station_id",
            "station_name",
        ],
        projection=projection,
        geometries=False,
    )


    features = sampled.getInfo()[
        "features"
    ]


    result = {}


    for feature in features:

        properties = feature[
            "properties"
        ]


        station_id = properties[
            "station_id"
        ]


        geopotential_value = properties[
            "geopotential"
        ]


        elevation_m = (
            geopotential_value
            /
            GRAVITY
        )


        result[
            station_id
        ] = elevation_m


    return result


# ============================================================
# 7. ÖSSZEHASONLÍTÁS
# ============================================================

def build_comparison(
    era5_elevations: dict,
) -> pd.DataFrame:
    """
    Elkészíti a station ↔ ERA5 elevation összehasonlító
    táblázatot.

    elevation_difference_m:

        ERA5 elevation - station elevation

    Pozitív:
        ERA5 modellfelszín magasabban van.

    Negatív:
        ERA5 modellfelszín alacsonyabban van.
    """

    records = []


    for station in STATIONS:

        station_id = station[
            "station_id"
        ]


        era5_elevation = era5_elevations[
            station_id
        ]


        station_elevation = station[
            "station_elevation_m"
        ]


        difference = (
            era5_elevation
            -
            station_elevation
        )


        # ----------------------------------------------------
        # Egyszerű lapse-rate diagnosztika
        # ----------------------------------------------------
        #
        # Standard környezeti lapse rate:
        #
        #     ~6.5 °C / 1000 m
        #
        # Ha az ERA5 modellfelszín magasabban van,
        # önmagában emiatt hidegebb hőmérséklet várható.
        #
        # Ez NEM korrekció, csak diagnosztikai összehasonlítás.
        # ----------------------------------------------------

        theoretical_lapse_bias = (
            -0.0065
            *
            difference
        )


        records.append(
            {
                "station_id": (
                    station_id
                ),

                "station_name": (
                    station[
                        "station_name"
                    ]
                ),

                "station_elevation_m": (
                    station_elevation
                ),

                "era5_elevation_m": (
                    era5_elevation
                ),

                "elevation_difference_m": (
                    difference
                ),

                "observed_temperature_bias_c": (
                    station[
                        "temperature_bias_c"
                    ]
                ),

                "theoretical_lapse_bias_c": (
                    theoretical_lapse_bias
                ),
            }
        )


    return pd.DataFrame(
        records
    )


# ============================================================
# 8. FŐPROGRAM
# ============================================================

def main() -> None:
    """
    Lefuttatja az ERA5 modellmagasság diagnosztikát.
    """

    print()

    print(
        "============================================================"
    )

    print(
        "STATION ↔ ERA5 ELEVATION MISMATCH"
    )

    print(
        "============================================================"
    )


    initialize_earth_engine()


    era5_elevations = (
        sample_era5_elevation()
    )


    comparison = build_comparison(
        era5_elevations
    )


    print()

    print(
        comparison.to_string(
            index=False,
            float_format=lambda value: (
                f"{value:.2f}"
            ),
        )
    )


    print()

    print(
        "Definíció:"
    )

    print(
        "  elevation_difference_m = "
        "ERA5 elevation - station elevation"
    )


    print()

    print(
        "Pozitív érték:"
    )

    print(
        "  ERA5 modellfelszín magasabban van"
    )


    print()

    print(
        "Negatív érték:"
    )

    print(
        "  ERA5 modellfelszín alacsonyabban van"
    )


    print()

    print(
        "FONTOS:"
    )

    print(
        "  theoretical_lapse_bias_c csak diagnosztika,"
    )

    print(
        "  nem alkalmazunk még hőmérséklet-korrekciót."
    )


    print()

    print(
        "============================================================"
    )

    print(
        "ELEVATION MISMATCH VIZSGÁLAT BEFEJEZVE ✅"
    )

    print(
        "============================================================"
    )


if __name__ == "__main__":

    main()