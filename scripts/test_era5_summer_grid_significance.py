#!/usr/bin/env python3

"""
ERA5 – Nyári hőmérséklet–csapadék kapcsolat
rácspontonkénti statisztikai ellenőrzése.

Módszerek:
    - Detrendelt Pearson-korreláció
    - OLS: csapadék ~ hőmérséklet + év
    - Newey–West HAC(3) hibabecslés
    - Holm-korrekció 50 összehasonlításra

Időszak:
    1977–2025

Kimenet:
    reports/validation/
    era5_summer_grid_hac_holm_1977_2025.csv
"""

import csv
import io
import subprocess

from collections import defaultdict
from pathlib import Path

import numpy as np
import statsmodels.api as sm

from statsmodels.stats.multitest import multipletests


# ============================================================
# 1. KONFIGURÁCIÓ
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

PROJECT = "dolomites-weather-thesis-2026"

SQL_FILE = (
    ROOT
    / "sql"
    / "23_summer_grid_significance_timeseries.sql"
)

OUTPUT_FILE = (
    ROOT
    / "reports"
    / "validation"
    / "era5_summer_grid_hac_holm_1977_2025.csv"
)

YEARS = list(range(1977, 2026))


# ============================================================
# 2. BIGQUERY-ADATOK BETÖLTÉSE
# ============================================================

def load_data():
    """Lekéri és ellenőrzi a 2450 nyári rekordot."""

    sql = SQL_FILE.read_text(encoding="utf-8")

    command = [
        "bq",
        f"--project_id={PROJECT}",
        "--location=EU",
        "query",
        "--use_legacy_sql=false",
        "--format=csv",
        "--max_rows=3000",
    ]

    result = subprocess.run(
        command,
        input=sql,
        text=True,
        encoding="utf-8",
        capture_output=True,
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
        io.StringIO(
            result.stdout.lstrip("\ufeff")
        )
    )

    required = {
        "year",
        "latitude",
        "longitude",
        "summer_temp_c",
        "summer_precip_mm",
    }

    if (
        not reader.fieldnames
        or not required.issubset(reader.fieldnames)
    ):
        raise ValueError(
            f"Váratlan CSV-fejléc: {reader.fieldnames}"
        )

    grid = defaultdict(dict)

    count = 0

    for row in reader:

        year = int(row["year"])

        point = (
            round(float(row["latitude"]), 8),
            round(float(row["longitude"]), 8),
        )

        temp = float(row["summer_temp_c"])
        precip = float(row["summer_precip_mm"])

        if (
            not np.isfinite(temp)
            or not np.isfinite(precip)
            or precip < 0
        ):
            raise ValueError(
                f"Hibás meteorológiai érték: "
                f"{point}, {year}"
            )

        if year in grid[point]:
            raise ValueError(
                f"Duplikált rekord: {point}, {year}"
            )

        grid[point][year] = (temp, precip)

        count += 1

    if count != 2450 or len(grid) != 50:
        raise ValueError(
            "2450 rekordot és 50 rácspontot vártunk. "
            f"Kapott: {count} rekord, {len(grid)} rácspont."
        )

    for point, values in grid.items():

        if sorted(values) != YEARS:
            raise ValueError(
                f"Hiányos évlista: {point}"
            )

    return grid


# ============================================================
# 3. RÁCSPONTONKÉNTI STATISZTIKAI ELEMZÉS
# ============================================================

def analyze_grid(grid):
    """HAC(3) regressziót illeszt minden rácspontban."""

    years = np.asarray(YEARS, dtype=float)

    centered_years = years - years.mean()

    results = []

    for (lat, lon), values in sorted(grid.items()):

        temps = np.array(
            [values[y][0] for y in YEARS],
            dtype=float,
        )

        precips = np.array(
            [values[y][1] for y in YEARS],
            dtype=float,
        )

        # Regresszió: csapadék ~ hőmérséklet + év.
        # Az évszám kontrollváltozó.

        X = sm.add_constant(
            np.column_stack([
                temps,
                centered_years,
            ])
        )

        ols = sm.OLS(precips, X).fit()

        hac = ols.get_robustcov_results(
            cov_type="HAC",
            maxlags=3,
            use_correction=True,
            use_t=True,
        )

        ci = np.asarray(
            hac.conf_int(alpha=0.05)
        )[1]

        # Mindkét változó külön detrendelése.
        # Ezzel reprodukáljuk a korábbi
        # rácsponti Pearson-korrelációt.

        time_X = sm.add_constant(centered_years)

        temp_residuals = sm.OLS(
            temps,
            time_X,
        ).fit().resid

        precip_residuals = sm.OLS(
            precips,
            time_X,
        ).fit().resid

        detrended_r = float(
            np.corrcoef(
                temp_residuals,
                precip_residuals,
            )[0, 1]
        )

        if not np.isfinite(detrended_r):
            raise ValueError(
                f"Érvénytelen korreláció: {lat}, {lon}"
            )

        results.append({
            "latitude": lat,
            "longitude": lon,
            "years": len(YEARS),
            "detrended_pearson_r": detrended_r,
            "temperature_coefficient_mm_per_c":
                float(hac.params[1]),
            "hac_ci95_lower": float(ci[0]),
            "hac_ci95_upper": float(ci[1]),
            "hac_p_value": float(hac.pvalues[1]),
        })

    # Holm-korrekció az 50 külön tesztre.
    # Ez nem feltételezi a rácspontok függetlenségét.

    significant, adjusted, _, _ = multipletests(
        [
            row["hac_p_value"]
            for row in results
        ],
        alpha=0.05,
        method="holm",
    )

    for row, is_significant, corrected_p in zip(
        results,
        significant,
        adjusted,
    ):

        row["holm_p_value"] = float(corrected_p)

        row["significant_holm_005"] = bool(
            is_significant
        )

    return results


# ============================================================
# 4. EREDMÉNYEK MENTÉSE
# ============================================================

def save_results(results):
    """A teljes statisztikai táblázat mentése."""

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with OUTPUT_FILE.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=list(results[0]),
        )

        writer.writeheader()
        writer.writerows(results)


# ============================================================
# 5. FŐPROGRAM
# ============================================================

def main():
    """Statisztikai tesztek és összesítés."""

    print("=" * 74)
    print(
        "ERA5 – NYÁRI HŐMÉRSÉKLET–CSAPADÉK: "
        "RÁCSPONTI SZIGNIFIKANCIA"
    )
    print("=" * 74)

    print("\nBigQuery-adatok betöltése...")

    grid = load_data()

    print("2450 rekord és 50 teljes idősor ellenőrizve.")

    print("\nStatisztikai elemzés...")

    results = analyze_grid(grid)

    save_results(results)

    negative = [
        row
        for row in results
        if row["detrended_pearson_r"] < 0
    ]

    nominal_negative = [
        row
        for row in negative
        if row["hac_p_value"] < 0.05
    ]

    significant_negative = [
        row
        for row in negative
        if row["significant_holm_005"]
    ]

    print("\nEREDMÉNYEK")
    print("-" * 74)

    print(
        f"Rácspontok: {len(results)}"
    )

    print(
        "Megfigyelés/rácspont: 49 év"
    )

    print(
        "Negatív detrendelt korreláció: "
        f"{len(negative)}/50"
    )

    print(
        "Negatív kapcsolat, nyers HAC p < 0,05: "
        f"{len(nominal_negative)}/50"
    )

    print(
        "Negatív kapcsolat, Holm-korrigált p < 0,05: "
        f"{len(significant_negative)}/50"
    )

    # Az egyetlen pozitív rácspont külön vizsgálata.

    exceptional = [
        row
        for row in results
        if row["detrended_pearson_r"] > 0
    ]

    print("\nPOZITÍV KIVÉTEL")

    for row in exceptional:

        print(
            f"Koordináta: "
            f"{row['latitude']:.4f}° É, "
            f"{row['longitude']:.4f}° K"
        )

        print(
            "Detrendelt Pearson r: "
            f"{row['detrended_pearson_r']:+.4f}"
        )

        print(
            "Hőmérsékleti együttható: "
            f"{row['temperature_coefficient_mm_per_c']:+.2f} "
            "mm/°C"
        )

        print(
            "HAC(3) 95%-os intervallum: "
            f"[{row['hac_ci95_lower']:+.2f}; "
            f"{row['hac_ci95_upper']:+.2f}] mm/°C"
        )

        print(
            f"HAC p-érték: {row['hac_p_value']:.6g}"
        )

        print(
            f"Holm-korrigált p: "
            f"{row['holm_p_value']:.6g}"
        )

    print("\nElkészült fájl:")

    print(
        OUTPUT_FILE.relative_to(ROOT)
    )

    print("\nSikeres elemzés!")


if __name__ == "__main__":
    main()