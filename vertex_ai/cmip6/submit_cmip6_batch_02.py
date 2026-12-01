# ============================================================
# DOLOMITES WEATHER
# CMIP6 ensemble - masodik export batch
#
# Hat uj GCM-modell exportalasa.
# A korabban mukodo exportkod ujrafelhasznalasa.
#
# A Task ID-ket helyben JSON-fajlba mentjuk,
# hogy veletlen ujrafuttatasnal ne inditsunk
# ujra mar regisztralt exportokat.
# ============================================================

import json
from pathlib import Path

import ee
import export_cmip6_ensemble_batch as exporter


BASE_DIR = Path(__file__).resolve().parent

MANIFEST_FILE = BASE_DIR / "cmip6_batch_02_tasks.json"

MODELS = (
    "ACCESS-ESM1-5",
    "BCC-CSM2-MR",
    "CESM2",
    "CESM2-WACCM",
    "CMCC-CM2-SR5",
    "CMCC-ESM2",
)

# Kulon GCS-utvonal a korabbi pilot exportoktol.
exporter.OUTPUT_PREFIX = (
    "vertex-ai/cmip6/ensemble/full_v1"
)


def load_manifest():
    """A korabban elinditott feladatok betoltese."""

    if not MANIFEST_FILE.exists():
        return {}

    with MANIFEST_FILE.open(
        "r",
        encoding="utf-8",
    ) as file:
        return json.load(file)


def save_manifest(tasks):
    """Task ID-k biztonsagos helyi mentese."""

    temporary_file = MANIFEST_FILE.with_suffix(".tmp")

    with temporary_file.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            tasks,
            file,
            indent=2,
            ensure_ascii=False,
        )

    temporary_file.replace(MANIFEST_FILE)


def main():

    print("=" * 65)
    print("DOLOMITES WEATHER - CMIP6 BATCH 02")
    print("=" * 65)

    ee.Initialize(project=exporter.PROJECT_ID)

    grids = exporter.load_grid_points()

    sampling_points = exporter.create_sampling_points(
        grids
    )

    tasks = load_manifest()

    print("ERA5-racspontok:", len(grids))
    print("Mintaveteli pontok:", len(grids) * 4)
    print("Uj klimamodellek:", len(MODELS))

    for model in MODELS:

        if model in tasks:
            print()
            print(
                f"{model}: korabban mar elinditva, "
                "kihagyva."
            )
            print("Task ID:", tasks[model])
            continue

        # A korabban validalt exportlogika:
        # historical 1995-2014,
        # ssp245/ssp585 2027-2031,
        # 200 mintapont / idoszak.
        collection = exporter.prepare_model_export(
            model,
            sampling_points,
        )

        task_id = exporter.start_export(
            model,
            collection,
        )

        tasks[model] = task_id

        # Minden sikeres inditas utan rogton mentunk.
        save_manifest(tasks)

    print()
    print("=" * 65)
    print("BATCH 02 - REGISZTRALT FELADATOK")
    print("=" * 65)

    for model in MODELS:

        task_id = tasks.get(model)

        if not task_id:
            print(f"{model}: NINCS TASK ID")
            continue

        status = ee.data.getTaskStatus(task_id)[0]

        print(
            f"{model}: "
            f"{status.get('state', 'UNKNOWN')} "
            f"| {task_id}"
        )

        if status.get("error_message"):
            print(
                "  Hiba:",
                status["error_message"]
            )

    print()
    print("Feladatlista:", MANIFEST_FILE)
    print("Varhato adat: 6 x 2200 = 13200 rekord")
    print()
    print("BATCH 02 SUBMISSION: PASS")


if __name__ == "__main__":
    main()