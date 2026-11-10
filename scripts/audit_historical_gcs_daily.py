
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ERA5 — HISTORIKUS GCS-EXPORTOK INTEGRITÁSVIZSGÁLATA

Vizsgált időszak: 1976–2025
Elvárt rácspontok: 50 / nap
Elvárt teljes rekordmennyiség: 913 150

Ellenőrzések:
    1. CSV-oszlopok és dátumok
    2. Éves rekordok száma
    3. Napi 50 rácspont megléte
    4. Duplikált dátum–koordináta párok
    5. Napi 24 órás aggregáció
    6. Hiányzó vagy érvénytelen numerikus értékek
    7. Negatív csapadékértékek
    8. Rácspontkészlet egyezése az évek között

A program csak olvas a GCS-ből.
Nem módosít felhőben tárolt adatot.
"""

import argparse
import csv
import io
import math
import subprocess

from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path


# ============================================================
# 1. PROJEKTBEÁLLÍTÁSOK
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

BUCKET = (
    "gs://dolomites-weather-thesis-2026-data/"
    "historical/era5/daily"
)

EXPECTED_GRID_POINTS = 50
START_YEAR = 1976
END_YEAR = 2025

COLUMNS = [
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

NUMERIC_COLUMNS = [
    col for col in COLUMNS
    if col != "date"
]


# ============================================================
# 2. GCS-FÁJL BEOLVASÁSA
# ============================================================

def read_gcs_csv(year):
    """
    Egy teljes éves GEE-export beolvasása.

    Kizárólag az év teljes CSV-fájlját használja;
    a rövid tesztexportok nem kerülnek be.
    """

    uri = (
        f"{BUCKET}/"
        f"era5_dolomites_daily_{year}_01_01_"
        f"to_{year + 1}_01_01.csv"
    )

    result = subprocess.run(
        ["gcloud", "storage", "cat", uri],
        capture_output=True,
        text=True,
        encoding="utf-8-sig",
        check=True,
    )

    reader = csv.DictReader(
        io.StringIO(result.stdout)
    )

    if reader.fieldnames != COLUMNS:
        raise ValueError(
            f"{year}: eltérő CSV-séma!\n"
            f"Talált oszlopok: {reader.fieldnames}"
        )

    return reader


# ============================================================
# 3. EGY ÉV ADATMINŐSÉGÉNEK ELLENŐRZÉSE
# ============================================================

def validate_year(year):
    """
    Egy év összes napi rekordját ellenőrzi.

    Visszatér:
        - összesítő rekord
        - tényleges rácspontkészlet
    """

    first_day = date(year, 1, 1)
    next_year = date(year + 1, 1, 1)

    expected_days = (
        next_year - first_day
    ).days

    expected_rows = (
        expected_days * EXPECTED_GRID_POINTS
    )

    expected_dates = {
        first_day + timedelta(days=i)
        for i in range(expected_days)
    }

    daily_points = defaultdict(set)
    grid_points = set()

    rows = 0
    duplicates = 0
    wrong_hour_count = 0
    invalid_values = 0
    tiny_negative_precip = 0
    significant_negative_precip = 0

    # --------------------------------------------------------
    # 3.1. Rekordok beolvasása
    # --------------------------------------------------------

    for record in read_gcs_csv(year):
        rows += 1

        try:
            current_date = date.fromisoformat(
                record["date"]
            )

            numbers = {
                col: float(record[col])
                for col in NUMERIC_COLUMNS
            }

            if not all(
                math.isfinite(value)
                for value in numbers.values()
            ):
                raise ValueError(
                    "Nem véges numerikus érték"
                )

        except (ValueError, TypeError, KeyError):
            invalid_values += 1
            continue

        # ----------------------------------------------------
        # 3.2. Dátum és rácspont
        # ----------------------------------------------------

        latitude = numbers["latitude"]
        longitude = numbers["longitude"]

        point = (
            round(latitude, 8),
            round(longitude, 8),
        )

        if current_date in daily_points:
            if point in daily_points[current_date]:
                duplicates += 1

        daily_points[current_date].add(point)
        grid_points.add(point)

        # ----------------------------------------------------
        # 3.3. Napi óraszám
        # ----------------------------------------------------

        if numbers["hour_count"] != 24:
            wrong_hour_count += 1

        # ----------------------------------------------------
        # 3.4. Negatív csapadék kezelése
        # ----------------------------------------------------

        precipitation = numbers[
            "daily_precipitation_mm"
        ]

        if -0.0001 <= precipitation < 0:
            tiny_negative_precip += 1

        elif precipitation < -0.0001:
            significant_negative_precip += 1

    # ========================================================
    # 4. TELJESSÉG ÉS KONZISZTENCIA
    # ========================================================

    actual_dates = set(daily_points)

    missing_dates = (
        expected_dates - actual_dates
    )

    unexpected_dates = (
        actual_dates - expected_dates
    )

    incomplete_days = sum(
        points != grid_points
        for points in daily_points.values()
    )

    problems = []

    if rows != expected_rows:
        problems.append("Rekordszám eltérés")

    if missing_dates:
        problems.append("Hiányzó dátumok")

    if unexpected_dates:
        problems.append("Időszakon kívüli dátumok")

    if len(grid_points) != EXPECTED_GRID_POINTS:
        problems.append("Nem 50 egyedi rácspont")

    if incomplete_days:
        problems.append("Hiányos napi rácspontkészlet")

    if duplicates:
        problems.append("Duplikált dátum–rácspont pár")

    if wrong_hour_count:
        problems.append("Nem 24 órás aggregáció")

    if invalid_values:
        problems.append("Érvénytelen numerikus adat")

    if significant_negative_precip:
        problems.append("Jelentős negatív csapadék")

    summary = {
        "year": year,
        "expected_days": expected_days,
        "actual_days": len(actual_dates),
        "expected_rows": expected_rows,
        "actual_rows": rows,
        "unique_grid_points": len(grid_points),
        "missing_dates": len(missing_dates),
        "unexpected_dates": len(unexpected_dates),
        "incomplete_days": incomplete_days,
        "duplicate_pairs": duplicates,
        "wrong_hour_count": wrong_hour_count,
        "invalid_values": invalid_values,
        "tiny_negative_precip": tiny_negative_precip,
        "significant_negative_precip": (
            significant_negative_precip
        ),
        "status": "OK" if not problems else "HIBA",
        "problems": " | ".join(problems),
    }

    return summary, grid_points


# ============================================================
# 5. EREDMÉNYEK MENTÉSE
# ============================================================

def save_summary(results, filename):
    """
    Az ellenőrzések CSV-összesítőjét elmenti.
    """

    output = (
        PROJECT_ROOT
        / "reports/validation"
        / filename
    )

    output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with output.open(
        "w",
        newline="",
        encoding="utf-8-sig",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=list(results[0]),
        )

        writer.writeheader()
        writer.writerows(results)

    print(f"\nMentett jelentés: {output}")


# ============================================================
# 6. FŐPROGRAM
# ============================================================

def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--years",
        type=int,
        nargs="+",
        default=list(
            range(START_YEAR, END_YEAR + 1)
        ),
        help="Vizsgálandó évek, például: 1976 2025",
    )

    args = parser.parse_args()

    years = sorted(set(args.years))

    if not years or any(
        year < START_YEAR or year > END_YEAR
        for year in years
    ):
        parser.error(
            "Csak 1976 és 2025 közötti évek adhatók meg."
        )

    print("=" * 85)
    print("ERA5 — HISTORIKUS GCS-INTEGRITÁSVIZSGÁLAT")
    print("=" * 85)

    results = []
    reference_grid = None

    for year in years:

        summary, points = validate_year(year)

        # ----------------------------------------------------
        # 6.1. Azonos földrajzi rács ellenőrzése
        # ----------------------------------------------------

        if reference_grid is None:
            reference_grid = points

        elif points != reference_grid:
            summary["status"] = "HIBA"

            summary["problems"] += (
                " | Eltérő rácspontkészlet az évek között"
            )

        results.append(summary)

        print(
            f"{year}: {summary['status']:4s} | "
            f"{summary['actual_rows']}/"
            f"{summary['expected_rows']} rekord | "
            f"{summary['unique_grid_points']} rácspont | "
            f"{summary['duplicate_pairs']} duplikáció | "
            f"{summary['invalid_values']} hibás érték"
        )

    # --------------------------------------------------------
    # 6.2. Kimeneti fájlnév
    # --------------------------------------------------------

    full_period = (
        years == list(
            range(START_YEAR, END_YEAR + 1)
        )
    )

    filename = (
        "historical_50_year_gcs_integrity.csv"
        if full_period
        else "historical_gcs_integrity_sample.csv"
    )

    save_summary(
        results,
        filename,
    )

    # ========================================================
    # 7. ÖSSZESÍTÉS
    # ========================================================

    total_rows = sum(
        item["actual_rows"]
        for item in results
    )

    failures = [
        item for item in results
        if item["status"] != "OK"
    ]

    print("\n" + "=" * 85)

    print(f"Vizsgált évek: {len(results)}")
    print(f"Összes feldolgozott rekord: {total_rows}")
    print(f"Hibásnak jelölt évek: {len(failures)}")

    if full_period:
        print("Teljes időszak elvárt rekordjai: 913150")

    if failures:
        print("\nELLENŐRZENDŐ ÉVEK:")

        for item in failures:
            print(
                f"  {item['year']}: "
                f"{item['problems']}"
            )

    else:
        print("\nAz ellenőrzött évek integritása megfelelő.")

    print("=" * 85)


# ============================================================
# 8. PROGRAM INDÍTÁSA
# ============================================================

if __name__ == "__main__":
    main()
