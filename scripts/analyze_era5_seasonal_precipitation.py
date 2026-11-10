
#!/usr/bin/env python3

"""
Dolomitok ERA5 – évszakos csapadékelemzés, 1977–2025.

Feladatok:
    - 196 évszakév-rekord lekérése BigQueryből
    - Évszakos csapadéktrendek kiszámítása
    - OLS és HAC(3) statisztikai elemzés
    - Holm-korrekció négy trendtesztre
    - Évszakos trendgrafikon készítése
    - Csapadékanomáliák ábrázolása
    - Eredmények mentése CSV-be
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

from matplotlib.patches import Patch
from statsmodels.stats.stattools import durbin_watson


# ============================================================
# 1. KONFIGURÁCIÓ
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

PROJECT = "dolomites-weather-thesis-2026"

SQL = (
    ROOT / "sql" / "19_seasonal_precipitation_timeseries.sql"
)

FIGURES = ROOT / "reports" / "figures"
DATA = ROOT / "reports" / "data"
VALIDATION = ROOT / "reports" / "validation"

YEARS = np.arange(1977, 2026)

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

LAGS = 3


# ============================================================
# 2. BIGQUERY-ADATOK LEKÉRÉSE
# ============================================================

def fetch_data():
    """Lekéri és ellenőrzi a 196 évszakév-rekordot."""

    if not SQL.is_file():
        raise FileNotFoundError(
            f"Hiányzó SQL-fájl: {SQL}"
        )

    result = subprocess.run(
        [
            "bq",
            f"--project_id={PROJECT}",
            "--location=EU",
            "query",
            "--use_legacy_sql=false",
            "--format=csv",
            "--max_rows=500",
        ],
        input=SQL.read_text(encoding="utf-8"),
        text=True,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )

    if result.returncode:
        raise RuntimeError(
            f"BigQuery-hiba:\n{result.stderr}"
        )

    reader = csv.DictReader(
        io.StringIO(result.stdout.lstrip("\ufeff"))
    )

    required = {
        "season_year",
        "season",
        "grid_points",
        "regional_precip_mm",
    }

    if (
        not reader.fieldnames
        or not required.issubset(reader.fieldnames)
    ):
        raise ValueError(
            f"Váratlan BigQuery-fejléc: {reader.fieldnames}"
        )

    data = {
        season: {}
        for season in SEASONS
    }

    count = 0

    for row in reader:
        year = int(row["season_year"])
        season = row["season"]
        points = int(row["grid_points"])
        amount = float(row["regional_precip_mm"])

        if (
            season not in data
            or year not in YEARS
            or points != 50
        ):
            raise ValueError(
                f"Hibás év/évszak/rácspont: {row}"
            )

        if not np.isfinite(amount) or amount < 0:
            raise ValueError(
                f"Érvénytelen csapadékérték: {row}"
            )

        if year in data[season]:
            raise ValueError(
                f"Duplikált évszak: {season}/{year}"
            )

        data[season][year] = amount
        count += 1

    if count != 196:
        raise ValueError(
            f"196 rekordot vártunk, érkezett: {count}"
        )

    for season, by_year in data.items():
        if set(by_year) != set(YEARS):
            raise ValueError(
                f"Hiányos évszakos idősor: {season}"
            )

    return data


# ============================================================
# 3. STATISZTIKAI ELEMZÉS
# ============================================================

def analyze(data):
    """OLS-trend, HAC(3) intervallum és Holm-korrekció."""

    output = {}

    x = YEARS.astype(float) - YEARS.mean()
    X = sm.add_constant(x)

    for season in SEASONS:

        amounts = np.array([
            data[season][int(year)]
            for year in YEARS
        ])

        model = sm.OLS(amounts, X).fit()

        hac = model.get_robustcov_results(
            cov_type="HAC",
            maxlags=LAGS,
            use_correction=True,
            use_t=True,
        )

        ci = np.asarray(
            hac.conf_int(alpha=0.05)
        )[1] * 10

        residuals = np.asarray(model.resid)

        baseline_mask = (
            (YEARS >= 1991)
            & (YEARS <= 2020)
        )

        baseline = float(
            amounts[baseline_mask].mean()
        )

        output[season] = {
            "amounts": amounts,
            "anomalies": amounts - baseline,
            "fitted_anomalies": (
                np.asarray(model.fittedvalues)
                - baseline
            ),
            "baseline_mm": baseline,
            "trend": float(model.params[1] * 10),
            "ci_lower": float(ci[0]),
            "ci_upper": float(ci[1]),
            "p": float(hac.pvalues[1]),
            "r2": float(model.rsquared),
            "lag1": float(
                np.corrcoef(
                    residuals[:-1],
                    residuals[1:],
                )[0, 1]
            ),
            "dw": float(
                durbin_watson(residuals)
            ),
        }

    # Holm-korrekció a négy évszakos trendtesztre.

    seasons = list(SEASONS)

    raw_p = np.array([
        output[season]["p"]
        for season in seasons
    ])

    order = np.argsort(raw_p)

    adjusted = np.zeros(len(raw_p))
    running = 0.0

    for rank, index in enumerate(order):

        candidate = min(
            1.0,
            (len(raw_p) - rank) * raw_p[index],
        )

        running = max(running, candidate)
        adjusted[index] = running

    for season, p_adjusted in zip(
        seasons,
        adjusted,
    ):
        output[season]["p_holm"] = float(
            p_adjusted
        )

    return output


# ============================================================
# 4. CSV-FÁJLOK MENTÉSE
# ============================================================

def save_csv(stats):
    """Elmenti az idősorokat és a regressziós statisztikákat."""

    for folder in [
        FIGURES,
        DATA,
        VALIDATION,
    ]:
        folder.mkdir(
            parents=True,
            exist_ok=True,
        )

    data_path = (
        DATA
        / "era5_seasonal_precipitation_1977_2025.csv"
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
            "regional_precip_mm",
            "anomaly_1991_2020_mm",
        ])

        for season in SEASONS:

            item = stats[season]

            for year, amount, anomaly in zip(
                YEARS,
                item["amounts"],
                item["anomalies"],
            ):
                writer.writerow([
                    int(year),
                    season,
                    f"{amount:.8f}",
                    f"{anomaly:.8f}",
                ])

    stats_path = (
        VALIDATION
        / "era5_seasonal_precipitation_statistics.csv"
    )

    with stats_path.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.writer(file)

        writer.writerow([
            "season",
            "years",
            "trend_mm_per_decade",
            "hac_ci95_lower",
            "hac_ci95_upper",
            "hac_p_value",
            "holm_p_value",
            "r_squared",
            "lag1_autocorrelation",
            "durbin_watson",
            "baseline_1991_2020_mm",
        ])

        for season in SEASONS:

            item = stats[season]

            writer.writerow([
                season,
                len(YEARS),
                item["trend"],
                item["ci_lower"],
                item["ci_upper"],
                item["p"],
                item["p_holm"],
                item["r2"],
                item["lag1"],
                item["dw"],
                item["baseline_mm"],
            ])

    return data_path, stats_path


# ============================================================
# 5. ELSŐ GRAFIKON – ÉVSZAKOS CSAPADÉKTRENDEK
# ============================================================

def plot_trends(stats):
    """Trendek és HAC(3) 95%-os konfidenciaintervallumok."""

    seasons = list(SEASONS)

    values = np.array([
        stats[s]["trend"]
        for s in seasons
    ])

    lower = np.array([
        stats[s]["ci_lower"]
        for s in seasons
    ])

    upper = np.array([
        stats[s]["ci_upper"]
        for s in seasons
    ])

    errors = np.vstack([
        values - lower,
        upper - values,
    ])

    positions = np.arange(4)

    fig, ax = plt.subplots(
        figsize=(11, 6)
    )

    ax.bar(
        positions,
        values,
        width=0.62,
        color=[
            COLORS[season]
            for season in seasons
        ],
        alpha=0.85,
    )

    ax.errorbar(
        positions,
        values,
        yerr=errors,
        fmt="none",
        ecolor="black",
        capsize=6,
    )

    ax.axhline(
        0,
        color="black",
        linewidth=1,
    )

    ax.set_xticks(
        positions,
        [
            SEASONS[season]
            for season in seasons
        ],
    )

    ax.set_ylabel(
        "Lineáris csapadéktrend (mm/évtized)"
    )

    ax.set_title(
        "Dolomitok – évszakos ERA5 csapadéktrendek\n"
        "1977–2025"
    )

    ax.grid(
        axis="y",
        alpha=0.25,
    )

    ax.set_axisbelow(True)

    for i, season in enumerate(seasons):

        top = max(values[i], upper[i])

        ax.annotate(
            f"{values[i]:+.2f}",
            (i, top),
            xytext=(0, 7),
            textcoords="offset points",
            ha="center",
            fontsize=10,
        )

    low = min(float(lower.min()), 0)
    high = max(float(upper.max()), 0)

    padding = max(
        (high - low) * 0.15,
        5,
    )

    ax.set_ylim(
        low - padding,
        high + padding,
    )

    fig.text(
        0.5,
        0.02,
        "Hibavonalak: HAC(3) 95%-os intervallumok. "
        "Szignifikanciadöntés: Holm-korrigált p-értékek.",
        ha="center",
        fontsize=9,
    )

    fig.tight_layout(
        rect=[0, 0.06, 1, 1]
    )

    output = (
        FIGURES
        / "era5_seasonal_precipitation_trends_1977_2025.png"
    )

    fig.savefig(
        output,
        dpi=200,
    )

    plt.close(fig)

    return output


# ============================================================
# 6. MÁSODIK GRAFIKON – CSAPADÉKANOMÁLIÁK
# ============================================================

def plot_anomalies(stats):
    """Négy évszak csapadékanomáliái, 1991–2020 referencia."""

    fig, axes = plt.subplots(
        2,
        2,
        figsize=(15, 9),
        sharex=True,
    )

    for ax, season in zip(
        axes.flat,
        SEASONS,
    ):

        item = stats[season]
        anomalies = item["anomalies"]

        bar_colors = [
            COLORS[season]
            if value >= 0
            else "#a1a1aa"
            for value in anomalies
        ]

        ax.bar(
            YEARS,
            anomalies,
            width=0.85,
            color=bar_colors,
            alpha=0.85,
        )

        ax.plot(
            YEARS,
            item["fitted_anomalies"],
            color="black",
            linestyle="--",
            linewidth=1.7,
        )

        ax.axhline(
            0,
            color="black",
            linewidth=0.8,
        )

        ax.set_title(
            f"{SEASONS[season]} – "
            f"{item['trend']:+.2f} mm/évtized"
        )

        ax.grid(
            axis="y",
            alpha=0.2,
        )

        ax.set_axisbelow(True)

    for row in axes:
        row[0].set_ylabel(
            "Csapadékanomália (mm)"
        )

    for ax in axes[1]:
        ax.set_xlabel("Év")

    axes[0, 0].legend(
        handles=[
            Patch(
                color=COLORS["DJF"],
                label="Átlag feletti",
            ),
            Patch(
                color="#a1a1aa",
                label="Átlag alatti",
            ),
        ],
        loc="upper left",
    )

    fig.suptitle(
        "Dolomitok – évszakos csapadékanomáliák\n"
        "1991–2020 referenciaidőszak | "
        "ERA5, 1977–2025",
        fontsize=15,
    )

    fig.tight_layout(
        rect=[0, 0, 1, 0.94]
    )

    output = (
        FIGURES
        / "era5_seasonal_precipitation_anomalies_1977_2025.png"
    )

    fig.savefig(
        output,
        dpi=200,
    )

    plt.close(fig)

    return output


# ============================================================
# 7. FŐPROGRAM
# ============================================================

def main():
    """Lefuttatja a teljes évszakos csapadékelemzést."""

    print("=" * 72)

    print(
        "DOLOMITOK ERA5 – ÉVSZAKOS CSAPADÉKTRENDEK"
    )

    print("=" * 72)

    print("\nBigQuery-adatok lekérése...")

    data = fetch_data()

    print(
        "Adatellenőrzés: "
        "49 év × 4 évszak = 196 rekord; "
        "minden évben 50 rácspont."
    )

    stats = analyze(data)

    print("\nÉvszakos statisztikák:")

    for season in SEASONS:

        item = stats[season]

        print(
            f"\n{SEASONS[season]} ({season}):"
        )

        print(
            f"  Trend: "
            f"{item['trend']:+.3f} mm/évtized"
        )

        print(
            "  HAC(3) 95% CI: "
            f"[{item['ci_lower']:+.3f}; "
            f"{item['ci_upper']:+.3f}]"
        )

        print(
            f"  HAC p-érték: {item['p']:.6g}"
        )

        print(
            f"  Holm-korrigált p: "
            f"{item['p_holm']:.6g}"
        )

        significant = (
            item["p_holm"] < 0.05
        )

        print(
            "  Szignifikáns (Holm): "
            f"{'IGEN' if significant else 'NEM'}"
        )

        print(
            f"  R²: {item['r2']:.4f}"
        )

        print(
            f"  Lag-1: {item['lag1']:+.4f}"
        )

        print(
            f"  Durbin–Watson: {item['dw']:.4f}"
        )

    data_csv, stats_csv = save_csv(stats)

    trend_png = plot_trends(stats)

    anomaly_png = plot_anomalies(stats)

    print("\nElkészült fájlok:")

    for path in [
        trend_png,
        anomaly_png,
        data_csv,
        stats_csv,
    ]:
        print(
            path.relative_to(ROOT)
        )

    print(
        "\nSikeres évszakos csapadékelemzés!"
    )


if __name__ == "__main__":
    main()