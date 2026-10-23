# ------------------------------------------------------------
# GOOGLE EARTH ENGINE ERA5 NAPI HISTORIKUS EXPORT
# DOLOMITOK VIZSGÁLATI RÉGIÓ
# ------------------------------------------------------------
#
# Cél:
#
#   ERA5 órás adatok
#       ↓
#   GEE szerveroldali napi aggregáció
#       ↓
#   50 ERA5 rácspont
#       ↓
#   Google Cloud Storage CSV export
#
#
# FONTOS:
#
# A napi feldolgozás nem Pythonban történik.
# Nem töltünk le minden egyes órás image-et.
#
# A teljes aggregáció Google Earth Engine oldalon történik.
#
#
# Példa:
#
# python scripts/export_gee_era5_daily_period.py \
#     --start-date 2025-04-01 \
#     --end-date 2025-04-04 \
#     --wait
#
#
# Az end-date KIZÁRÓ dátum.
#
# A fenti példa tehát:
#
#   2025-04-01
#   2025-04-02
#   2025-04-03
#
# napokat dolgozza fel.
#
# 3 nap × 50 rácspont = 150 rekord.
# ------------------------------------------------------------


import argparse
import time

from datetime import date

import ee


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------

GCP_PROJECT = "dolomites-weather-thesis-2026"

GCS_BUCKET = "dolomites-weather-thesis-2026-data"

GEE_DATASET = "ECMWF/ERA5/HOURLY"


# ------------------------------------------------------------
# Dolomitok ERA5 munkaterület
# ------------------------------------------------------------
#
# Latitude:
#
#   46.75
#   46.50
#   46.25
#   46.00
#   45.75
#
#
# Longitude:
#
#   10.75 → 13.00
#
# 0.25° lépésközzel.
#
#
# Összesen:
#
#   5 × 10 = 50 rácspont
# ------------------------------------------------------------

NORTH = 46.75
SOUTH = 45.75

WEST = 10.75
EAST = 13.00

GRID_STEP = 0.25

EXPECTED_GRID_POINTS = 50
EXPECTED_HOURS_PER_DAY = 24


# ------------------------------------------------------------
# 2. PARANCSSORI ARGUMENTUMOK
# ------------------------------------------------------------

def parse_arguments():

    parser = argparse.ArgumentParser(
        description=(
            "ERA5 napi aggregált adatok exportálása "
            "Google Earth Engine-ből Cloud Storage-ba."
        )
    )

    parser.add_argument(
        "--start-date",
        required=True,
        help="Kezdő dátum YYYY-MM-DD formátumban.",
    )

    parser.add_argument(
        "--end-date",
        required=True,
        help=(
            "Kizáró záró dátum YYYY-MM-DD formátumban."
        ),
    )

    parser.add_argument(
        "--wait",
        action="store_true",
        help=(
            "Megvárja az Earth Engine export "
            "befejeződését."
        ),
    )

    return parser.parse_args()


# ------------------------------------------------------------
# 3. DÁTUMOK ELLENŐRZÉSE
# ------------------------------------------------------------

def validate_dates(
    start_date_string,
    end_date_string,
):

    start_date = date.fromisoformat(
        start_date_string
    )

    end_date = date.fromisoformat(
        end_date_string
    )

    if end_date <= start_date:

        raise ValueError(
            "Az end-date dátumnak későbbinek "
            "kell lennie a start-date dátumnál."
        )

    number_of_days = (
        end_date - start_date
    ).days

    return (
        start_date,
        end_date,
        number_of_days,
    )


# ------------------------------------------------------------
# 4. EARTH ENGINE INICIALIZÁLÁS
# ------------------------------------------------------------

def initialize_earth_engine():

    print(
        "Google Earth Engine inicializálása..."
    )

    ee.Initialize(
        project=GCP_PROJECT
    )

    print(
        "Google Earth Engine kapcsolat: OK"
    )


# ------------------------------------------------------------
# 5. AZ 50 ERA5 RÁCSPONT ELŐÁLLÍTÁSA
# ------------------------------------------------------------

def create_grid_points():

    features = []

    latitude_count = int(
        round(
            (NORTH - SOUTH)
            /
            GRID_STEP
        )
    ) + 1

    longitude_count = int(
        round(
            (EAST - WEST)
            /
            GRID_STEP
        )
    ) + 1


    for latitude_index in range(
        latitude_count
    ):

        latitude = (
            NORTH
            -
            latitude_index * GRID_STEP
        )


        for longitude_index in range(
            longitude_count
        ):

            longitude = (
                WEST
                +
                longitude_index * GRID_STEP
            )


            point = ee.Geometry.Point(
                [
                    longitude,
                    latitude,
                ]
            )


            feature = ee.Feature(
                point,
                {
                    "latitude": latitude,
                    "longitude": longitude,
                },
            )


            features.append(
                feature
            )


    if len(features) != EXPECTED_GRID_POINTS:

        raise ValueError(
            "Hibás ERA5 rácspontszám: "
            f"{len(features)}; "
            f"várt: {EXPECTED_GRID_POINTS}"
        )


    return ee.FeatureCollection(
        features
    )


# ------------------------------------------------------------
# 6. SZÉLSEBESSÉG BAND
# ------------------------------------------------------------

def add_wind_speed_band(
    image,
):

    u = image.select(
        "u_component_of_wind_10m"
    )

    v = image.select(
        "v_component_of_wind_10m"
    )


    wind_speed = (
        u
        .pow(2)
        .add(
            v.pow(2)
        )
        .sqrt()
        .rename(
            "wind_speed_10m"
        )
    )


    return image.addBands(
        wind_speed
    )


# ------------------------------------------------------------
# 7. EGY NAP NAPI AGGREGÁLT IMAGE-E
# ------------------------------------------------------------

def create_daily_image(
    day_start,
):

    day_end = day_start.advance(
        1,
        "day",
    )


    collection = (
        ee.ImageCollection(
            GEE_DATASET
        )
        .filterDate(
            day_start,
            day_end,
        )
        .select(
            [
                "temperature_2m",
                "total_precipitation",
                "surface_pressure",
                "u_component_of_wind_10m",
                "v_component_of_wind_10m",
            ]
        )
        .sort(
            "system:time_start"
        )
    )


    first_image = ee.Image(
        collection.first()
    )


    native_projection = (
        first_image
        .select(
            "temperature_2m"
        )
        .projection()
    )


    # --------------------------------------------------------
    # Hőmérséklet
    # Kelvin → Celsius
    # --------------------------------------------------------

    temperature = collection.select(
        "temperature_2m"
    )


    avg_temp_c = (
        temperature
        .mean()
        .subtract(273.15)
        .rename(
            "avg_temp_c"
        )
    )


    min_temp_c = (
        temperature
        .min()
        .subtract(273.15)
        .rename(
            "min_temp_c"
        )
    )


    max_temp_c = (
        temperature
        .max()
        .subtract(273.15)
        .rename(
            "max_temp_c"
        )
    )


    # --------------------------------------------------------
    # Csapadék
    # méter → milliméter
    # --------------------------------------------------------

    daily_precipitation_mm = (
        collection
        .select(
            "total_precipitation"
        )
        .sum()
        .multiply(
            1000.0
        )
        .rename(
            "daily_precipitation_mm"
        )
    )


    # --------------------------------------------------------
    # Felszíni légnyomás
    # --------------------------------------------------------

    avg_surface_pressure_pa = (
        collection
        .select(
            "surface_pressure"
        )
        .mean()
        .rename(
            "avg_surface_pressure_pa"
        )
    )


    # --------------------------------------------------------
    # U / V komponensek
    # --------------------------------------------------------

    avg_u10 = (
        collection
        .select(
            "u_component_of_wind_10m"
        )
        .mean()
        .rename(
            "avg_u10"
        )
    )


    avg_v10 = (
        collection
        .select(
            "v_component_of_wind_10m"
        )
        .mean()
        .rename(
            "avg_v10"
        )
    )


    # --------------------------------------------------------
    # Szélsebesség
    # --------------------------------------------------------

    wind_collection = (
        collection.map(
            add_wind_speed_band
        )
    )


    avg_wind_speed = (
        wind_collection
        .select(
            "wind_speed_10m"
        )
        .mean()
        .rename(
            "avg_wind_speed_10m"
        )
    )


    max_wind_speed = (
        wind_collection
        .select(
            "wind_speed_10m"
        )
        .max()
        .rename(
            "max_wind_speed_10m"
        )
    )


    daily_image = ee.Image.cat(
        [
            avg_temp_c,
            min_temp_c,
            max_temp_c,
            daily_precipitation_mm,
            avg_wind_speed,
            max_wind_speed,
            avg_u10,
            avg_v10,
            avg_surface_pressure_pa,
        ]
    )


    return (
        daily_image
        .setDefaultProjection(
            native_projection
        )
    )


# ------------------------------------------------------------
# 8. EGY NAP 50 RÁCSPONTOS FEATURECOLLECTIONJE
# ------------------------------------------------------------

def create_daily_features(
    day_start,
    grid_points,
):

    daily_image = create_daily_image(
        day_start
    )


    projection = (
        daily_image
        .select(
            "avg_temp_c"
        )
        .projection()
    )


    hour_count = (
        ee.ImageCollection(
            GEE_DATASET
        )
        .filterDate(
            day_start,
            day_start.advance(
                1,
                "day",
            ),
        )
        .size()
    )


    sampled = (
        daily_image
        .sampleRegions(

            collection=grid_points,

            properties=[
                "latitude",
                "longitude",
            ],

            projection=projection,

            geometries=False,
        )
    )


    date_string = day_start.format(
        "YYYY-MM-dd"
    )


    def add_metadata(feature):

        return feature.set(
            {
                "date": date_string,
                "hour_count": hour_count,
            }
        )


    return sampled.map(
        add_metadata
    )


# ------------------------------------------------------------
# 9. TELJES IDŐSZAK SZERVEROLDALI FELDOLGOZÁSA
# ------------------------------------------------------------

def create_period_feature_collection(
    start_date_string,
    end_date_string,
    grid_points,
):

    start_date = ee.Date(
        start_date_string
    )

    end_date = ee.Date(
        end_date_string
    )


    day_count = (
        end_date
        .difference(
            start_date,
            "day",
        )
        .toInt()
    )


    day_offsets = ee.List.sequence(
        0,
        day_count.subtract(1),
    )


    def process_day(
        day_offset,
    ):

        current_day = (
            start_date
            .advance(
                ee.Number(
                    day_offset
                ),
                "day",
            )
        )


        return create_daily_features(
            current_day,
            grid_points,
        )


    daily_feature_collections = (
        day_offsets.map(
            process_day
        )
    )


    return (
        ee.FeatureCollection(
            daily_feature_collections
        )
        .flatten()
    )


# ------------------------------------------------------------
# 10. EXPORT CLOUD STORAGE-BA
# ------------------------------------------------------------

def export_to_gcs(
    feature_collection,
    start_date_string,
    end_date_string,
):

    start_slug = (
        start_date_string.replace(
            "-",
            "_",
        )
    )

    end_slug = (
        end_date_string.replace(
            "-",
            "_",
        )
    )


    description = (
        "era5_dolomites_daily_"
        f"{start_slug}_to_{end_slug}"
    )


    file_prefix = (
        "historical/era5/daily/"
        + description
    )


    selectors = [
        "date",
        "latitude",
        "longitude",
        "avg_temp_c",
        "min_temp_c",
        "max_temp_c",
        "daily_precipitation_mm",
        "avg_wind_speed_10m",
        "max_wind_speed_10m",
        "avg_u10",
        "avg_v10",
        "avg_surface_pressure_pa",
        "hour_count",
    ]


    task = ee.batch.Export.table.toCloudStorage(

        collection=feature_collection,

        description=description,

        bucket=GCS_BUCKET,

        fileNamePrefix=file_prefix,

        fileFormat="CSV",

        selectors=selectors,
    )


    task.start()


    return (
        task,
        file_prefix,
    )


# ------------------------------------------------------------
# 11. EXPORT MEGVÁRÁSA
# ------------------------------------------------------------

def wait_for_task(
    task,
):

    print()

    print(
        "Earth Engine export fut..."
    )


    while True:

        status = task.status()

        state = status.get(
            "state"
        )


        print(
            f"Task állapot: {state}"
        )


        if state == "COMPLETED":

            print(
                "EXPORT SIKERESEN BEFEJEZŐDÖTT."
            )

            return


        if state in {
            "FAILED",
            "CANCELLED",
        }:

            error_message = status.get(
                "error_message",
                "Ismeretlen hiba",
            )

            raise RuntimeError(
                "Earth Engine export sikertelen: "
                f"{error_message}"
            )


        time.sleep(
            5
        )


# ------------------------------------------------------------
# 12. MAIN
# ------------------------------------------------------------

def main():

    args = parse_arguments()


    (
        start_date,
        end_date,
        number_of_days,
    ) = validate_dates(
        args.start_date,
        args.end_date,
    )


    expected_rows = (
        number_of_days
        *
        EXPECTED_GRID_POINTS
    )


    print(
        "============================================"
    )

    print(
        "ERA5 GEE HISTORIKUS NAPI EXPORT"
    )

    print(
        "============================================"
    )

    print(
        f"Kezdő dátum: {start_date}"
    )

    print(
        f"Záró dátum: {end_date} (kizáró)"
    )

    print(
        f"Napok száma: {number_of_days}"
    )

    print(
        f"ERA5 rácspontok: {EXPECTED_GRID_POINTS}"
    )

    print(
        f"Várt rekordok: {expected_rows:,}"
    )


    initialize_earth_engine()


    grid_points = create_grid_points()


    print(
        "ERA5 rácspont FeatureCollection: OK"
    )


    feature_collection = (
        create_period_feature_collection(
            args.start_date,
            args.end_date,
            grid_points,
        )
    )


    print(
        "Szerveroldali napi pipeline elkészítve."
    )


    task, file_prefix = export_to_gcs(

        feature_collection,

        args.start_date,

        args.end_date,
    )


    print()

    print(
        f"Earth Engine Task ID: {task.id}"
    )

    print(
        "Cloud Storage cél:"
    )

    print(
        f"gs://{GCS_BUCKET}/{file_prefix}*.csv"
    )


    if args.wait:

        wait_for_task(
            task
        )


    print()

    print(
        "============================================"
    )

    print(
        "EXPORT TASK ELINDÍTVA"
    )

    print(
        "============================================"
    )


if __name__ == "__main__":

    main()