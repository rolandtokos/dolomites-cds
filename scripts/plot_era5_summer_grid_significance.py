#!/usr/bin/env python3

"""
DOLOMITOK ERA5 – NYÁRI KORRELÁCIÓK SZIGNIFIKANCIATÉRKÉPE
=========================================================

Időszak: 1977–2025

Bemenet:
    reports/validation/era5_summer_grid_hac_holm_1977_2025.csv

Kimenet:
    reports/figures/era5_summer_grid_significance_map.png

Ábrázolás:
    - Kék: negatív detrendelt Pearson-korreláció
    - Piros: pozitív detrendelt Pearson-korreláció
    - Fekete X: Holm-korrekció után nem szignifikáns
    - Színes négyzet X nélkül: szignifikáns kapcsolat

Az 50 rácspontot különálló pontként jelenítjük meg.
Nincs térbeli interpoláció.
"""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from matplotlib.colors import TwoSlopeNorm
from matplotlib.lines import Line2D


# ============================================================
# 1. KONFIGURÁCIÓ
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    ROOT
    / "reports"
    / "validation"
    / "era5_summer_grid_hac_holm_1977_2025.csv"
)

OUTPUT_FILE = (
    ROOT
    / "reports"
    / "figures"
    / "era5_summer_grid_significance_map.png"
)


# ============================================================
# 2. ADATOK BETÖLTÉSE
# ============================================================

def load_data():
    """Betölti és ellenőrzi az 50 rácspont eredményét."""

    if not INPUT_FILE.is_file():
        raise FileNotFoundError(
            f"Hiányzik a bemeneti fájl: {INPUT_FILE}"
        )

    records = []
    coordinates = set()

    with INPUT_FILE.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as file:

        reader = csv.DictReader(file)

        required = {
            "latitude",
            "longitude",
            "years",
            "detrended_pearson_r",
            "holm_p_value",
            "significant_holm_005",
        }

        if not reader.fieldnames or not required.issubset(
            reader.fieldnames
        ):
            raise ValueError(
                f"Nem megfelelő CSV-fejléc: {reader.fieldnames}"
            )

        for row in reader:

            latitude = float(row["latitude"])
            longitude = float(row["longitude"])

            years = int(row["years"])

            correlation = float(
                row["detrended_pearson_r"]
            )

            holm_p = float(
                row["holm_p_value"]
            )

            status = row["significant_holm_005"].strip().lower()

            if status not in {"true", "false"}:
                raise ValueError(
                    f"Ismeretlen szignifikanciastátusz: {status}"
                )

            significant = status == "true"

            if years != 49:
                raise ValueError(
                    f"Hiányos idősor: {latitude}, {longitude}"
                )

            if not all(
                np.isfinite(value)
                for value in [
                    latitude,
                    longitude,
                    correlation,
                    holm_p,
                ]
            ):
                raise ValueError(
                    "Hiányzó vagy érvénytelen numerikus érték."
                )

            if not (-1 <= correlation <= 1):
                raise ValueError(
                    f"Érvénytelen korreláció: {correlation}"
                )

            if not (0 <= holm_p <= 1):
                raise ValueError(
                    f"Érvénytelen p-érték: {holm_p}"
                )

            if significant != (holm_p < 0.05):
                raise ValueError(
                    "A Holm p-érték és a szignifikanciajelölés "
                    "nem egyezik."
                )

            point = (latitude, longitude)

            if point in coordinates:
                raise ValueError(
                    f"Duplikált rácspont: {point}"
                )

            coordinates.add(point)

            records.append({
                "latitude": latitude,
                "longitude": longitude,
                "correlation": correlation,
                "holm_p": holm_p,
                "significant": significant,
            })

    if len(records) != 50:
        raise ValueError(
            f"50 rácspontot vártunk, kapott: {len(records)}"
        )

    return records


# ============================================================
# 3. TÉRKÉP KÉSZÍTÉSE
# ============================================================

def create_map(records):
    """Megrajzolja a detrendelt korrelációk térképét."""

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    latitudes = np.array([
        row["latitude"] for row in records
    ])

    longitudes = np.array([
        row["longitude"] for row in records
    ])

    correlations = np.array([
        row["correlation"] for row in records
    ])

    significant = np.array([
        row["significant"] for row in records
    ])

    negative = int(np.sum(correlations < 0))

    significant_negative = int(
        np.sum((correlations < 0) & significant)
    )

    nonsignificant = ~significant

    fig, ax = plt.subplots(
        figsize=(12, 8)
    )

    norm = TwoSlopeNorm(
        vmin=-1,
        vcenter=0,
        vmax=1,
    )

    points = ax.scatter(
        longitudes,
        latitudes,
        c=correlations,
        cmap="RdBu_r",
        norm=norm,
        marker="s",
        s=360,
        edgecolors="white",
        linewidths=1,
        zorder=3,
    )

    # A nem szignifikáns rácspontokat
    # fekete X-szel jelöljük.

    ax.scatter(
        longitudes[nonsignificant],
        latitudes[nonsignificant],
        marker="x",
        color="black",
        s=130,
        linewidths=2.5,
        zorder=5,
    )

    # Földrajzi arányok közelítő korrekciója.

    mean_latitude = float(
        np.mean(latitudes)
    )

    ax.set_aspect(
        1 / np.cos(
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

    ax.set_xlabel(
        "Földrajzi hosszúság (°)"
    )

    ax.set_ylabel(
        "Földrajzi szélesség (°)"
    )

    ax.set_title(
        "Dolomitok – nyári hőmérséklet és csapadék\n"
        "Detrendelt korrelációk és statisztikai szignifikancia\n"
        "ERA5, 1977–2025",
        fontsize=14,
    )

    ax.grid(
        alpha=0.2,
        linestyle="--",
        zorder=0,
    )

    colorbar = fig.colorbar(
        points,
        ax=ax,
        shrink=0.8,
        pad=0.03,
    )

    colorbar.set_label(
        "Detrendelt Pearson-korreláció (r)"
    )

    legend_items = [
        Line2D(
            [0],
            [0],
            marker="s",
            linestyle="None",
            markerfacecolor="steelblue",
            markeredgecolor="white",
            markersize=10,
            label="Szignifikáns negatív kapcsolat",
        ),
        Line2D(
            [0],
            [0],
            marker="x",
            linestyle="None",
            color="black",
            markeredgewidth=2,
            markersize=10,
            label="Nem szignifikáns (Holm)",
        ),
    ]

    ax.legend(
        handles=legend_items,
        loc="lower left",
        fontsize=9,
    )

    info = (
        f"Rácspontok: {len(records)}\n"
        f"Negatív korreláció: {negative}/50\n"
        f"Szignifikáns negatív: "
        f"{significant_negative}/50\n"
        f"Nem szignifikáns: "
        f"{int(nonsignificant.sum())}/50"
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
            "edgecolor": "lightgray",
            "alpha": 0.95,
        },
    )

    fig.text(
        0.5,
        0.025,
        "Rácspontonkénti HAC(3) regresszió; "
        "50 teszt Holm-korrekcióval, α = 0,05. "
        "Az X nem szignifikáns kapcsolatot jelöl.",
        ha="center",
        fontsize=9,
    )

    fig.tight_layout(
        rect=[0, 0.05, 1, 1]
    )

    fig.savefig(
        OUTPUT_FILE,
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)

    return OUTPUT_FILE


# ============================================================
# 4. FŐPROGRAM
# ============================================================

def main():
    """Ellenőrzi az eredményeket és elkészíti a térképet."""

    print("=" * 72)
    print("ERA5 – NYÁRI RÁCSPONTI SZIGNIFIKANCIATÉRKÉP")
    print("=" * 72)

    records = load_data()

    negative = sum(
        row["correlation"] < 0
        for row in records
    )

    significant_negative = sum(
        row["correlation"] < 0
        and row["significant"]
        for row in records
    )

    nonsignificant = sum(
        not row["significant"]
        for row in records
    )

    print(f"\nEllenőrzött rácspontok: {len(records)}")
    print(f"Negatív korrelációk: {negative}")
    print(
        "Szignifikáns negatív kapcsolatok: "
        f"{significant_negative}"
    )
    print(
        f"Nem szignifikáns kapcsolatok: {nonsignificant}"
    )

    print("\nTérkép készítése...")

    output = create_map(records)

    print("\nElkészült:")
    print(output.relative_to(ROOT))

    print("\nSikeres feldolgozás!")


if __name__ == "__main__":
    main()