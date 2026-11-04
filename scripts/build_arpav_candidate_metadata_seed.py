"""
Build ARPAV Veneto candidate-station metadata seed
==================================================

Cél
---
Az ARPAV Veneto állomások első candidate metadata táblájának
előállítása az ARPAV hivatalos station-network dokumentációjából.

Miért seed és nem API fetch?
----------------------------
A helyi hálózatból az ARPAV domainek jelenleg TCP connect timeoutot
adnak, miközben a hivatalos dokumentáció más úton továbbra is
elérhető.

Ezért az első candidate selectionhöz az ARPAV hivatalos
MasterPlan / station maintenance dokumentumaiban publikált:

- SIRAV station code;
- station name;
- province;
- elevation;
- longitude;
- latitude;
- sensor list;

adatokat használjuk.

Később, amikor az ARPAV API elérhető lesz másik hálózatról,
ez a metadata ellenőrizhető / automatikusan újragenerálható.

Study area
----------
ERA5 grid centers:

    latitude:
        45.75 -> 46.75
        step 0.25°

    longitude:
        10.75 -> 13.00
        step 0.25°

50 grid point.

A külső study-area envelope:

    latitude:
        45.625 -> 46.875

    longitude:
        10.625 -> 13.125

Target Veneto provinces
-----------------------
BL = Belluno
TV = Treviso
VI = Vicenza
VE = Venezia

Elevation bands
---------------
Az eddigi station-selection logikával konzisztensen:

    low:
        elevation < 750 m

    mid:
        750 <= elevation < 1500 m

    high:
        elevation >= 1500 m

Output
------
data/processed/stations/arpav/

    arpav_candidate_metadata_seed.csv

Megjegyzés
----------
Ez még NEM végleges station selection.

A következő lépés:
    2010-2025 historical coverage vizsgálat.
"""

from __future__ import annotations

import math
from pathlib import Path

import pandas as pd


# ============================================================
# 1. OUTPUT
# ============================================================

OUTPUT_DIR = Path(
    "data/processed/stations/arpav"
)

OUTPUT_FILE = (
    OUTPUT_DIR
    /
    "arpav_candidate_metadata_seed.csv"
)


# ============================================================
# 2. STUDY AREA
# ============================================================

MIN_LATITUDE = 45.625
MAX_LATITUDE = 46.875

MIN_LONGITUDE = 10.625
MAX_LONGITUDE = 13.125


# ============================================================
# 3. ERA5 GRID
# ============================================================

ERA5_LATITUDES = [
    45.75,
    46.00,
    46.25,
    46.50,
    46.75,
]

ERA5_LONGITUDES = [
    10.75,
    11.00,
    11.25,
    11.50,
    11.75,
    12.00,
    12.25,
    12.50,
    12.75,
    13.00,
]


# ============================================================
# 4. OFFICIAL ARPAV CANDIDATE METADATA
# ============================================================
#
# A lista szándékosan nem az összes Veneto station.
#
# Olyan elsődleges candidate-eket tartalmazunk, amelyek:
#
# - a study area szempontjából releváns provinciában vannak;
# - meteorológiai állomások;
# - temperature + precipitation validációhoz megfelelő
#   szenzorokkal rendelkeznek;
# - megfelelő térbeli / magassági változatosságot adnak.
#
# Pr / P:
#     precipitation sensor
#
# T:
#     air-temperature sensor
#
# A teljes sensorlista megmarad audit célra.
# ============================================================

STATIONS = [

    # ========================================================
    # BELLUNO — low / valley candidates
    # ========================================================

    {
        "station_code": 217,
        "station_name": "Feltre",
        "province": "BL",
        "elevation_m": 264,
        "longitude": 11.89462516,
        "latitude": 46.01620135,
        "sensors": "Pr,Rg,I,Asr,T,W",
    },

    {
        "station_code": 264,
        "station_name": "Belluno - aeroporto",
        "province": "BL",
        "elevation_m": 377,
        "longitude": 12.24470834,
        "latitude": 46.16467858,
        "sensors": "Pr,Rg,I,Asr,B,T,W",
    },

    {
        "station_code": 199,
        "station_name": "Longarone",
        "province": "BL",
        "elevation_m": 435,
        "longitude": 12.30351169,
        "latitude": 46.26152058,
        "sensors": "Pr,Rg,I,Asr,T,W",
    },


    # ========================================================
    # BELLUNO — mid-elevation candidates
    # ========================================================

    {
        "station_code": 48,
        "station_name": "Podestagno (Cortina d'Ampezzo)",
        "province": "BL",
        "elevation_m": 1316,
        "longitude": 12.11232905,
        "latitude": 46.59362172,
        "sensors": "Pr,T",
    },

    {
        "station_code": 238,
        "station_name": "Misurina",
        "province": "BL",
        "elevation_m": 1743,
        "longitude": 12.25007045,
        "latitude": 46.57641220,
        "sensors": "Pr,Rg,I,Asr,T",
    },


    # ========================================================
    # BELLUNO — high-elevation candidates
    # ========================================================

    {
        "station_code": 37,
        "station_name": "Passo Falzarego",
        "province": "BL",
        "elevation_m": 2090,
        "longitude": 12.00683651,
        "latitude": 46.51873107,
        "sensors": "Pr,Asr,T",
    },

    {
        "station_code": 80,
        "station_name": "Passo Pordoi",
        "province": "BL",
        "elevation_m": 2154,
        "longitude": 11.82249512,
        "latitude": 46.48343791,
        "sensors": "Pr,Rg,I,Asr,T",
    },

    {
        "station_code": 203,
        "station_name": "Passo Valles",
        "province": "BL",
        "elevation_m": 2042,
        "longitude": 11.80160227,
        "latitude": 46.33914263,
        "sensors": "Pr,Rg,I,Asr,T",
    },


    # ========================================================
    # TREVISO
    # ========================================================

    {
        "station_code": 156,
        "station_name": "Crespano del Grappa",
        "province": "TV",
        "elevation_m": 404,
        "longitude": 11.84066348,
        "latitude": 45.84169964,
        "sensors": "Pr,Rg,I,Asr,T",
    },

    {
        "station_code": 189,
        "station_name": "Valdobbiadene - Bigolino",
        "province": "TV",
        "elevation_m": 225,
        "longitude": 12.00709720,
        "latitude": 45.88205751,
        "sensors": "Pr,I,U,Asr,T",
    },

    {
        "station_code": 240,
        "station_name": "Vittorio Veneto",
        "province": "TV",
        "elevation_m": 123,
        "longitude": 12.30760378,
        "latitude": 45.98539025,
        "sensors": "Pr,Rg,I,Asr,T",
    },

    {
        "station_code": 220,
        "station_name": "Treviso",
        "province": "TV",
        "elevation_m": 19,
        "longitude": 12.22154715,
        "latitude": 45.68093386,
        "sensors": "Pr,Rg,I,B,T",
    },


    # ========================================================
    # VICENZA
    # ========================================================

    {
        "station_code": 68,
        "station_name": "Castana",
        "province": "VI",
        "elevation_m": 420,
        "longitude": 11.30843985,
        "latitude": 45.81551626,
        "sensors": "Pr,Rg,I,Asr,T",
    },

    {
        "station_code": 135,
        "station_name": "Rifugio la Guardia (Recoaro Terme)",
        "province": "VI",
        "elevation_m": 1130,
        "longitude": 11.18131677,
        "latitude": 45.71889138,
        "sensors": "Pr,Rg,I,Asr,T",
    },

    {
        "station_code": 139,
        "station_name": "Lusiana",
        "province": "VI",
        "elevation_m": 767,
        "longitude": 11.58812049,
        "latitude": 45.78414598,
        "sensors": "Pr,Rg,I,Asr,T",
    },

    {
        "station_code": 192,
        "station_name": "Passo Xomo (Posina)",
        "province": "VI",
        "elevation_m": 1051,
        "longitude": 11.23766620,
        "latitude": 45.77777304,
        "sensors": "Pr,I,Asr,T",
    },

    {
        "station_code": 218,
        "station_name": "Asiago - aeroporto",
        "province": "VI",
        "elevation_m": 1016,
        "longitude": 11.51100804,
        "latitude": 45.88342502,
        "sensors": "Pr,Rg,I,Asr,T,B,Rr",
    },

    {
        "station_code": 248,
        "station_name": "Piana di Marcesina - Rendole",
        "province": "VI",
        "elevation_m": 1310,
        "longitude": 11.61226574,
        "latitude": 45.94933182,
        "sensors": "Pr,Rg,I,Asr,T",
    },


    # ========================================================
    # VENEZIA — northern part intersecting study area
    # ========================================================

    {
        "station_code": 159,
        "station_name": "Portogruaro - Lison",
        "province": "VE",
        "elevation_m": 2,
        "longitude": 12.76128681,
        "latitude": 45.74548888,
        "sensors": "Pr,Rg,I,U,V,F,Rr,Asr,T,T05,TS,W",
    },

    {
        "station_code": 163,
        "station_name": "Noventa di Piave - Grassaga",
        "province": "VE",
        "elevation_m": 1,
        "longitude": 12.58851069,
        "latitude": 45.66841156,
        "sensors": "Pr,Rg,I,U,Asr,T",
    },

    {
        "station_code": 165,
        "station_name": "Fossalta di Portogruaro",
        "province": "VE",
        "elevation_m": 3,
        "longitude": 12.89394125,
        "latitude": 45.77566742,
        "sensors": "P,Rg,I,U,Asr,T",
    },

    {
        "station_code": 166,
        "station_name": "Lugugnana (Portogruaro)",
        "province": "VE",
        "elevation_m": 0,
        "longitude": 12.94668823,
        "latitude": 45.70491156,
        "sensors": "P,Rg,I,U,Asr,T,TS",
    },
]


# ============================================================
# 5. HAVERSINE DISTANCE
# ============================================================

def haversine_km(
    latitude_1: float,
    longitude_1: float,
    latitude_2: float,
    longitude_2: float,
) -> float:
    """
    Great-circle distance between two WGS84 coordinates.

    Sufficient for assigning a station to the nearest ERA5
    0.25-degree grid center.
    """

    earth_radius_km = 6371.0088

    lat1 = math.radians(
        latitude_1
    )

    lon1 = math.radians(
        longitude_1
    )

    lat2 = math.radians(
        latitude_2
    )

    lon2 = math.radians(
        longitude_2
    )

    delta_lat = (
        lat2
        -
        lat1
    )

    delta_lon = (
        lon2
        -
        lon1
    )

    a = (
        math.sin(
            delta_lat / 2
        )
        ** 2
        +
        math.cos(
            lat1
        )
        *
        math.cos(
            lat2
        )
        *
        math.sin(
            delta_lon / 2
        )
        ** 2
    )

    c = (
        2
        *
        math.atan2(
            math.sqrt(
                a
            ),
            math.sqrt(
                1 - a
            ),
        )
    )

    return (
        earth_radius_km
        *
        c
    )


# ============================================================
# 6. NEAREST ERA5 GRID
# ============================================================

def find_nearest_era5_grid(
    station_latitude: float,
    station_longitude: float,
) -> tuple[
    float,
    float,
    str,
    float,
]:
    """
    Find nearest one of the 50 ERA5 grid centers.
    """

    best_latitude = None
    best_longitude = None
    best_distance = None

    for grid_latitude in ERA5_LATITUDES:

        for grid_longitude in ERA5_LONGITUDES:

            distance = haversine_km(
                latitude_1=station_latitude,
                longitude_1=station_longitude,
                latitude_2=grid_latitude,
                longitude_2=grid_longitude,
            )

            if (
                best_distance is None
                or
                distance
                <
                best_distance
            ):

                best_distance = distance
                best_latitude = grid_latitude
                best_longitude = grid_longitude

    grid_id = (
        f"{best_latitude:.2f}_"
        f"{best_longitude:.2f}"
    )

    return (
        best_latitude,
        best_longitude,
        grid_id,
        best_distance,
    )


# ============================================================
# 7. ELEVATION BAND
# ============================================================

def classify_elevation_band(
    elevation_m: float,
) -> str:
    """
    Use the same broad elevation classes as earlier providers.
    """

    if elevation_m < 750:
        return "low"

    if elevation_m < 1500:
        return "mid"

    return "high"


# ============================================================
# 8. MAIN
# ============================================================

def main() -> None:
    """
    Build the ARPAV candidate metadata seed.
    """

    dataframe = pd.DataFrame(
        STATIONS
    )


    # ========================================================
    # 9. STUDY-AREA CHECK
    # ========================================================

    dataframe[
        "inside_study_area"
    ] = (
        dataframe[
            "latitude"
        ].between(
            MIN_LATITUDE,
            MAX_LATITUDE,
        )
        &
        dataframe[
            "longitude"
        ].between(
            MIN_LONGITUDE,
            MAX_LONGITUDE,
        )
    )


    # ========================================================
    # 10. ELEVATION BAND
    # ========================================================

    dataframe[
        "elevation_band"
    ] = (
        dataframe[
            "elevation_m"
        ]
        .apply(
            classify_elevation_band
        )
    )


    # ========================================================
    # 11. NEAREST ERA5 GRID
    # ========================================================

    nearest_records = []

    for _, station in dataframe.iterrows():

        (
            grid_latitude,
            grid_longitude,
            grid_id,
            distance_km,
        ) = find_nearest_era5_grid(
            station_latitude=(
                station[
                    "latitude"
                ]
            ),
            station_longitude=(
                station[
                    "longitude"
                ]
            ),
        )

        nearest_records.append(
            {
                "nearest_era5_latitude": (
                    grid_latitude
                ),
                "nearest_era5_longitude": (
                    grid_longitude
                ),
                "nearest_era5_grid_id": (
                    grid_id
                ),
                "distance_to_era5_grid_km": (
                    distance_km
                ),
            }
        )


    nearest = pd.DataFrame(
        nearest_records
    )


    dataframe = pd.concat(
        [
            dataframe,
            nearest,
        ],
        axis=1,
    )


    # ========================================================
    # 12. SOURCE METADATA
    # ========================================================

    dataframe[
        "metadata_source"
    ] = (
        "ARPAV official station-network documentation"
    )


    dataframe[
        "metadata_reference_date"
    ] = (
        "2024-12"
    )


    # ========================================================
    # 13. SORT
    # ========================================================

    province_order = {
        "BL": 0,
        "TV": 1,
        "VI": 2,
        "VE": 3,
    }


    band_order = {
        "low": 0,
        "mid": 1,
        "high": 2,
    }


    dataframe[
        "_province_order"
    ] = (
        dataframe[
            "province"
        ]
        .map(
            province_order
        )
    )


    dataframe[
        "_band_order"
    ] = (
        dataframe[
            "elevation_band"
        ]
        .map(
            band_order
        )
    )


    dataframe = (
        dataframe
        .sort_values(
            [
                "_province_order",
                "_band_order",
                "elevation_m",
                "station_code",
            ]
        )
        .drop(
            columns=[
                "_province_order",
                "_band_order",
            ]
        )
        .reset_index(
            drop=True
        )
    )


    # ========================================================
    # 14. SAVE
    # ========================================================

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    dataframe.to_csv(
        OUTPUT_FILE,
        index=False,
    )


    # ========================================================
    # 15. TERMINAL SUMMARY
    # ========================================================

    print()

    print(
        "=" * 120
    )

    print(
        "ARPAV CANDIDATE METADATA SEED"
    )

    print(
        "=" * 120
    )


    print(
        f"Candidates: "
        f"{len(dataframe)}"
    )


    print(
        f"Inside study area: "
        f"{int(dataframe['inside_study_area'].sum())}"
    )


    print()

    print(
        "Province counts:"
    )

    print(
        dataframe[
            "province"
        ]
        .value_counts()
        .sort_index()
        .to_string()
    )


    print()

    print(
        "Elevation-band counts:"
    )

    print(
        dataframe[
            "elevation_band"
        ]
        .value_counts()
        .reindex(
            [
                "low",
                "mid",
                "high",
            ],
            fill_value=0,
        )
        .to_string()
    )


    print()

    print(
        "Candidates:"
    )


    print(
        dataframe[
            [
                "station_code",
                "station_name",
                "province",
                "elevation_m",
                "elevation_band",
                "latitude",
                "longitude",
                "nearest_era5_grid_id",
                "distance_to_era5_grid_km",
                "inside_study_area",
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
        "Output:"
    )

    print(
        f"  {OUTPUT_FILE}"
    )


    print()

    print(
        "=" * 120
    )

    print(
        "ARPAV CANDIDATE METADATA SEED COMPLETE ✅"
    )

    print(
        "=" * 120
    )


if __name__ == "__main__":
    main()