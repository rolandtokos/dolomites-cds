"""
South Tyrol station elevation ↔ ERA5 model elevation diagnostic
================================================================

Cél
---
A három végleges South Tyrol referenciaállomás tényleges
magasságának összehasonlítása a hozzájuk rendelt ERA5 gridcella
modell-orográfiájával.

Végleges állomások
------------------
LOW
    22210MS  St. Martin in Passeier

MID
    41000MS  Toblach / Dobbiaco

HIGH
    11400MS  Hintermartell / Alta Val Martello

Miért fontos?
-------------
Az ERA5 kb. 0.25° térbeli felbontású reanalízis.

Hegyvidéken egy ERA5 rácscella átlagolt modellfelszíne jelentősen
eltérhet a meteorológiai állomás valódi magasságától.

Ez szisztematikus hőmérsékleti bias egyik lehetséges oka lehet.

ERA5 model elevation
--------------------
Az ECMWF/ERA5/HOURLY dataset tartalmazza a felszíni:

    geopotential

mezőt.

A modellmagasság:

    elevation_m = geopotential / 9.80665

A geopotential felszíni orográfiai mező időben állandó, ezért
elegendő egyetlen ERA5 image-et mintavételezni.

FONTOS
------
Ez a script:

    - diagnosztizálja az elevation mismatch-et;
    - melléteszi a korábban számolt Tmin/Tmax biasokat;
    - NEM korrigálja még az ERA5 hőmérsékletet;
    - NEM állít oksági kapcsolatot automatikusan.

Bias convention
---------------
A korábbi temperature validation szerint:

    bias = ERA5 - station

Output
------
reports/validation/south_tyrol/
    south_tyrol_era5_elevation_mismatch.csv
"""

from __future__ import annotations

from pathlib import Path

import ee
import pandas as pd


# ============================================================
# 1. GOOGLE EARTH ENGINE CONFIGURATION
# ============================================================

GCP_PROJECT = "dolomites-weather-thesis-2026"

GEE_DATASET = "ECMWF/ERA5/HOURLY"

GRAVITY = 9.80665


# ============================================================
# 2. FINAL SOUTH TYROL STATIONS
# ============================================================

FINAL_STATION_CODES = [
    "22210MS",   # LOW
    "41000MS",   # MID
    "11400MS",   # HIGH
]


ROLE_MAP = {
    "22210MS": "low",
    "41000MS": "mid",
    "11400MS": "high",
}


# ============================================================
# 3. INPUT FILES
# ============================================================

STATION_METADATA_FILE = Path(
    "data/processed/stations/south_tyrol/"
    "south_tyrol_station_metadata.csv"
)

TEMPERATURE_VALIDATION_FILE = Path(
    "reports/validation/south_tyrol/"
    "south_tyrol_temperature_validation_summary_2010_2025.csv"
)


# ============================================================
# 4. OUTPUT FILE
# ============================================================

OUTPUT_FILE = Path(
    "reports/validation/south_tyrol/"
    "south_tyrol_era5_elevation_mismatch.csv"
)


# ============================================================
# 5. EARTH ENGINE INITIALIZATION
# ============================================================

def initialize_earth_engine() -> None:
    """
    Inicializálja a Google Earth Engine kapcsolatot.

    Ugyanazt a GCP projektet használjuk, mint a teljes
    Dolomites ERA5 pipeline.
    """

    print(
        f"Initializing Earth Engine "
        f"with project: {GCP_PROJECT}"
    )

    ee.Initialize(
        project=GCP_PROJECT
    )


# ============================================================
# 6. ERA5 GEOPOTENTIAL IMAGE
# ============================================================

def get_geopotential_image() -> ee.Image:
    """
    Lekér egy ERA5 hourly image-et és kiválasztja
    a felszíni geopotential mezőt.

    A geopotential modell-orográfiai mező időben állandó,
    ezért egyetlen időpont elegendő a grid elevation
    meghatározásához.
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


    if image is None:

        raise RuntimeError(
            "Nem sikerült ERA5 image-et lekérni."
        )


    return image.select(
        "geopotential"
    )


# ============================================================
# 7. GRID ID PARSING
# ============================================================

def parse_grid_id(
    grid_id: str,
) -> tuple[float, float]:
    """
    ERA5 grid ID -> latitude, longitude.

    Példa:
        46.75_11.25

    ->
        latitude  = 46.75
        longitude = 11.25
    """

    parts = str(
        grid_id
    ).split(
        "_"
    )


    if len(
        parts
    ) != 2:

        raise ValueError(
            f"Érvénytelen ERA5 grid ID: {grid_id}"
        )


    latitude = float(
        parts[
            0
        ]
    )


    longitude = float(
        parts[
            1
        ]
    )


    return (
        latitude,
        longitude,
    )


# ============================================================
# 8. LOAD FINAL STATION METADATA
# ============================================================

def load_station_metadata() -> pd.DataFrame:
    """
    Betölti a South Tyrol station metadata táblát és
    kiválasztja a három végleges állomást.
    """

    if not STATION_METADATA_FILE.exists():

        raise FileNotFoundError(
            f"Station metadata nem található:\n"
            f"{STATION_METADATA_FILE}"
        )


    metadata = pd.read_csv(
        STATION_METADATA_FILE
    )


    metadata = metadata[
        metadata[
            "station_code"
        ].isin(
            FINAL_STATION_CODES
        )
    ].copy()


    missing = (
        set(
            FINAL_STATION_CODES
        )
        -
        set(
            metadata[
                "station_code"
            ]
        )
    )


    if missing:

        raise RuntimeError(
            f"Hiányzó station code-ok: "
            f"{sorted(missing)}"
        )


    metadata[
        "validation_role"
    ] = (
        metadata[
            "station_code"
        ]
        .map(
            ROLE_MAP
        )
    )


    role_order = {
        "low": 0,
        "mid": 1,
        "high": 2,
    }


    metadata[
        "_role_order"
    ] = (
        metadata[
            "validation_role"
        ]
        .map(
            role_order
        )
    )


    return (
        metadata
        .sort_values(
            "_role_order"
        )
        .drop(
            columns=[
                "_role_order",
            ]
        )
        .reset_index(
            drop=True
        )
    )


# ============================================================
# 9. CREATE EARTH ENGINE GRID FEATURES
# ============================================================

def create_grid_features(
    metadata: pd.DataFrame,
) -> ee.FeatureCollection:
    """
    Earth Engine FeatureCollectiont készít a három station
    hozzájuk rendelt ERA5 GRIDKÖZÉPPONTJÁBÓL.

    FONTOS
    ------
    Nem az állomás fizikai koordinátáján mintavételezünk,
    hanem pontosan azon az ERA5 gridponton, amelyet a
    temperature validation során is használtunk.

    Így ugyanannak a modellcellának az orográfiáját kapjuk,
    amelyből a Tmin/Tmax értékek származtak.
    """

    features = []


    for _, station in metadata.iterrows():

        station_code = (
            station[
                "station_code"
            ]
        )


        grid_id = (
            station[
                "nearest_era5_grid_id"
            ]
        )


        (
            grid_latitude,
            grid_longitude,
        ) = parse_grid_id(
            grid_id
        )


        feature = ee.Feature(
            ee.Geometry.Point(
                [
                    grid_longitude,
                    grid_latitude,
                ]
            ),
            {
                "station_code": (
                    station_code
                ),

                "station_name": (
                    station[
                        "station_name_de"
                    ]
                ),

                "era5_grid_id": (
                    grid_id
                ),

                "grid_latitude": (
                    grid_latitude
                ),

                "grid_longitude": (
                    grid_longitude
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
# 10. SAMPLE ERA5 MODEL ELEVATION
# ============================================================

def sample_era5_elevation(
    metadata: pd.DataFrame,
) -> dict[str, float]:
    """
    Mintavételezi az ERA5 geopotential mezőt a három
    kiválasztott gridközépponton.

    Returns
    -------
    dict
        station_code -> ERA5 model elevation [m]
    """

    geopotential = (
        get_geopotential_image()
    )


    projection = (
        geopotential
        .projection()
    )


    scale = (
        projection
        .nominalScale()
    )


    features = (
        create_grid_features(
            metadata
        )
    )


    sampled = (
        geopotential
        .sampleRegions(
            collection=features,

            properties=[
                "station_code",
                "station_name",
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


    results: dict[str, float] = {}


    for feature in sampled[
        "features"
    ]:

        properties = feature[
            "properties"
        ]


        station_code = (
            properties[
                "station_code"
            ]
        )


        geopotential_value = float(
            properties[
                "geopotential"
            ]
        )


        elevation_m = (
            geopotential_value
            /
            GRAVITY
        )


        results[
            station_code
        ] = elevation_m


    return results


# ============================================================
# 11. LOAD TEMPERATURE BIASES
# ============================================================

def load_temperature_biases() -> pd.DataFrame:
    """
    Betölti a már elkészült South Tyrol temperature
    validation summary-t.

    Tmin és Tmax bias külön oszlopba kerül.
    """

    if not TEMPERATURE_VALIDATION_FILE.exists():

        raise FileNotFoundError(
            f"Temperature validation summary nem található:\n"
            f"{TEMPERATURE_VALIDATION_FILE}"
        )


    validation = pd.read_csv(
        TEMPERATURE_VALIDATION_FILE
    )


    validation = validation[
        validation[
            "station_code"
        ].isin(
            FINAL_STATION_CODES
        )
    ].copy()


    bias_table = (
        validation
        .pivot(
            index="station_code",
            columns="variable",
            values="bias_c",
        )
        .reset_index()
    )


    bias_table.columns.name = None


    bias_table = bias_table.rename(
        columns={
            "tmin": "tmin_bias_c",
            "tmax": "tmax_bias_c",
        }
    )


    return bias_table


# ============================================================
# 12. BUILD COMPARISON TABLE
# ============================================================

def build_comparison(
    metadata: pd.DataFrame,
    era5_elevations: dict[str, float],
    temperature_biases: pd.DataFrame,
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

    records = []


    bias_lookup = (
        temperature_biases
        .set_index(
            "station_code"
        )
        .to_dict(
            orient="index"
        )
    )


    for _, station in metadata.iterrows():

        station_code = (
            station[
                "station_code"
            ]
        )


        if (
            station_code
            not in
            era5_elevations
        ):

            raise RuntimeError(
                f"Nincs ERA5 elevation: "
                f"{station_code}"
            )


        station_elevation = float(
            station[
                "elevation_m"
            ]
        )


        era5_elevation = float(
            era5_elevations[
                station_code
            ]
        )


        elevation_difference = (
            era5_elevation
            -
            station_elevation
        )


        biases = bias_lookup.get(
            station_code,
            {},
        )


        records.append(
            {
                "station_code": (
                    station_code
                ),

                "station_name_de": (
                    station[
                        "station_name_de"
                    ]
                ),

                "station_name_it": (
                    station[
                        "station_name_it"
                    ]
                ),

                "validation_role": (
                    station[
                        "validation_role"
                    ]
                ),

                "station_elevation_m": (
                    station_elevation
                ),

                "era5_grid_id": (
                    station[
                        "nearest_era5_grid_id"
                    ]
                ),

                "distance_to_era5_grid_km": (
                    station[
                        "distance_to_era5_grid_km"
                    ]
                ),

                "era5_elevation_m": (
                    era5_elevation
                ),

                "elevation_difference_m": (
                    elevation_difference
                ),

                "tmin_bias_c": (
                    biases.get(
                        "tmin_bias_c"
                    )
                ),

                "tmax_bias_c": (
                    biases.get(
                        "tmax_bias_c"
                    )
                ),
            }
        )


    return pd.DataFrame(
        records
    )


# ============================================================
# 13. MAIN
# ============================================================

def main() -> None:
    """
    Lefuttatja a South Tyrol station ↔ ERA5 model
    elevation diagnosztikát.
    """

    print()

    print(
        "=" * 100
    )

    print(
        "SOUTH TYROL STATION ↔ ERA5 ELEVATION MISMATCH"
    )

    print(
        "=" * 100
    )


    # ========================================================
    # 14. INITIALIZE EARTH ENGINE
    # ========================================================

    initialize_earth_engine()


    # ========================================================
    # 15. LOAD STATION METADATA
    # ========================================================

    metadata = (
        load_station_metadata()
    )


    # ========================================================
    # 16. SAMPLE ERA5 OROGRAPHY
    # ========================================================

    print()

    print(
        "Sampling ERA5 geopotential..."
    )


    era5_elevations = (
        sample_era5_elevation(
            metadata
        )
    )


    # ========================================================
    # 17. LOAD EXISTING TEMPERATURE BIASES
    # ========================================================

    temperature_biases = (
        load_temperature_biases()
    )


    # ========================================================
    # 18. BUILD COMPARISON
    # ========================================================

    comparison = (
        build_comparison(
            metadata=metadata,
            era5_elevations=era5_elevations,
            temperature_biases=temperature_biases,
        )
    )


    # ========================================================
    # 19. SAVE
    # ========================================================

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )


    comparison.to_csv(
        OUTPUT_FILE,
        index=False,
    )


    # ========================================================
    # 20. TERMINAL OUTPUT
    # ========================================================

    print()

    print(
        "=" * 100
    )

    print(
        "ELEVATION MISMATCH + TEMPERATURE BIAS"
    )

    print(
        "=" * 100
    )


    print(
        comparison[
            [
                "station_code",
                "station_name_de",
                "validation_role",
                "station_elevation_m",
                "era5_elevation_m",
                "elevation_difference_m",
                "tmin_bias_c",
                "tmax_bias_c",
            ]
        ]
        .to_string(
            index=False,
            float_format=lambda value: (
                f"{value:.3f}"
            ),
        )
    )


    print()

    print(
        "Definition:"
    )


    print(
        "  elevation_difference_m = "
        "ERA5 elevation - station elevation"
    )


    print(
        "  temperature bias = "
        "ERA5 - station"
    )


    print()

    print(
        "Interpretation:"
    )


    print(
        "  elevation_difference > 0:"
    )


    print(
        "      ERA5 model surface is higher "
        "than the station."
    )


    print(
        "  elevation_difference < 0:"
    )


    print(
        "      ERA5 model surface is lower "
        "than the station."
    )


    print()

    print(
        "No temperature correction has been applied."
    )


    print()

    print(
        f"Output: {OUTPUT_FILE}"
    )


    print()

    print(
        "=" * 100
    )

    print(
        "ELEVATION DIAGNOSTIC COMPLETE ✅"
    )

    print(
        "=" * 100
    )


if __name__ == "__main__":

    main()