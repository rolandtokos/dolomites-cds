# ============================================================
# DOLOMITES WEATHER
# CMIP6 historikus klimatologiai adatok exportalasa
#
# Har kulonallo idoszak:
#   1985-1994: train
#   1995-2004: validation
#   2005-2014: test
#
# Tiz CMIP6-klimamodell, 50 ERA5-racspont.
# Negy CMIP6-pixelkozeppont minden ERA5-ponthoz.
#
# Valtozok:
#   - mean_temp_c
#   - precipitation_mm
#
# Minden modellhez 600 rekord:
#   3 idoszak * 50 pont * 4 szomszedos pixel
#
# A program modellenkent egy GCS-exportot indit.
# Nem irja felul a korabbi CMIP6-projekciokat.
# ============================================================

import json
from pathlib import Path

import ee

import export_cmip6_ensemble_batch as exporter


BASE_DIR = Path(__file__).resolve().parent

MANIFEST_FILE = (
    BASE_DIR / "historical_validation_tasks.json"
)

OUTPUT_PREFIX = (
    "vertex-ai/cmip6/validation/decades_v1"
)

MODELS = (
    "ACCESS-CM2",
    "ACCESS-ESM1-5",
    "BCC-CSM2-MR",
    "CESM2",
    "CESM2-WACCM",
    "CMCC-CM2-SR5",
    "CMCC-ESM2",
    "MIROC6",
    "MPI-ESM1-2-LR",
    "MRI-ESM2-0",
)

PERIODS = (
    ("train", 1985, 1994),
    ("validation", 1995, 2004),
    ("test", 2005, 2014),
)


def load_manifest():
    """A mar regisztralt Earth Engine-feladatok betoltese."""

    if not MANIFEST_FILE.exists():
        return {}

    with MANIFEST_FILE.open(
        "r",
        encoding="utf-8",
    ) as file:
        result = json.load(file)

    if not isinstance(result, dict):
        raise ValueError(
            "A manifest fajl szerkezete hibas."
        )

    return result


def save_manifest(tasks):
    """A Task ID-k mentese minden inditas utan."""

    temporary = MANIFEST_FILE.with_suffix(".tmp")

    with temporary.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            tasks,
            file,
            indent=2,
            ensure_ascii=False,
        )

    temporary.replace(MANIFEST_FILE)


def prepare_historical_model(model, sampling_points):
    """
    Har kulonallo historikus klimatologia eloallitasa.

    Az aggregacio es a terbeli mintavetelezes
    a korabban mar ellenorzott fuggvenyekkel tortenik.
    """

    print()
    print("=" * 60)
    print("KLIMAMODELL:", model)
    print("=" * 60)

    combined = None

    for period_type, start_year, end_year in PERIODS:

        print()
        print(
            f"Idoszak: {period_type} "
            f"({start_year}-{end_year})"
        )

        collection = exporter.get_collection(
            model=model,
            scenario="historical",
            start_year=start_year,
            end_year=end_year,
        )

        image_count = exporter.validate_collection(
            collection=collection,
            model=model,
            scenario="historical",
            start_year=start_year,
            end_year=end_year,
        )

        print("Napi kepek:", image_count)

        projection = exporter.validate_projection(
            collection
        )

        # Tizeves atlaghomerseklet es
        # atlagos eves csapadekosszeg.
        climate_image = exporter.aggregate_period(
            collection=collection,
            projection=projection,
            number_of_years=10,
        )

        samples = exporter.sample_period(
            image=climate_image,
            sampling_points=sampling_points,
            projection=projection,
            model=model,
            scenario="historical",
            year=end_year,
            period_type=period_type,
        )

        if combined is None:
            combined = samples
        else:
            combined = combined.merge(samples)

    return combined


def start_export(model, collection):
    """Egy modell har historikus idoszakanak exportja."""

    slug = model.lower().replace("-", "_")

    file_prefix = (
        f"{OUTPUT_PREFIX}/"
        f"{slug}_historical_1985_2014"
    )

    task = ee.batch.Export.table.toCloudStorage(
        collection=collection,
        description=(
            f"dolomites_cmip6_hist_{slug}"
        ),
        bucket=exporter.BUCKET_NAME,
        fileNamePrefix=file_prefix,
        fileFormat="CSV",
        selectors=exporter.SELECTORS,
    )

    task.start()

    print()
    print("Export regisztralva:", model)
    print("Task ID:", task.id)
    print("Allapot:", task.status().get("state"))

    print(
        "GCS cel:",
        f"gs://{exporter.BUCKET_NAME}/"
        f"{file_prefix}.csv"
    )

    return task.id


def main():

    print("=" * 65)
    print("DOLOMITES WEATHER - CMIP6 HISTORICAL VALIDATION")
    print("=" * 65)

    ee.Initialize(
        project=exporter.PROJECT_ID
    )

    grid_points = exporter.load_grid_points()

    if len(grid_points) != 50:
        raise ValueError(
            "Nem pontosan 50 ERA5-racspont."
        )

    sampling_points = exporter.create_sampling_points(
        grid_points
    )

    tasks = load_manifest()

    print("Klimamodellek:", len(MODELS))
    print("ERA5-racspontok:", len(grid_points))
    print("Historikus idoszakok:", len(PERIODS))
    print("Elvart rekord / modell:", 600)

    for model in MODELS:

        if model in tasks:

            task_id = tasks[model]

            status = ee.data.getTaskStatus(
                task_id
            )[0]

            print()
            print(
                f"{model}: mar regisztralva"
            )
            print("Task ID:", task_id)
            print(
                "Allapot:",
                status.get("state", "UNKNOWN")
            )

            if status.get("error_message"):
                print(
                    "Hiba:",
                    status["error_message"]
                )

            continue

        collection = prepare_historical_model(
            model,
            sampling_points,
        )

        task_id = start_export(
            model,
            collection,
        )

        tasks[model] = task_id

        save_manifest(tasks)

    print()
    print("=" * 65)
    print("HISTORIKUS EXPORTOK OSSZESITESE")
    print("=" * 65)

    for model in MODELS:

        task_id = tasks.get(model)

        if task_id:
            print(f"{model}: {task_id}")

    print()
    print("Regisztralt feladatok:", len(tasks))
    print("Elvart teljes rekordszam:", 6000)
    print("Task ID fajl:", MANIFEST_FILE)

    print()
    print("HISTORICAL VALIDATION SUBMISSION: PASS")
    print(
        "Az exportok befejezeset kesobb "
        "kulon ellenorizni kell."
    )


if __name__ == "__main__":
    main()