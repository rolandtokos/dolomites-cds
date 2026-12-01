#!/usr/bin/env python3

"""
ERA5 – SPI-3 / SPI-6 aszályelemzés
1976–2025, 50 ERA5-rácspont.

Bemenet: a calculate_era5_spi.py által generált CSV-k.
Nem módosít BigQuery-adatokat és meglévő CSV-ket.

Kimenet:
- Regionális rácsponti SPI-átlagok idősora
- Éves aszálygyakoriság és trend
- HAC(3) statisztikák Holm-korrekcióval
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm

from statsmodels.stats.multitest import multipletests


ROOT = Path(__file__).resolve().parents[1]

GRID_CSV = ROOT / (
    "reports/data/"
    "era5_spi3_spi6_grid_monthly_1976_2025.csv"
)

REGIONAL_CSV = ROOT / (
    "reports/data/"
    "era5_spi3_spi6_regional_monthly_1976_2025.csv"
)

PARAMETERS_CSV = ROOT / (
    "reports/validation/"
    "era5_spi_gamma_fit_parameters.csv"
)

FIGURE_TIMESERIES = ROOT / (
    "reports/figures/"
    "era5_spi_regional_timeseries_1976_2025.png"
)

FIGURE_FREQUENCY = ROOT / (
    "reports/figures/"
    "era5_spi_drought_frequency_1977_2025.png"
)

STATS_CSV = ROOT / (
    "reports/validation/"
    "era5_spi_drought_trend_statistics.csv"
)

HAC_LAGS = 3


def load_and_validate():
    """Betölti és ellenőrzi a már kiszámított SPI-ket."""

    print("\nSPI CSV-k betöltése...")

    grid = pd.read_csv(
        GRID_CSV,
        parse_dates=["month_start_date"],
    )

    regional = pd.read_csv(
        REGIONAL_CSV,
        parse_dates=["month_start_date"],
    )

    params = pd.read_csv(PARAMETERS_CSV)

    expected_grid = {
        "month_start_date",
        "latitude",
        "longitude",
        "scale_months",
        "spi",
    }

    expected_regional = {
        "month_start_date",
        "scale_months",
        "grid_points",
        "mean_grid_spi",
        "dry_grid_fraction",
    }

    if not expected_grid.issubset(grid.columns):
        raise ValueError("Hiányzó oszlop a rácspontos CSV-ben.")

    if not expected_regional.issubset(regional.columns):
        raise ValueError("Hiányzó oszlop a regionális CSV-ben.")

    if len(grid) != 59650:
        raise ValueError(
            f"Hibás SPI-rekordszám: {len(grid)}"
        )

    if len(params) != 1200:
        raise ValueError(
            f"Hibás Gamma-paraméterszám: {len(params)}"
        )

    if grid.duplicated(
        [
            "scale_months",
            "month_start_date",
            "latitude",
            "longitude",
        ]
    ).any():
        raise ValueError("Duplikált SPI-rekord.")

    if not np.isfinite(grid["spi"].to_numpy()).all():
        raise ValueError("Nem véges SPI-érték.")

    for scale, expected_months, first_date in [
        (3, 598, "1976-03-01"),
        (6, 595, "1976-06-01"),
    ]:
        subset = regional.loc[
            regional["scale_months"] == scale
        ].sort_values("month_start_date")

        expected = pd.date_range(
            first_date,
            "2025-12-01",
            freq="MS",
        )

        actual = pd.DatetimeIndex(
            subset["month_start_date"]
        )

        if len(subset) != expected_months:
            raise ValueError(
                f"Hiányos SPI-{scale} idősor."
            )

        if not actual.equals(expected):
            raise ValueError(
                f"Hibás SPI-{scale} hónapsorrend."
            )

        if subset["grid_points"].ne(50).any():
            raise ValueError(
                f"Hiányos SPI-{scale} rácspontlefedettség."
            )

    # A regionális CSV egyezzen meg a rácspontos
    # SPI-kből újraszámított összesítéssel.
    calculated = (
        grid.groupby(
            ["scale_months", "month_start_date"]
        )
        .agg(
            mean_spi=("spi", "mean"),
            dry_fraction=(
                "spi",
                lambda x: (x <= -1.0).mean(),
            ),
            points=("spi", "size"),
        )
        .reset_index()
    )

    comparison = regional.merge(
        calculated,
        on=["scale_months", "month_start_date"],
        validate="one_to_one",
    )

    if len(comparison) != len(regional):
        raise ValueError("Regionális összehasonlítás hiányos.")

    if comparison["points"].ne(50).any():
        raise ValueError("Nem minden hónapban van 50 pont.")

    if not np.allclose(
        comparison["mean_grid_spi"],
        comparison["mean_spi"],
        atol=1e-10,
    ):
        raise ValueError("Eltérő regionális SPI-átlagok.")

    if not np.allclose(
        comparison["dry_grid_fraction"],
        comparison["dry_fraction"],
        atol=1e-10,
    ):
        raise ValueError("Eltérő száraz rácspontarányok.")

    print("SPI-3: 598 hónap, 29 900 rácsponti rekord – OK")
    print("SPI-6: 595 hónap, 29 750 rácsponti rekord – OK")
    print("Gamma-illesztések: 1200 – OK")
    print("Regionális összesítések: OK")

    return grid, regional


def create_annual_frequencies(regional):
    """
    Évente kiszámítja az SPI <= -1 értékek
    rácspont–hónap arányát.

    1976 kimarad a részleges lefedettség miatt.
    """

    data = regional.copy()
    data["year"] = data["month_start_date"].dt.year

    data = data.loc[
        data["year"].between(1977, 2025)
    ]

    annual = (
        data.groupby(["scale_months", "year"])
        .agg(
            months=("month_start_date", "size"),
            dry_fraction=("dry_grid_fraction", "mean"),
        )
        .reset_index()
    )

    if len(annual) != 98:
        raise ValueError("Nem pontosan 98 éves összesítés.")

    if annual["months"].ne(12).any():
        raise ValueError("Hiányos éves SPI-lefedettség.")

    annual["dry_percent"] = (
        annual["dry_fraction"] * 100
    )

    return annual


def calculate_trends(annual):
    """
    OLS + Newey–West HAC(3) az éves
    száraz rácspont–hónap arányra.

    A meredekség mértékegysége:
    százalékpont/évtized.
    """

    results = []
    models = {}

    for scale in (3, 6):
        sub = annual.loc[
            annual["scale_months"] == scale
        ].sort_values("year")

        years = sub["year"].to_numpy(dtype=float)
        values = sub["dry_percent"].to_numpy(dtype=float)

        if len(years) != 49:
            raise ValueError("A trendhez 49 év kell.")

        x = years - years.mean()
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
            (years >= 1977)
            & (years <= 1986)
        ].mean()

        last = values[
            (years >= 2016)
            & (years <= 2025)
        ].mean()

        result = {
            "scale_months": scale,
            "years": 49,
            "trend_percentage_points_per_decade": (
                float(ols.params[1] * 10)
            ),
            "hac_ci95_lower": float(ci[0]),
            "hac_ci95_upper": float(ci[1]),
            "hac_p_value": float(hac.pvalues[1]),
            "r_squared": float(ols.rsquared),
            "dry_percent_1977_1986": float(first),
            "dry_percent_2016_2025": float(last),
            "difference_percentage_points": (
                float(last - first)
            ),
        }

        results.append(result)
        models[scale] = {
            "years": years,
            "fitted": np.asarray(ols.fittedvalues),
        }

    # Két külön trendhipotézist teszteltünk.
    adjusted = multipletests(
        [r["hac_p_value"] for r in results],
        alpha=0.05,
        method="holm",
    )[1]

    for result, p_adjusted in zip(results, adjusted):
        result["holm_p_value"] = float(p_adjusted)
        result["significant_after_holm"] = bool(
            p_adjusted < 0.05
        )

    return pd.DataFrame(results), models


def plot_spi_timeseries(regional):
    """SPI-3 és SPI-6 regionális rácspontátlagok."""

    FIGURE_TIMESERIES.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    fig, axes = plt.subplots(
        2,
        1,
        figsize=(13, 8),
        sharex=True,
    )

    for ax, scale in zip(axes, (3, 6)):
        sub = regional.loc[
            regional["scale_months"] == scale
        ].sort_values("month_start_date")

        dates = sub["month_start_date"]
        values = sub["mean_grid_spi"].to_numpy()

        ax.plot(
            dates,
            values,
            linewidth=0.9,
            label=f"SPI-{scale} – 50 rácspont átlaga",
        )

        ax.fill_between(
            dates,
            values,
            0,
            where=values < 0,
            color="indianred",
            alpha=0.25,
        )

        ax.axhline(
            0,
            color="gray",
            linewidth=0.8,
        )

        ax.set_ylabel("Átlagos rácsponti SPI")
        ax.set_title(f"SPI-{scale} – havi idősor")
        ax.grid(alpha=0.2)
        ax.legend(loc="upper right")

    axes[-1].set_xlabel("Év")

    fig.suptitle(
        "Dolomitok és környező térségek – "
        "meteorológiai szárazság\n"
        "ERA5, 1976–2025; referencia: 1991–2020",
        fontsize=14,
    )

    fig.text(
        0.5,
        0.015,
        "A megjelenített érték az 50 rácspont "
        "külön-külön kalibrált SPI-indexének átlaga.",
        ha="center",
        fontsize=9,
    )

    fig.tight_layout(rect=[0, 0.04, 1, 0.93])
    fig.savefig(FIGURE_TIMESERIES, dpi=200)
    plt.close(fig)


def plot_drought_frequency(annual, stats, models):
    """
    Éves száraz rácspont–hónap arányok,
    trendvonalakkal.
    """

    fig, ax = plt.subplots(figsize=(12, 6))

    for scale in (3, 6):
        sub = annual.loc[
            annual["scale_months"] == scale
        ].sort_values("year")

        result = stats.loc[
            stats["scale_months"] == scale
        ].iloc[0]

        ax.plot(
            sub["year"],
            sub["dry_percent"],
            marker="o",
            markersize=3,
            linewidth=1.2,
            label=f"SPI-{scale} éves gyakoriság",
        )

        ax.plot(
            models[scale]["years"],
            models[scale]["fitted"],
            linestyle="--",
            linewidth=2,
            label=(
                f"SPI-{scale} trend: "
                f"{result['trend_percentage_points_per_decade']:+.2f} "
                "százalékpont/évtized"
            ),
        )

    ax.set_title(
        "Meteorológiai szárazság gyakorisága\n"
        "SPI ≤ −1; ERA5, 1977–2025"
    )

    ax.set_xlabel("Év")
    ax.set_ylabel(
        "Száraz rácspont–hónapok aránya (%)"
    )

    ax.set_ylim(bottom=0)
    ax.grid(alpha=0.25)
    ax.legend()

    fig.tight_layout()
    fig.savefig(FIGURE_FREQUENCY, dpi=200)
    plt.close(fig)


def main():
    print("=" * 72)
    print("ERA5 – SPI-3 / SPI-6 VALIDÁCIÓ ÉS ASZÁLYTRENDEK")
    print("=" * 72)

    grid, regional = load_and_validate()

    print("\nÉves gyakoriságok számítása...")
    annual = create_annual_frequencies(regional)

    print("OLS + HAC(3) trendelemzés...")
    stats, models = calculate_trends(annual)

    print("\nGrafikonok készítése...")
    plot_spi_timeseries(regional)
    plot_drought_frequency(annual, stats, models)

    STATS_CSV.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    stats.to_csv(
        STATS_CSV,
        index=False,
        lineterminator="\n",
    )

    print("\n" + "=" * 72)
    print("ASZÁLYGYAKORISÁG – EREDMÉNYEK")
    print("=" * 72)

    for row in stats.itertuples(index=False):
        print(f"\nSPI-{row.scale_months}")

        print(
            "  Trend: "
            f"{row.trend_percentage_points_per_decade:+.3f} "
            "százalékpont/évtized"
        )

        print(
            "  HAC(3) 95% CI: "
            f"[{row.hac_ci95_lower:+.3f}; "
            f"{row.hac_ci95_upper:+.3f}]"
        )

        print(
            f"  HAC p-érték: {row.hac_p_value:.6g}"
        )

        print(
            f"  Holm-korrigált p: {row.holm_p_value:.6g}"
        )

        print(
            f"  R²: {row.r_squared:.4f}"
        )

        print(
            "  1977–1986: "
            f"{row.dry_percent_1977_1986:.2f}%"
        )

        print(
            "  2016–2025: "
            f"{row.dry_percent_2016_2025:.2f}%"
        )

        print(
            "  Különbség: "
            f"{row.difference_percentage_points:+.2f} "
            "százalékpont"
        )

    print("\nElkészült fájlok:")

    for path in (
        FIGURE_TIMESERIES,
        FIGURE_FREQUENCY,
        STATS_CSV,
    ):
        print(f"  {path.relative_to(ROOT)}")

    print("\nElemzés kész!")


if __name__ == "__main__":
    main()