
# ============================================================
# DOLOMITES WEATHER
# CMIP6 batch 02 - exportfeladatok ellenorzese es letoltese
#
# A program:
#   1. Beolvassa a korabbi Earth Engine Task ID-ket
#   2. Ellenorzi az exportok allapotat
#   3. Letolti a COMPLETED allomanyokat a GCS-bol
#   4. Ellenorzi a CSV-k alapveto epseget es lefedettseget
#
# Nem indit uj Earth Engine-exportot.
# ============================================================

import csv
import json
import subprocess
from collections import Counter
from pathlib import Path

import ee


PROJECT_ID = "dolomites-weather-thesis-2026"
BUCKET = "dolomites-weather-thesis-2026-data"

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "ensemble_raw"
MANIFEST = BASE_DIR / "cmip6_batch_02_tasks.json"

GCS_PREFIX = "vertex-ai/cmip6/ensemble/full_v1"

MODELS = {
    "ACCESS-ESM1-5": "access_esm1_5",
    "BCC-CSM2-MR": "bcc_csm2_mr",
    "CESM2": "cesm2",
    "CESM2-WACCM": "cesm2_waccm",
    "CMCC-CM2-SR5": "cmcc_cm2_sr5",
    "CMCC-ESM2": "cmcc_esm2",
}

REQUIRED_COLUMNS = {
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
}

DIRECTIONS = {"NW", "NE", "SW", "SE"}


def validate_csv(path, model):
    """Egy exportalt CMIP6 CSV ellenorzese."""

    with path.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as file:

        reader = csv.DictReader(file)

        if not REQUIRED_COLUMNS.issubset(
            reader.fieldnames or []
        ):
            raise ValueError(
                f"{model}: hianyzo CSV-oszlopok."
            )

        rows = list(reader)

    if len(rows) != 2200:
        raise ValueError(
            f"{model}: 2200 helyett {len(rows)} rekord."
        )

    if {row["model"] for row in rows} != {model}:
        raise ValueError(
            f"{model}: hibas modellazonosito."
        )

    groups = Counter()
    unique_samples = set()
    grid_ids = set()

    for row in rows:

        if any(
            not row.get(column)
            for column in REQUIRED_COLUMNS
        ):
            raise ValueError(
                f"{model}: hianyzo adat."
            )

        year_value = float(row["year"])

        if not year_value.is_integer():
            raise ValueError(
                f"{model}: ervenytelen ev."
            )

        year = int(year_value)

        direction = row["direction"]
        grid_id = row["grid_id"]

        if direction not in DIRECTIONS:
            raise ValueError(
                f"{model}: ervenytelen irany."
            )

        if row["scenario"] == "historical":
            if (
                year != 0
                or row["period_type"]
                != "reference_1995_2014"
            ):
                raise ValueError(
                    f"{model}: hibas historikus rekord."
                )
        elif row["scenario"] in {"ssp245", "ssp585"}:
            if (
                year not in range(2027, 2032)
                or row["period_type"] != "projection"
            ):
                raise ValueError(
                    f"{model}: hibas jovobeli rekord."
                )
        else:
            raise ValueError(
                f"{model}: ismeretlen forgatokonyv."
            )

        key = (row["scenario"], year, grid_id)

        sample_key = (*key, direction)

        if sample_key in unique_samples:
            raise ValueError(
                f"{model}: duplikalt minta: {sample_key}"
            )

        unique_samples.add(sample_key)
        grid_ids.add(grid_id)
        groups[key] += 1

    if len(grid_ids) != 50:
        raise ValueError(
            f"{model}: nem 50 kulonbozo racspont."
        )

    if len(groups) != 550:
        raise ValueError(
            f"{model}: nem 550 racsponti csoport."
        )

    if any(count != 4 for count in groups.values()):
        raise ValueError(
            f"{model}: hianyos negycellas csoport."
        )

    return len(rows)


def download_model(model, slug):
    """Egy befejezett export biztonsagos letoltese."""

    target = RAW_DIR / f"{slug}.csv"
    temporary = RAW_DIR / f"{slug}.download"

    if target.exists():
        try:
            count = validate_csv(target, model)
            print(
                f"  Helyi CSV mar ervenyes: {count} rekord"
            )
            return True

        except (ValueError, OSError) as error:
            print("  Helyi fajl nem ervenyes:", error)

    source = (
        f"gs://{BUCKET}/{GCS_PREFIX}/"
        f"{slug}_1995_2014_2027_2031.csv"
    )

    print("  Letoltes:", source)

    try:
        subprocess.run(
            [
                "gcloud",
                "storage",
                "cp",
                source,
                str(temporary),
            ],
            check=True,
        )

        count = validate_csv(temporary, model)

        # Csak ervenyes fajllal csereljuk le a celallomanyt.
        temporary.replace(target)

        print(
            f"  CSV VALIDATION: PASS ({count} rekord)"
        )

        return True

    finally:
        if temporary.exists():
            temporary.unlink()


def main():
    print("=" * 65)
    print("DOLOMITES WEATHER - CMIP6 BATCH 02 SYNC")
    print("=" * 65)

    if not MANIFEST.exists():
        raise FileNotFoundError(
            f"Nem talalhato a Task ID fajl: {MANIFEST}"
        )

    with MANIFEST.open(
        "r",
        encoding="utf-8",
    ) as file:
        task_ids = json.load(file)

    ee.Initialize(project=PROJECT_ID)

    RAW_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    completed = 0
    downloaded = 0
    failed = 0

    for model, slug in MODELS.items():

        print()
        print("Modell:", model)

        task_id = task_ids.get(model)

        if not task_id:
            print("  Hianyzo Task ID!")
            failed += 1
            continue

        status = ee.data.getTaskStatus(task_id)[0]
        state = status.get("state", "UNKNOWN")

        print("  Task:", task_id)
        print("  Allapot:", state)

        if state == "COMPLETED":
            completed += 1

            try:
                if download_model(model, slug):
                    downloaded += 1

            except Exception as error:
                print("  Feldolgozasi hiba:", error)
                failed += 1

        elif state in {"FAILED", "CANCELLED"}:
            print(
                "  Earth Engine hiba:",
                status.get("error_message", "Ismeretlen"),
            )
            failed += 1

        else:
            print("  Export meg folyamatban.")

    print()
    print("=" * 65)
    print("BATCH 02 OSSZESITES")
    print("=" * 65)

    print(f"Earth Engine COMPLETED: {completed}/6")
    print(f"Helyben validalt CSV: {downloaded}/6")
    print(f"Hibas feladat vagy fajl: {failed}")

    if downloaded == 6 and failed == 0:
        print("CMIP6 BATCH 02: PASS")
    elif failed == 0:
        print("CMIP6 BATCH 02: IN PROGRESS")
    else:
        print("CMIP6 BATCH 02: ATTENTION REQUIRED")


if __name__ == "__main__":
    main()
