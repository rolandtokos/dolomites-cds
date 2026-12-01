
# ============================================================
# DOLOMITES WEATHER
# ERA5 es CMIP6 terbeli illesztes ellenorzese
#
# 50 ERA5-racspont osszerendelese a CMIP6
# eredeti felbontasu pixeljeivel.
#
# A program nem indit exportot vagy modelltanitast.
# ============================================================

import csv
from pathlib import Path

import ee

PROJECT_ID = "dolomites-weather-thesis-2026"
DATASET_ID = "NASA/GDDP-CMIP6"

MODEL = "ACCESS-CM2"
SCENARIO = "historical"

BASE_DIR = Path("vertex_ai/cmip6")

INPUT_FILE = BASE_DIR / "grid_points.csv"
OUTPUT_FILE = BASE_DIR / "spatial_alignment_50.csv"


def main():

    print("=" * 60)
    print("DOLOMITES WEATHER - SPATIAL ALIGNMENT")
    print("=" * 60)

    ee.Initialize(project=PROJECT_ID)

    # --------------------------------------------------------
    # 1. ERA5 koordinatak beolvasasa
    # --------------------------------------------------------

    with INPUT_FILE.open(
        "r",
        encoding="utf-8",
        newline=""
    ) as file:
        points = list(csv.DictReader(file))

    if len(points) != 50:
        raise ValueError(
            f"50 racspont helyett {len(points)} talalhato."
        )

    grid_ids = [row["grid_id"] for row in points]

    if len(set(grid_ids)) != 50:
        raise ValueError("Duplikalt grid_id talalhato.")

    print(f"ERA5 racspontok: {len(points)}")

    # --------------------------------------------------------
    # 2. Earth Engine FeatureCollection
    # --------------------------------------------------------

    features = []

    for row in points:

        latitude = float(row["latitude"])
        longitude = float(row["longitude"])

        feature = ee.Feature(
            ee.Geometry.Point([
                longitude,
                latitude
            ]),
            {
                "grid_id": row["grid_id"],
                "era5_latitude": latitude,
                "era5_longitude": longitude
            }
        )

        features.append(feature)

    grid_collection = ee.FeatureCollection(features)

    # --------------------------------------------------------
    # 3. Egy historikus CMIP6-kep kivalasztasa
    # --------------------------------------------------------

    collection = (
        ee.ImageCollection(DATASET_ID)
        .filterDate("2010-07-01", "2010-07-02")
        .filter(ee.Filter.eq("model", MODEL))
        .filter(ee.Filter.eq("scenario", SCENARIO))
        .select("tas")
    )

    image_count = collection.size().getInfo()

    if image_count != 1:
        raise RuntimeError(
            "Nem pontosan egy referencia CMIP6-kep "
            f"talalhato: {image_count}"
        )

    image = ee.Image(collection.first())

    # A forrasadat eredeti vetulete.
    native_projection = image.projection()

    print("CMIP6 modell:", MODEL)
    print("Referencia:", "2010-07-01")
    print(
        "CMIP6 vetulet:",
        native_projection.getInfo()
    )

    # --------------------------------------------------------
    # 4. Eredeti CMIP6-pixelkozeppontok meghatarozasa
    # --------------------------------------------------------

    pixel_coordinates = (
        ee.Image.pixelLonLat()
        .rename([
            "cmip6_pixel_lon",
            "cmip6_pixel_lat"
        ])
    )

    sampled_image = image.addBands(
        pixel_coordinates
    )

    samples = sampled_image.sampleRegions(
        collection=grid_collection,
        properties=[
            "grid_id",
            "era5_latitude",
            "era5_longitude"
        ],
        projection=native_projection,
        tileScale=2,
        geometries=False
    )

    result = samples.getInfo()

    records = []

    for feature in result["features"]:

        properties = feature["properties"]

        temperature_k = properties["tas"]

        records.append({
            "grid_id": properties["grid_id"],
            "era5_latitude": properties["era5_latitude"],
            "era5_longitude": properties["era5_longitude"],
            "cmip6_pixel_lat": properties["cmip6_pixel_lat"],
            "cmip6_pixel_lon": properties["cmip6_pixel_lon"],
            "sample_temp_c": temperature_k - 273.15
        })

    if len(records) != 50:
        raise RuntimeError(
            f"Csak {len(records)} racspontot sikerult mintazni."
        )

    returned_ids = {
        record["grid_id"] for record in records
    }

    if returned_ids != set(grid_ids):
        raise RuntimeError(
            "A mintazott racspontazonositok elternek!"
        )

    # --------------------------------------------------------
    # 5. Kulonbozo CMIP6-cellak szama
    # --------------------------------------------------------

    unique_cells = {
        (
            round(record["cmip6_pixel_lat"], 6),
            round(record["cmip6_pixel_lon"], 6)
        )
        for record in records
    }

    unique_count = len(unique_cells)

    print()
    print("ERA5 racspontok:", len(records))
    print("Kulonbozo CMIP6-pixelek:", unique_count)
    print(
        "Azonos CMIP6-pixelhez tartozo tovabbi pontok:",
        len(records) - unique_count
    )

    # --------------------------------------------------------
    # 6. Eredmenyek CSV-be mentese
    # --------------------------------------------------------

    records.sort(key=lambda row: row["grid_id"])

    with OUTPUT_FILE.open(
        "w",
        encoding="utf-8",
        newline=""
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=[
                "grid_id",
                "era5_latitude",
                "era5_longitude",
                "cmip6_pixel_lat",
                "cmip6_pixel_lon",
                "sample_temp_c"
            ]
        )

        writer.writeheader()
        writer.writerows(records)

    print()
    print("Eredmenyfajl:", OUTPUT_FILE)

    print()
    print("Elso 5 osszerendeles:")

    for record in records[:5]:
        print(
            record["grid_id"],
            "->",
            f'{record["cmip6_pixel_lat"]:.4f}',
            f'{record["cmip6_pixel_lon"]:.4f}'
        )

    print()
    print("SPATIAL ALIGNMENT CHECK: PASS")


if __name__ == "__main__":
    main()
