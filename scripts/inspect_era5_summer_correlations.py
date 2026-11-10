#!/usr/bin/env python3

"""
ERA5 – Nyári hőmérséklet és csapadék rácsponti ellenőrzése.

Feladatok:
    1. Az 50 rácspont eredményének betöltése
    2. Pozitív detrendelt korrelációk azonosítása
    3. Öt legerősebb negatív korreláció megjelenítése
    4. Rácspontok számának ellenőrzése

A script kizárólag a korábban elkészített CSV-t olvassa.
"""

import csv
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    ROOT
    / "reports"
    / "data"
    / "era5_summer_temp_precip_grid_correlations.csv"
)


def main():
    if not INPUT_FILE.is_file():
        raise FileNotFoundError(
            f"Hiányzik a bemeneti CSV: {INPUT_FILE}"
        )

    with INPUT_FILE.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as file:
        reader = csv.DictReader(file)

        records = []

        for row in reader:
            records.append({
                "latitude": float(row["latitude"]),
                "longitude": float(row["longitude"]),
                "years": int(row["years"]),
                "raw_r": float(row["raw_pearson_r"]),
                "detrended_r": float(
                    row["detrended_pearson_r"]
                ),
            })

    if len(records) != 50:
        raise ValueError(
            f"50 rácspontot vártunk, kapott: {len(records)}"
        )

    if any(row["years"] != 49 for row in records):
        raise ValueError(
            "Legalább egy rácspont idősora hiányos."
        )

    positive = [
        row for row in records
        if row["detrended_r"] > 0
    ]

    negative = sorted(
        [
            row for row in records
            if row["detrended_r"] < 0
        ],
        key=lambda row: row["detrended_r"],
    )

    print("=" * 70)
    print("ERA5 – NYÁRI KORRELÁCIÓK TÉRBELI ELLENŐRZÉSE")
    print("=" * 70)

    print(f"\nÖsszes rácspont: {len(records)}")
    print(f"Negatív kapcsolat: {len(negative)}")
    print(f"Pozitív kapcsolat: {len(positive)}")

    print("\nPOZITÍV DETRENDELT KORRELÁCIÓJÚ RÁCSPONTOK")
    print("-" * 70)

    for row in positive:
        print(
            f"Koordináta: "
            f"{row['latitude']:.4f}° É, "
            f"{row['longitude']:.4f}° K"
        )
        print(f"Eredeti Pearson r: {row['raw_r']:+.4f}")
        print(
            f"Detrendelt Pearson r: "
            f"{row['detrended_r']:+.4f}"
        )

    print("\nÖT LEGERŐSEBB NEGATÍV KAPCSOLAT")
    print("-" * 70)

    for index, row in enumerate(negative[:5], start=1):
        print(
            f"{index}. "
            f"{row['latitude']:.4f}° É, "
            f"{row['longitude']:.4f}° K | "
            f"r = {row['detrended_r']:+.4f}"
        )

    print("\nEllenőrzés befejezve.")


if __name__ == "__main__":
    main()