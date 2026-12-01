# ============================================================
# DOLOMITES WEATHER
# CMIP6 - bilinearis terbeli mintavetelezes ellenorzese
#
# Modell: ACCESS-CM2
# Idoszak: 2010 (historical)
# Valtozo: tas - napi atlaghomerseklet (Kelvin)
#
# Az ERA5-racspont a negy szomszedos CMIP6-pixel
# kozos sarkan helyezkedik el.
# Emiatt a bilinearis interpolacio a negy
# pixelkozeppont ertekenek szamtani atlaga.
#
# A program nem indit exportot vagy Vertex AI-tanitast.
# ============================================================

import csv
from pathlib import Path
from statistics import mean

import ee


PROJECT_ID = "dolomites-weather-thesis-2026"
DATASET_ID = "NASA/GDDP-CMIP6"

MODEL = "ACCESS-CM2"
SCENARIO = "historical"
YEAR = 2010

GRID_STEP = 0.25
HALF_STEP = GRID_STEP / 2.0

BASE_DIR = Path("vertex_ai/cmip6")
INPUT_FILE = BASE_DIR / "grid_points.csv"
OUTPUT_FILE = BASE_DIR / "bilinear_check_2010.csv"

# A negy szomszedos cellakozeppont eltolasa.
OFFSETS = {
    "NW": (-HALF_STEP, HALF_STEP),
    "NE": (HALF_STEP, HALF_STEP),
    "SW": (-HALF_STEP, -HALF_STEP),
    "SE": (HALF_STEP, -HALF_STEP),
}


def load_grid_points():
    """Az eredeti 50 ERA5-racspont beolvasasa."""

    with INPUT_FILE.open(
        "r",
        encoding="utf-8",
        newline="",
    ) as file:
        rows = list(csv.DictReader(file))

    if len(rows) != 50:
        raise ValueError(
            f"50 racspont helyett {len(rows)} van."
        )

    if len({row["grid_id"] for row in rows}) != 50:
        raise ValueError("Duplikalt grid_id.")

    return rows


def create_sample_points(rows):
    """Negy CMIP6-pixelkozeppont minden ERA5-ponthoz."""

    features = []

    for row in rows:
        lon = float(row["longitude"])
        lat = float(row["latitude"])

        for direction, (dx, dy) in OFFSETS.items():
            feature = ee.Feature(
                ee.Geometry.Point([lon + dx, lat + dy]),
                {
                    "grid_id": row["grid_id"],
                    "direction": direction,
                },
            )

            features.append(feature)

    return ee.FeatureCollection(features)


def load_annual_cmip6():
    """A 2010-es napi CMIP6-kepek eves atlaga."""

    collection = (
        ee.ImageCollection(DATASET_ID)
        .filterDate("2010-01-01", "2011-01-01")
        .filter(ee.Filter.eq("model", MODEL))
        .filter(ee.Filter.eq("scenario", SCENARIO))
        .select("tas")
    )

    image_count = collection.size().getInfo()

    print("CMIP6-modell:", MODEL)
    print("Forgatokonyv:", SCENARIO)
    print("Ev:", YEAR)
    print("Napi kepek:", image_count)

    if image_count != 365:
        raise RuntimeError(
            "A 2010-es adatsor nem tartalmaz "
            "pontosan 365 napi kepet."
        )

    native_projection = (
        ee.Image(collection.first())
        .select("tas")
        .projection()
    )

    projection_info = native_projection.getInfo()
    transform = projection_info["transform"]

    print("Forrasvetulet:", projection_info)

    # A negy szomszedos pixelkozeppont logikaja
    # csak a korabban ellenorzott 0,25 fokos
    # forrasracson alkalmazhato.
    if (
        projection_info["crs"] != "EPSG:4326"
        or abs(transform[0] - GRID_STEP) > 1e-9
        or abs(transform[4] + GRID_STEP) > 1e-9
        or abs(transform[1]) > 1e-9
        or abs(transform[3]) > 1e-9
    ):
        raise RuntimeError(
            "A CMIP6-forras vetulete elter az elvart "
            "0,25 fokos EPSG:4326 racstol."
        )

    annual_mean = (
        collection.mean()
        .select("tas")
        .setDefaultProjection(native_projection)
    )

    return annual_mean, native_projection


def main():
    print("=" * 60)
    print("DOLOMITES WEATHER - BILINEAR SAMPLING")
    print("=" * 60)

    ee.Initialize(project=PROJECT_ID)

    grid_points = load_grid_points()
    sample_points = create_sample_points(grid_points)

    annual_image, projection = load_annual_cmip6()

    samples = annual_image.sampleRegions(
        collection=sample_points,
        properties=["grid_id", "direction"],
        projection=projection,
        geometries=False,
        tileScale=2,
    )

    result = samples.getInfo()

    if len(result["features"]) != 200:
        raise RuntimeError(
            "Nem sikerult mind a 200 pixelkozeppont "
            "mintavetelezese."
        )

    grouped = {}

    for feature in result["features"]:
        props = feature["properties"]

        grid_id = props["grid_id"]
        direction = props["direction"]

        temperature_k = props["tas"]

        if temperature_k is None:
            raise ValueError(
                f"Hianyzo homerseklet: {grid_id}"
            )

        values = grouped.setdefault(grid_id, {})

        if direction in values:
            raise ValueError(
                f"Duplikalt irany: {grid_id} {direction}"
            )

        values[direction] = float(temperature_k) - 273.15

    records = []

    for point in grid_points:
        grid_id = point["grid_id"]
        values = grouped[grid_id]

        if set(values) != set(OFFSETS):
            raise ValueError(
                f"Nem teljes a negy cella: {grid_id}"
            )

        # A korabbi kozvetlen mintavetelezesnek
        # megfelelo delkeleti pixel.
        nearest_c = values["SE"]

        # A racspont a negy pixelkozepponttol
        # racskoordinatak szerint egyenlo tavolsagra van.
        bilinear_c = mean(values.values())

        records.append({
            "grid_id": grid_id,
            "latitude": float(point["latitude"]),
            "longitude": float(point["longitude"]),
            "nw_temp_c": values["NW"],
            "ne_temp_c": values["NE"],
            "sw_temp_c": values["SW"],
            "se_temp_c": values["SE"],
            "nearest_se_temp_c": nearest_c,
            "bilinear_temp_c": bilinear_c,
            "difference_c": bilinear_c - nearest_c,
        })

    records.sort(key=lambda row: row["grid_id"])

    with OUTPUT_FILE.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(records[0].keys()),
        )
        writer.writeheader()
        writer.writerows(records)

    differences = [
        abs(row["difference_c"])
        for row in records
    ]

    print()
    print("ERA5-racspontok:", len(records))
    print("CMIP6 mintazott cellakozeppontok:", 200)

    print(
        "Atlagos abszolut interpolacios elteres:",
        f"{mean(differences):.4f} C",
    )

    print(
        "Legnagyobb abszolut interpolacios elteres:",
        f"{max(differences):.4f} C",
    )

    print()
    print("Elso ot osszehasonlitas:")

    for row in records[:5]:
        print(
            row["grid_id"],
            "| SE:",
            f'{row["nearest_se_temp_c"]:.3f} C',
            "| bilinearis:",
            f'{row["bilinear_temp_c"]:.3f} C',
        )

    print()
    print("CSV:", OUTPUT_FILE)
    print("BILINEAR SAMPLING CHECK: PASS")


if __name__ == "__main__":
    main()