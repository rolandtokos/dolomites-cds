#!/usr/bin/env python3

"""
DOLOMITOK ERA5 – NYÁRI HŐHULLÁMOK TRENDELEMZÉSE
=================================================

Időszak: 1976–2025

Módszerek:
    - Éves hőhullámesemények és hőhullámos napok
    - OLS lineáris regresszió
    - Newey–West HAC(3) konfidenciaintervallum
    - Első és utolsó évtized összehasonlítása
    - Két PNG-ábra és CSV-eredmények

A script kizárólag olvassa a BigQuery-adatokat.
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


# ============================================================
# 1. KONFIGURÁCIÓ
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

PROJECT = "dolomites-weather-thesis-2026"

SQL_FILE = ROOT / "sql" / "27_summer_heatwave_timeseries.sql"

DATA_FILE = (
    ROOT / "reports" / "data"
    / "era5_summer_heatwaves_1976_2025.csv"
)

STATS_FILE = (
    ROOT / "reports" / "validation"
    / "era5_summer_heatwave_statistics.csv"
)

TREND_FIGURE = (
    ROOT / "reports" / "figures"
    / "era5_summer_heatwave_trends_1976_2025.png"
)

DECADE_FIGURE = (
    ROOT / "reports" / "figures"
    / "era5_summer_heatwave_decades_1976_2025.png"
)

START_YEAR = 1976
END_YEAR = 2025
HAC_LAGS = 3


# ============================================================
# 2. BIGQUERY-ADATOK BETÖLTÉSE
# ============================================================

def load_data():
    """Lekéri és ellenőrzi az 50 éves idősorokat."""

    if not SQL_FILE.is_file():
        raise FileNotFoundError(
            f"Hiányzó SQL-fájl: {SQL_FILE}"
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
        "source_summer_records",
        "mean_events_per_grid",
        "mean_heatwave_days_per_grid",
        "longest_event_any_grid",
    }

    if not reader.fieldnames or not required.issubset(
        reader.fieldnames
    ):
        raise ValueError(
            f"Hibás BigQuery-fejléc: {reader.fieldnames}"
        )

    rows = []

    for row in reader:
        year = int(row["year"])
        points = int(row["grid_points"])
        source = int(row["source_summer_records"])

        events = float(row["mean_events_per_grid"])
        days = float(row["mean_heatwave_days_per_grid"])
        longest = int(row["longest_event_any_grid"])

        if points != 50 or source != 4600:
            raise ValueError(
                f"{year}: hibás rácspont- vagy rekordszám."
            )

        if not all(np.isfinite(v) for v in [events, days]):
            raise ValueError(
                f"{year}: érvénytelen numerikus érték."
            )

        if events < 0 or days < 0:
            raise ValueError(
                f"{year}: negatív esemény- vagy napszám."
            )

        if days + 1e-8 < 3 * events:
            raise ValueError(
                f"{year}: a hőhullámnapok száma túl alacsony."
            )

        if not 0 <= longest <= 92:
            raise ValueError(
                f"{year}: érvénytelen maximális időtartam."
            )

        rows.append((year, events, days, longest))

    rows.sort(key=lambda item: item[0])

    years = np.array([row[0] for row in rows], dtype=int)

    if years.tolist() != list(
        range(START_YEAR, END_YEAR + 1)
    ):
        raise ValueError(
            "Hiányos vagy duplikált 50 éves idősor."
        )

    events = np.array([row[1] for row in rows])
    days = np.array([row[2] for row in rows])
    longest = np.array([row[3] for row in rows])

    print(
        "Adatellenőrzés: 50 év, 50 rácspont, "
        "230 000 nyári napi rekord – OK"
    )

    return years, events, days, longest


# ============================================================
# 3. STATISZTIKAI ELEMZÉS
# ============================================================

def analyze_series(years, values):
    """OLS és HAC(3) trendelemzés egy idősorra."""

    x = years.astype(float) - years.mean()
    X = sm.add_constant(x)

    ols = sm.OLS(values, X).fit()

    hac = ols.get_robustcov_results(
        cov_type="HAC",
        maxlags=HAC_LAGS,
        use_correction=True,
        use_t=True,
    )

    ci = np.asarray(
        hac.conf_int(alpha=0.05)
    )[1] * 10

    first = values[
        (years >= 1976) & (years <= 1985)
    ].mean()

    last = values[
        (years >= 2016) & (years <= 2025)
    ].mean()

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
        "first_mean": float(first),
        "last_mean": float(last),
        "difference": float(last - first),
    }


# ============================================================
# 4. KONFIDENCIASÁV
# ============================================================

def confidence_band(stats):
    """A regressziós átlagtrend HAC konfidenciasávja."""

    ols = stats["ols"]
    X = stats["X"]

    fitted = np.asarray(ols.fittedvalues)

    covariance = np.asarray(
        stats["hac"].cov_params()
    )

    variance = np.einsum(
        "ij,jk,ik->i",
        X,
        covariance,
        X,
    )

    standard_error = np.sqrt(
        np.maximum(variance, 0)
    )

    critical = t.ppf(
        0.975,
        df=ols.df_resid,
    )

    return (
        fitted,
        fitted - critical * standard_error,
        fitted + critical * standard_error,
    )


# ============================================================
# 5. IDŐSOROS GRAFIKON
# ============================================================

def plot_trends(years, events, days, event_stats, day_stats):
    """Két panelen megjeleníti a két éves idősor trendjét."""

    TREND_FIGURE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    fig, axes = plt.subplots(
        2, 1,
        figsize=(12, 9),
        sharex=True,
    )

    datasets = [
        (
            axes[0],
            events,
            event_stats,
            "Hőhullámesemények",
            "Esemény/év/rácspont",
        ),
        (
            axes[1],
            days,
            day_stats,
            "Hőhullámos napok",
            "Nap/év/rácspont",
        ),
    ]

    for ax, values, stats, title, ylabel in datasets:

        fitted, lower, upper = confidence_band(stats)

        ax.plot(
            years,
            values,
            marker="o",
            markersize=3.5,
            linewidth=1.3,
            label="Éves érték",
        )

        ax.plot(
            years,
            fitted,
            linestyle="--",
            linewidth=2,
            label=(
                f"Trend: {stats['trend']:+.3f} "
                "évtizedenként"
            ),
        )

        ax.fill_between(
            years,
            lower,
            upper,
            alpha=0.15,
            label="95%-os HAC(3) konfidenciasáv",
        )

        ax.set_title(title)
        ax.set_ylabel(ylabel)
        ax.set_ylim(bottom=0)
        ax.grid(alpha=0.25)
        ax.legend(loc="upper left")

    axes[1].set_xlabel("Év")

    fig.suptitle(
        "Dolomitok – nyári hőhullámok alakulása\n"
        "ERA5, 1976–2025",
        fontsize=15,
    )

    fig.tight_layout(rect=[0, 0, 1, 0.94])

    fig.savefig(
        TREND_FIGURE,
        dpi=200,
    )

    plt.close(fig)


# ============================================================
# 6. ÉVTIZEDES ÖSSZEHASONLÍTÁS
# ============================================================

def plot_decades(event_stats, day_stats):
    """Az első és utolsó évtizedet hasonlítja össze."""

    DECADE_FIGURE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    fig, axes = plt.subplots(
        1, 2,
        figsize=(12, 5.5),
    )

    datasets = [
        (
            axes[0],
            event_stats,
            "Hőhullámesemények",
            "Esemény/év/rácspont",
        ),
        (
            axes[1],
            day_stats,
            "Hőhullámos napok",
            "Nap/év/rácspont",
        ),
    ]

    for ax, stats, title, ylabel in datasets:

        values = [
            stats["first_mean"],
            stats["last_mean"],
        ]

        bars = ax.bar(
            ["1976–1985", "2016–2025"],
            values,
            width=0.55,
        )

        ax.bar_label(
            bars,
            fmt="%.2f",
            padding=5,
        )

        ax.set_title(title)
        ax.set_ylabel(ylabel)

        ax.set_ylim(
            0,
            max(values) * 1.3,
        )

        ax.grid(axis="y", alpha=0.25)
        ax.set_axisbelow(True)

    fig.suptitle(
        "Dolomitok – nyári hőhullámok\n"
        "Első és utolsó évtized összehasonlítása",
        fontsize=15,
    )

    fig.tight_layout(rect=[0, 0, 1, 0.92])

    fig.savefig(
        DECADE_FIGURE,
        dpi=200,
    )

    plt.close(fig)


# ============================================================
# 7. CSV-K MENTÉSE
# ============================================================

def save_results(
    years,
    events,
    days,
    longest,
    event_stats,
    day_stats,
):
    """Elmenti az éves adatokat és statisztikai eredményeket."""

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
        encoding="utf-8",
        newline="",
    ) as file:

        writer = csv.writer(file)

        writer.writerow([
            "year",
            "mean_heatwave_events_per_grid",
            "mean_heatwave_days_per_grid",
            "longest_event_any_grid",
        ])

        for year, event, day, maximum in zip(
            years, events, days, longest
        ):
            writer.writerow([
                int(year),
                f"{event:.8f}",
                f"{day:.8f}",
                int(maximum),
            ])

    with STATS_FILE.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:

        writer = csv.writer(file)

        writer.writerow([
            "metric",
            "value",
            "unit",
        ])

        for prefix, stats, unit in [
            ("events", event_stats, "esemény/évtized"),
            ("days", day_stats, "nap/évtized"),
        ]:
            metrics = [
                ("trend", stats["trend"], unit),
                ("hac_ci95_lower", stats["ci_lower"], unit),
                ("hac_ci95_upper", stats["ci_upper"], unit),
                ("hac_p_value", stats["p_value"], ""),
                ("r_squared", stats["r_squared"], ""),
                ("lag1", stats["lag1"], ""),
                ("first_decade_mean", stats["first_mean"], ""),
                ("last_decade_mean", stats["last_mean"], ""),
                ("decade_difference", stats["difference"], ""),
            ]

            for metric, value, metric_unit in metrics:
                writer.writerow([
                    f"{prefix}_{metric}",
                    value,
                    metric_unit,
                ])


# ============================================================
# 8. FŐPROGRAM
# ============================================================

def main():
    """Elvégzi a hőhullámok statisztikai elemzését."""

    print("=" * 72)
    print("ERA5 – NYÁRI HŐHULLÁMOK, 1976–2025")
    print("=" * 72)

    print("\nBigQuery-adatok lekérése...")

    years, events, days, longest = load_data()

    print("\nRegressziós elemzések...")

    event_stats = analyze_series(years, events)
    day_stats = analyze_series(years, days)

    for name, stats, unit in [
        ("Hőhullámesemények", event_stats, "esemény"),
        ("Hőhullámos napok", day_stats, "nap"),
    ]:
        print(f"\n{name}")

        print(
            f"  Trend: {stats['trend']:+.4f} "
            f"{unit}/évtized"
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
            f"  Lag-1: {stats['lag1']:+.4f}"
        )

        print(
            f"  Első évtized: {stats['first_mean']:.3f}"
        )

        print(
            f"  Utolsó évtized: {stats['last_mean']:.3f}"
        )

    print("\nGrafikonok készítése...")

    plot_trends(
        years,
        events,
        days,
        event_stats,
        day_stats,
    )

    plot_decades(
        event_stats,
        day_stats,
    )

    save_results(
        years,
        events,
        days,
        longest,
        event_stats,
        day_stats,
    )

    print("\nElkészült fájlok:")

    for path in [
        TREND_FIGURE,
        DECADE_FIGURE,
        DATA_FILE,
        STATS_FILE,
    ]:
        print(path.relative_to(ROOT))

    print("\nSikeres elemzés!")


if __name__ == "__main__":
    main()