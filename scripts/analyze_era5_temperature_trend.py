#!/usr/bin/env python3

"""
DOLOMITOK ERA5 – 50 ÉVES HŐMÉRSÉKLETI TRENDELEMZÉS
==================================================

Időszak:
    1976–2025

Forrás:
    BigQuery – éves ERA5 Gold Grid

Feladatok:
    1. Éves térségi átlaghőmérsékletek lekérése
    2. Lineáris regresszió (OLS)
    3. 95%-os konfidenciaintervallum
    4. Newey–West HAC(3) robusztus becslés
    5. Autokorreláció vizsgálata
    6. Hőmérsékleti trendgrafikon készítése
    7. Hőmérsékleti anomáliák ábrázolása
    8. Eredmények mentése CSV-be

Futtatás:
    python scripts/analyze_era5_temperature_trend.py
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
    ROOT / "sql" / "12_annual_temperature_timeseries.sql"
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
# 2. BIGQUERY ADATOK LEKÉRÉSE
# ============================================================

def load_from_bigquery():
    """
    Lekéri az éves regionális átlaghőmérsékleteket
    a BigQueryből a mentett SQL-fájl segítségével.
    """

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
            "BigQuery lekérdezési hiba:\n"
            + result.stderr
        )

    reader = csv.DictReader(
        io.StringIO(result.stdout.lstrip("\ufeff"))
    )

    required_columns = {
        "year",
        "regional_mean_temp_c",
    }

    if not reader.fieldnames:
        raise ValueError(
            "Üres BigQuery-válasz érkezett."
        )

    if not required_columns.issubset(reader.fieldnames):
        raise ValueError(
            f"Nem megfelelő oszlopok: {reader.fieldnames}"
        )

    rows = []

    for row in reader:
        rows.append(
            (
                int(row["year"]),
                float(row["regional_mean_temp_c"]),
            )
        )

    rows.sort(key=lambda item: item[0])

    years = np.array(
        [row[0] for row in rows],
        dtype=int,
    )

    temperatures = np.array(
        [row[1] for row in rows],
        dtype=float,
    )

    expected_years = list(
        range(START_YEAR, END_YEAR + 1)
    )

    if years.tolist() != expected_years:
        raise ValueError(
            "A BigQuery-adatok nem fedik le "
            "pontosan az 1976–2025 közötti időszakot."
        )

    if not np.all(np.isfinite(temperatures)):
        raise ValueError(
            "Hiányzó vagy érvénytelen hőmérsékleti érték."
        )

    return years, temperatures


# ============================================================
# 3. STATISZTIKAI ELEMZÉS
# ============================================================

def calculate_statistics(years, temperatures):
    """
    Kiszámítja a lineáris trendet és annak
    statisztikai bizonytalanságát.
    """

    # Az évszámok középre igazítása javítja
    # a regresszió numerikus stabilitását.

    x = years.astype(float) - years.mean()

    X = sm.add_constant(x)

    # Hagyományos legkisebb négyzetek módszere.

    ols = sm.OLS(temperatures, X).fit()

    # Newey–West HAC becslés:
    # heteroszkedaszticitás és bizonyos
    # időbeli autokorreláció figyelembevétele.

    hac = ols.get_robustcov_results(
        cov_type="HAC",
        maxlags=HAC_LAGS,
        use_correction=True,
        use_t=True,
    )

    # Évenkénti trend átváltása évtizedre.

    trend_per_decade = float(
        ols.params[1] * 10
    )

    # 95%-os konfidenciaintervallumok.

    ols_ci = np.asarray(
        ols.conf_int(alpha=0.05)
    )[1] * 10

    hac_ci = np.asarray(
        hac.conf_int(alpha=0.05)
    )[1] * 10

    # Maradékok elsőrendű autokorrelációja.

    residuals = np.asarray(ols.resid)

    lag1_correlation = float(
        np.corrcoef(
            residuals[:-1],
            residuals[1:],
        )[0, 1]
    )

    # Durbin–Watson statisztika.

    dw = float(
        durbin_watson(residuals)
    )

    # 1991–2020-as referencia-időszak.

    baseline_mask = (
        (years >= BASELINE_START)
        & (years <= BASELINE_END)
    )

    baseline_mean = float(
        temperatures[baseline_mask].mean()
    )

    # Éves hőmérsékleti anomáliák.

    anomalies = temperatures - baseline_mean

    return {
        "ols": ols,
        "hac": hac,
        "X": X,
        "trend_per_decade": trend_per_decade,
        "ols_ci": ols_ci,
        "hac_ci": hac_ci,
        "lag1_correlation": lag1_correlation,
        "durbin_watson": dw,
        "baseline_mean": baseline_mean,
        "anomalies": anomalies,
    }


# ============================================================
# 4. ÉVES ADATSOR MENTÉSE
# ============================================================

def save_temperature_data(
    years,
    temperatures,
    anomalies,
):
    """
    Elmenti az éves átlaghőmérsékleteket
    és az 1991–2020-as referencia szerinti anomáliákat.
    """

    output = (
        DATA_DIR
        / "era5_regional_temperature_1976_2025.csv"
    )

    with output.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.writer(file)

        writer.writerow([
            "year",
            "regional_mean_temp_c",
            "anomaly_1991_2020_c",
        ])

        for year, temperature, anomaly in zip(
            years,
            temperatures,
            anomalies,
        ):

            writer.writerow([
                int(year),
                f"{temperature:.8f}",
                f"{anomaly:.8f}",
            ])

    return output


# ============================================================
# 5. STATISZTIKAI EREDMÉNYEK MENTÉSE
# ============================================================

def save_statistics(stats):
    """
    Elmenti a regresszió és az autokorreláció
    fontosabb statisztikai mutatóit.
    """

    output = (
        VALIDATION_DIR
        / "era5_regional_temperature_trend_statistics.csv"
    )

    ols = stats["ols"]
    hac = stats["hac"]

    rows = [
        (
            "trend_c_per_decade",
            stats["trend_per_decade"],
            "°C/évtized",
        ),
        (
            "ols_ci95_lower",
            stats["ols_ci"][0],
            "°C/évtized",
        ),
        (
            "ols_ci95_upper",
            stats["ols_ci"][1],
            "°C/évtized",
        ),
        (
            "hac_lags",
            HAC_LAGS,
            "év",
        ),
        (
            "hac_ci95_lower",
            stats["hac_ci"][0],
            "°C/évtized",
        ),
        (
            "hac_ci95_upper",
            stats["hac_ci"][1],
            "°C/évtized",
        ),
        (
            "hac_p_value",
            float(hac.pvalues[1]),
            "",
        ),
        (
            "r_squared",
            float(ols.rsquared),
            "",
        ),
        (
            "residual_lag1_correlation",
            stats["lag1_correlation"],
            "",
        ),
        (
            "durbin_watson",
            stats["durbin_watson"],
            "",
        ),
        (
            "baseline_1991_2020_c",
            stats["baseline_mean"],
            "°C",
        ),
    ]

    with output.open(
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

        writer.writerows(rows)

    return output


# ============================================================
# 6. ELSŐ GRAFIKON – HŐMÉRSÉKLETI TREND
# ============================================================

def create_temperature_chart(
    years,
    temperatures,
    stats,
):
    """
    Éves átlaghőmérséklet, lineáris trend
    és HAC-alapú 95%-os konfidenciasáv.
    """

    ols = stats["ols"]
    hac = stats["hac"]
    X = stats["X"]

    fitted = np.asarray(
        ols.fittedvalues
    )

    # A becsült regressziós átlag
    # standard hibája a HAC kovarianciamátrixból.

    covariance = np.asarray(
        hac.cov_params()
    )

    fit_se = np.sqrt(
        np.einsum(
            "ij,jk,ik->i",
            X,
            covariance,
            X,
        )
    )

    critical = t.ppf(
        0.975,
        df=ols.df_resid,
    )

    lower = fitted - critical * fit_se
    upper = fitted + critical * fit_se

    fig, ax = plt.subplots(
        figsize=(12, 5.5)
    )

    ax.plot(
        years,
        temperatures,
        marker="o",
        markersize=3,
        linewidth=1.2,
        label="Éves átlaghőmérséklet",
    )

    ax.plot(
        years,
        fitted,
        linestyle="--",
        linewidth=2,
        label=(
            "Lineáris trend: "
            f"{stats['trend_per_decade']:+.4f} °C/évtized"
        ),
    )

    ax.fill_between(
        years,
        lower,
        upper,
        alpha=0.15,
        label="95%-os HAC konfidenciasáv",
    )

    ax.set_title(
        "Dolomitok – ERA5 éves átlaghőmérséklet (1976–2025)"
    )

    ax.set_xlabel("Év")
    ax.set_ylabel("Hőmérséklet (°C)")

    ax.grid(alpha=0.25)

    ax.legend()

    fig.tight_layout()

    output = (
        FIGURE_DIR
        / "era5_temperature_1976_2025_trend.png"
    )

    fig.savefig(
        output,
        dpi=200,
    )

    plt.close(fig)

    return output


# ============================================================
# 7. MÁSODIK GRAFIKON – HŐMÉRSÉKLETI ANOMÁLIÁK
# ============================================================

def create_anomaly_chart(
    years,
    anomalies,
):
    """
    Éves hőmérsékleti anomáliák
    az 1991–2020-as referenciaátlaghoz képest.
    """

    fig, ax = plt.subplots(
        figsize=(12, 5.5)
    )

    ax.bar(
        years,
        anomalies,
        width=0.85,
    )

    ax.axhline(
        0,
        linewidth=1,
    )

    ax.set_title(
        "Dolomitok – éves hőmérsékleti anomáliák (1976–2025)"
    )

    ax.set_xlabel("Év")

    ax.set_ylabel(
        "Eltérés az 1991–2020-as átlagtól (°C)"
    )

    ax.grid(
        axis="y",
        alpha=0.25,
    )

    fig.tight_layout()

    output = (
        FIGURE_DIR
        / "era5_temperature_1976_2025_anomalies.png"
    )

    fig.savefig(
        output,
        dpi=200,
    )

    plt.close(fig)

    return output


# ============================================================
# 8. FŐPROGRAM
# ============================================================

def main():
    """
    Teljes adatelemzési és vizualizációs folyamat.
    """

    print("=" * 75)
    print("ERA5 – 50 ÉVES HŐMÉRSÉKLETI TRENDELEMZÉS")
    print("=" * 75)

    # Kimeneti könyvtárak létrehozása.

    for directory in [
        DATA_DIR,
        VALIDATION_DIR,
        FIGURE_DIR,
    ]:
        directory.mkdir(
            parents=True,
            exist_ok=True,
        )

    print("\nBigQuery-adatok lekérése...")

    years, temperatures = load_from_bigquery()

    print(
        f"Betöltött évek: {len(years)}"
    )

    print("\nStatisztikai elemzés...")

    stats = calculate_statistics(
        years,
        temperatures,
    )

    print("\nCSV-fájlok készítése...")

    data_file = save_temperature_data(
        years,
        temperatures,
        stats["anomalies"],
    )

    stats_file = save_statistics(
        stats
    )

    print("\nGrafikonok készítése...")

    trend_file = create_temperature_chart(
        years,
        temperatures,
        stats,
    )

    anomaly_file = create_anomaly_chart(
        years,
        stats["anomalies"],
    )

    print("\n" + "=" * 75)
    print("EREDMÉNYEK")
    print("=" * 75)

    print(
        "Hőmérsékleti trend: "
        f"{stats['trend_per_decade']:+.4f} °C/évtized"
    )

    print(
        "OLS 95% CI: "
        f"[{stats['ols_ci'][0]:+.4f}; "
        f"{stats['ols_ci'][1]:+.4f}]"
    )

    print(
        f"HAC({HAC_LAGS}) 95% CI: "
        f"[{stats['hac_ci'][0]:+.4f}; "
        f"{stats['hac_ci'][1]:+.4f}]"
    )

    print(
        "HAC p-érték: "
        f"{stats['hac'].pvalues[1]:.6f}"
    )

    print(
        "R²: "
        f"{stats['ols'].rsquared:.4f}"
    )

    print(
        "Lag-1 autokorreláció: "
        f"{stats['lag1_correlation']:+.4f}"
    )

    print(
        "Durbin–Watson: "
        f"{stats['durbin_watson']:.4f}"
    )

    print(
        "1991–2020 referenciaátlag: "
        f"{stats['baseline_mean']:.4f} °C"
    )

    print("\nElkészült fájlok:")

    for path in [
        trend_file,
        anomaly_file,
        data_file,
        stats_file,
    ]:
        print(
            path.relative_to(ROOT)
        )

    print("\nAz elemzés sikeresen befejeződött.")


if __name__ == "__main__":
    main()