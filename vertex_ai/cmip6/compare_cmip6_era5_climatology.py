
# ============================================================
# DOLOMITES WEATHER
# CMIP6 es ERA5 klimatologiai osszehasonlitasa
#
# Idoszak: 1995-2014
# CMIP6 modell: ACCESS-CM2
# Forgatokonyv: historical
# Racspontok: 50
#
# Osszehasonlitott mintaveteli modszerek:
#   1. Kozvetlen delkeleti pixel
#   2. Bilinearis interpolacio (4 pixel atlaga)
#
# Ez egy diagnosztikai vizsgalat, nem fuggetlen
# predikcios teljesitmenyteszt.
# ============================================================

import csv
import math
from pathlib import Path
from statistics import fmean

import ee


PROJECT_ID = "dolomites-weather-thesis-2026"
DATASET_ID = "NASA/GDDP-CMIP6"

MODEL = "ACCESS-CM2"

START_DATE = "1995-01-01"
END_DATE = "2015-01-01"

BASE_DIR = Path("vertex_ai/cmip6")

POINTS_FILE = BASE_DIR / "grid_points.csv"

ERA5_FILE = (
    BASE_DIR / "era5_climatology_1995_2014.csv"
)

OUTPUT_FILE = (
    BASE_DIR / "cmip6_era5_comparison_1995_2014.csv"
)

OFFSETS = {
    "NW": (-0.125, 0.125),
    "NE": (0.125, 0.125),
    "SW": (-0.125, -0.125),
    "SE": (0.125, -0.125),
}


def read_csv(path):
    """CSV-fajl beolvasasa."""
    with path.open(
        "r",
        encoding="utf-8",
        newline="",
    ) as file:
        return list(csv.DictReader(file))


def calculate_metrics(actual, predicted):
    """Hiba, MAE es RMSE kiszamitasa."""

    errors = [
        prediction - observation
        for observation, prediction
        in zip(actual, predicted)
    ]

    return {
        "bias": fmean(errors),
        "mae": fmean(abs(error) for error in errors),
        "rmse": math.sqrt(
            fmean(error ** 2 for error in errors)
        ),
    }


def main():

    print("=" * 60)
    print("CMIP6 - ERA5 KLIMATOLOGIAI OSSZEHASONLITAS")
    print("=" * 60)

    points = read_csv(POINTS_FILE)
    era5_rows = read_csv(ERA5_FILE)

    if len(points) != 50 or len(era5_rows) != 50:
        raise ValueError(
            "Nem pontosan 50 racspont szerepel az adatokban."
        )

    era5 = {
        row["grid_id"]: float(row["era5_mean_temp_c"])
        for row in era5_rows
    }

    if len(era5) != 50:
        raise ValueError("Duplikalt ERA5-racspont.")

    ee.Initialize(project=PROJECT_ID)

    collection = (
        ee.ImageCollection(DATASET_ID)
        .filterDate(START_DATE, END_DATE)
        .filter(ee.Filter.eq("model", MODEL))
        .filter(ee.Filter.eq("scenario", "historical"))
        .select("tas")
    )

    image_count = collection.size().getInfo()

    print("Modell:", MODEL)
    print("Idoszak: 1995-2014")
    print("Napi CMIP6-kepek:", image_count)

    # 20 ev, ot szokoevvel.
    if image_count != 7305:
        raise RuntimeError(
            f"Nem teljes a CMIP6-idosor: {image_count}"
        )

    projection = (
        ee.Image(collection.first())
        .select("tas")
        .projection()
    )

    projection_data = projection.getInfo()

    if (
        projection_data["crs"] != "EPSG:4326"
        or projection_data["transform"]
        != [0.25, 0, -180, 0, -0.25, 90]
    ):
        raise RuntimeError(
            "A forrasracs vetulete megvaltozott."
        )

    annual_climatology = (
        collection.mean()
        .select("tas")
        .setDefaultProjection(projection)
    )

    features = []

    for point in points:
        grid_id = point["grid_id"]

        if grid_id not in era5:
            raise ValueError(
                f"Hianyzo ERA5-referencia: {grid_id}"
            )

        lat = float(point["latitude"])
        lon = float(point["longitude"])

        for direction, (dx, dy) in OFFSETS.items():
            features.append(
                ee.Feature(
                    ee.Geometry.Point([
                        lon + dx,
                        lat + dy,
                    ]),
                    {
                        "grid_id": grid_id,
                        "direction": direction,
                    },
                )
            )

    samples = annual_climatology.sampleRegions(
        collection=ee.FeatureCollection(features),
        properties=["grid_id", "direction"],
        projection=projection,
        geometries=False,
        tileScale=4,
    )

    result = samples.getInfo()["features"]

    if len(result) != 200:
        raise RuntimeError(
            f"200 helyett {len(result)} minta erkezett."
        )

    cmip6 = {}

    for feature in result:
        values = feature["properties"]

        grid_id = values["grid_id"]
        direction = values["direction"]

        temperature = values["tas"] - 273.15

        grid_values = cmip6.setdefault(grid_id, {})

        if direction in grid_values:
            raise ValueError(
                f"Duplikalt minta: {grid_id}, {direction}"
            )

        grid_values[direction] = temperature

    rows = []

    for point in points:
        grid_id = point["grid_id"]

        if set(cmip6[grid_id]) != set(OFFSETS):
            raise ValueError(
                f"Hianyos CMIP6-minta: {grid_id}"
            )

        values = cmip6[grid_id]

        nearest = values["SE"]
        bilinear = fmean(values.values())
        actual = era5[grid_id]

        rows.append({
            "grid_id": grid_id,
            "latitude": float(point["latitude"]),
            "longitude": float(point["longitude"]),
            "era5_mean_temp_c": actual,
            "cmip6_nearest_c": nearest,
            "cmip6_bilinear_c": bilinear,
            "nearest_error_c": nearest - actual,
            "bilinear_error_c": bilinear - actual,
        })

    rows.sort(key=lambda row: row["grid_id"])

    with OUTPUT_FILE.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(rows[0].keys()),
        )
        writer.writeheader()
        writer.writerows(rows)

    actual = [
        row["era5_mean_temp_c"] for row in rows
    ]

    nearest = [
        row["cmip6_nearest_c"] for row in rows
    ]

    bilinear = [
        row["cmip6_bilinear_c"] for row in rows
    ]

    nearest_metrics = calculate_metrics(
        actual, nearest
    )

    bilinear_metrics = calculate_metrics(
        actual, bilinear
    )

    print()
    print("ERA5 - CMIP6: 1995-2014")
    print("Racspontok:", len(rows))

    print()
    print("KOZVETLEN PIXEL:")
    print(
        f"  Bias: {nearest_metrics['bias']:.4f} C"
    )
    print(
        f"  MAE:  {nearest_metrics['mae']:.4f} C"
    )
    print(
        f"  RMSE: {nearest_metrics['rmse']:.4f} C"
    )

    print()
    print("BILINEARIS INTERPOLACIO:")
    print(
        f"  Bias: {bilinear_metrics['bias']:.4f} C"
    )
    print(
        f"  MAE:  {bilinear_metrics['mae']:.4f} C"
    )
    print(
        f"  RMSE: {bilinear_metrics['rmse']:.4f} C"
    )

    print()
    print("CSV:", OUTPUT_FILE)
    print("KLIMATOLOGIAI OSSZEHASONLITAS: PASS")


if __name__ == "__main__":
    main()
