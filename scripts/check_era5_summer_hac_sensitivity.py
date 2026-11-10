#!/usr/bin/env python3

"""
DOLOMITOK ERA5 – NYÁRI KORRELÁCIÓK HAC-ÉRZÉKENYSÉGE
====================================================

Időszak: 1977–2025
Rácspontok: 50
Megfigyelések: 49 év/rácspont

Feladatok:
    1. Nyári rácsponti adatok lekérése BigQueryből
    2. Teljesség és duplikációk ellenőrzése
    3. OLS regresszió minden rácsponton
    4. HAC-késleltetések: 0, 1, 3, 5, 7
    5. Holm-korrekció mindegyik beállításhoz
    6. Szignifikáns negatív kapcsolatok összehasonlítása
    7. CSV-jelentések és grafikon készítése

A script kizárólag olvassa a BigQuery-adatokat.
"""

import csv
import io
import subprocess

from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import statsmodels.api as sm

from statsmodels.stats.multitest import multipletests


# ============================================================
# 1. KONFIGURÁCIÓ
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

PROJECT_ID = "dolomites-weather-thesis-2026"

SQL_FILE = (
    ROOT
    / "sql"
    / "23_summer_grid_significance_timeseries.sql"
)

VALIDATION_DIR = ROOT / "reports" / "validation"
FIGURE_DIR = ROOT / "reports" / "figures"

DETAIL_FILE = (
    VALIDATION_DIR
    / "era5_summer_grid_hac_sensitivity_details.csv"
)

SUMMARY_FILE = (
    VALIDATION_DIR
    / "era5_summer_grid_hac_sensitivity_summary.csv"
)

FIGURE_FILE = (
    FIGURE_DIR
    / "era5_summer_grid_hac_sensitivity.png"
)

START_YEAR = 1977
END_YEAR = 2025

EXPECTED_YEARS = list(range(START_YEAR, END_YEAR + 1))

HAC_LAGS = [0, 1, 3, 5, 7]

ALPHA = 0.05


# ============================================================
# 2. BIGQUERY-ADATOK
# ============================================================

def load_data():
    """Betölti és ellenőrzi a teljes nyári rácsponti idősorokat."""

    if not SQL_FILE.is_file():
        raise FileNotFoundError(
            f"Hiányzik az SQL-fájl: {SQL_FILE}"
        )

    result = subprocess.run(
        [
            "bq",
            f"--project_id={PROJECT_ID}",
            "--location=EU",
            "query",
            "--use_legacy_sql=false",
            "--format=csv",
            "--max_rows=3000",
        ],
        input=SQL_FILE.read_text(encoding="utf-8"),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )

    if result.returncode != 0:
        raise RuntimeError(
            "BigQuery-hiba:\n"
            + result.stderr
            + "\n"
            + result.stdout
        )

    reader = csv.DictReader(
        io.StringIO(result.stdout.lstrip("\ufeff"))
    )

    required = {
        "year",
        "latitude",
        "longitude",
        "summer_temp_c",
        "summer_precip_mm",
    }

    if not reader.fieldnames or not required.issubset(
        reader.fieldnames
    ):
        raise ValueError(
            f"Hibás CSV-fejléc: {reader.fieldnames}"
        )

    grid = defaultdict(dict)
    total = 0

    for row in reader:
        year = int(row["year"])

        lat = float(row["latitude"])
        lon = float(row["longitude"])

        point = (
            round(lat, 8),
            round(lon, 8),
        )

        temperature = float(row["summer_temp_c"])
        precipitation = float(row["summer_precip_mm"])

        if not all(
            np.isfinite(value)
            for value in [
                lat,
                lon,
                temperature,
                precipitation,
            ]
        ):
            raise ValueError(
                f"Nem véges numerikus érték: {point}, {year}"
            )

        if precipitation < 0:
            raise ValueError(
                f"Negatív évszakos csapadék: {point}, {year}"
            )

        if year in grid[point]:
            raise ValueError(
                f"Duplikált rekord: {point}, {year}"
            )

        grid[point][year] = (
            temperature,
            precipitation,
        )

        total += 1

    if len(grid) != 50 or total != 2450:
        raise ValueError(
            f"50 rácspontot és 2450 rekordot vártunk. "
            f"Kapott: {len(grid)} rácspont, {total} rekord."
        )

    for point, years in grid.items():
        if sorted(years) != EXPECTED_YEARS:
            raise ValueError(
                f"Hiányos évlista: {point}"
            )

    print(
        f"Adatellenőrzés sikeres: "
        f"{len(grid)} rácspont, {total} rekord."
    )

    return grid


# ============================================================
# 3. REGRESSZIÓS MODELLEK
# ============================================================

def fit_models(grid):
    """Minden rácspontban egyszer illeszti az OLS-modellt."""

    years = np.asarray(
        EXPECTED_YEARS,
        dtype=float,
    )

    centered_years = years - years.mean()

    models = []

    for (lat, lon), values in sorted(grid.items()):

        temperatures = np.asarray(
            [values[year][0] for year in EXPECTED_YEARS],
            dtype=float,
        )

        precipitation = np.asarray(
            [values[year][1] for year in EXPECTED_YEARS],
            dtype=float,
        )

        # Regresszió:
        # csapadék = konstans + hőmérséklet + év

        X = sm.add_constant(
            np.column_stack([
                temperatures,
                centered_years,
            ])
        )

        model = sm.OLS(
            precipitation,
            X,
        ).fit()

        models.append({
            "latitude": lat,
            "longitude": lon,
            "model": model,
            "coefficient": float(model.params[1]),
        })

    return models


# ============================================================
# 4. HAC-ÉRZÉKENYSÉG
# ============================================================

def analyze_sensitivity(models):
    """
    Különböző HAC-késleltetésekkel vizsgálja
    a hőmérsékleti együttható szignifikanciáját.

    Minden késleltetésnél külön Holm-korrekciót végzünk
    az 50 rácspont tesztjére.
    """

    details = []
    summaries = []

    stability = {
        (item["latitude"], item["longitude"]): []
        for item in models
    }

    for lag in HAC_LAGS:

        lag_results = []

        for item in models:

            hac = item["model"].get_robustcov_results(
                cov_type="HAC",
                maxlags=lag,
                use_correction=True,
                use_t=True,
            )

            p_value = float(hac.pvalues[1])

            ci = np.asarray(
                hac.conf_int(alpha=ALPHA)
            )[1]

            if not all(
                np.isfinite(value)
                for value in [
                    p_value,
                    float(ci[0]),
                    float(ci[1]),
                ]
            ):
                raise ValueError(
                    "Érvénytelen statisztikai eredmény: "
                    f"HAC({lag}), "
                    f"{item['latitude']}, {item['longitude']}"
                )

            lag_results.append({
                "latitude": item["latitude"],
                "longitude": item["longitude"],
                "hac_lags": lag,
                "coefficient_mm_per_c": item["coefficient"],
                "ci_lower": float(ci[0]),
                "ci_upper": float(ci[1]),
                "raw_p": p_value,
            })

        # Holm-korrekció az adott késleltetés 50 tesztjére.

        significant, adjusted_p, _, _ = multipletests(
            [row["raw_p"] for row in lag_results],
            alpha=ALPHA,
            method="holm",
        )

        for row, is_significant, p_corrected in zip(
            lag_results,
            significant,
            adjusted_p,
        ):

            row["holm_p"] = float(p_corrected)

            row["significant_negative"] = bool(
                is_significant
                and row["coefficient_mm_per_c"] < 0
            )

            point = (
                row["latitude"],
                row["longitude"],
            )

            stability[point].append(
                row["significant_negative"]
            )

        negative_count = sum(
            row["coefficient_mm_per_c"] < 0
            for row in lag_results
        )

        significant_negative_count = sum(
            row["significant_negative"]
            for row in lag_results
        )

        significant_positive_count = sum(
            row["holm_p"] < ALPHA
            and row["coefficient_mm_per_c"] > 0
            for row in lag_results
        )

        summary = {
            "hac_lags": lag,
            "negative_coefficients": negative_count,
            "significant_negative_holm":
                significant_negative_count,
            "significant_positive_holm":
                significant_positive_count,
            "nonsignificant":
                len(lag_results)
                - significant_negative_count
                - significant_positive_count,
        }

        summaries.append(summary)
        details.extend(lag_results)

    stable_negative = sum(
        all(statuses)
        for statuses in stability.values()
    )

    return details, summaries, stable_negative


# ============================================================
# 5. CSV-FÁJLOK MENTÉSE
# ============================================================

def save_csv(details, summaries):
    """Elmenti a részletes és összesített eredményeket."""

    VALIDATION_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    with DETAIL_FILE.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=list(details[0]),
        )

        writer.writeheader()
        writer.writerows(details)

    with SUMMARY_FILE.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=list(summaries[0]),
        )

        writer.writeheader()
        writer.writerows(summaries)


# ============================================================
# 6. GRAFIKON
# ============================================================

def create_chart(summaries):
    """Ábrázolja a szignifikáns negatív rácspontok számát."""

    FIGURE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    lags = [
        row["hac_lags"]
        for row in summaries
    ]

    counts = [
        row["significant_negative_holm"]
        for row in summaries
    ]

    fig, ax = plt.subplots(
        figsize=(10, 5.5)
    )

    bars = ax.bar(
        [str(lag) for lag in lags],
        counts,
        width=0.65,
    )

    ax.bar_label(
        bars,
        padding=4,
        fontsize=11,
    )

    ax.axhline(
        46,
        linestyle="--",
        linewidth=1.3,
        color="gray",
        label="Korábbi HAC(3) eredmény: 46/50",
    )

    ax.set_ylim(0, 54)

    ax.set_xlabel(
        "Newey–West HAC-késleltetés (év)"
    )

    ax.set_ylabel(
        "Szignifikáns negatív rácspontok száma"
    )

    ax.set_title(
        "Dolomitok – nyári hőmérséklet és csapadék\n"
        "A rácsponti szignifikancia érzékenysége, 1977–2025"
    )

    ax.grid(
        axis="y",
        alpha=0.25,
    )

    ax.set_axisbelow(True)
    ax.legend()

    fig.tight_layout()

    fig.savefig(
        FIGURE_FILE,
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)


# ============================================================
# 7. FŐPROGRAM
# ============================================================

def main():
    """Lefuttatja a HAC-érzékenységi vizsgálatot."""

    print("=" * 74)
    print("ERA5 – NYÁRI KORRELÁCIÓK HAC-ÉRZÉKENYSÉGE")
    print("=" * 74)

    print("\nBigQuery-adatok lekérése...")

    grid = load_data()

    print("\nRegressziós modellek illesztése...")

    models = fit_models(grid)

    print("\nHAC-késleltetések összehasonlítása...")

    details, summaries, stable_negative = (
        analyze_sensitivity(models)
    )

    print("\nEREDMÉNYEK")
    print("-" * 74)

    print(
        f"{'HAC-lag':<10}"
        f"{'Negatív':<12}"
        f"{'Szign. negatív':<20}"
        f"{'Nem szign.':<12}"
    )

    for row in summaries:
        print(
            f"{row['hac_lags']:<10}"
            f"{row['negative_coefficients']:<12}"
            f"{row['significant_negative_holm']:<20}"
            f"{row['nonsignificant']:<12}"
        )

    print(
        "\nMind az öt beállítás mellett "
        "szignifikáns negatív rácspontok: "
        f"{stable_negative}/50"
    )

    hac3 = next(
        row for row in summaries
        if row["hac_lags"] == 3
    )

    if hac3["significant_negative_holm"] != 46:
        print(
            "\nFIGYELEM: a HAC(3) eredmény eltér "
            "a korábbi 46/50 értéktől!"
        )

    save_csv(details, summaries)
    create_chart(summaries)

    print("\nElkészült fájlok:")

    for path in [
        DETAIL_FILE,
        SUMMARY_FILE,
        FIGURE_FILE,
    ]:
        print(path.relative_to(ROOT))

    print("\nSikeres érzékenységi vizsgálat!")


if __name__ == "__main__":
    main()