# ============================================================
# DOLOMITES WEATHER
# CMIP6 historikus referencia es 2027-2031 projekciok
#
# Adatforras: NASA/GDDP-CMIP6
# Modell: ACCESS-CM2
# Forgatokonyvek: historical, ssp245, ssp585
#
# Terbeli mintavetelezes:
#   50 ERA5-racspont
#   4 szomszedos CMIP6-cellakozeppont / racspont
#
# A negy sarokpont bilinearis atlagolasa a kovetkezo
# feldolgozasi lepesben tortenik.
#
# Kimenet: Google Cloud Storage CSV-export
# ============================================================

import csv
from pathlib import Path

import ee


PROJECT_ID = "dolomites-weather-thesis-2026"
BUCKET_NAME = "dolomites-weather-thesis-2026-data"

DATASET_ID = "NASA/GDDP-CMIP6"
MODEL = "ACCESS-CM2"

HISTORICAL_START = 1995
HISTORICAL_END = 2014

FUTURE_START = 2027
FUTURE_END = 2031

SCENARIOS = ("ssp245", "ssp585")

INPUT_FILE = Path("vertex_ai/cmip6/grid_points.csv")

OUTPUT_PREFIX = (
    "vertex-ai/cmip6/pilot/"
    "access_cm2_1995_2014_2027_2031"
)

# A korabban ellenorzott, 0,25 fokos raszter.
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


def load_grid_points():
    """A sajat 50 ERA5-racspont beolvasasa."""

    with INPUT_FILE.open(
        "r",
        encoding="utf-8",
        newline="",
    ) as file:
        rows = list(csv.DictReader(file))

    if len(rows) != 50:
        raise ValueError(
            f"50 helyett {len(rows)} racspont talalhato."
        )

    grid_ids = [row["grid_id"] for row in rows]

    if len(set(grid_ids)) != 50:
        raise ValueError("Duplikalt racspontazonosito.")

    return rows


def create_sampling_points(rows):
    """
    Minden ERA5-ponthoz negy CMIP6-cellakozeppont.

    Az eredmeny 200 Earth Engine Feature.
    """

    features = []

    for row in rows:
        latitude = float(row["latitude"])
        longitude = float(row["longitude"])

        for direction, (dx, dy) in OFFSETS.items():

            geometry = ee.Geometry.Point([
                longitude + dx,
                latitude + dy,
            ])

            feature = ee.Feature(
                geometry,
                {
                    "grid_id": row["grid_id"],
                    "latitude": latitude,
                    "longitude": longitude,
                    "direction": direction,
                },
            )

            features.append(feature)

    return ee.FeatureCollection(features)


def filter_cmip6(start_year, end_year, scenario):
    """CMIP6-idointervallum kivalasztasa."""

    start_date = f"{start_year}-01-01"
    end_date = f"{end_year + 1}-01-01"

    return (
        ee.ImageCollection(DATASET_ID)
        .filterDate(start_date, end_date)
        .filter(ee.Filter.eq("model", MODEL))
        .filter(ee.Filter.eq("scenario", scenario))
        .select(["tas", "pr"])
    )


def expected_days(start_year, end_year):
    """Napok szama az intervallumban."""

    from datetime import date

    return (
        date(end_year + 1, 1, 1)
        - date(start_year, 1, 1)
    ).days


def aggregate_period(
    collection,
    projection,
    number_of_years,
):
    """
    Eves atlaghomerseklet es atlagos eves
    csapadekosszeg szamitasa.

    tas: Kelvin -> Celsius
    pr: kg/m2/s -> mm/nap

    A historikus 20 eves csapadekosszegbol
    eves atlagot kepzunk.
    """

    temperature_c = (
        collection
        .select("tas")
        .mean()
        .subtract(273.15)
        .rename("mean_temp_c")
    )

    annual_precipitation_mm = (
        collection
        .select("pr")
        .sum()
        .multiply(86400.0 / number_of_years)
        .rename("precipitation_mm")
    )

    return (
        ee.Image.cat([
            temperature_c,
            annual_precipitation_mm,
        ])
        .setDefaultProjection(projection)
    )


def sample_period(
    image,
    points,
    projection,
    scenario,
    year,
    period_type,
):
    """
    A CMIP6-keprol a 200 mintapont lekepzese.

    A bilinearis interpolaciohoz szukseges
    negy erteket megorizzuk.
    """

    samples = image.sampleRegions(
        collection=points,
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
            "model": MODEL,
            "scenario": scenario,
            "year": year,
            "period_type": period_type,
        })

    return samples.map(add_metadata)


def main():

    print("=" * 60)
    print("DOLOMITES WEATHER - CMIP6 PILOT EXPORT")
    print("=" * 60)

    ee.Initialize(project=PROJECT_ID)

    rows = load_grid_points()

    points = create_sampling_points(rows)

    print("ERA5-racspontok:", len(rows))
    print("CMIP6-mintapontok:", len(rows) * 4)
    print("Modell:", MODEL)

    # --------------------------------------------------------
    # Eredeti rasztervetulet ellenorzese
    # --------------------------------------------------------

    reference_collection = filter_cmip6(
        HISTORICAL_START,
        HISTORICAL_END,
        "historical",
    )

    reference_image = ee.Image(
        reference_collection.first()
    )

    projection = (
        reference_image
        .select("tas")
        .projection()
    )

    projection_info = projection.getInfo()

    if (
        projection_info["crs"] != "EPSG:4326"
        or projection_info["transform"]
        != EXPECTED_PROJECTION
    ):
        raise RuntimeError(
            "A CMIP6 vetulete elter az elvarttol."
        )

    print("CMIP6 vetulet: PASS")

    # --------------------------------------------------------
    # Historikus referencia: 1995-2014
    # --------------------------------------------------------

    historical_count = (
        reference_collection.size().getInfo()
    )

    expected_historical = expected_days(
        HISTORICAL_START,
        HISTORICAL_END,
    )

    print()
    print("Historikus referencia: 1995-2014")
    print("Napi kepek:", historical_count)

    if historical_count != expected_historical:
        raise RuntimeError(
            "Nem teljes a historikus CMIP6-idosor."
        )

    historical_image = aggregate_period(
        reference_collection,
        projection,
        number_of_years=20,
    )

    historical_samples = sample_period(
        historical_image,
        points,
        projection,
        scenario="historical",
        year=0,
        period_type="reference_1995_2014",
    )

    results = historical_samples

    # --------------------------------------------------------
    # Jovobeli SSP-forgatokonyvek
    # --------------------------------------------------------

    for scenario in SCENARIOS:

        print()
        print("Forgatokonyv:", scenario)

        for year in range(
            FUTURE_START,
            FUTURE_END + 1,
        ):

            yearly_collection = filter_cmip6(
                year,
                year,
                scenario,
            )

            image_count = (
                yearly_collection.size().getInfo()
            )

            expected_count = expected_days(
                year,
                year,
            )

            print(
                f"  {year}: {image_count} napi kep"
            )

            if image_count != expected_count:
                raise RuntimeError(
                    f"Hianyos CMIP6-adatsor: "
                    f"{scenario}, {year}"
                )

            annual_image = aggregate_period(
                yearly_collection,
                projection,
                number_of_years=1,
            )

            annual_samples = sample_period(
                annual_image,
                points,
                projection,
                scenario=scenario,
                year=year,
                period_type="projection",
            )

            results = results.merge(
                annual_samples
            )

    # --------------------------------------------------------
    # Export a Cloud Storage-ba
    # --------------------------------------------------------

    selectors = [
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

    task = ee.batch.Export.table.toCloudStorage(
        collection=results,
        description="dolomites_cmip6_access_cm2_pilot",
        bucket=BUCKET_NAME,
        fileNamePrefix=OUTPUT_PREFIX,
        fileFormat="CSV",
        selectors=selectors,
    )

    task.start()

    print()
    print("=" * 60)
    print("CMIP6 EXPORT FELADAT ELINDITVA")
    print("=" * 60)

    print("Task ID:", task.id)

    print(
        "Cel:",
        f"gs://{BUCKET_NAME}/{OUTPUT_PREFIX}.csv"
    )

    print("Elvart rekordok:", 2200)
    print(
        "  200 historikus referencia + "
        "2000 jovobeli minta"
    )

    print("Aktualis feladatallapot:")
    print(task.status())

    print()
    print(
        "Fontos: a feladat elinditasa nem jelenti "
        "az export sikeres befejezeset."
    )


if __name__ == "__main__":
    main()