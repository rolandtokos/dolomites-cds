#!/usr/bin/env python3

"""
DOLOMITOK ERA5 – SZÉLSŐSÉGESEN MELEG NAPOK
==========================================

Időszak: 1976–2025
Referencia: 1991–2020

Feladatok:
    1. Éves extrémmelegnap-adatok lekérése BigQueryből
    2. Adatok teljességének ellenőrzése
    3. OLS lineáris regresszió
    4. HAC(3) konfidenciaintervallum és p-érték
    5. Első és utolsó évtized összehasonlítása
    6. Két PNG-ábra készítése
    7. CSV-eredmények mentése

A kód nem módosít BigQuery-táblákat.
"""

import csv
import io
import calendar
import subprocess
from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import statsmodels.api as sm

from scipy.stats import t


# ============================================================
# 1. KONFIGURÁCIÓ
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

PROJECT = "dolomites-weather-thesis-2026"

SQL_FILE = (
    ROOT / "sql" / "25_extreme_hot_days_timeseries.sql"
)

DATA_FILE = (
    ROOT / "reports" / "data"
    / "era5_extreme_hot_days_1976_2025.csv"
)

STATS_FILE = (
    ROOT / "reports" / "validation"
    / "era5_extreme_hot_days_statistics.csv"
)

TREND_FIGURE = (
    ROOT / "reports" / "figures"
    / "era5_extreme_hot_days_trend_1976_2025.png"
)

DECADES_FIGURE = (
    ROOT / "reports" / "figures"
    / "era5_extreme_hot_days_decades.png"
)

HAC_LAGS = 3

START_YEAR = 1976
END_YEAR = 2025


# ============================================================
# 2. BIGQUERY-ADATOK BETÖLTÉSE
# ============================================================

def load_data():
    """Betölti és ellenőrzi az 50 éves idősorunkat."""

    if not SQL_FILE.is_file():
        raise FileNotFoundError(
            f"Hiányzik az SQL-fájl: {SQL_FILE}"
        )

    result = subprocess.run(
        [
            "bq",
            f"--project_id={PROJECT}",
            "--location=EU",
            "query",
            "--use_legacy_sql=false",
            "--format=csv",
            "--max_rows=100",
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
        "grid_points",
        "source_daily_records",
        "mean_hot_days_per_grid",
    }

    if not reader.fieldnames or not required.issubset(
        reader.fieldnames
    ):
        raise ValueError(
            f"Váratlan BigQuery-fejléc: {reader.fieldnames}"
        )

    rows = []

    for row in reader:
        year = int(row["year"])
        points = int(row["grid_points"])
        records = int(row["source_daily_records"])
        hot_days = float(row["mean_hot_days_per_grid"])

        expected_days = (
            366 if calendar.isleap(year) else 365
        )

        if points != 50:
            raise ValueError(
                f"{year}: nem 50 rácspont található."
            )

        if records != expected_days * 50:
            raise ValueError(
                f"{year}: hibás napi rekordszám: {records}"
            )

        if not np.isfinite(hot_days):
            raise ValueError(
                f"{year}: érvénytelen extrémmelegnap-szám."
            )

        if not 0 <= hot_days <= expected_days:
            raise ValueError(
                f"{year}: értelmezhetetlen napérték: {hot_days}"
            )

        rows.append((year, hot_days, records))

    rows.sort(key=lambda row: row[0])

    years = np.array(
        [row[0] for row in rows],
        dtype=int,
    )

    hot_days = np.array(
        [row[1] for row in rows],
        dtype=float,
    )

    expected_years = list(
        range(START_YEAR, END_YEAR + 1)
    )

    if years.tolist() != expected_years:
        raise ValueError(
            "Nem teljes vagy duplikált az 50 éves idősor."
        )

    total_records = sum(
        row[2] for row in rows
    )

    if total_records != 913150:
        raise ValueError(
            f"Hibás összes rekordszám: {total_records}"
        )

    print(
        "Adatellenőrzés sikeres: "
        "50 év, 50 rácspont, 913150 napi rekord."
    )

    return years, hot_days


# ============================================================
# 3. STATISZTIKAI VIZSGÁLAT
# ============================================================

def analyze(years, hot_days):
    """OLS és Newey–West HAC(3) trendelemzés."""

    x = years.astype(float) - years.mean()
    X = sm.add_constant(x)

    ols = sm.OLS(hot_days, X).fit()

    hac = ols.get_robustcov_results(
        cov_type="HAC",
        maxlags=HAC_LAGS,
        use_correction=True,
        use_t=True,
    )

    ci = np.asarray(
        hac.conf_int(alpha=0.05)
    )[1] * 10

    first_mask = (
        (years >= 1976)
        & (years <= 1985)
    )

    last_mask = (
        (years >= 2016)
        & (years <= 2025)
    )

    baseline_mask = (
        (years >= 1991)
        & (years <= 2020)
    )

    first_mean = float(
        hot_days[first_mask].mean()
    )

    last_mean = float(
        hot_days[last_mask].mean()
    )

    baseline_mean = float(
        hot_days[baseline_mask].mean()
    )

    residuals = np.asarray(ols.resid)

    lag1 = float(
        np.corrcoef(
            residuals[:-1],
            residuals[1:],
        )[0, 1]
    )

    return {
        "ols": ols,
        "hac": hac,
        "X": X,
        "trend": float(ols.params[1] * 10),
        "ci_lower": float(ci[0]),
        "ci_upper": float(ci[1]),
        "p_value": float(hac.pvalues[1]),
        "r_squared": float(ols.rsquared),
        "lag1": lag1,
        "first_mean": first_mean,
        "last_mean": last_mean,
        "baseline_mean": baseline_mean,
        "difference": last_mean - first_mean,
    }


# ============================================================
# 4. ELSŐ ÁBRA – 50 ÉVES IDŐSOR
# ============================================================

def plot_trend(years, hot_days, stats):
    """Extrémmeleg napok és regressziós trend ábrázolása."""

    TREND_FIGURE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    ols = stats["ols"]
    hac = stats["hac"]
    X = stats["X"]

    fitted = np.asarray(ols.fittedvalues)

    covariance = np.asarray(
        hac.cov_params()
    )

    variance = np.einsum(
        "ij,jk,ik->i",
        X,
        covariance,
        X,
    )

    se = np.sqrt(
        np.maximum(variance, 0)
    )

    critical = t.ppf(
        0.975,
        df=ols.df_resid,
    )

    lower = fitted - critical * se
    upper = fitted + critical * se

    fig, ax = plt.subplots(
        figsize=(12, 6)
    )

    ax.plot(
        years,
        hot_days,
        marker="o",
        markersize=3.5,
        linewidth=1.3,
        label="Extrémmeleg napok éves átlaga",
    )

    ax.plot(
        years,
        fitted,
        linestyle="--",
        linewidth=2,
        label=(
            f"Lineáris trend: "
            f"{stats['trend']:+.3f} nap/évtized"
        ),
    )

    ax.fill_between(
        years,
        lower,
        upper,
        alpha=0.15,
        label="95%-os HAC(3) konfidenciasáv",
    )

    ax.axhline(
        stats["baseline_mean"],
        linestyle=":",
        color="gray",
        label="1991–2020 referenciaátlag",
    )

    ax.set_title(
        "Dolomitok – szélsőségesen meleg napok\n"
        "ERA5, 1976–2025"
    )

    ax.set_xlabel("Év")
    ax.set_ylabel(
        "Extrémmeleg napok száma "
        "(nap/év/rácspont)"
    )

    ax.set_ylim(
        bottom=0
    )

    ax.grid(alpha=0.25)
    ax.legend()

    fig.tight_layout()

    fig.savefig(
        TREND_FIGURE,
        dpi=200,
    )

    plt.close(fig)


# ============================================================
# 5. MÁSODIK ÁBRA – ÉVTIZEDEK ÖSSZEHASONLÍTÁSA
# ============================================================

def plot_decades(stats):
    """Első és utolsó évtized leíró összehasonlítása."""

    DECADES_FIGURE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    values = [
        stats["first_mean"],
        stats["last_mean"],
    ]

    labels = [
        "1976–1985",
        "2016–2025",
    ]

    fig, ax = plt.subplots(
        figsize=(8.5, 5.5)
    )

    bars = ax.bar(
        labels,
        values,
        width=0.5,
    )

    ax.bar_label(
        bars,
        fmt="%.2f",
        padding=5,
        fontsize=12,
    )

    ax.set_ylabel(
        "Extrémmeleg napok száma "
        "(nap/év/rácspont)"
    )

    ax.set_title(
        "Dolomitok – extrémmeleg napok gyakorisága\n"
        "Az első és az utolsó évtized összehasonlítása"
    )

    ax.set_ylim(
        0,
        max(values) * 1.25,
    )

    ax.grid(
        axis="y",
        alpha=0.2,
    )

    ax.set_axisbelow(True)

    fig.text(
        0.5,
        0.02,
        "Küszöb: 1991–2020 havi 95. percentilis, "
        "rácspontonként.",
        ha="center",
        fontsize=9,
    )

    fig.tight_layout(
        rect=[0, 0.06, 1, 1]
    )

    fig.savefig(
        DECADES_FIGURE,
        dpi=200,
    )

    plt.close(fig)


# ============================================================
# 6. CSV-FÁJLOK
# ============================================================

def save_results(years, hot_days, stats):
    """Éves adatok és statisztikák mentése."""

    DATA_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    STATS_FILE.parent.mkdir(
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
            "year",
            "mean_extreme_hot_days_per_grid",
        ])

        for year, count in zip(
            years,
            hot_days,
        ):
            writer.writerow([
                int(year),
                f"{count:.6f}",
            ])

    metrics = [
        ("years", len(years), "év"),
        ("trend_days_per_decade", stats["trend"], "nap/évtized"),
        ("hac_ci95_lower", stats["ci_lower"], "nap/évtized"),
        ("hac_ci95_upper", stats["ci_upper"], "nap/évtized"),
        ("hac_p_value", stats["p_value"], ""),
        ("r_squared", stats["r_squared"], ""),
        ("lag1_autocorrelation", stats["lag1"], ""),
        ("first_decade_mean", stats["first_mean"], "nap/év"),
        ("last_decade_mean", stats["last_mean"], "nap/év"),
        ("decade_difference", stats["difference"], "nap/év"),
        ("baseline_1991_2020", stats["baseline_mean"], "nap/év"),
    ]

    with STATS_FILE.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.writer(file)

        writer.writerow([
            "metric",
            "value",
            "unit",
        ])

        writer.writerows(metrics)


# ============================================================
# 7. FŐPROGRAM
# ============================================================

def main():
    """Teljes elemzés és grafikonkészítés."""

    print("=" * 72)
    print("ERA5 – SZÉLSŐSÉGESEN MELEG NAPOK, 1976–2025")
    print("=" * 72)

    print("\nBigQuery-adatok lekérése...")

    years, hot_days = load_data()

    print("\nStatisztikai elemzés...")

    stats = analyze(years, hot_days)

    print("\nGrafikonok készítése...")

    plot_trend(years, hot_days, stats)
    plot_decades(stats)

    save_results(years, hot_days, stats)

    print("\nEREDMÉNYEK")
    print("-" * 72)

    print(
        f"Trend: {stats['trend']:+.3f} nap/évtized"
    )

    print(
        "HAC(3) 95% CI: "
        f"[{stats['ci_lower']:+.3f}; "
        f"{stats['ci_upper']:+.3f}] nap/évtized"
    )

    print(
        f"HAC(3) p-érték: {stats['p_value']:.6g}"
    )

    print(
        f"R²: {stats['r_squared']:.4f}"
    )

    print(
        f"Lag-1 autokorreláció: {stats['lag1']:+.4f}"
    )

    print(
        f"Első évtized: {stats['first_mean']:.2f} nap"
    )

    print(
        f"Utolsó évtized: {stats['last_mean']:.2f} nap"
    )

    print(
        f"Különbség: {stats['difference']:+.2f} nap"
    )

    print(
        f"Referenciaátlag: "
        f"{stats['baseline_mean']:.2f} nap"
    )

    print("\nElkészült fájlok:")

    for path in [
        TREND_FIGURE,
        DECADES_FIGURE,
        DATA_FILE,
        STATS_FILE,
    ]:
        print(path.relative_to(ROOT))

    print("\nSikeres elemzés!")


if __name__ == "__main__":
    main()