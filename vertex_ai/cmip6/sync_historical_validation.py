
# ============================================================
# DOLOMITES WEATHER
# CMIP6 historikus exportok ellenorzese es letoltese
#
# 10 klimamodell, modellenkent 3 idoszak:
#   train:      1985-1994
#   validation: 1995-2004
#   test:       2005-2014
#
# Minden modell: 3 * 50 * 4 = 600 nyers rekord
# Teljes adatmennyiseg: 6000 nyers rekord
#
# A program:
#   - ellenorzi az Earth Engine-feladatok allapotat
#   - letolti a COMPLETED exportokat
#   - ellenorzi az adatokat es a lefedettseget
#   - nem indit uj exportfeladatot
# ============================================================

import csv
import json
import math
import subprocess
from collections import defaultdict
from pathlib import Path

import ee


PROJECT_ID = "dolomites-weather-thesis-2026"
BUCKET = "dolomites-weather-thesis-2026-data"

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "historical_raw"

MANIFEST = BASE_DIR / "historical_validation_tasks.json"
GRID_FILE = BASE_DIR / "grid_points.csv"

GCS_PREFIX = "vertex-ai/cmip6/validation/decades_v1"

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

PERIODS = {
    "train": 1994,
    "validation": 2004,
    "test": 2014,
}

DIRECTIONS = {"NW", "NE", "SW", "SE"}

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


def load_reference_points():
    """Az eredeti 50 ERA5-koordinata betoltese."""

    with GRID_FILE.open(
        encoding="utf-8",
        newline="",
    ) as file:
        rows = list(csv.DictReader(file))

    if len(rows) != 50:
        raise ValueError("Nem 50 ERA5-racspont.")

    points = {}

    for row in rows:
        grid_id = row["grid_id"]

        if grid_id in points:
            raise ValueError("Duplikalt grid_id.")

        points[grid_id] = (
            float(row["latitude"]),
            float(row["longitude"]),
        )

    return points


def validate_csv(path, expected_model, reference_points):
    """A historikus CMIP6-export teljes validalasa."""

    with path.open(
        encoding="utf-8-sig",
        newline="",
    ) as file:

        reader = csv.DictReader(file)

        if not REQUIRED_COLUMNS.issubset(
            reader.fieldnames or []
        ):
            raise ValueError(
                "Hianyzo oszlopok: "
                f"{REQUIRED_COLUMNS - set(reader.fieldnames or [])}"
            )

        rows = list(reader)

    if len(rows) != 600:
        raise ValueError(
            f"600 helyett {len(rows)} nyers rekord."
        )

    samples = defaultdict(set)
    period_counts = defaultdict(int)

    for row in rows:

        if any(
            row[column] is None
            or not row[column].strip()
            for column in REQUIRED_COLUMNS
        ):
            raise ValueError("Hianyzo adat a CSV-ben.")

        if row["model"] != expected_model:
            raise ValueError(
                f"Hibas modellazonosito: {row['model']}"
            )

        if row["scenario"] != "historical":
            raise ValueError("Nem historikus forgatokonyv.")

        period = row["period_type"]

        if period not in PERIODS:
            raise ValueError(
                f"Ismeretlen idoszak: {period}"
            )

        year_number = float(row["year"])

        if (
            not math.isfinite(year_number)
            or not year_number.is_integer()
            or int(year_number) != PERIODS[period]
        ):
            raise ValueError(
                f"Hibas idoszakhoz tartozo ev: {period}"
            )

        grid_id = row["grid_id"]

        if grid_id not in reference_points:
            raise ValueError(
                f"Ismeretlen ERA5-racspont: {grid_id}"
            )

        latitude = float(row["latitude"])
        longitude = float(row["longitude"])
        temperature = float(row["mean_temp_c"])
        precipitation = float(row["precipitation_mm"])

        if not all(
            math.isfinite(value)
            for value in (
                latitude,
                longitude,
                temperature,
                precipitation,
            )
        ):
            raise ValueError("Nem veges numerikus ertek.")

        if precipitation < 0:
            raise ValueError("Negativ csapadekosszeg.")

        expected_lat, expected_lon = reference_points[grid_id]

        if (
            abs(latitude - expected_lat) > 1e-8
            or abs(longitude - expected_lon) > 1e-8
        ):
            raise ValueError(
                f"Eltero ERA5-koordinata: {grid_id}"
            )

        direction = row["direction"]

        if direction not in DIRECTIONS:
            raise ValueError(
                f"Ismeretlen mintaveteli irany: {direction}"
            )

        key = (period, grid_id)

        if direction in samples[key]:
            raise ValueError(
                f"Duplikalt minta: {key}, {direction}"
            )

        samples[key].add(direction)
        period_counts[period] += 1

    if len(samples) != 150:
        raise ValueError(
            f"150 helyett {len(samples)} idoszak-racspont."
        )

    for period in PERIODS:

        if period_counts[period] != 200:
            raise ValueError(
                f"{period}: hibas rekordszam."
            )

        for grid_id in reference_points:

            if samples[(period, grid_id)] != DIRECTIONS:
                raise ValueError(
                    f"Hianyos mintacsoport: {period}, {grid_id}"
                )

    return len(rows)


def sync_model(model, task_id, reference_points):
    """Egy Earth Engine-export allapotanak es fajljanak kezelese."""

    status = ee.data.getTaskStatus(task_id)[0]
    state = status.get("state", "UNKNOWN")

    print()
    print("Modell:", model)
    print("Task ID:", task_id)
    print("Allapot:", state)

    if state in {"FAILED", "CANCELLED"}:
        print(
            "Earth Engine hiba:",
            status.get("error_message", "Ismeretlen"),
        )
        return "failed"

    if state != "COMPLETED":
        return "pending"

    slug = model.lower().replace("-", "_")

    target = (
        RAW_DIR / f"{slug}_historical.csv"
    )

    temporary = (
        RAW_DIR / f"{slug}_historical.download"
    )

    if target.exists():
        try:
            count = validate_csv(
                target,
                model,
                reference_points,
            )

            print(f"Helyi CSV: PASS ({count} rekord)")
            return "valid"

        except (ValueError, OSError) as error:
            print("Helyi CSV ujraellenorzendo:", error)

    source = (
        f"gs://{BUCKET}/{GCS_PREFIX}/"
        f"{slug}_historical_1985_2014.csv"
    )

    print("Letoltes:", source)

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

        count = validate_csv(
            temporary,
            model,
            reference_points,
        )

        # Csak sikeresen validalt allomanyt veglegesitunk.
        temporary.replace(target)

        print(f"CSV VALIDATION: PASS ({count} rekord)")
        return "valid"

    finally:
        if temporary.exists():
            temporary.unlink()


def main():

    print("=" * 65)
    print("DOLOMITES WEATHER - HISTORICAL CMIP6 SYNC")
    print("=" * 65)

    if not MANIFEST.exists():
        raise FileNotFoundError(
            f"Hianyzo Task ID manifest: {MANIFEST}"
        )

    with MANIFEST.open(
        encoding="utf-8",
    ) as file:
        tasks = json.load(file)

    reference_points = load_reference_points()

    RAW_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    ee.Initialize(project=PROJECT_ID)

    results = {
        "valid": 0,
        "pending": 0,
        "failed": 0,
    }

    for model in MODELS:

        task_id = tasks.get(model)

        if not task_id:
            print(f"\n{model}: hianyzo Task ID")
            results["failed"] += 1
            continue

        try:
            state = sync_model(
                model,
                task_id,
                reference_points,
            )

        except Exception as error:
            print(f"{model}: HIBA: {error}")
            state = "failed"

        results[state] += 1

    print()
    print("=" * 65)
    print("HISTORIKUS CMIP6 OSSZESITES")
    print("=" * 65)

    print("Validalt modellek:", results["valid"], "/ 10")
    print("Folyamatban:", results["pending"])
    print("Hibas:", results["failed"])

    print(
        "Ellenorzott rekordok:",
        results["valid"] * 600,
        "/ 6000",
    )

    if results["valid"] == 10:
        print("HISTORICAL CMIP6 SYNC: PASS")

    elif results["failed"] == 0:
        print("HISTORICAL CMIP6 SYNC: IN PROGRESS")

    else:
        print("HISTORICAL CMIP6 SYNC: ATTENTION REQUIRED")


if __name__ == "__main__":
    main()
