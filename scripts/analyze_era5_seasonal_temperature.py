#!/usr/bin/env python3

"""
DOLOMITOK ERA5 – ÉVSZAKOS HŐMÉRSÉKLETI TRENDEK
================================================

Időszak: 1977–2025

Feladatok:
    1. Évszakos hőmérsékleti idősorok lekérése BigQueryből
    2. Teljességellenőrzés: 49 év × 4 évszak
    3. OLS regresszió évszakonként
    4. Newey–West HAC(3) konfidenciaintervallumok
    5. Autokorreláció és Durbin–Watson vizsgálata
    6. Évszakos trendek összehasonlító ábrája
    7. Négy évszak hőmérsékleti anomáliái
    8. CSV-eredmények mentése

Futtatás:
    python scripts/analyze_era5_seasonal_temperature.py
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

from statsmodels.stats.stattools import durbin_watson


# ============================================================
# 1. KONFIGURÁCIÓ
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

PROJECT_ID = "dolomites-weather-thesis-2026"

SQL_FILE = (
    ROOT / "sql" / "17_seasonal_temperature_timeseries.sql"
)

FIGURE_DIR = ROOT / "reports" / "figures"
DATA_DIR = ROOT / "reports" / "data"
VALIDATION_DIR = ROOT / "reports" / "validation"

START_YEAR = 1977
END_YEAR = 2025

BASELINE_START = 1991
BASELINE_END = 2020

HAC_LAGS = 3

SEASONS = {
    "DJF": "Tél",
    "MAM": "Tavasz",
    "JJA": "Nyár",
    "SON": "Ősz",
}

COLORS = {
    "DJF": "#4472C4",
    "MAM": "#70AD47",
    "JJA": "#ED7D31",
    "SON": "#A66DD4",
}


# ============================================================
# 2. ADATOK LEKÉRÉSE
# ============================================================

def load_bigquery_data():
    """Lekéri és ellenőrzi a négy évszak éves idősorait."""

    if not SQL_FILE.exists():
        raise FileNotFoundError(
            f"Hiányzik az SQL-fájl: {SQL_FILE}"
        )

    sql = SQL_FILE.read_text(encoding="utf-8")

    result = subprocess.run(
        [
            "bq",
            f"--project_id={PROJECT_ID}",
            "--location=EU",
            "query",
            "--use_legacy_sql=false",
            "--format=csv",
            "--max_rows=250",
        ],
        input=sql,
        capture_output=True,
        text=True,
        encoding="utf-8",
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
        "season_year",
        "season",
        "grid_points",
        "regional_mean_temp_c",
    }

    if not reader.fieldnames or not required.issubset(
        reader.fieldnames
    ):
        raise ValueError(
            f"Nem megfelelő oszlopok: {reader.fieldnames}"
        )

    data = {season: {} for season in SEASONS}

    for row in reader:
        year = int(row["season_year"])
        season = row["season"]
        points = int(row["grid_points"])
        temperature = float(row["regional_mean_temp_c"])

        if season not in SEASONS:
            raise ValueError(f"Ismeretlen évszak: {season}")

        if points != 50:
            raise ValueError(
                f"{year}/{season}: {points} rácspont, 50 helyett."
            )

        if not np.isfinite(temperature):
            raise ValueError(
                f"{year}/{season}: érvénytelen hőmérséklet."
            )

        if year in data[season]:
            raise ValueError(
                f"Duplikált évszak: {year}/{season}"
            )

        data[season][year] = temperature

    expected_years = set(
        range(START_YEAR, END_YEAR + 1)
    )

    for season in SEASONS:
        if set(data[season]) != expected_years:
            raise ValueError(
                f"Hiányos évszakos idősor: {season}"
            )

    return data


# ============================================================
# 3. STATISZTIKAI ELEMZÉS
# ============================================================

def calculate_season_statistics(year_values):
    """OLS és HAC(3) elemzés egy évszakra."""

    years = np.array(
        sorted(year_values),
        dtype=int,
    )

    temperatures = np.array(
        [year_values[year] for year in years],
        dtype=float,
    )

    x = years.astype(float) - years.mean()
    X = sm.add_constant(x)

    ols = sm.OLS(temperatures, X).fit()

    hac = ols.get_robustcov_results(
        cov_type="HAC",
        maxlags=HAC_LAGS,
        use_correction=True,
        use_t=True,
    )

    trend = float(ols.params[1]) * 10

    ci = np.asarray(
        hac.conf_int(alpha=0.05)
    )[1] * 10

    baseline_mask = (
        (years >= BASELINE_START)
        & (years <= BASELINE_END)
    )

    baseline = float(
        temperatures[baseline_mask].mean()
    )

    anomalies = temperatures - baseline

    residuals = np.asarray(ols.resid)

    lag1 = float(
        np.corrcoef(
            residuals[:-1],
            residuals[1:],
        )[0, 1]
    )

    dw = float(durbin_watson(residuals))

    fitted_anomalies = (
        np.asarray(ols.fittedvalues) - baseline
    )

    return {
        "years": years,
        "temperatures": temperatures,
        "anomalies": anomalies,
        "fitted_anomalies": fitted_anomalies,
        "trend": trend,
        "ci_lower": float(ci[0]),
        "ci_upper": float(ci[1]),
        "p_value": float(hac.pvalues[1]),
        "r_squared": float(ols.rsquared),
        "lag1": lag1,
        "durbin_watson": dw,
        "baseline": baseline,
    }


# ============================================================
# 4. ELSŐ ÁBRA – ÉVSZAKOS TRENDEK
# ============================================================

def plot_seasonal_trends(statistics):
    """Összehasonlító oszlopdiagram HAC-intervallumokkal."""

    seasons = list(SEASONS)

    trends = np.array([
        statistics[s]["trend"] for s in seasons
    ])

    lower = np.array([
        statistics[s]["ci_lower"] for s in seasons
    ])

    upper = np.array([
        statistics[s]["ci_upper"] for s in seasons
    ])

    errors = np.vstack([
        trends - lower,
        upper - trends,
    ])

    positions = np.arange(len(seasons))

    fig, ax = plt.subplots(figsize=(10, 6))

    ax.bar(
        positions,
        trends,
        width=0.62,
        color=[COLORS[s] for s in seasons],
        alpha=0.85,
    )

    ax.errorbar(
        positions,
        trends,
        yerr=errors,
        fmt="none",
        ecolor="black",
        capsize=6,
        linewidth=1.5,
    )

    ax.axhline(
        0,
        color="black",
        linewidth=0.9,
    )

    ax.set_xticks(
        positions,
        [SEASONS[s] for s in seasons],
    )

    ax.set_ylabel("Felmelegedési trend (°C/évtized)")

    ax.set_title(
        "Dolomitok – évszakos hőmérsékleti trendek\n"
        "ERA5, 1977–2025"
    )

    ax.grid(axis="y", alpha=0.25)
    ax.set_axisbelow(True)

    for i, value in enumerate(trends):
        ax.annotate(
            f"{value:+.4f}",
            (positions[i], upper[i]),
            xytext=(0, 8),
            textcoords="offset points",
            ha="center",
            fontsize=10,
        )

    bottom = min(0, float(lower.min())) - 0.1
    top = max(0, float(upper.max())) + 0.18

    ax.set_ylim(bottom, top)

    fig.text(
        0.5,
        0.025,
        "Hibavonalak: HAC(3) 95%-os konfidenciaintervallum. "
        "Az évszakok közötti trendkülönbségeket "
        "külön nem teszteltük.",
        ha="center",
        fontsize=9,
    )

    fig.tight_layout(rect=[0, 0.065, 1, 1])

    output = (
        FIGURE_DIR
        / "era5_seasonal_temperature_trends_1977_2025.png"
    )

    fig.savefig(output, dpi=200)
    plt.close(fig)

    return output


# ============================================================
# 5. MÁSODIK ÁBRA – ÉVSZAKOS ANOMÁLIÁK
# ============================================================

def plot_seasonal_anomalies(statistics):
    """Négy panelen ábrázolja az évszakos anomáliákat."""

    fig, axes = plt.subplots(
        2,
        2,
        figsize=(14, 9),
        sharex=True,
        sharey=True,
    )

    for ax, season in zip(axes.flat, SEASONS):
        stats = statistics[season]

        years = stats["years"]
        anomalies = stats["anomalies"]

        ax.bar(
            years,
            anomalies,
            color=COLORS[season],
            width=0.85,
            alpha=0.75,
            label="Éves anomália",
        )

        ax.plot(
            years,
            stats["fitted_anomalies"],
            color="black",
            linestyle="--",
            linewidth=1.8,
            label="Lineáris trend",
        )

        ax.axhline(
            0,
            color="gray",
            linewidth=1,
        )

        ax.set_title(
            f"{SEASONS[season]} – "
            f"{stats['trend']:+.4f} °C/évtized"
        )

        ax.grid(axis="y", alpha=0.2)
        ax.set_axisbelow(True)

    axes[0, 0].set_ylabel(
        "Hőmérsékleti anomália (°C)"
    )

    axes[1, 0].set_ylabel(
        "Hőmérsékleti anomália (°C)"
    )

    axes[1, 0].set_xlabel("Év")
    axes[1, 1].set_xlabel("Év")

    axes[0, 0].legend(loc="upper left")

    fig.suptitle(
        "Dolomitok – évszakos hőmérsékleti anomáliák\n"
        "1991–2020 referenciaidőszak | ERA5, 1977–2025",
        fontsize=15,
    )

    fig.tight_layout(rect=[0, 0, 1, 0.94])

    output = (
        FIGURE_DIR
        / "era5_seasonal_temperature_anomalies_1977_2025.png"
    )

    fig.savefig(output, dpi=200)
    plt.close(fig)

    return output


# ============================================================
# 6. CSV-K MENTÉSE
# ============================================================

def save_results(statistics):
    """Elmenti az idősorokat és a statisztikai eredményeket."""

    data_path = (
        DATA_DIR
        / "era5_seasonal_temperature_1977_2025.csv"
    )

    stats_path = (
        VALIDATION_DIR
        / "era5_seasonal_temperature_statistics.csv"
    )

    with data_path.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.writer(file)

        writer.writerow([
            "season_year",
            "season",
            "regional_mean_temp_c",
            "anomaly_1991_2020_c",
        ])

        for season in SEASONS:
            stats = statistics[season]

            for year, temp, anomaly in zip(
                stats["years"],
                stats["temperatures"],
                stats["anomalies"],
            ):
                writer.writerow([
                    int(year),
                    season,
                    float(temp),
                    float(anomaly),
                ])

    with stats_path.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.writer(file)

        writer.writerow([
            "season",
            "years",
            "trend_c_per_decade",
            "hac_ci95_lower",
            "hac_ci95_upper",
            "hac_p_value",
            "r_squared",
            "lag1_autocorrelation",
            "durbin_watson",
            "baseline_1991_2020_c",
        ])

        for season in SEASONS:
            stats = statistics[season]

            writer.writerow([
                season,
                len(stats["years"]),
                stats["trend"],
                stats["ci_lower"],
                stats["ci_upper"],
                stats["p_value"],
                stats["r_squared"],
                stats["lag1"],
                stats["durbin_watson"],
                stats["baseline"],
            ])

    return data_path, stats_path


# ============================================================
# 7. FŐPROGRAM
# ============================================================

def main():
    """Elkészíti az évszakos elemzést és a grafikonokat."""

    print("=" * 72)
    print("DOLOMITOK ERA5 – ÉVSZAKOS HŐMÉRSÉKLETI TRENDEK")
    print("=" * 72)

    for directory in [
        FIGURE_DIR,
        DATA_DIR,
        VALIDATION_DIR,
    ]:
        directory.mkdir(parents=True, exist_ok=True)

    print("\nBigQuery-adatok lekérése...")

    data = load_bigquery_data()

    statistics = {}

    print("\nÉvszakos regressziók:")

    for season, values in data.items():
        stats = calculate_season_statistics(values)
        statistics[season] = stats

        print(
            f"\n{SEASONS[season]} ({season}):"
        )

        print(
            f"  Trend: {stats['trend']:+.4f} °C/évtized"
        )

        print(
            "  HAC(3) 95% CI: "
            f"[{stats['ci_lower']:+.4f}; "
            f"{stats['ci_upper']:+.4f}]"
        )

        print(
            f"  HAC p-érték: {stats['p_value']:.6g}"
        )

        print(
            f"  R²: {stats['r_squared']:.4f}"
        )

        print(
            f"  Lag-1 autokorreláció: {stats['lag1']:+.4f}"
        )

        print(
            f"  Durbin–Watson: {stats['durbin_watson']:.4f}"
        )

    print("\nGrafikonok készítése...")

    trend_chart = plot_seasonal_trends(statistics)

    anomaly_chart = plot_seasonal_anomalies(statistics)

    data_csv, stats_csv = save_results(statistics)

    print("\nElkészült fájlok:")

    for path in [
        trend_chart,
        anomaly_chart,
        data_csv,
        stats_csv,
    ]:
        print(path.relative_to(ROOT))

    print("\nSikeres évszakos elemzés!")


if __name__ == "__main__":
    main()