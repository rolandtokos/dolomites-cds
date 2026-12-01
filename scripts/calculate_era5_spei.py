#!/usr/bin/env python3

"""
Dolomites Weather – SPEI-3 és SPEI-6
1976–2025, 50 ERA5-rácspont.

Referencia: 1991–2020.

ET0:
    Hargreaves–Samani, havi hőmérsékleti
    összesítésekből becsülve.

SPEI:
    3/6 havi halmozott P-ET0 vízmérleg.
    Generalized Logistic (GLO) eloszlás.
    Unbiased probability-weighted moments.
    Rácspontonként, naptári hónaponként.

Trend:
    OLS + HAC(3), Holm-korrekció.

A BigQuery táblát kizárólag olvassa.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from scipy.special import expit
from scipy.stats import norm

import statsmodels.api as sm

from statsmodels.stats.multitest import multipletests

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt

from google.cloud import bigquery


# ============================================================
# 1. KONFIGURÁCIÓ
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

PROJECT = "dolomites-weather-thesis-2026"

TABLE = (
    f"{PROJECT}.weather_dolomites."
    "gold_era5_monthly_grid_1976_2025"
)

REFERENCE_START = 1991
REFERENCE_END = 2020

PROBABILITY_EPSILON = 1e-6

OUT_GRID = ROOT / (
    "reports/data/"
    "era5_spei3_spei6_grid_1976_2025.csv"
)

OUT_REGIONAL = ROOT / (
    "reports/data/"
    "era5_spei3_spei6_regional_1976_2025.csv"
)

OUT_PARAMETERS = ROOT / (
    "reports/validation/"
    "era5_spei_glo_parameters.csv"
)

OUT_STATISTICS = ROOT / (
    "reports/validation/"
    "era5_spei_trend_statistics.csv"
)

OUT_TIMESERIES = ROOT / (
    "reports/figures/"
    "era5_spei_regional_timeseries_1976_2025.png"
)

OUT_COMPARISON = ROOT / (
    "reports/figures/"
    "era5_spi_spei_drought_frequency_1977_2025.png"
)

SPI_REGIONAL = ROOT / (
    "reports/data/"
    "era5_spi3_spi6_regional_monthly_1976_2025.csv"
)


# ============================================================
# 2. BIGQUERY-ADATOK
# ============================================================

def load_data():

    print("BigQuery havi Gold-adatok lekérése...")

    sql = f"""
        SELECT
            month_start_date,
            latitude,
            longitude,
            days_present,
            mean_temp_c,
            mean_daily_min_temp_c,
            mean_daily_max_temp_c,
            total_precipitation_mm

        FROM `{TABLE}`

        ORDER BY
            latitude,
            longitude,
            month_start_date
    """

    client = bigquery.Client(
        project=PROJECT,
        location="EU",
    )

    df = client.query(
        sql,
        location="EU",
    ).to_dataframe(
        create_bqstorage_client=False
    )

    df["month_start_date"] = pd.to_datetime(
        df["month_start_date"]
    )

    numeric_columns = [
        "latitude",
        "longitude",
        "days_present",
        "mean_temp_c",
        "mean_daily_min_temp_c",
        "mean_daily_max_temp_c",
        "total_precipitation_mm",
    ]

    for column in numeric_columns:
        df[column] = pd.to_numeric(
            df[column],
            errors="raise",
        )

    if len(df) != 30000:
        raise ValueError(
            f"30000 rekordot vártunk: {len(df)}"
        )

    if df[
        numeric_columns + ["month_start_date"]
    ].isna().any().any():
        raise ValueError("Hiányzó havi adat.")

    keys = [
        "latitude",
        "longitude",
        "month_start_date",
    ]

    if df.duplicated(keys).any():
        raise ValueError(
            "Duplikált rácspont-hónap."
        )

    groups = df.groupby(
        ["latitude", "longitude"]
    )

    if groups.ngroups != 50:
        raise ValueError(
            "Nem pontosan 50 rácspont."
        )

    expected_dates = (
        pd.date_range(
            "1976-01-01",
            "2025-12-01",
            freq="MS",
        )
        .strftime("%Y-%m-%d")
        .tolist()
    )

    for point, group in groups:

        actual_dates = (
            group["month_start_date"]
            .sort_values()
            .dt.strftime("%Y-%m-%d")
            .tolist()
        )

        if actual_dates != expected_dates:
            raise ValueError(
                f"Hiányos havi idősor: {point}"
            )

    expected_days = (
        df["month_start_date"].dt.days_in_month
    )

    if (df["days_present"] != expected_days).any():
        raise ValueError(
            "Hiányos naplefedettség."
        )

    if (
        df["total_precipitation_mm"] < -1e-7
    ).any():
        raise ValueError(
            "Negatív havi csapadék."
        )

    if (
        df["mean_daily_max_temp_c"]
        < df["mean_daily_min_temp_c"] - 1e-8
    ).any():
        raise ValueError(
            "Hibás havi minimum/maximum."
        )

    df["total_precipitation_mm"] = (
        df["total_precipitation_mm"]
        .clip(lower=0)
    )

    print(
        "Adatellenőrzés: 30000 rekord, "
        "50 rácspont, 600 hónap – OK"
    )

    return df


# ============================================================
# 3. EXTRATERRESZTRIÁLIS SUGÁRZÁS
# ============================================================

def add_extraterrestrial_radiation(df):

    """
    FAO-56 egyenletek szerinti Ra.

    A napi értékeket havi átlagra számoljuk.
    Mértékegység: MJ / m² / nap.
    """

    days = pd.date_range(
        "1976-01-01",
        "2025-12-31",
        freq="D",
    )

    day_of_year = days.dayofyear.to_numpy(
        dtype=float
    )

    relative_distance = (
        1
        + 0.033 * np.cos(
            2 * np.pi * day_of_year / 365
        )
    )

    declination = (
        0.409
        * np.sin(
            2 * np.pi * day_of_year / 365
            - 1.39
        )
    )

    parts = []

    for latitude in sorted(
        df["latitude"].unique()
    ):

        phi = np.deg2rad(
            float(latitude)
        )

        sunset_angle = np.arccos(
            np.clip(
                -np.tan(phi)
                * np.tan(declination),
                -1,
                1,
            )
        )

        ra = (
            (24 * 60 / np.pi)
            * 0.0820
            * relative_distance
            * (
                sunset_angle
                * np.sin(phi)
                * np.sin(declination)
                +
                np.cos(phi)
                * np.cos(declination)
                * np.sin(sunset_angle)
            )
        )

        if (
            not np.isfinite(ra).all()
            or (ra < 0).any()
        ):
            raise ValueError(
                "Érvénytelen sugárzási érték."
            )

        daily = pd.DataFrame({
            "month_start_date": (
                days.to_period("M")
                .to_timestamp()
            ),
            "latitude": latitude,
            "ra": ra,
        })

        monthly = (
            daily.groupby(
                [
                    "month_start_date",
                    "latitude",
                ],
                as_index=False,
            )["ra"]
            .mean()
        )

        parts.append(monthly)

    radiation = pd.concat(
        parts,
        ignore_index=True,
    )

    df = df.merge(
        radiation,
        on=[
            "month_start_date",
            "latitude",
        ],
        how="left",
        validate="many_to_one",
    )

    if df["ra"].isna().any():
        raise ValueError(
            "Hiányzó Ra érték."
        )

    return df


# ============================================================
# 4. HARGREAVES–SAMANI ET0
# ============================================================

def estimate_evapotranspiration(df):

    df = add_extraterrestrial_radiation(
        df
    )

    temperature_range = (
        df["mean_daily_max_temp_c"]
        - df["mean_daily_min_temp_c"]
    ).clip(lower=0)

    # Ra MJ/m²/nap értékét 0,408-cal
    # váltjuk mm egyenértékre.

    et0_daily = (
        0.0023
        * 0.408
        * df["ra"]
        * (
            df["mean_temp_c"] + 17.8
        ).clip(lower=0)
        * np.sqrt(temperature_range)
    )

    df["pet_hargreaves_mm"] = (
        et0_daily * df["days_present"]
    )

    df["water_balance_mm"] = (
        df["total_precipitation_mm"]
        - df["pet_hargreaves_mm"]
    )

    checked = df[
        [
            "pet_hargreaves_mm",
            "water_balance_mm",
        ]
    ]

    if not np.isfinite(
        checked
    ).all().all():
        raise ValueError(
            "Nem véges ET0 vagy vízmérleg."
        )

    if (
        (df["pet_hargreaves_mm"] < 0).any()
        or (df["pet_hargreaves_mm"] > 500).any()
    ):
        raise ValueError(
            "Valószínűtlen havi ET0 érték."
        )

    print(
        "Hargreaves–Samani havi ET0: OK"
    )

    return df


# ============================================================
# 5. GLO-ELOSZLÁS ILLESZTÉSE
# ============================================================

def fit_glo(calibration):

    """
    Generalized Logistic (GLO) eloszlás.

    Unbiased probability-weighted moments
    és L-momentumok segítségével.

    A GLO a SPEI klasszikus háromparaméteres
    log-logisztikus eloszláscsaládja.
    """

    x = np.sort(
        np.asarray(
            calibration,
            dtype=float,
        )
    )

    n = len(x)

    if (
        n != 30
        or not np.isfinite(x).all()
    ):
        raise ValueError(
            "30 véges referenciaérték szükséges."
        )

    i = np.arange(
        n,
        dtype=float,
    )

    b0 = x.mean()

    b1 = (
        np.sum(
            i / (n - 1) * x
        ) / n
    )

    b2 = (
        np.sum(
            i * (i - 1)
            / ((n - 1) * (n - 2))
            * x
        ) / n
    )

    l1 = b0
    l2 = 2 * b1 - b0
    l3 = 6 * b2 - 6 * b1 + b0

    if l2 <= 1e-9:
        raise ValueError(
            "Nem kalibrálható GLO: L2 túl kicsi."
        )

    kappa = -l3 / l2

    if abs(kappa) >= 0.98:
        raise ValueError(
            f"Extrém L-skewness: {kappa}"
        )

    sinc = np.sinc(kappa)

    alpha = l2 * sinc

    if abs(kappa) < 1e-5:

        xi = (
            l1
            + l2
            * (np.pi ** 2)
            * kappa / 6
        )

    else:

        xi = (
            l1
            + l2
            * (1 - sinc)
            / kappa
        )

    if (
        not np.isfinite(
            [xi, alpha, kappa]
        ).all()
        or alpha <= 0
    ):
        raise ValueError(
            "Érvénytelen GLO-paraméter."
        )

    return xi, alpha, kappa


def glo_cdf(values, xi, alpha, kappa):

    """
    GLO eloszlásfüggvény.

    A kalibrációs tartományon kívüli
    értékeket is kezeli.
    """

    x = np.asarray(
        values,
        dtype=float,
    )

    if abs(kappa) < 1e-7:

        probabilities = expit(
            (x - xi) / alpha
        )

        return (
            probabilities,
            np.zeros(
                len(x),
                dtype=bool,
            ),
        )

    q = (
        1
        - kappa * (x - xi) / alpha
    )

    within_support = q > 0

    probabilities = np.empty(
        len(x),
        dtype=float,
    )

    probabilities[within_support] = (
        expit(
            -np.log(
                q[within_support]
            ) / kappa
        )
    )

    probabilities[~within_support] = (
        1.0 if kappa > 0 else 0.0
    )

    return (
        probabilities,
        ~within_support,
    )


# ============================================================
# 6. SPEI-3 ÉS SPEI-6 KISZÁMÍTÁSA
# ============================================================

def calculate_spei(df):

    parts = []
    parameters = []

    outside_total = 0
    clipped_total = 0

    for scale in (3, 6):

        print(
            f"\nSPEI-{scale} számítása..."
        )

        grouped = df.groupby(
            ["latitude", "longitude"],
            sort=True,
        )

        for number, (
            (latitude, longitude),
            group,
        ) in enumerate(
            grouped,
            start=1,
        ):

            group = (
                group.sort_values(
                    "month_start_date"
                )
                .copy()
                .reset_index(drop=True)
            )

            accumulated = (
                group["water_balance_mm"]
                .rolling(
                    scale,
                    min_periods=scale,
                )
                .sum()
                .to_numpy(dtype=float)
            )

            months = (
                group["month_start_date"]
                .dt.month.to_numpy()
            )

            years = (
                group["month_start_date"]
                .dt.year.to_numpy()
            )

            spei = np.full(
                len(group),
                np.nan,
            )

            for month in range(1, 13):

                reference = accumulated[
                    (months == month)
                    & (years >= REFERENCE_START)
                    & (years <= REFERENCE_END)
                ]

                xi, alpha, kappa = (
                    fit_glo(reference)
                )

                mask = (
                    (months == month)
                    & np.isfinite(accumulated)
                )

                probabilities, outside = (
                    glo_cdf(
                        accumulated[mask],
                        xi,
                        alpha,
                        kappa,
                    )
                )

                outside_total += int(
                    outside.sum()
                )

                clipped_total += int(
                    (
                        (probabilities <= PROBABILITY_EPSILON)
                        | (
                            probabilities
                            >= 1 - PROBABILITY_EPSILON
                        )
                    ).sum()
                )

                probabilities = np.clip(
                    probabilities,
                    PROBABILITY_EPSILON,
                    1 - PROBABILITY_EPSILON,
                )

                spei[mask] = norm.ppf(
                    probabilities
                )

                parameters.append({
                    "latitude": latitude,
                    "longitude": longitude,
                    "scale_months": scale,
                    "calendar_month": month,
                    "reference_samples": 30,
                    "glo_xi": xi,
                    "glo_alpha": alpha,
                    "glo_kappa": kappa,
                })

            result = group[
                [
                    "month_start_date",
                    "latitude",
                    "longitude",
                    "total_precipitation_mm",
                    "pet_hargreaves_mm",
                    "water_balance_mm",
                ]
            ].copy()

            result["scale_months"] = scale

            result[
                "accumulated_water_balance_mm"
            ] = accumulated

            result["spei"] = spei

            parts.append(
                result.dropna(
                    subset=["spei"]
                )
            )

            if number % 10 == 0:

                print(
                    f"  Feldolgozva: "
                    f"{number}/50 rácspont"
                )

    grid = pd.concat(
        parts,
        ignore_index=True,
    )

    grid = grid.sort_values(
        [
            "scale_months",
            "month_start_date",
            "latitude",
            "longitude",
        ]
    )

    if len(grid) != 59650:
        raise ValueError(
            f"Hibás SPEI-rekordszám: {len(grid)}"
        )

    if len(parameters) != 1200:
        raise ValueError(
            "Nem 1200 GLO-illesztés történt."
        )

    if not np.isfinite(
        grid["spei"]
    ).all():
        raise ValueError(
            "Nem véges SPEI-érték."
        )

    regional = (
        grid.groupby(
            [
                "scale_months",
                "month_start_date",
            ],
            as_index=False,
        )
        .agg(
            grid_points=(
                "spei",
                "size",
            ),
            mean_grid_spei=(
                "spei",
                "mean",
            ),
            dry_grid_fraction=(
                "spei",
                lambda x: float(
                    (x <= -1).mean()
                ),
            ),
            severe_grid_fraction=(
                "spei",
                lambda x: float(
                    (x <= -1.5).mean()
                ),
            ),
        )
    )

    if regional["grid_points"].ne(50).any():
        raise ValueError(
            "Hiányos regionális lefedettség."
        )

    print(
        "\nSPEI-számítás: "
        "59650 rekord, 1200 illesztés – OK"
    )

    print(
        "Eloszlási tartományon kívüli értékek:",
        outside_total,
    )

    print(
        "Numerikusan korlátozott valószínűségek:",
        clipped_total,
    )

    return (
        grid,
        regional,
        pd.DataFrame(parameters),
    )


# ============================================================
# 7. ÉVES ASZÁLYGYAKORISÁG
# ============================================================

def annual_drought_frequency(
    regional,
    fraction_column,
):

    df = regional.copy()

    df["year"] = (
        df["month_start_date"].dt.year
    )

    df = df.loc[
        df["year"].between(
            1977,
            2025,
        )
    ]

    annual = (
        df.groupby(
            ["scale_months", "year"],
            as_index=False,
        )
        .agg(
            months=(
                "month_start_date",
                "size",
            ),
            dry_percent=(
                fraction_column,
                lambda x: float(
                    100 * x.mean()
                ),
            ),
        )
    )

    if len(annual) != 98:
        raise ValueError(
            "Nem 98 éves összesítés."
        )

    if annual["months"].ne(12).any():
        raise ValueError(
            "Hiányos 1977–2025 idősor."
        )

    return annual


# ============================================================
# 8. OLS + HAC(3) TRENDELEMZÉS
# ============================================================

def analyze_trends(annual):

    results = []

    for scale in (3, 6):

        data = annual.loc[
            annual["scale_months"] == scale
        ].sort_values("year")

        years = data[
            "year"
        ].to_numpy(dtype=float)

        values = data[
            "dry_percent"
        ].to_numpy(dtype=float)

        X = sm.add_constant(
            years - years.mean()
        )

        ols = sm.OLS(
            values,
            X,
        ).fit()

        hac = ols.get_robustcov_results(
            cov_type="HAC",
            maxlags=3,
            use_correction=True,
            use_t=True,
        )

        ci = np.asarray(
            hac.conf_int(
                alpha=0.05
            )
        )[1] * 10

        results.append({
            "scale_months": scale,
            "trend_percentage_points_per_decade": (
                float(ols.params[1] * 10)
            ),
            "ci95_lower": float(ci[0]),
            "ci95_upper": float(ci[1]),
            "hac_p": float(hac.pvalues[1]),
            "r_squared": float(
                ols.rsquared
            ),
            "first_decade_percent": float(
                values[:10].mean()
            ),
            "last_decade_percent": float(
                values[-10:].mean()
            ),
        })

    adjusted = multipletests(
        [
            row["hac_p"]
            for row in results
        ],
        method="holm",
    )[1]

    for result, p_value in zip(
        results,
        adjusted,
    ):

        result["holm_p"] = float(
            p_value
        )

    return pd.DataFrame(
        results
    )


# ============================================================
# 9. SPEI-IDŐSOROS GRAFIKON
# ============================================================

def plot_spei_timeseries(regional):

    OUT_TIMESERIES.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    fig, axes = plt.subplots(
        2,
        1,
        figsize=(12, 7),
        sharex=True,
    )

    for ax, scale in zip(
        axes,
        (3, 6),
    ):

        data = regional.loc[
            regional["scale_months"] == scale
        ]

        values = data[
            "mean_grid_spei"
        ].to_numpy(dtype=float)

        ax.plot(
            data["month_start_date"],
            values,
            linewidth=1.1,
            color="#2474b5",
        )

        ax.fill_between(
            data["month_start_date"],
            values,
            0,
            where=values < 0,
            color="#d86c5b",
            alpha=0.27,
        )

        ax.axhline(
            -1,
            color="#c65343",
            linestyle="--",
            linewidth=0.8,
        )

        ax.axhline(
            0,
            color="gray",
            linewidth=0.8,
        )

        ax.set_ylabel(
            f"Átlagos SPEI-{scale}"
        )

        ax.grid(alpha=0.2)

    fig.suptitle(
        "SPEI-3 és SPEI-6 – rácsponti átlagok, "
        "1976–2025\n"
        "Hargreaves–Samani ET0; "
        "referencia: 1991–2020"
    )

    fig.text(
        0.5,
        0.02,
        "Az ábrázolt érték 50 külön-külön "
        "kalibrált SPEI-index átlaga.",
        ha="center",
        fontsize=8,
    )

    fig.tight_layout(
        rect=[0, 0.04, 1, 0.92]
    )

    fig.savefig(
        OUT_TIMESERIES,
        dpi=180,
    )

    plt.close(fig)


# ============================================================
# 10. SPI ÉS SPEI ÖSSZEHASONLÍTÁS
# ============================================================

def plot_spi_spei_comparison(annual):

    spi = pd.read_csv(
        SPI_REGIONAL,
        parse_dates=["month_start_date"],
    )

    required = {
        "month_start_date",
        "scale_months",
        "dry_grid_fraction",
    }

    if not required.issubset(
        spi.columns
    ):
        raise ValueError(
            "Hiányzó SPI-adatoszlop."
        )

    spi_annual = annual_drought_frequency(
        spi,
        "dry_grid_fraction",
    )

    fig, axes = plt.subplots(
        2,
        1,
        figsize=(12, 7),
        sharex=True,
    )

    for ax, scale in zip(
        axes,
        (3, 6),
    ):

        spei_data = annual.loc[
            annual["scale_months"] == scale
        ]

        spi_data = spi_annual.loc[
            spi_annual["scale_months"] == scale
        ]

        ax.plot(
            spei_data["year"],
            spei_data["dry_percent"],
            marker=".",
            color="#c35c39",
            label=(
                f"SPEI-{scale} "
                "(csapadék − ET0)"
            ),
        )

        ax.plot(
            spi_data["year"],
            spi_data["dry_percent"],
            marker=".",
            color="#2874b8",
            label=(
                f"SPI-{scale} "
                "(csak csapadék)"
            ),
        )

        ax.set_ylabel(
            "Száraz pont–hónapok (%)"
        )

        ax.legend()
        ax.grid(alpha=0.2)

    axes[-1].set_xlabel("Év")

    fig.suptitle(
        "SPI és SPEI összehasonlítása\n"
        "1977–2025 | Aszályküszöb: index ≤ −1"
    )

    fig.tight_layout(
        rect=[0, 0, 1, 0.92]
    )

    fig.savefig(
        OUT_COMPARISON,
        dpi=180,
    )

    plt.close(fig)


# ============================================================
# 11. FŐPROGRAM
# ============================================================

def main():

    print("=" * 72)
    print(
        "DOLOMITOK – SPEI-3 ÉS SPEI-6, 1976–2025"
    )
    print("=" * 72)

    data = load_data()

    data = estimate_evapotranspiration(
        data
    )

    grid, regional, parameters = (
        calculate_spei(data)
    )

    annual = annual_drought_frequency(
        regional,
        "dry_grid_fraction",
    )

    statistics = analyze_trends(
        annual
    )

    print("\nGrafikonok készítése...")

    plot_spei_timeseries(
        regional
    )

    plot_spi_spei_comparison(
        annual
    )

    outputs = [
        (OUT_GRID, grid),
        (OUT_REGIONAL, regional),
        (OUT_PARAMETERS, parameters),
        (OUT_STATISTICS, statistics),
    ]

    for path, dataframe in outputs:

        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        dataframe.to_csv(
            path,
            index=False,
            lineterminator="\n",
        )

    print("\n" + "=" * 72)
    print(
        "SPEI ASZÁLYGYAKORISÁG – EREDMÉNYEK"
    )
    print("=" * 72)

    for row in statistics.itertuples():

        print(
            f"\nSPEI-{row.scale_months}"
        )

        print(
            "  Trend: "
            f"{row.trend_percentage_points_per_decade:+.3f} "
            "százalékpont/évtized"
        )

        print(
            "  HAC(3) 95% CI: "
            f"[{row.ci95_lower:+.3f}; "
            f"{row.ci95_upper:+.3f}]"
        )

        print(
            f"  HAC p-érték: {row.hac_p:.6g}"
        )

        print(
            f"  Holm-korrigált p: {row.holm_p:.6g}"
        )

        print(
            "  1977–1986: "
            f"{row.first_decade_percent:.2f}%"
        )

        print(
            "  2016–2025: "
            f"{row.last_decade_percent:.2f}%"
        )

    print("\nElkészült fájlok:")

    for path in [
        OUT_GRID,
        OUT_REGIONAL,
        OUT_PARAMETERS,
        OUT_STATISTICS,
        OUT_TIMESERIES,
        OUT_COMPARISON,
    ]:

        print(
            f"  {path.relative_to(ROOT)}"
        )

    print(
        "\nSPEI számítás és összehasonlítás kész!"
    )


if __name__ == "__main__":
    main()