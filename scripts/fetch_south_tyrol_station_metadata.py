"""
South Tyrol / Alto Adige meteorológiai állomás metadata
========================================================

Cél
---
A Provincia autonoma di Bolzano / Südtirol hivatalos
Meteo OpenData API-jából:

1. letöltjük az összes állomás metadata rekordját;
2. letöltjük az aktuálisan elérhető szenzorlistát;
3. összekapcsoljuk őket SCODE alapján;
4. azonosítjuk a hőmérséklet- és csapadékszenzorokat;
5. megjelöljük azokat az állomásokat, ahol BOTH:
       LT = air temperature
       N  = precipitation
   rendelkezésre áll;
6. kiszámítjuk a legközelebbi ERA5 0.25° grid center-t;
7. kiszámítjuk az ERA5 grid centertől való távolságot;
8. magassági kategóriát rendelünk az állomáshoz.

FONTOS
------
A /stations endpoint nem kizárólag meteorológiai
állomásokat tartalmaz. Hidrológiai állomások is vannak.

Ezért az állomások kiválasztásánál nem elég az SCODE
vagy az állomásnév.

Meteorológiai validációs candidate-nek első körben azt
tekintjük, ahol:

    has_temperature == True
    has_precipitation == True

A tényleges 2010-2025 historikus lefedettséget majd
külön coverage scan fogja ellenőrizni.

ERA5 domain
-----------
Grid center:

Latitude:
    45.75 ... 46.75
    0.25° step

Longitude:
    10.75 ... 13.00
    0.25° step

Az ERA5 cellák külső geometriai határa:

Latitude:
    45.625 ... 46.875

Longitude:
    10.625 ... 13.125

Output
------
data/processed/stations/south_tyrol/
    south_tyrol_station_metadata.csv
"""

from pathlib import Path

import math

import pandas as pd
import requests


# ============================================================
# 1. API ENDPOINTOK
# ============================================================

STATIONS_URL = (
    "https://geoservices.buergernetz.bz.it/"
    "services/meteo/v1/stations"
)

SENSORS_URL = (
    "https://geoservices.buergernetz.bz.it/"
    "services/meteo/v1/sensors"
)


# ============================================================
# 2. OUTPUT
# ============================================================

OUTPUT_FILE = Path(
    "data/processed/stations/south_tyrol/"
    "south_tyrol_station_metadata.csv"
)


# ============================================================
# 3. HTTP BEÁLLÍTÁS
# ============================================================

REQUEST_TIMEOUT_SECONDS = 30


# ============================================================
# 4. ERA5 GRID DEFINÍCIÓ
# ============================================================

ERA5_LATITUDES = [
    round(
        45.75 + 0.25 * index,
        2,
    )
    for index in range(5)
]


ERA5_LONGITUDES = [
    round(
        10.75 + 0.25 * index,
        2,
    )
    for index in range(10)
]


# ------------------------------------------------------------
# Az ERA5 grid-cellák külső határa.
#
# A grid center első/utolsó pontján túl fél grid step:
#
# 0.25 / 2 = 0.125°
# ------------------------------------------------------------

ERA5_DOMAIN_LAT_MIN = 45.625
ERA5_DOMAIN_LAT_MAX = 46.875

ERA5_DOMAIN_LON_MIN = 10.625
ERA5_DOMAIN_LON_MAX = 13.125


# ============================================================
# 5. SENSOR KÓDOK
# ============================================================
#
# Az API szerint:
#
# LT = Lufttemperatur / Temperatura dell'aria
# N  = Niederschlag / Precipitazioni
#
# ============================================================

TEMPERATURE_SENSOR_CODE = "LT"
PRECIPITATION_SENSOR_CODE = "N"


# ============================================================
# 6. HAVERSINE TÁVOLSÁG
# ============================================================

def haversine_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    """
    Két földrajzi koordináta közötti nagy kör távolságot
    számít kilométerben.

    Ez elegendően pontos ahhoz, hogy eldöntsük,
    melyik ERA5 grid center van legközelebb egy
    meteorológiai állomáshoz.
    """

    earth_radius_km = 6371.0088


    lat1_rad = math.radians(
        lat1
    )

    lon1_rad = math.radians(
        lon1
    )

    lat2_rad = math.radians(
        lat2
    )

    lon2_rad = math.radians(
        lon2
    )


    delta_lat = (
        lat2_rad
        -
        lat1_rad
    )

    delta_lon = (
        lon2_rad
        -
        lon1_rad
    )


    a = (
        math.sin(
            delta_lat / 2
        ) ** 2
        +
        math.cos(
            lat1_rad
        )
        *
        math.cos(
            lat2_rad
        )
        *
        math.sin(
            delta_lon / 2
        ) ** 2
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
# 7. LEGKÖZELEBBI ERA5 GRID CENTER
# ============================================================

def find_nearest_era5_grid(
    station_latitude: float,
    station_longitude: float,
) -> tuple[
    float,
    float,
    float,
]:
    """
    Megkeresi egy állomáshoz a legközelebbi ERA5
    0.25° grid centert.

    Visszatér:

        nearest_latitude
        nearest_longitude
        distance_km
    """

    best_latitude = None
    best_longitude = None
    best_distance_km = None


    for latitude in ERA5_LATITUDES:

        for longitude in ERA5_LONGITUDES:

            distance_km = haversine_km(
                station_latitude,
                station_longitude,
                latitude,
                longitude,
            )


            if (
                best_distance_km is None
                or
                distance_km
                <
                best_distance_km
            ):

                best_latitude = (
                    latitude
                )

                best_longitude = (
                    longitude
                )

                best_distance_km = (
                    distance_km
                )


    return (
        best_latitude,
        best_longitude,
        best_distance_km,
    )


# ============================================================
# 8. MAGASSÁGI KATEGÓRIA
# ============================================================

def classify_elevation(
    elevation_m: float,
) -> str:
    """
    Az eddigi MeteoTrentino station-selection logikával
    kompatibilis magassági kategóriát ad.

    low:
        < 800 m

    mid:
        800-1599 m

    high:
        >= 1600 m
    """

    if elevation_m < 800:

        return "low"


    if elevation_m < 1600:

        return "mid"


    return "high"


# ============================================================
# 9. STATION API LETÖLTÉS
# ============================================================

def fetch_stations() -> list[dict]:
    """
    Letölti a hivatalos South Tyrol station GeoJSON-t.

    Az API root dictionary, az állomásrekordok pedig
    a 'features' listában találhatók.
    """

    response = requests.get(
        STATIONS_URL,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )


    response.raise_for_status()


    payload = response.json()


    features = payload.get(
        "features",
        [],
    )


    if not features:

        raise RuntimeError(
            "A station API nem adott "
            "'features' rekordokat."
        )


    return features


# ============================================================
# 10. SENSOR API LETÖLTÉS
# ============================================================

def fetch_sensors() -> list[dict]:
    """
    Letölti az aktuális South Tyrol sensor listát.

    A sensor endpoint root szinten JSON listát ad.

    Egy record például:

        SCODE
        TYPE
        DESC_D
        DESC_I
        UNIT
        DATE
        VALUE
    """

    response = requests.get(
        SENSORS_URL,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )


    response.raise_for_status()


    payload = response.json()


    if not isinstance(
        payload,
        list,
    ):

        raise RuntimeError(
            "A sensor API root objektuma "
            "nem lista."
        )


    return payload


# ============================================================
# 11. SENSOR INDEX ÉPÍTÉSE
# ============================================================

def build_sensor_index(
    sensors: list[dict],
) -> dict[str, set[str]]:
    """
    SCODE alapján összegyűjti az adott állomáson
    jelenleg elérhető sensor TYPE értékeket.

    Például:

        {
            "43200MS": {
                "LT",
                "N",
                ...
            }
        }

    A sensor endpoint egy állomáshoz több recordot adhat,
    ezért set-et használunk.
    """

    sensor_index: dict[
        str,
        set[str],
    ] = {}


    for sensor in sensors:

        station_code = (
            sensor.get(
                "SCODE"
            )
        )


        sensor_type = (
            sensor.get(
                "TYPE"
            )
        )


        if (
            not station_code
            or
            not sensor_type
        ):

            continue


        if station_code not in (
            sensor_index
        ):

            sensor_index[
                station_code
            ] = set()


        sensor_index[
            station_code
        ].add(
            sensor_type
        )


    return sensor_index


# ============================================================
# 12. STATION METADATA NORMALIZÁLÁS
# ============================================================

def create_station_dataframe(
    features: list[dict],
    sensor_index: dict[str, set[str]],
) -> pd.DataFrame:
    """
    A GeoJSON station rekordokat egységes,
    tabuláris metadata formátumba alakítja.
    """

    records = []


    for feature in features:

        properties = feature.get(
            "properties",
            {}
        )


        station_code = (
            properties.get(
                "SCODE"
            )
        )


        latitude = (
            properties.get(
                "LAT"
            )
        )


        longitude = (
            properties.get(
                "LONG"
            )
        )


        elevation_m = (
            properties.get(
                "ALT"
            )
        )


        # ----------------------------------------------------
        # Hiányos koordinátájú rekordokat nem tudunk
        # ERA5 gridhez rendelni.
        # ----------------------------------------------------

        if (
            station_code is None
            or
            latitude is None
            or
            longitude is None
            or
            elevation_m is None
        ):

            continue


        latitude = float(
            latitude
        )

        longitude = float(
            longitude
        )

        elevation_m = float(
            elevation_m
        )


        # ----------------------------------------------------
        # Az állomáshoz tartozó sensor típusok.
        # ----------------------------------------------------

        station_sensor_types = (
            sensor_index.get(
                station_code,
                set(),
            )
        )


        has_temperature = (
            TEMPERATURE_SENSOR_CODE
            in
            station_sensor_types
        )


        has_precipitation = (
            PRECIPITATION_SENSOR_CODE
            in
            station_sensor_types
        )


        has_temperature_and_precipitation = (
            has_temperature
            and
            has_precipitation
        )


        # ----------------------------------------------------
        # Study-domain ellenőrzés.
        #
        # Nem töröljük a domainen kívüli rekordokat,
        # csak megjelöljük őket.
        # ----------------------------------------------------

        inside_era5_domain = (
            ERA5_DOMAIN_LAT_MIN
            <=
            latitude
            <=
            ERA5_DOMAIN_LAT_MAX
            and
            ERA5_DOMAIN_LON_MIN
            <=
            longitude
            <=
            ERA5_DOMAIN_LON_MAX
        )


        # ----------------------------------------------------
        # Legközelebbi ERA5 center.
        # ----------------------------------------------------

        (
            era5_latitude,
            era5_longitude,
            era5_distance_km,
        ) = find_nearest_era5_grid(
            latitude,
            longitude,
        )


        records.append(
            {
                "station_code": (
                    station_code
                ),

                "station_name_de": (
                    properties.get(
                        "NAME_D"
                    )
                ),

                "station_name_it": (
                    properties.get(
                        "NAME_I"
                    )
                ),

                "station_name_en": (
                    properties.get(
                        "NAME_E"
                    )
                ),

                "latitude": (
                    latitude
                ),

                "longitude": (
                    longitude
                ),

                "elevation_m": (
                    elevation_m
                ),

                "elevation_band": (
                    classify_elevation(
                        elevation_m
                    )
                ),

                "sensor_types": (
                    ",".join(
                        sorted(
                            station_sensor_types
                        )
                    )
                ),

                "has_temperature": (
                    has_temperature
                ),

                "has_precipitation": (
                    has_precipitation
                ),

                "has_temp_and_precip": (
                    has_temperature_and_precipitation
                ),

                "inside_era5_domain": (
                    inside_era5_domain
                ),

                "nearest_era5_latitude": (
                    era5_latitude
                ),

                "nearest_era5_longitude": (
                    era5_longitude
                ),

                "nearest_era5_grid_id": (
                    f"{era5_latitude:.2f}_"
                    f"{era5_longitude:.2f}"
                ),

                "distance_to_era5_grid_km": (
                    era5_distance_km
                ),
            }
        )


    dataframe = pd.DataFrame(
        records
    )


    return dataframe


# ============================================================
# 13. FŐPROGRAM
# ============================================================

def main() -> None:
    """
    Letölti, normalizálja és összekapcsolja a South Tyrol
    station + sensor metadata adatokat.
    """

    print()

    print(
        "============================================================"
    )

    print(
        "SOUTH TYROL STATION METADATA"
    )

    print(
        "============================================================"
    )


    # ========================================================
    # 14. STATIONS
    # ========================================================

    print()

    print(
        "Station API letöltése..."
    )


    station_features = fetch_stations()


    print(
        f"Station rekordok: "
        f"{len(station_features)}"
    )


    # ========================================================
    # 15. SENSORS
    # ========================================================

    print()

    print(
        "Sensor API letöltése..."
    )


    sensors = fetch_sensors()


    print(
        f"Sensor rekordok: "
        f"{len(sensors)}"
    )


    sensor_index = (
        build_sensor_index(
            sensors
        )
    )


    print(
        f"Szenzorral rendelkező egyedi "
        f"állomáskódok: "
        f"{len(sensor_index)}"
    )


    # ========================================================
    # 16. DATAFRAME
    # ========================================================

    dataframe = (
        create_station_dataframe(
            station_features,
            sensor_index,
        )
    )


    dataframe = (
        dataframe
        .sort_values(
            [
                "inside_era5_domain",
                "has_temp_and_precip",
                "elevation_m",
                "station_code",
            ],
            ascending=[
                False,
                False,
                True,
                True,
            ],
        )
        .reset_index(
            drop=True
        )
    )


    # ========================================================
    # 17. CSV MENTÉS
    # ========================================================

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )


    dataframe.to_csv(
        OUTPUT_FILE,
        index=False,
    )


    # ========================================================
    # 18. ÖSSZEFOGLALÓ
    # ========================================================

    print()

    print(
        "ÖSSZEFOGLALÓ"
    )

    print(
        "------------------------------------------------------------"
    )


    print(
        f"Normalizált station rekordok: "
        f"{len(dataframe)}"
    )


    print(
        "ERA5 domainen belül:"
    )

    print(
        int(
            dataframe[
                "inside_era5_domain"
            ].sum()
        )
    )


    print(
        "Hőmérséklet sensor (LT):"
    )

    print(
        int(
            dataframe[
                "has_temperature"
            ].sum()
        )
    )


    print(
        "Csapadék sensor (N):"
    )

    print(
        int(
            dataframe[
                "has_precipitation"
            ].sum()
        )
    )


    print(
        "Hőmérséklet + csapadék:"
    )

    print(
        int(
            dataframe[
                "has_temp_and_precip"
            ].sum()
        )
    )


    # ========================================================
    # 19. VALIDÁCIÓS CANDIDATE-EK
    # ========================================================

    candidates = dataframe[
        dataframe[
            "inside_era5_domain"
        ]
        &
        dataframe[
            "has_temp_and_precip"
        ]
    ].copy()


    print()

    print(
        "============================================================"
    )

    print(
        "ERA5 DOMAIN + LT + N CANDIDATE-EK"
    )

    print(
        "============================================================"
    )


    if candidates.empty:

        print(
            "Nincs megfelelő candidate."
        )

    else:

        print(
            candidates[
                [
                    "station_code",
                    "station_name_de",
                    "station_name_it",
                    "elevation_m",
                    "elevation_band",
                    "latitude",
                    "longitude",
                    "nearest_era5_grid_id",
                    "distance_to_era5_grid_km",
                ]
            ].to_string(
                index=False,
                float_format=lambda value: (
                    f"{value:.3f}"
                ),
            )
        )


    # ========================================================
    # 20. ELEVATION BAND ÖSSZEFOGLALÓ
    # ========================================================

    if not candidates.empty:

        print()

        print(
            "CANDIDATE-EK MAGASSÁGI KATEGÓRIÁNKÉNT"
        )

        print(
            "------------------------------------------------------------"
        )


        elevation_summary = (
            candidates[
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
        )


        print(
            elevation_summary.to_string()
        )


    # ========================================================
    # 21. OUTPUT
    # ========================================================

    print()

    print(
        f"Output:"
    )

    print(
        f"  {OUTPUT_FILE}"
    )


    print()

    print(
        "============================================================"
    )

    print(
        "SOUTH TYROL STATION METADATA BEFEJEZVE ✅"
    )

    print(
        "============================================================"
    )


if __name__ == "__main__":

    main()