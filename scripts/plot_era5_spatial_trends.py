#!/usr/bin/env python3

"""
ERA5 - Dolomitok 50 eves homersekleti trendterkepe.

Forras:
    BigQuery Annual Gold Grid, 1976-2025

Kimenetek:
    reports/data/era5_temperature_spatial_trends.csv
    reports/figures/era5_temperature_spatial_trends.png
"""

import csv
import io
import subprocess
from pathlib import Path

import numpy as np
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[1]

SQL_PATH = ROOT / "sql" / "13_temperature_spatial_trends.sql"

CSV_PATH = (
    ROOT / "reports" / "data"
    / "era5_temperature_spatial_trends.csv"
)

FIGURE_PATH = (
    ROOT / "reports" / "figures"
    / "era5_temperature_spatial_trends.png"
)

PROJECT_ID = "dolomites-weather-thesis-2026"


def load_bigquery_data():
    """Lekeri az 50 racspont eves homersekleti trendjet."""

    sql = SQL_PATH.read_text(encoding="utf-8")

    command = [
        "bq",
        f"--project_id={PROJECT_ID}",
        "--location=EU",
        "query",
        "--use_legacy_sql=false",
        "--format=csv",
    ]

    result = subprocess.run(
        command,
        input=sql,
        text=True,
        capture_output=True,
        check=False,
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"BigQuery hiba:\n{result.stderr}"
        )

    reader = csv.DictReader(
        io.StringIO(result.stdout.lstrip("\ufeff"))
    )

    required = {
        "latitude",
        "longitude",
        "years",
        "trend_c_per_decade",
        "r_squared",
    }

    if not reader.fieldnames or not required.issubset(
        reader.fieldnames
    ):
        raise ValueError(
            f"Hibas BigQuery oszlopok: {reader.fieldnames}"
        )

    rows = list(reader)

    if len(rows) != 50:
        raise ValueError(
            f"50 racspontot vartunk, kapott: {len(rows)}"
        )

    latitudes = []
    longitudes = []
    trends = []
    r_squared = []

    coordinates = set()

    for row in rows:
        lat = float(row["latitude"])
        lon = float(row["longitude"])
        trend = float(row["trend_c_per_decade"])
        r2 = float(row["r_squared"])
        years = int(row["years"])

        if years != 50:
            raise ValueError(
                f"Hianyos idosor: {lat}, {lon}"
            )

        if not all(
            np.isfinite(x)
            for x in [lat, lon, trend, r2]
        ):
            raise ValueError("Nem veges numerikus ertek.")

        if (lat, lon) in coordinates:
            raise ValueError(
                f"Duplikalt racspont: {lat}, {lon}"
            )

        coordinates.add((lat, lon))

        latitudes.append(lat)
        longitudes.append(lon)
        trends.append(trend)
        r_squared.append(r2)

    return (
        np.array(latitudes),
        np.array(longitudes),
        np.array(trends),
        np.array(r_squared),
    )


def save_csv(latitudes, longitudes, trends, r_squared):
    """Elmenti a terkepezeshez hasznalt adatokat."""

    CSV_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with CSV_PATH.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.writer(file)

        writer.writerow([
            "latitude",
            "longitude",
            "trend_c_per_decade",
            "r_squared",
        ])

        for lat, lon, trend, r2 in zip(
            latitudes,
            longitudes,
            trends,
            r_squared,
        ):
            writer.writerow([
                lat,
                lon,
                f"{trend:.6f}",
                f"{r2:.6f}",
            ])


def create_map(latitudes, longitudes, trends):
    """Kirajzolja a racsponti homersekleti trendeket."""

    FIGURE_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    fig, ax = plt.subplots(
        figsize=(11, 8)
    )

    points = ax.scatter(
        longitudes,
        latitudes,
        c=trends,
        cmap="YlOrRd",
        s=300,
        marker="s",
        edgecolors="white",
        linewidths=0.8,
        vmin=0.4,
        vmax=0.85,
        zorder=3,
    )

    colorbar = fig.colorbar(
        points,
        ax=ax,
        shrink=0.8,
        pad=0.04,
    )

    colorbar.set_label(
        "Hőmérsékleti trend (°C/évtized)"
    )

    ax.set_title(
        "Dolomitok – ERA5 hőmérsékleti trendek\n"
        "50 rácspont, 1976–2025",
        fontsize=15,
    )

    ax.set_xlabel("Földrajzi hosszúság (°)")
    ax.set_ylabel("Földrajzi szélesség (°)")

    # A hosszusagi fokok tavolsagat korrigaljuk
    # a vizsgalt szelessegi kor kozeleben.

    mean_latitude = float(
        np.mean(latitudes)
    )

    ax.set_aspect(
        1.0 / np.cos(np.deg2rad(mean_latitude))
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
        zorder=0,
    )

    info = (
        f"Rácspontok: {len(trends)}\n"
        f"Pozitív trendek: {np.sum(trends > 0)}\n"
        f"Minimum: {trends.min():+.4f} °C/évtized\n"
        f"Maximum: {trends.max():+.4f} °C/évtized"
    )

    ax.text(
        0.02,
        0.98,
        info,
        transform=ax.transAxes,
        va="top",
        fontsize=10,
        bbox={
            "boxstyle": "round",
            "facecolor": "white",
            "alpha": 0.9,
            "edgecolor": "lightgray",
        },
    )

    fig.tight_layout()

    fig.savefig(
        FIGURE_PATH,
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)


def main():
    """Lefuttatja a teljes terkepezesi folyamatot."""

    print("=" * 70)
    print("ERA5 - DOLomitok 50 EVES HOMERSEKLETI TRENDEK")
    print("=" * 70)

    print("\nBigQuery adatok lekerese...")

    lat, lon, trends, r2 = load_bigquery_data()

    print(f"Racspontok: {len(trends)}")
    print(f"Melegedo racspontok: {np.sum(trends > 0)}")
    print(f"Minimum trend: {trends.min():+.4f} C/evtized")
    print(f"Maximum trend: {trends.max():+.4f} C/evtized")
    print(f"Atlagos trend: {trends.mean():+.4f} C/evtized")
    print(f"Atlagos R2: {r2.mean():.4f}")

    save_csv(lat, lon, trends, r2)

    print("\nTerbeli trendterkep keszitese...")

    create_map(lat, lon, trends)

    print("\nElkeszult fajlok:")
    print(CSV_PATH.relative_to(ROOT))
    print(FIGURE_PATH.relative_to(ROOT))

    print("\nSikeres feldolgozas!")


if __name__ == "__main__":
    main()