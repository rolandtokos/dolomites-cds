#!/usr/bin/env python3

"""
DOLOMITOK ERA5 – NYÁRI HŐMÉRSÉKLET ÉS CSAPADÉK
TÉRBELI KORRELÁCIÓS TÉRKÉPE
================================================

Időszak: 1977–2025

Feladatok:
    1. Rácsponti korrelációk lekérése BigQueryből
    2. 50 rácspont és 49 év ellenőrzése
    3. Eredeti és detrendelt korrelációk összehasonlítása
    4. Kétpaneles korrelációs térkép készítése
    5. Eredmények mentése CSV-be

Bemenet:
    sql/22_summer_temperature_precipitation_by_grid.sql

Kimenetek:
    reports/data/era5_summer_temp_precip_grid_correlations.csv
    reports/figures/era5_summer_temp_precip_correlation_map.png
"""

import csv
import io
import subprocess
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from matplotlib.colors import TwoSlopeNorm


# ============================================================
# 1. KONFIGURÁCIÓ
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

PROJECT_ID = "dolomites-weather-thesis-2026"

SQL_FILE = (
    ROOT
    / "sql"
    / "22_summer_temperature_precipitation_by_grid.sql"
)

DATA_FILE = (
    ROOT
    / "reports"
    / "data"
    / "era5_summer_temp_precip_grid_correlations.csv"
)

FIGURE_FILE = (
    ROOT
    / "reports"
    / "figures"
    / "era5_summer_temp_precip_correlation_map.png"
)

EXPECTED_GRID_POINTS = 50
EXPECTED_YEARS = 49


# ============================================================
# 2. BIGQUERY-ADATOK LEKÉRÉSE
# ============================================================

def load_data():
    """Lekéri az 50 rácspont korrelációs értékeit."""

    if not SQL_FILE.exists():
        raise FileNotFoundError(
            f"Nem található az SQL-fájl: {SQL_FILE}"
        )

    sql = SQL_FILE.read_text(encoding="utf-8")

    command = [
        "bq",
        f"--project_id={PROJECT_ID}",
        "--location=EU",
        "query",
        "--use_legacy_sql=false",
        "--format=csv",
        "--max_rows=200",
    ]

    result = subprocess.run(
        command,
        input=sql,
        text=True,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )

    if result.returncode != 0:
        raise RuntimeError(
            "BigQuery lekérdezési hiba:\n"
            + result.stderr
        )

    reader = csv.DictReader(
        io.StringIO(
            result.stdout.lstrip("\ufeff")
        )
    )

    required = {
        "latitude",
        "longitude",
        "years",
        "raw_pearson_r",
        "detrended_pearson_r",
    }

    if (
        not reader.fieldnames
        or not required.issubset(reader.fieldnames)
    ):
        raise ValueError(
            f"Nem megfelelő BigQuery-oszlopok: "
            f"{reader.fieldnames}"
        )

    records = []
    coordinates = set()

    for row in reader:

        lat = float(row["latitude"])
        lon = float(row["longitude"])

        years = int(row["years"])

        raw_r = float(row["raw_pearson_r"])

        detrended_r = float(
            row["detrended_pearson_r"]
        )

        if years != EXPECTED_YEARS:
            raise ValueError(
                f"Hiányos idősor: "
                f"({lat}, {lon}), {years} év."
            )

        if not all(
            np.isfinite(value)
            for value in [
                lat,
                lon,
                raw_r,
                detrended_r,
            ]
        ):
            raise ValueError(
                "Hiányzó vagy érvénytelen numerikus érték."
            )

        if abs(raw_r) > 1 or abs(detrended_r) > 1:
            raise ValueError(
                f"Érvénytelen korreláció: ({lat}, {lon})"
            )

        point = (lat, lon)

        if point in coordinates:
            raise ValueError(
                f"Duplikált rácspont: {point}"
            )

        coordinates.add(point)

        records.append(
            (lat, lon, years, raw_r, detrended_r)
        )

    if len(records) != EXPECTED_GRID_POINTS:
        raise ValueError(
            f"{EXPECTED_GRID_POINTS} rácspontot vártunk, "
            f"de {len(records)} érkezett."
        )

    return records


# ============================================================
# 3. CSV MENTÉSE
# ============================================================

def save_csv(records):
    """Elmenti a rácsponti korrelációs eredményeket."""

    DATA_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with DATA_FILE.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.writer(file)

        writer.writerow([
            "latitude",
            "longitude",
            "years",
            "raw_pearson_r",
            "detrended_pearson_r",
        ])

        for record in records:
            writer.writerow(record)

    return DATA_FILE


# ============================================================
# 4. KÉTPANELES TÉRKÉP
# ============================================================

def create_map(records):
    """
    Ábrázolja az eredeti és detrendelt korrelációkat.

    A két térkép azonos színskálát használ:
        -1 = erős negatív kapcsolat
         0 = nincs lineáris kapcsolat
        +1 = erős pozitív kapcsolat

    A négyzetek valódi ERA5-rácspontok.
    Nem interpolálunk közöttük.
    """

    FIGURE_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    data = np.array(records, dtype=float)

    latitudes = data[:, 0]
    longitudes = data[:, 1]

    raw = data[:, 3]
    detrended = data[:, 4]

    norm = TwoSlopeNorm(
        vmin=-1,
        vcenter=0,
        vmax=1,
    )

    fig, axes = plt.subplots(
        1,
        2,
        figsize=(15, 6.5),
        sharex=True,
        sharey=True,
    )

    datasets = [
        (
            axes[0],
            raw,
            "Eredeti Pearson-korreláció",
        ),
        (
            axes[1],
            detrended,
            "Detrendelt Pearson-korreláció",
        ),
    ]

    mean_latitude = float(
        np.mean(latitudes)
    )

    scatter = None

    for ax, values, title in datasets:

        scatter = ax.scatter(
            longitudes,
            latitudes,
            c=values,
            cmap="RdBu_r",
            norm=norm,
            marker="s",
            s=260,
            edgecolors="white",
            linewidths=0.8,
            zorder=3,
        )

        negative = int(
            np.count_nonzero(values < 0)
        )

        positive = int(
            np.count_nonzero(values > 0)
        )

        ax.set_title(
            f"{title}\n"
            f"Negatív: {negative}/50 | "
            f"Pozitív: {positive}/50",
            fontsize=12,
        )

        ax.set_xlabel(
            "Földrajzi hosszúság (°)"
        )

        ax.set_aspect(
            1.0 / np.cos(
                np.deg2rad(mean_latitude)
            )
        )

        ax.set_xlim(
            float(longitudes.min()) - 0.25,
            float(longitudes.max()) + 0.25,
        )

        ax.set_ylim(
            float(latitudes.min()) - 0.25,
            float(latitudes.max()) + 0.25,
        )

        ax.grid(
            alpha=0.2,
            linestyle="--",
        )

        ax.text(
            0.02,
            0.025,
            f"Min: {values.min():+.3f}\n"
            f"Átlag: {values.mean():+.3f}\n"
            f"Max: {values.max():+.3f}",
            transform=ax.transAxes,
            fontsize=9,
            va="bottom",
            bbox={
                "boxstyle": "round",
                "facecolor": "white",
                "edgecolor": "lightgray",
                "alpha": 0.9,
            },
        )

    axes[0].set_ylabel(
        "Földrajzi szélesség (°)"
    )

    fig.suptitle(
        "Dolomitok – nyári hőmérséklet és csapadék "
        "térbeli korrelációja\n"
        "ERA5, 1977–2025 | 49 nyár/rácspont",
        fontsize=15,
    )

    # Közös színskála mindkét térképhez.

    fig.subplots_adjust(
        left=0.07,
        right=0.87,
        bottom=0.14,
        top=0.83,
        wspace=0.18,
    )

    colorbar_ax = fig.add_axes(
        [0.90, 0.20, 0.025, 0.57]
    )

    colorbar = fig.colorbar(
        scatter,
        cax=colorbar_ax,
    )

    colorbar.set_label(
        "Pearson-korreláció (r)"
    )

    fig.text(
        0.5,
        0.05,
        "Az 50 rácspont korrelációit külön számítottuk. "
        "A detrendelés minden rácsponton önállóan történt.",
        ha="center",
        fontsize=10,
    )

    fig.savefig(
        FIGURE_FILE,
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)

    return FIGURE_FILE


# ============================================================
# 5. FŐPROGRAM
# ============================================================

def main():
    """Lefuttatja a térbeli korrelációelemzést."""

    print("=" * 72)
    print(
        "DOLOMITOK ERA5 – NYÁRI HŐMÉRSÉKLET–CSAPADÉK "
        "TÉRBELI KORRELÁCIÓ"
    )
    print("=" * 72)

    print("\nBigQuery-adatok lekérése...")

    records = load_data()

    data = np.array(records, dtype=float)

    raw = data[:, 3]
    detrended = data[:, 4]

    print(
        f"Ellenőrzött rácspontok: {len(records)}"
    )

    print(
        f"Évek rácspontonként: {EXPECTED_YEARS}"
    )

    print("\nEREDETI KORRELÁCIÓK")

    print(
        f"Negatív rácspontok: "
        f"{np.count_nonzero(raw < 0)}"
    )

    print(
        f"Pozitív rácspontok: "
        f"{np.count_nonzero(raw > 0)}"
    )

    print(
        f"Minimum: {raw.min():+.4f}"
    )

    print(
        f"Átlag: {raw.mean():+.4f}"
    )

    print(
        f"Maximum: {raw.max():+.4f}"
    )

    print("\nDETRENDELT KORRELÁCIÓK")

    print(
        f"Negatív rácspontok: "
        f"{np.count_nonzero(detrended < 0)}"
    )

    print(
        f"Pozitív rácspontok: "
        f"{np.count_nonzero(detrended > 0)}"
    )

    print(
        f"Minimum: {detrended.min():+.4f}"
    )

    print(
        f"Átlag: {detrended.mean():+.4f}"
    )

    print(
        f"Maximum: {detrended.max():+.4f}"
    )

    print("\nEredmények mentése...")

    csv_file = save_csv(records)

    map_file = create_map(records)

    print("\nElkészült fájlok:")

    print(
        csv_file.relative_to(ROOT)
    )

    print(
        map_file.relative_to(ROOT)
    )

    print("\nSikeres térbeli korrelációelemzés!")


if __name__ == "__main__":
    main()