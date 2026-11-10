#!/usr/bin/env python3

"""
DOLOMITOK ERA5 – 50 ÉVES CSAPADÉKTRENDELEMZÉS
=============================================

Időszak: 1976–2025

Feladatok:
    1. Éves csapadékadatok lekérése BigQueryből
    2. Az 50 rácspont teljességének ellenőrzése
    3. OLS lineáris regresszió
    4. Newey–West HAC(3) bizonytalanságbecslés
    5. Autokorreláció vizsgálata
    6. Éves csapadéktrend ábrázolása
    7. Csapadékanomáliák ábrázolása (1991–2020)
    8. CSV-eredmények mentése

Futtatás:
    python scripts/analyze_era5_precipitation_trend.py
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

from scipy.stats import t
from statsmodels.stats.stattools import durbin_watson


# ============================================================
# 1. KONFIGURÁCIÓ
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

PROJECT_ID = "dolomites-weather-thesis-2026"

SQL_FILE = (
    ROOT / "sql" / "15_annual_precipitation_timeseries.sql"
)

DATA_DIR = ROOT / "reports" / "data"
VALIDATION_DIR = ROOT / "reports" / "validation"
FIGURE_DIR = ROOT / "reports" / "figures"

START_YEAR = 1976
END_YEAR = 2025

BASELINE_START = 1991
BASELINE_END = 2020

HAC_LAGS = 3


# ============================================================
# 2. BIGQUERY-ADATOK LEKÉRÉSE
# ============================================================

def load_bigquery_data():
    """Betölti az 50 éves regionális csapadék-idősort."""

    if not SQL_FILE.exists():
        raise FileNotFoundError(
            f"Hiányzik az SQL-fájl: {SQL_FILE}"
        )

    sql = SQL_FILE.read_text(encoding="utf-8")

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
        "regional_precip_mm",
    }

    if not reader.fieldnames:
        raise ValueError("Üres BigQuery-válasz.")

    if not required.issubset(reader.fieldnames):
        raise ValueError(
            f"Hibás oszlopok: {reader.fieldnames}"
        )

    records = []

    for row in reader:
        year = int(row["year"])
        points = int(row["grid_points"])
        precipitation = float(row["regional_precip_mm"])

        if points != 50:
            raise ValueError(
                f"{year}: csak {points} rácspont található."
            )

        if not np.isfinite(precipitation):
            raise ValueError(
                f"{year}: érvénytelen csapadékérték."
            )

        if precipitation < 0:
            raise ValueError(
                f"{year}: negatív éves csapadékösszeg."
            )

        records.append((year, precipitation))

    records.sort(key=lambda item: item[0])

    years = np.array(
        [item[0] for item in records],
        dtype=int,
    )

    precipitation = np.array(
        [item[1] for item in records],
        dtype=float,
    )

    expected = list(range(START_YEAR, END_YEAR + 1))

    if years.tolist() != expected:
        raise ValueError(
            "Nem teljes az 1976–2025 közötti éves idősor."
        )

    return years, precipitation


# ============================================================
# 3. STATISZTIKAI ELEMZÉS
# ============================================================

def calculate_statistics(years, precipitation):
    """OLS és HAC(3) trendelemzést végez."""

    # Évszámok középre igazítása.
    x = years.astype(float) - years.mean()

    X = sm.add_constant(x)

    # Hagyományos lineáris regresszió.
    ols = sm.OLS(precipitation, X).fit()

    # HAC(3) robusztus kovarianciabecslés.
    hac = ols.get_robustcov_results(
        cov_type="HAC",
        maxlags=HAC_LAGS,
        use_correction=True,
        use_t=True,
    )

    # Trend mm/évtized egységben.
    trend = float(ols.params[1]) * 10

    ols_ci = np.asarray(
        ols.conf_int(alpha=0.05)
    )[1] * 10

    hac_ci = np.asarray(
        hac.conf_int(alpha=0.05)
    )[1] * 10

    residuals = np.asarray(ols.resid)

    lag1 = float(
        np.corrcoef(
            residuals[:-1],
            residuals[1:],
        )[0, 1]
    )

    dw = float(durbin_watson(residuals))

    # 1991–2020-as referencia-időszak.
    mask = (
        (years >= BASELINE_START)
        & (years <= BASELINE_END)
    )

    baseline_mean = float(
        precipitation[mask].mean()
    )

    # Eltérés a referenciaátlagtól.
    anomalies = precipitation - baseline_mean

    # Első és utolsó évtized összehasonlítása.
    first_decade = float(
        precipitation[
            (years >= 1976) & (years <= 1985)
        ].mean()
    )

    last_decade = float(
        precipitation[
            (years >= 2016) & (years <= 2025)
        ].mean()
    )

    return {
        "ols": ols,
        "hac": hac,
        "X": X,
        "trend": trend,
        "ols_ci": ols_ci,
        "hac_ci": hac_ci,
        "lag1": lag1,
        "dw": dw,
        "baseline_mean": baseline_mean,
        "anomalies": anomalies,
        "first_decade": first_decade,
        "last_decade": last_decade,
    }


# ============================================================
# 4. ÉVES CSV MENTÉSE
# ============================================================

def save_annual_data(years, precipitation, anomalies):
    """Elmenti az éves csapadékadatokat."""

    output = (
        DATA_DIR
        / "era5_regional_precipitation_1976_2025.csv"
    )

    with output.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.writer(file)

        writer.writerow([
            "year",
            "regional_precipitation_mm",
            "anomaly_1991_2020_mm",
        ])

        for year, precip, anomaly in zip(
            years,
            precipitation,
            anomalies,
        ):
            writer.writerow([
                int(year),
                f"{precip:.8f}",
                f"{anomaly:.8f}",
            ])

    return output


# ============================================================
# 5. STATISZTIKAI CSV MENTÉSE
# ============================================================

def save_statistics(stats):
    """Elmenti a statisztikai vizsgálat eredményeit."""

    output = (
        VALIDATION_DIR
        / "era5_regional_precipitation_trend_statistics.csv"
    )

    ols = stats["ols"]
    hac = stats["hac"]

    metrics = [
        ("trend_mm_per_decade", stats["trend"], "mm/évtized"),
        ("ols_ci95_lower", stats["ols_ci"][0], "mm/évtized"),
        ("ols_ci95_upper", stats["ols_ci"][1], "mm/évtized"),
        ("ols_p_value", float(ols.pvalues[1]), ""),
        ("hac_lags", HAC_LAGS, "év"),
        ("hac_ci95_lower", stats["hac_ci"][0], "mm/évtized"),
        ("hac_ci95_upper", stats["hac_ci"][1], "mm/évtized"),
        ("hac_p_value", float(hac.pvalues[1]), ""),
        ("r_squared", float(ols.rsquared), ""),
        ("lag1_autocorrelation", stats["lag1"], ""),
        ("durbin_watson", stats["dw"], ""),
        ("baseline_1991_2020_mm", stats["baseline_mean"], "mm"),
        ("first_decade_mean_mm", stats["first_decade"], "mm"),
        ("last_decade_mean_mm", stats["last_decade"], "mm"),
    ]

    with output.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.writer(file)

        writer.writerow(["metric", "value", "unit"])

        writer.writerows(metrics)

    return output


# ============================================================
# 6. ELSŐ GRAFIKON – ÉVES CSAPADÉKTREND
# ============================================================

def plot_precipitation_trend(years, precipitation, stats):
    """
    Éves csapadékösszegek és lineáris trend.

    A sáv a regressziós átlagtrend HAC(3) kovariancia-
    becslésén alapuló 95%-os konfidenciasávja,
    nem előrejelzési intervallum.
    """

    ols = stats["ols"]
    hac = stats["hac"]
    X = stats["X"]

    fitted = np.asarray(ols.fittedvalues)

    covariance = np.asarray(hac.cov_params())

    variance = np.einsum(
        "ij,jk,ik->i",
        X,
        covariance,
        X,
    )

    fit_se = np.sqrt(
        np.maximum(variance, 0)
    )

    critical = t.ppf(
        0.975,
        df=ols.df_resid,
    )

    lower = fitted - critical * fit_se
    upper = fitted + critical * fit_se

    fig, ax = plt.subplots(figsize=(12, 5.5))

    ax.plot(
        years,
        precipitation,
        marker="o",
        markersize=3.5,
        linewidth=1.2,
        label="Éves csapadékösszeg átlaga",
    )

    ax.plot(
        years,
        fitted,
        linestyle="--",
        linewidth=2,
        label=(
            f"Lineáris trend: "
            f"{stats['trend']:+.2f} mm/évtized"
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
        linewidth=1.3,
        color="gray",
        label="1991–2020 referenciaátlag",
    )

    ax.set_title(
        "Dolomitok – ERA5 éves csapadékösszeg (1976–2025)"
    )

    ax.set_xlabel("Év")
    ax.set_ylabel("Rácspontok éves csapadékösszegének átlaga (mm)")

    ax.grid(alpha=0.25)
    ax.legend(loc="best")

    fig.tight_layout()

    output = (
        FIGURE_DIR
        / "era5_precipitation_1976_2025_trend.png"
    )

    fig.savefig(output, dpi=200)
    plt.close(fig)

    return output


# ============================================================
# 7. MÁSODIK GRAFIKON – CSAPADÉKANOMÁLIÁK
# ============================================================

def plot_precipitation_anomalies(years, anomalies):
    """Csapadékanomáliák az 1991–2020-as átlaghoz képest."""

    fig, ax = plt.subplots(figsize=(12, 5.5))

    colors = [
        "steelblue" if value >= 0 else "darkorange"
        for value in anomalies
    ]

    ax.bar(
        years,
        anomalies,
        color=colors,
        width=0.85,
    )

    ax.axhline(
        0,
        color="black",
        linewidth=1,
    )

    ax.set_title(
        "Dolomitok – éves csapadékanomáliák (1976–2025)"
    )

    ax.set_xlabel("Év")

    ax.set_ylabel(
        "Eltérés az 1991–2020-as átlagtól (mm)"
    )

    ax.grid(
        axis="y",
        alpha=0.25,
    )

    from matplotlib.patches import Patch

    ax.legend(
        handles=[
            Patch(
                facecolor="steelblue",
                label="Átlag feletti csapadék",
            ),
            Patch(
                facecolor="darkorange",
                label="Átlag alatti csapadék",
            ),
        ],
        loc="best",
    )

    fig.tight_layout()

    output = (
        FIGURE_DIR
        / "era5_precipitation_1976_2025_anomalies.png"
    )

    fig.savefig(output, dpi=200)
    plt.close(fig)

    return output


# ============================================================
# 8. FŐPROGRAM
# ============================================================

def main():
    """Elvégzi a csapadékelemzést és elkészíti az ábrákat."""

    print("=" * 75)
    print("DOLOMITOK ERA5 – 50 ÉVES CSAPADÉKTRENDELEMZÉS")
    print("=" * 75)

    for directory in [
        DATA_DIR,
        VALIDATION_DIR,
        FIGURE_DIR,
    ]:
        directory.mkdir(parents=True, exist_ok=True)

    print("\nBigQuery-adatok lekérése...")

    years, precipitation = load_bigquery_data()

    print(f"Évek száma: {len(years)}")
    print(f"Átlagos éves csapadék: {precipitation.mean():.2f} mm")

    print("\nStatisztikai elemzés...")

    stats = calculate_statistics(years, precipitation)

    data_file = save_annual_data(
        years,
        precipitation,
        stats["anomalies"],
    )

    stats_file = save_statistics(stats)

    print("\nGrafikonok készítése...")

    trend_file = plot_precipitation_trend(
        years,
        precipitation,
        stats,
    )

    anomaly_file = plot_precipitation_anomalies(
        years,
        stats["anomalies"],
    )

    print("\n" + "=" * 75)
    print("EREDMÉNYEK")
    print("=" * 75)

    print(
        f"Csapadéktrend: "
        f"{stats['trend']:+.3f} mm/évtized"
    )

    print(
        f"OLS 95% CI: "
        f"[{stats['ols_ci'][0]:+.3f}; "
        f"{stats['ols_ci'][1]:+.3f}] mm/évtized"
    )

    print(
        f"HAC({HAC_LAGS}) 95% CI: "
        f"[{stats['hac_ci'][0]:+.3f}; "
        f"{stats['hac_ci'][1]:+.3f}] mm/évtized"
    )

    print(
        f"OLS p-érték: "
        f"{stats['ols'].pvalues[1]:.6f}"
    )

    print(
        f"HAC p-érték: "
        f"{stats['hac'].pvalues[1]:.6f}"
    )

    print(
        f"R²: {stats['ols'].rsquared:.4f}"
    )

    print(
        f"Lag-1 autokorreláció: "
        f"{stats['lag1']:+.4f}"
    )

    print(
        f"Durbin–Watson: {stats['dw']:.4f}"
    )

    print(
        f"1991–2020 referenciaátlag: "
        f"{stats['baseline_mean']:.2f} mm"
    )

    print(
        f"Első évtized átlaga: "
        f"{stats['first_decade']:.2f} mm"
    )

    print(
        f"Utolsó évtized átlaga: "
        f"{stats['last_decade']:.2f} mm"
    )

    print("\nElkészült fájlok:")

    for path in [
        trend_file,
        anomaly_file,
        data_file,
        stats_file,
    ]:
        print(path.relative_to(ROOT))

    print("\nA csapadékelemzés sikeresen befejeződött.")


if __name__ == "__main__":
    main()