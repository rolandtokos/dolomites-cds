# ============================================================
# DOLOMITES WEATHER
# CMIP6 - tobbmodell-es ensemble export, elso batch
#
# Forras: NASA/GDDP-CMIP6 (Google Earth Engine)
#
# Modellek:
#   MIROC6
#   MPI-ESM1-2-LR
#   MRI-ESM2-0
#
# Historikus referencia: 1995-2014
# Jovobeli idoszak: 2027-2031
# Forgatokonyvek: SSP2-4.5, SSP5-8.5
#
# Valtozok:
#   tas -> Celsius-fok
#   pr  -> eves csapadekosszeg (mm)
#
# Terbeli mintavetelezes:
#   50 ERA5-racspont
#   4 CMIP6-cellakozeppont / racspont
#
# A program modellenkent kulon GCS-exportot indit.
# A sikeres task.start() meg nem jelent kesz exportot.
# ============================================================

import csv
from datetime import date
from pathlib import Path

import ee


PROJECT_ID = "dolomites-weather-thesis-2026"
BUCKET_NAME = "dolomites-weather-thesis-2026-data"

DATASET_ID = "NASA/GDDP-CMIP6"

MODELS = (
    "MIROC6",
    "MPI-ESM1-2-LR",
    "MRI-ESM2-0",
)

SCENARIOS = ("ssp245", "ssp585")

HISTORICAL_START = 1995
HISTORICAL_END = 2014

FUTURE_START = 2027
FUTURE_END = 2031

BASE_DIR = Path(__file__).resolve().parent
GRID_FILE = BASE_DIR / "grid_points.csv"

OUTPUT_PREFIX = (
    "vertex-ai/cmip6/ensemble/pilot_v1"
)

HALF_GRID_STEP = 0.125

OFFSETS = {
    "NW": (-HALF_GRID_STEP, HALF_GRID_STEP),
    "NE": (HALF_GRID_STEP, HALF_GRID_STEP),
    "SW": (-HALF_GRID_STEP, -HALF_GRID_STEP),
    "SE": (HALF_GRID_STEP, -HALF_GRID_STEP),
}

EXPECTED_PROJECTION = [
    0.25, 0, -180,
    0, -0.25, 90,
]

SELECTORS = [
    "model",
    "scenario",
    "period_type",
    "year",
    "grid_id",
    "latitude",
    "longitude",
    "direction",
    "mean_temp_c",
    "precipitation_mm",
]


def load_grid_points():
    """Az 50 eredeti ERA5-racspont betoltese."""

    with GRID_FILE.open(
        "r",
        encoding="utf-8",
        newline="",
    ) as file:
        rows = list(csv.DictReader(file))

    if len(rows) != 50:
        raise ValueError(
            f"Hibas racspontszam: {len(rows)}"
        )

    if len({row["grid_id"] for row in rows}) != 50:
        raise ValueError(
            "Duplikalt racspontazonosito."
        )

    return rows


def create_sampling_points(rows):
    """
    A negy szomszedos CMIP6-cellakozeppont
    letrehozasa minden ERA5-racsponthoz.
    """

    features = []

    for row in rows:

        latitude = float(row["latitude"])
        longitude = float(row["longitude"])

        for direction, (dx, dy) in OFFSETS.items():

            feature = ee.Feature(
                ee.Geometry.Point([
                    longitude + dx,
                    latitude + dy,
                ]),
                {
                    "grid_id": row["grid_id"],
                    "latitude": latitude,
                    "longitude": longitude,
                    "direction": direction,
                },
            )

            features.append(feature)

    return ee.FeatureCollection(features)


def expected_days(start_year, end_year):
    """Az intervallum teljes naptari napjainak szama."""

    return (
        date(end_year + 1, 1, 1)
        - date(start_year, 1, 1)
    ).days


def get_collection(
    model,
    scenario,
    start_year,
    end_year,
):
    """Adott modell, forgatokonyv es idoszak szurese."""

    return (
        ee.ImageCollection(DATASET_ID)
        .filter(
            ee.Filter.eq("model", model)
        )
        .filter(
            ee.Filter.eq("scenario", scenario)
        )
        .filterDate(
            f"{start_year}-01-01",
            f"{end_year + 1}-01-01",
        )
        .select(["tas", "pr"])
    )


def validate_collection(
    collection,
    model,
    scenario,
    start_year,
    end_year,
):
    """Az elvart napi kepdarabszam ellenorzese."""

    actual = collection.size().getInfo()

    expected = expected_days(
        start_year,
        end_year,
    )

    if actual != expected:
        raise RuntimeError(
            f"Hianyos vagy tobbszorozott adatsor: "
            f"{model}, {scenario}, "
            f"{start_year}-{end_year}: "
            f"{actual} / {expected}"
        )

    return actual


def validate_projection(collection):
    """A forrasraszter terbeni felbontasanak ellenorzese."""

    projection = (
        ee.Image(collection.first())
        .select("tas")
        .projection()
    )

    info = projection.getInfo()

    if (
        info["crs"] != "EPSG:4326"
        or info["transform"] != EXPECTED_PROJECTION
    ):
        raise RuntimeError(
            "Nem a vart 0,25 fokos CMIP6-racs."
        )

    return projection


def aggregate_period(
    collection,
    projection,
    number_of_years,
):
    """
    Atlaghomerseklet es atlagos eves csapadek.

    tas: K -> Celsius-fok
    pr: kg/m2/s -> mm

    Historikus referencia:
      20 ev osszes csapadeka / 20

    Jovobeli evek:
      1 ev osszes csapadeka
    """

    temperature = (
        collection
        .select("tas")
        .mean()
        .subtract(273.15)
        .rename("mean_temp_c")
    )

    precipitation = (
        collection
        .select("pr")
        .sum()
        .multiply(
            86400.0 / number_of_years
        )
        .rename("precipitation_mm")
    )

    return (
        ee.Image.cat([
            temperature,
            precipitation,
        ])
        .setDefaultProjection(projection)
    )


def sample_period(
    image,
    sampling_points,
    projection,
    model,
    scenario,
    year,
    period_type,
):
    """A 200 mintapont lekepzese es metaadatok hozzarendelese."""

    samples = image.sampleRegions(
        collection=sampling_points,
        properties=[
            "grid_id",
            "latitude",
            "longitude",
            "direction",
        ],
        projection=projection,
        tileScale=4,
        geometries=False,
    )

    def add_metadata(feature):
        return feature.set({
            "model": model,
            "scenario": scenario,
            "year": year,
            "period_type": period_type,
        })

    return samples.map(add_metadata)


def prepare_model_export(
    model,
    sampling_points,
):
    """
    Egy klímamodell teljes, 11 idoszakos
    exportjanak elokeszitese.
    """

    print()
    print("=" * 60)
    print("MODELL:", model)
    print("=" * 60)

    historical = get_collection(
        model=model,
        scenario="historical",
        start_year=HISTORICAL_START,
        end_year=HISTORICAL_END,
    )

    historical_count = validate_collection(
        historical,
        model,
        "historical",
        HISTORICAL_START,
        HISTORICAL_END,
    )

    print(
        "Historikus napi kepek:",
        historical_count,
    )

    projection = validate_projection(
        historical
    )

    historical_image = aggregate_period(
        historical,
        projection,
        number_of_years=20,
    )

    results = sample_period(
        historical_image,
        sampling_points,
        projection,
        model=model,
        scenario="historical",
        year=0,
        period_type="reference_1995_2014",
    )

    for scenario in SCENARIOS:

        print("Forgatokonyv:", scenario)

        for year in range(
            FUTURE_START,
            FUTURE_END + 1,
        ):

            collection = get_collection(
                model=model,
                scenario=scenario,
                start_year=year,
                end_year=year,
            )

            count = validate_collection(
                collection,
                model,
                scenario,
                year,
                year,
            )

            print(
                f"  {year}: {count} napi kep"
            )

            annual_image = aggregate_period(
                collection,
                projection,
                number_of_years=1,
            )

            annual_samples = sample_period(
                annual_image,
                sampling_points,
                projection,
                model=model,
                scenario=scenario,
                year=year,
                period_type="projection",
            )

            results = results.merge(
                annual_samples
            )

    return results


def start_export(model, collection):
    """GCS-export inditasa egyetlen klímamodellhez."""

    model_slug = (
        model.lower()
        .replace("-", "_")
    )

    filename = (
        f"{model_slug}_"
        "1995_2014_2027_2031"
    )

    file_prefix = (
        f"{OUTPUT_PREFIX}/{filename}"
    )

    task = ee.batch.Export.table.toCloudStorage(
        collection=collection,
        description=(
            f"dolomites_cmip6_{model_slug}"
        ),
        bucket=BUCKET_NAME,
        fileNamePrefix=file_prefix,
        fileFormat="CSV",
        selectors=SELECTORS,
    )

    task.start()

    print()
    print("Export elinditva:", model)
    print("Task ID:", task.id)
    print("Allapot:", task.status().get("state"))

    print(
        "GCS cel:",
        f"gs://{BUCKET_NAME}/{file_prefix}.csv",
    )

    return task.id


def main():

    print("=" * 60)
    print("DOLOMITES WEATHER - CMIP6 ENSEMBLE BATCH")
    print("=" * 60)

    ee.Initialize(project=PROJECT_ID)

    grid_points = load_grid_points()

    sampling_points = create_sampling_points(
        grid_points
    )

    print("ERA5-racspontok:", len(grid_points))
    print("CMIP6-mintapontok:", len(grid_points) * 4)
    print("Exportalando modellek:", len(MODELS))

    task_ids = {}

    for model in MODELS:

        collection = prepare_model_export(
            model,
            sampling_points,
        )

        task_id = start_export(
            model,
            collection,
        )

        task_ids[model] = task_id

    print()
    print("=" * 60)
    print("ELINDITOTT CMIP6 EXPORTOK")
    print("=" * 60)

    for model, task_id in task_ids.items():
        print(f"{model}: {task_id}")

    print()
    print("Elvart exportadatok modellenkent: 2200")
    print("Elvart exportadatok osszesen: 6600")
    print()
    print(
        "A feladatok sikeres befejezeset "
        "kulon ellenorizni kell."
    )


if __name__ == "__main__":
    main()