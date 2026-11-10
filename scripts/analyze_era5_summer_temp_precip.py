#!/usr/bin/env python3

"""
DOLOMITOK ERA5 – NYÁRI HŐMÉRSÉKLET ÉS CSAPADÉK KAPCSOLATA
========================================================

Időszak: 1977–2025, 49 nyár.

Feladatok:
    1. Nyári idősor lekérése BigQueryből
    2. Adatok teljességének ellenőrzése
    3. Eredeti Pearson-korreláció
    4. Lineáris időtrend eltávolítása mindkét idősorból
    5. Detrendelt Pearson-korreláció
    6. Évszámmal kontrollált lineáris regresszió
    7. Newey–West HAC(3) konfidenciaintervallum és p-érték
    8. Kétpaneles szórásdiagram
    9. CSV-eredmények mentése

A regressziós kapcsolat nem bizonyít oksági összefüggést.
"""

import csv
import io
import subprocess
from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import statsmodels.api as sm

from scipy.stats import pearsonr


# ============================================================
# 1. KONFIGURÁCIÓ
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

PROJECT = "dolomites-weather-thesis-2026"

SQL_PATH = (
    ROOT
    / "sql"
    / "21_summer_temperature_precipitation_timeseries.sql"
)

DATA_PATH = (
    ROOT
    / "reports"
    / "data"
    / "era5_summer_temp_precip_1977_2025.csv"
)

STATS_PATH = (
    ROOT
    / "reports"
    / "validation"
    / "era5_summer_temp_precip_statistics.csv"
)

FIGURE_PATH = (
    ROOT
    / "reports"
    / "figures"
    / "era5_summer_temperature_precipitation_relationship.png"
)

START_YEAR = 1977
END_YEAR = 2025

HAC_LAGS = 3


# ============================================================
# 2. BIGQUERY-ADATOK
# ============================================================

def load_data():
    """Lekéri az éves nyári hőmérséklet- és csapadékadatokat."""

    if not SQL_PATH.is_file():
        raise FileNotFoundError(
            f"Nem található az SQL-fájl: {SQL_PATH}"
        )

    command = [
        "bq",
        f"--project_id={PROJECT}",
        "--location=EU",
        "query",
        "--use_legacy_sql=false",
        "--format=csv",
        "--max_rows=100",
    ]

    result = subprocess.run(
        command,
        input=SQL_PATH.read_text(encoding="utf-8"),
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
        io.StringIO(result.stdout.lstrip("\ufeff"))
    )

    required = {
        "year",
        "grid_points",
        "mean_summer_temp_c",
        "mean_summer_precip_mm",
    }

    if not reader.fieldnames or not required.issubset(
        reader.fieldnames
    ):
        raise ValueError(
            f"Nem megfelelő BigQuery-oszlopok: {reader.fieldnames}"
        )

    records = []

    for row in reader:
        year = int(row["year"])
        points = int(row["grid_points"])
        temperature = float(row["mean_summer_temp_c"])
        precipitation = float(row["mean_summer_precip_mm"])

        if points != 50:
            raise ValueError(
                f"{year}: csak {points} rácspont szerepel."
            )

        if not np.isfinite(temperature):
            raise ValueError(
                f"{year}: érvénytelen hőmérséklet."
            )

        if not np.isfinite(precipitation) or precipitation < 0:
            raise ValueError(
                f"{year}: érvénytelen csapadékmennyiség."
            )

        records.append((year, temperature, precipitation))

    records.sort(key=lambda row: row[0])

    years = np.array(
        [row[0] for row in records],
        dtype=int,
    )

    temperatures = np.array(
        [row[1] for row in records],
        dtype=float,
    )

    precipitation = np.array(
        [row[2] for row in records],
        dtype=float,
    )

    expected = list(range(START_YEAR, END_YEAR + 1))

    if years.tolist() != expected:
        raise ValueError(
            "Nem teljes vagy duplikált az 1977–2025-ös idősor."
        )

    return years, temperatures, precipitation


# ============================================================
# 3. STATISZTIKAI ELEMZÉS
# ============================================================

def analyze(years, temperatures, precipitation):
    """
    Eredeti és detrendelt Pearson-korrelációt számol.

    A statisztikai következtetést a csapadék ~ hőmérséklet
    + év regresszió HAC(3) robusztus kovarianciájával
    is ellenőrzi.
    """

    raw_r, raw_p = pearsonr(
        temperatures,
        precipitation,
    )

    # Az évszámok középre igazítása.
    centered_years = years.astype(float) - years.mean()

    time_design = sm.add_constant(centered_years)

    # Az időtrend eltávolítása a két változóból.
    temp_time_model = sm.OLS(
        temperatures,
        time_design,
    ).fit()

    precip_time_model = sm.OLS(
        precipitation,
        time_design,
    ).fit()

    temp_residuals = np.asarray(
        temp_time_model.resid
    )

    precip_residuals = np.asarray(
        precip_time_model.resid
    )

    detrended_r = float(
        np.corrcoef(
            temp_residuals,
            precip_residuals,
        )[0, 1]
    )

    # Többváltozós modell: csapadék ~ hőmérséklet + év.
    # Az év hatásának kontrollálásával kapott hőmérsékleti
    # együttható megfelel a detrendelt változók
    # regressziós meredekségének.

    design = sm.add_constant(
        np.column_stack([
            temperatures,
            centered_years,
        ])
    )

    ols = sm.OLS(
        precipitation,
        design,
    ).fit()

    hac = ols.get_robustcov_results(
        cov_type="HAC",
        maxlags=HAC_LAGS,
        use_correction=True,
        use_t=True,
    )

    ci = np.asarray(
        hac.conf_int(alpha=0.05)
    )[1]

    return {
        "raw_r": float(raw_r),
        "raw_p": float(raw_p),
        "detrended_r": detrended_r,
        "temp_residuals": temp_residuals,
        "precip_residuals": precip_residuals,
        "coefficient": float(ols.params[1]),
        "ci_lower": float(ci[0]),
        "ci_upper": float(ci[1]),
        "hac_p": float(hac.pvalues[1]),
        "model_r2": float(ols.rsquared),
    }


# ============================================================
# 4. CSV-EREDMÉNYEK
# ============================================================

def save_results(years, temperatures, precipitation, stats):
    """Elmenti a nyári idősorokat és a statisztikákat."""

    DATA_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    STATS_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with DATA_PATH.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.writer(file)

        writer.writerow([
            "year",
            "summer_temperature_c",
            "summer_precipitation_mm",
            "detrended_temperature_c",
            "detrended_precipitation_mm",
        ])

        for year, temp, precip, temp_res, precip_res in zip(
            years,
            temperatures,
            precipitation,
            stats["temp_residuals"],
            stats["precip_residuals"],
        ):
            writer.writerow([
                int(year),
                f"{temp:.8f}",
                f"{precip:.8f}",
                f"{temp_res:.8f}",
                f"{precip_res:.8f}",
            ])

    metrics = [
        ("years", len(years), "év"),
        ("raw_pearson_r", stats["raw_r"], ""),
        ("raw_pearson_p", stats["raw_p"], ""),
        ("detrended_pearson_r", stats["detrended_r"], ""),
        (
            "temperature_coefficient_mm_per_c",
            stats["coefficient"],
            "mm/°C",
        ),
        (
            "hac_ci95_lower",
            stats["ci_lower"],
            "mm/°C",
        ),
        (
            "hac_ci95_upper",
            stats["ci_upper"],
            "mm/°C",
        ),
        ("hac_p_value", stats["hac_p"], ""),
        ("hac_lags", HAC_LAGS, "év"),
        ("full_model_r_squared", stats["model_r2"], ""),
    ]

    with STATS_PATH.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.writer(file)

        writer.writerow(["metric", "value", "unit"])
        writer.writerows(metrics)


# ============================================================
# 5. KÉTPANELES SZÓRÁSDIAGRAM
# ============================================================

def create_chart(temperatures, precipitation, stats):
    """Eredeti és detrendelt összefüggés ábrázolása."""

    FIGURE_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    fig, axes = plt.subplots(
        1,
        2,
        figsize=(14, 6),
    )

    datasets = [
        (
            axes[0],
            temperatures,
            precipitation,
            stats["raw_r"],
            "Eredeti idősorok",
            "Nyári átlaghőmérséklet (°C)",
            "Nyári csapadékösszeg (mm)",
        ),
        (
            axes[1],
            stats["temp_residuals"],
            stats["precip_residuals"],
            stats["detrended_r"],
            "Lineáris időtrend eltávolítása után",
            "Detrendelt hőmérséklet (°C)",
            "Detrendelt csapadék (mm)",
        ),
    ]

    for ax, x, y, correlation, title, xlabel, ylabel in datasets:

        ax.scatter(
            x,
            y,
            alpha=0.8,
            s=45,
        )

        slope, intercept = np.polyfit(
            x,
            y,
            1,
        )

        line_x = np.linspace(
            float(np.min(x)),
            float(np.max(x)),
            100,
        )

        line_y = slope * line_x + intercept

        ax.plot(
            line_x,
            line_y,
            linestyle="--",
            linewidth=2,
            label="Lineáris illesztés",
        )

        ax.set_title(
            f"{title}\nPearson r = {correlation:+.4f}"
        )

        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)

        ax.grid(alpha=0.25)
        ax.legend()

    fig.suptitle(
        "Dolomitok – nyári hőmérséklet és csapadék kapcsolata\n"
        "ERA5, 1977–2025 | 49 év, 50 rácspont átlaga",
        fontsize=15,
    )

    fig.tight_layout(
        rect=[0, 0, 1, 0.90]
    )

    fig.savefig(
        FIGURE_PATH,
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)


# ============================================================
# 6. FŐPROGRAM
# ============================================================

def main():
    """Teljes nyári hőmérséklet–csapadék elemzés."""

    print("=" * 72)
    print("DOLOMITOK ERA5 – NYÁRI HŐMÉRSÉKLET ÉS CSAPADÉK")
    print("=" * 72)

    print("\nBigQuery-adatok lekérése...")

    years, temperatures, precipitation = load_data()

    print(f"Évek száma: {len(years)}")

    stats = analyze(
        years,
        temperatures,
        precipitation,
    )

    print("\nEREDMÉNYEK")
    print("-" * 72)

    print(
        f"Eredeti Pearson r: {stats['raw_r']:+.4f}"
    )

    print(
        f"Eredeti Pearson p: {stats['raw_p']:.6g}"
    )

    print(
        f"Detrendelt Pearson r: "
        f"{stats['detrended_r']:+.4f}"
    )

    print(
        "Hőmérsékleti együttható az év kontrollálásával: "
        f"{stats['coefficient']:+.3f} mm/°C"
    )

    print(
        "HAC(3) 95%-os intervallum: "
        f"[{stats['ci_lower']:+.3f}; "
        f"{stats['ci_upper']:+.3f}] mm/°C"
    )

    print(
        f"HAC(3) p-érték: {stats['hac_p']:.6g}"
    )

    print(
        f"Teljes regressziós modell R²: "
        f"{stats['model_r2']:.4f}"
    )

    save_results(
        years,
        temperatures,
        precipitation,
        stats,
    )

    create_chart(
        temperatures,
        precipitation,
        stats,
    )

    print("\nElkészült fájlok:")

    print(DATA_PATH.relative_to(ROOT))
    print(STATS_PATH.relative_to(ROOT))
    print(FIGURE_PATH.relative_to(ROOT))

    print("\nSikeres elemzés!")


if __name__ == "__main__":
    main()