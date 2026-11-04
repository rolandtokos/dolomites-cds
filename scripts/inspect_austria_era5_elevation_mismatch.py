"""
GeoSphere Austria állomásmagasság ↔ ERA5 modellmagasság vizsgálat
=================================================================

Cél
---
A kiválasztott osztrák GeoSphere állomások tényleges tengerszint
feletti magasságának összehasonlítása a hozzájuk rendelt ERA5
gridpont modellfelszínének magasságával.

Kiválasztott állomások
----------------------
PRIMARY:

    55   Lienz
         station elevation = 661 m

    130  Sillian
         station elevation = 1081.4 m

SENSITIVITY:

    185  St. Jakob im Defereggental
         station elevation = 1383 m

Miért fontos?
-------------
A baseline validációban jelentős negatív ERA5 hőmérsékleti bias
jelent meg:

    Lienz Tmean:
        kb. -5.33 °C

    Sillian Tmean:
        kb. -3.71 °C

    St. Jakob Tmean:
        kb. -1.31 °C

A komplex alpesi domborzat miatt az ERA5 modellfelszín magassága
jelentősen eltérhet az állomás tényleges magasságától.

Ha:

    ERA5 elevation > station elevation

akkor a modellfelszín magasabban van, ami önmagában hidegebb
ERA5 hőmérséklet irányába hathat.

Ha:

    ERA5 elevation < station elevation

akkor a modellfelszín alacsonyabban van, ami önmagában melegebb
ERA5 hőmérséklet irányába hathat.

ERA5 modellmagasság
-------------------
A Google Earth Engine:

    ECMWF/ERA5/HOURLY

dataset:

    geopotential

mezőjét használjuk.

A geopotential [m²/s²] értéket modellmagassággá alakítjuk:

    elevation_m = geopotential / 9.80665

A geopotential/orography időben állandónak tekinthető, ezért
egyetlen ERA5 image elegendő.

Mintavétel
----------
FONTOS:

Nem az állomás koordinátáján mintázunk.

A stationhöz már korábban hozzárendelt:

    nearest_era5_grid_id

gridközépponton kérjük le az ERA5 geopotential értéket.

Így pontosan annak a gridcellának a modellmagasságát vizsgáljuk,
amelyből a validáció meteorológiai adatai származnak.

Magasságkülönbség
-----------------
Definíció:

    elevation_difference_m
        =
    ERA5 elevation
        -
    station elevation

Diagnosztikai elméleti bias
---------------------------
Kiegészítő diagnosztikai értékként 6.5 °C/km gradienssel:

    theoretical_bias_6_5_c
        =
    -6.5
        *
    elevation_difference_m / 1000

Ez NEM végleges korrekció.

Ez NEM tekintendő fizikailag univerzális lapse rate-nek.

A tényleges sensitivity vizsgálat a következő külön scriptben
több lapse-rate értékkel történik majd.

Kimenet
-------
data/processed/stations/austria/validation/
    austria_era5_elevation_mismatch.csv
"""

from __future__ import annotations


# ============================================================================
# 1. IMPORTOK
# ============================================================================

from pathlib import Path

import ee
import pandas as pd


# ============================================================================
# 2. GEE / ERA5 KONFIGURÁCIÓ
# ============================================================================

GCP_PROJEKT = (
    "dolomites-weather-thesis-2026"
)

ERA5_GEE_DATASET = (
    "ECMWF/ERA5/HOURLY"
)

GEOPOTENTIAL_SAV = (
    "geopotential"
)

GRAVITACIO = 9.80665

DIAGNOSZTIKAI_LAPSE_RATE_C_PER_KM = (
    6.5
)


# ============================================================================
# 3. KIVÁLASZTOTT ÁLLOMÁSOK
# ============================================================================

KIVALASZTOTT_ALLOMAS_ID_K = [
    55,
    130,
    185,
]


# ============================================================================
# 4. PROJEKTÚTVONALAK
# ============================================================================

PROJEKT_GYOKER = Path(
    __file__
).resolve().parents[1]

AUSTRIA_KONYVTAR = (
    PROJEKT_GYOKER
    / "data"
    / "processed"
    / "stations"
    / "austria"
)

VALIDACIOS_KONYVTAR = (
    AUSTRIA_KONYVTAR
    / "validation"
)

ALLOMAS_METAADAT_FAJL = (
    AUSTRIA_KONYVTAR
    / "geosphere_selected_daily_summary_2010_2025.csv"
)

HOMERSEKLET_METRIKA_FAJL = (
    VALIDACIOS_KONYVTAR
    / "austria_era5_temperature_metrics_2010_2025.csv"
)

KIMENET_FAJL = (
    VALIDACIOS_KONYVTAR
    / "austria_era5_elevation_mismatch.csv"
)


# ============================================================================
# 5. EARTH ENGINE INICIALIZÁLÁSA
# ============================================================================


def earth_engine_inicializalasa() -> None:
    """
    Inicializálja a Google Earth Engine kapcsolatot
    a dolgozat GCP projektjével.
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
# 6. ERA5 GEOPOTENTIAL IMAGE
# ============================================================================


def geopotential_image_lekerese() -> ee.Image:
    """
    Lekéri az ERA5 geopotential mezőt.

    A felszíni geopotential időben gyakorlatilag állandó,
    ezért egyetlen időpont elegendő a modellorográfia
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
        .select(
            GEOPOTENTIAL_SAV
        )
    )

    return image


# ============================================================================
# 7. STATION METAADAT BETÖLTÉSE
# ============================================================================


def allomas_metaadatok_betoltese() -> pd.DataFrame:
    """
    Betölti a kiválasztott osztrák stationök metaadatait.
    """

    if not ALLOMAS_METAADAT_FAJL.exists():

        raise FileNotFoundError(
            "Nem található az Austria station summary:\n"
            f"{ALLOMAS_METAADAT_FAJL}"
        )

    adat = pd.read_csv(
        ALLOMAS_METAADAT_FAJL
    )

    szukseges_oszlopok = {
        "station_id",
        "station_name",
        "validation_role",
        "latitude",
        "longitude",
        "elevation_m",
        "nearest_era5_grid_id",
        "nearest_era5_distance_km",
    }

    hianyzo = (
        szukseges_oszlopok
        - set(
            adat.columns
        )
    )

    if hianyzo:

        raise RuntimeError(
            "Hiányzó station summary oszlopok: "
            f"{sorted(hianyzo)}"
        )

    adat[
        "station_id"
    ] = pd.to_numeric(
        adat[
            "station_id"
        ],
        errors="coerce",
    ).astype(
        "Int64"
    )

    adat = adat[
        adat[
            "station_id"
        ].isin(
            KIVALASZTOTT_ALLOMAS_ID_K
        )
    ].copy()

    if len(
        adat
    ) != len(
        KIVALASZTOTT_ALLOMAS_ID_K
    ):

        raise RuntimeError(
            "Nem található mindhárom kiválasztott "
            "Austria állomás a summary fájlban."
        )

    return adat


# ============================================================================
# 8. ERA5 GRID ID FELDOLGOZÁSA
# ============================================================================


def grid_id_feldolgozasa(
    grid_id: str,
) -> tuple[
    float,
    float,
]:
    """
    ERA5 grid ID-ból latitude / longitude koordinátát készít.

    Példa:

        46.75_12.50

    ->

        46.75
        12.50
    """

    reszek = str(
        grid_id
    ).split(
        "_"
    )

    if len(
        reszek
    ) != 2:

        raise ValueError(
            f"Érvénytelen ERA5 grid ID: {grid_id}"
        )

    return (
        float(
            reszek[0]
        ),
        float(
            reszek[1]
        ),
    )


# ============================================================================
# 9. GEE FEATURE COLLECTION
# ============================================================================


def grid_feature_collection_letrehozasa(
    allomasok: pd.DataFrame,
) -> ee.FeatureCollection:
    """
    Minden állomáshoz létrehoz egy GEE pontot a hozzá rendelt
    ERA5 gridközépponton.

    A station koordinátát csak metaadatként tartjuk meg.
    A geopotential mintavétel a grid center koordinátán történik.
    """

    feature_lista = []

    for _, sor in (
        allomasok.iterrows()
    ):

        grid_latitude, grid_longitude = (
            grid_id_feldolgozasa(
                sor[
                    "nearest_era5_grid_id"
                ]
            )
        )

        feature = ee.Feature(
            ee.Geometry.Point(
                [
                    grid_longitude,
                    grid_latitude,
                ]
            ),
            {
                "station_id": int(
                    sor[
                        "station_id"
                    ]
                ),

                "station_name": str(
                    sor[
                        "station_name"
                    ]
                ),

                "validation_role": str(
                    sor[
                        "validation_role"
                    ]
                ),

                "station_latitude": float(
                    sor[
                        "latitude"
                    ]
                ),

                "station_longitude": float(
                    sor[
                        "longitude"
                    ]
                ),

                "station_elevation_m": float(
                    sor[
                        "elevation_m"
                    ]
                ),

                "era5_grid_id": str(
                    sor[
                        "nearest_era5_grid_id"
                    ]
                ),

                "era5_grid_latitude": (
                    grid_latitude
                ),

                "era5_grid_longitude": (
                    grid_longitude
                ),

                "distance_to_era5_grid_km": float(
                    sor[
                        "nearest_era5_distance_km"
                    ]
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
# 10. ERA5 MODELLMAGASSÁG MINTAVÉTELEZÉSE
# ============================================================================


def era5_modellmagassag_mintavetelezese(
    geopotential_image: ee.Image,
    feature_collection: ee.FeatureCollection,
) -> pd.DataFrame:
    """
    Az ERA5 geopotential értéket a stationhöz rendelt
    gridközéppontokon mintavételezi.

    A geopotential értéket méterben kifejezett
    modellmagassággá alakítja:

        elevation = geopotential / g
    """

    vetulet = (
        geopotential_image
        .projection()
    )

    skala = (
        vetulet
        .nominalScale()
    )

    mintak = (
        geopotential_image
        .sampleRegions(
            collection=feature_collection,
            properties=[
                "station_id",
                "station_name",
                "validation_role",
                "station_latitude",
                "station_longitude",
                "station_elevation_m",
                "era5_grid_id",
                "era5_grid_latitude",
                "era5_grid_longitude",
                "distance_to_era5_grid_km",
            ],
            scale=skala,
            projection=vetulet,
            geometries=True,
        )
        .getInfo()
    )

    rekordok = []

    for feature in mintak.get(
        "features",
        []
    ):

        tulajdonsagok = feature.get(
            "properties",
            {}
        )

        geopotential = tulajdonsagok.get(
            GEOPOTENTIAL_SAV
        )

        if geopotential is None:

            raise RuntimeError(
                "Hiányzó geopotential érték: "
                f"{tulajdonsagok}"
            )

        era5_elevation_m = (
            float(
                geopotential
            )
            / GRAVITACIO
        )

        station_elevation_m = float(
            tulajdonsagok[
                "station_elevation_m"
            ]
        )

        elevation_difference_m = (
            era5_elevation_m
            - station_elevation_m
        )

        theoretical_bias = (
            -DIAGNOSZTIKAI_LAPSE_RATE_C_PER_KM
            * elevation_difference_m
            / 1000.0
        )

        rekordok.append(
            {
                "station_id": int(
                    tulajdonsagok[
                        "station_id"
                    ]
                ),

                "station_name": (
                    tulajdonsagok[
                        "station_name"
                    ]
                ),

                "validation_role": (
                    tulajdonsagok[
                        "validation_role"
                    ]
                ),

                "station_latitude": float(
                    tulajdonsagok[
                        "station_latitude"
                    ]
                ),

                "station_longitude": float(
                    tulajdonsagok[
                        "station_longitude"
                    ]
                ),

                "station_elevation_m": (
                    station_elevation_m
                ),

                "era5_grid_id": (
                    tulajdonsagok[
                        "era5_grid_id"
                    ]
                ),

                "era5_grid_latitude": float(
                    tulajdonsagok[
                        "era5_grid_latitude"
                    ]
                ),

                "era5_grid_longitude": float(
                    tulajdonsagok[
                        "era5_grid_longitude"
                    ]
                ),

                "distance_to_era5_grid_km": float(
                    tulajdonsagok[
                        "distance_to_era5_grid_km"
                    ]
                ),

                "era5_elevation_m": (
                    era5_elevation_m
                ),

                "elevation_difference_m": (
                    elevation_difference_m
                ),

                "theoretical_bias_6_5_c": (
                    theoretical_bias
                ),
            }
        )

    eredmeny = pd.DataFrame(
        rekordok
    )

    if len(
        eredmeny
    ) != len(
        KIVALASZTOTT_ALLOMAS_ID_K
    ):

        raise RuntimeError(
            "Nem kaptunk minden Austria állomáshoz "
            "ERA5 elevation mintát."
        )

    return eredmeny


# ============================================================================
# 11. BASELINE HŐMÉRSÉKLETI BIASOK BETÖLTÉSE
# ============================================================================


def homersekleti_biasok_betoltese() -> pd.DataFrame:
    """
    Betölti a korábban elkészített Austria baseline
    hőmérsékleti validáció eredményeit.

    A station scope-ból:

        Tmin
        Tmean
        Tmax

    bias értékeket pivotálja egyetlen station sorba.
    """

    if not HOMERSEKLET_METRIKA_FAJL.exists():

        raise FileNotFoundError(
            "Nem található az Austria temperature metrics fájl:\n"
            f"{HOMERSEKLET_METRIKA_FAJL}"
        )

    adat = pd.read_csv(
        HOMERSEKLET_METRIKA_FAJL
    )

    szukseges_oszlopok = {
        "scope",
        "station_id",
        "variable",
        "bias",
    }

    hianyzo = (
        szukseges_oszlopok
        - set(
            adat.columns
        )
    )

    if hianyzo:

        raise RuntimeError(
            "Hiányzó temperature validation oszlopok: "
            f"{sorted(hianyzo)}"
        )

    adat[
        "station_id"
    ] = pd.to_numeric(
        adat[
            "station_id"
        ],
        errors="coerce",
    ).astype(
        "Int64"
    )

    adat = adat[
        (
            adat[
                "scope"
            ]
            == "station"
        )
        &
        (
            adat[
                "station_id"
            ].isin(
                KIVALASZTOTT_ALLOMAS_ID_K
            )
        )
    ].copy()

    pivot = (
        adat
        .pivot(
            index="station_id",
            columns="variable",
            values="bias",
        )
        .reset_index()
    )

    pivot.columns.name = None

    pivot = pivot.rename(
        columns={
            "tmin": "tmin_bias_c",
            "tmean": "tmean_bias_c",
            "tmax": "tmax_bias_c",
        }
    )

    szukseges_biasok = {
        "tmin_bias_c",
        "tmean_bias_c",
        "tmax_bias_c",
    }

    hianyzo_bias = (
        szukseges_biasok
        - set(
            pivot.columns
        )
    )

    if hianyzo_bias:

        raise RuntimeError(
            "Nem található minden hőmérsékleti bias: "
            f"{sorted(hianyzo_bias)}"
        )

    return pivot


# ============================================================================
# 12. ÖSSZEHASONLÍTÓ TÁBLA
# ============================================================================


def osszehasonlito_tabla_keszitese(
    elevation: pd.DataFrame,
    biasok: pd.DataFrame,
) -> pd.DataFrame:
    """
    Összekapcsolja az ERA5 modellmagasságot és a baseline
    hőmérsékleti biasokat.
    """

    eredmeny = elevation.merge(
        biasok,
        on="station_id",
        how="left",
        validate="1:1",
    )

    hianyzo_bias = (
        eredmeny[
            [
                "tmin_bias_c",
                "tmean_bias_c",
                "tmax_bias_c",
            ]
        ]
        .isna()
        .any(
            axis=1
        )
    )

    if hianyzo_bias.any():

        problemak = (
            eredmeny.loc[
                hianyzo_bias,
                "station_id",
            ]
            .tolist()
        )

        raise RuntimeError(
            "Hiányzó baseline bias a következő station ID-khez: "
            f"{problemak}"
        )

    # Stabil station sorrend.
    sorrend = {
        station_id: index
        for index, station_id
        in enumerate(
            KIVALASZTOTT_ALLOMAS_ID_K
        )
    }

    eredmeny[
        "_sorrend"
    ] = eredmeny[
        "station_id"
    ].map(
        sorrend
    )

    eredmeny = (
        eredmeny
        .sort_values(
            "_sorrend"
        )
        .drop(
            columns=[
                "_sorrend"
            ]
        )
        .reset_index(
            drop=True
        )
    )

    oszlop_sorrend = [
        "station_id",
        "station_name",
        "validation_role",
        "station_latitude",
        "station_longitude",
        "station_elevation_m",
        "era5_grid_id",
        "distance_to_era5_grid_km",
        "era5_elevation_m",
        "elevation_difference_m",
        "tmin_bias_c",
        "tmean_bias_c",
        "tmax_bias_c",
        "theoretical_bias_6_5_c",
    ]

    return eredmeny[
        oszlop_sorrend
    ]


# ============================================================================
# 13. EREDMÉNYEK KIÍRÁSA
# ============================================================================


def eredmenyek_kiirasa(
    eredmeny: pd.DataFrame,
) -> None:
    """
    Kiírja a station ↔ ERA5 elevation mismatch fő eredményeit.
    """

    print()
    print("=" * 120)
    print("AUSTRIA STATION ↔ ERA5 ELEVATION MISMATCH")
    print("=" * 120)

    print(
        eredmeny[
            [
                "station_id",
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
        ].to_string(
            index=False
        )
    )

    print()

    print(
        "Értelmezés:"
    )

    print()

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
        "ezért önmagában az orográfia hidegebb ERA5 "
        "hőmérséklet irányába hathat."
    )

    print()

    print(
        "  elevation_difference_m < 0:"
    )

    print(
        "      az ERA5 modellfelszín alacsonyabban van, "
        "ezért önmagában az orográfia melegebb ERA5 "
        "hőmérséklet irányába hathat."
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
        "      Nem tekintendő fizikai magyarázatnak "
        "vagy végleges hőmérséklet-korrekciónak."
    )


# ============================================================================
# 14. FŐPROGRAM
# ============================================================================


def main() -> None:
    """
    Lefuttatja az Austria station ↔ ERA5 elevation mismatch
    diagnosztikát.
    """

    print("=" * 120)

    print(
        "AUSTRIA ÁLLOMÁSMAGASSÁG ↔ ERA5 MODELLMAGASSÁG VIZSGÁLAT"
    )

    print("=" * 120)

    print()

    print(
        "Austria állomás-metaadatok betöltése..."
    )

    allomasok = (
        allomas_metaadatok_betoltese()
    )

    print(
        f"Kiválasztott állomások: {len(allomasok)}"
    )

    print()

    print(
        allomasok[
            [
                "station_id",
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

    geopotential_image = (
        geopotential_image_lekerese()
    )

    feature_collection = (
        grid_feature_collection_letrehozasa(
            allomasok
        )
    )

    elevation = (
        era5_modellmagassag_mintavetelezese(
            geopotential_image=geopotential_image,
            feature_collection=feature_collection,
        )
    )

    print(
        "ERA5 modellmagasságok lekérése sikeres."
    )

    print()

    print(
        "Baseline hőmérsékleti biasok betöltése..."
    )

    biasok = (
        homersekleti_biasok_betoltese()
    )

    eredmeny = (
        osszehasonlito_tabla_keszitese(
            elevation=elevation,
            biasok=biasok,
        )
    )

    VALIDACIOS_KONYVTAR.mkdir(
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
        "AUSTRIA ELEVATION MISMATCH VIZSGÁLAT BEFEJEZVE ✅"
    )


if __name__ == "__main__":
    main()