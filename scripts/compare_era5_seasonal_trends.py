
#!/usr/bin/env python3

"""
DOLOMITOK ERA5 – ÉVSZAKOS TRENDEK ÖSSZEHASONLÍTÁSA
===================================================

Időszak: 1977–2025

Összehasonlítások:
    Tél - Tavasz
    Tél - Nyár
    Tél - Ősz

Módszertan:
    Párosított éves hőmérsékletkülönbségek
    OLS lineáris regresszió
    Newey-West HAC(3) kovarianciabecslés
    95%-os konfidenciaintervallum
    Holm-korrekció három összehasonlításra

Bemenet:
    reports/data/era5_seasonal_temperature_1977_2025.csv

Kimenetek:
    reports/validation/era5_seasonal_trend_differences_1977_2025.csv
    reports/figures/era5_seasonal_trend_differences_1977_2025.png

A script nem módosítja a BigQuery-adatokat.
"""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import statsmodels.api as sm


# ============================================================
# 1. KONFIGURÁCIÓ
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    ROOT
    / "reports"
    / "data"
    / "era5_seasonal_temperature_1977_2025.csv"
)

OUTPUT_CSV = (
    ROOT
    / "reports"
    / "validation"
    / "era5_seasonal_trend_differences_1977_2025.csv"
)

OUTPUT_PNG = (
    ROOT
    / "reports"
    / "figures"
    / "era5_seasonal_trend_differences_1977_2025.png"
)

START_YEAR = 1977
END_YEAR = 2025
HAC_LAGS = 3
ALPHA = 0.05

SEASONS = ("DJF", "MAM", "JJA", "SON")

COMPARISONS = [
    ("DJF", "MAM", "Tél - Tavasz"),
    ("DJF", "JJA", "Tél - Nyár"),
    ("DJF", "SON", "Tél - Ősz"),
]


# ============================================================
# 2. ADATOK BETÖLTÉSE ÉS ELLENŐRZÉSE
# ============================================================

def load_data():
    """Betölti és ellenőrzi a négy teljes évszakos idősort."""

    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Nem található a bemeneti CSV: {INPUT_FILE}"
        )

    data = {season: {} for season in SEASONS}

    with INPUT_FILE.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as file:

        reader = csv.DictReader(file)

        required = {
            "season_year",
            "season",
            "regional_mean_temp_c",
        }

        if not reader.fieldnames or not required.issubset(
            reader.fieldnames
        ):
            raise ValueError(
                f"Hiányzó CSV-oszlopok: {reader.fieldnames}"
            )

        for row in reader:
            year = int(row["season_year"])
            season = row["season"]
            temperature = float(
                row["regional_mean_temp_c"]
            )

            if season not in data:
                raise ValueError(
                    f"Ismeretlen évszak: {season}"
                )

            if not np.isfinite(temperature):
                raise ValueError(
                    f"Érvénytelen hőmérséklet: {year}/{season}"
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
        actual_years = set(data[season])

        if actual_years != expected_years:
            missing = sorted(expected_years - actual_years)
            extra = sorted(actual_years - expected_years)

            raise ValueError(
                f"Hiányos idősor: {season}. "
                f"Hiányzik: {missing}; többlet: {extra}"
            )

    print(
        "Sikeres adatellenőrzés: "
        "49 év × 4 évszak = 196 rekord."
    )

    return data


# ============================================================
# 3. PÁROSÍTOTT TRENDEK ÖSSZEHASONLÍTÁSA
# ============================================================

def calculate_comparison(data, first, second, label):
    """
    Két évszak éves hőmérsékletkülönbségének
    lineáris trendjét becsli.

    A különbség trendje megegyezik
    a két külön regressziós meredekség különbségével.
    """

    years = np.arange(
        START_YEAR,
        END_YEAR + 1,
        dtype=int,
    )

    first_temperatures = np.array(
        [data[first][int(year)] for year in years],
        dtype=float,
    )

    second_temperatures = np.array(
        [data[second][int(year)] for year in years],
        dtype=float,
    )

    differences = (
        first_temperatures - second_temperatures
    )

    x = years.astype(float) - years.mean()
    X = sm.add_constant(x)

    ols = sm.OLS(differences, X).fit()

    hac = ols.get_robustcov_results(
        cov_type="HAC",
        maxlags=HAC_LAGS,
        use_correction=True,
        use_t=True,
    )

    confidence_interval = np.asarray(
        hac.conf_int(alpha=ALPHA)
    )[1] * 10

    return {
        "comparison": label,
        "years": len(years),
        "difference_c_per_decade": float(
            ols.params[1] * 10
        ),
        "ci_lower": float(confidence_interval[0]),
        "ci_upper": float(confidence_interval[1]),
        "p_value": float(hac.pvalues[1]),
    }


# ============================================================
# 4. HOLM-KORREKCIÓ
# ============================================================

def holm_adjustment(p_values):
    """
    Holm-féle többszörös tesztelési korrekció.

    A három összehasonlítás családszintű
    elsőfajú hibáját kontrollálja.
    """

    p_values = np.asarray(
        p_values,
        dtype=float,
    )

    count = len(p_values)

    order = np.argsort(p_values)

    adjusted = np.empty(count, dtype=float)

    running_maximum = 0.0

    for rank, index in enumerate(order):
        candidate = min(
            1.0,
            (count - rank) * p_values[index],
        )

        running_maximum = max(
            running_maximum,
            candidate,
        )

        adjusted[index] = running_maximum

    return adjusted


# ============================================================
# 5. CSV MENTÉSE
# ============================================================

def save_results(results):
    """Elmenti az összehasonlítások eredményeit."""

    OUTPUT_CSV.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with OUTPUT_CSV.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.writer(file)

        writer.writerow([
            "comparison",
            "years",
            "difference_c_per_decade",
            "hac_ci95_lower",
            "hac_ci95_upper",
            "hac_p_value",
            "holm_adjusted_p_value",
            "significant_after_holm",
        ])

        for result in results:
            writer.writerow([
                result["comparison"],
                result["years"],
                result["difference_c_per_decade"],
                result["ci_lower"],
                result["ci_upper"],
                result["p_value"],
                result["adjusted_p_value"],
                result["significant"],
            ])


# ============================================================
# 6. GRAFIKON KÉSZÍTÉSE
# ============================================================

def create_chart(results):
    """
    Megjeleníti a három párosított trendkülönbséget.

    A hibavonalak egyenkénti 95%-os
    HAC(3) konfidenciaintervallumok.
    """

    OUTPUT_PNG.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    labels = [
        result["comparison"]
        for result in results
    ]

    values = np.array([
        result["difference_c_per_decade"]
        for result in results
    ])

    lower = np.array([
        result["ci_lower"]
        for result in results
    ])

    upper = np.array([
        result["ci_upper"]
        for result in results
    ])

    errors = np.vstack([
        values - lower,
        upper - values,
    ])

    positions = np.arange(len(results))

    fig, ax = plt.subplots(
        figsize=(10, 5.5)
    )

    ax.errorbar(
        values,
        positions,
        xerr=errors,
        fmt="o",
        markersize=8,
        capsize=6,
        linewidth=2,
    )

    ax.axvline(
        0,
        color="black",
        linestyle="--",
        linewidth=1,
        label="Nincs trendkülönbség",
    )

    ax.set_yticks(
        positions,
        labels,
    )

    ax.invert_yaxis()

    ax.set_xlabel(
        "Évszakos trendek különbsége (°C/évtized)"
    )

    ax.set_title(
        "Dolomitok – a téli felmelegedés összehasonlítása\n"
        "ERA5, 1977–2025"
    )

    ax.grid(
        axis="x",
        alpha=0.25,
    )

    ax.legend(loc="best")

    fig.text(
        0.5,
        0.02,
        "Hibavonalak: egyenkénti HAC(3) 95%-os "
        "konfidenciaintervallumok. "
        "Döntés: Holm-korrigált p-értékek.",
        ha="center",
        fontsize=9,
    )

    fig.tight_layout(
        rect=[0, 0.06, 1, 1]
    )

    fig.savefig(
        OUTPUT_PNG,
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)


# ============================================================
# 7. FŐPROGRAM
# ============================================================

def main():
    """Lefuttatja a három évszakos trendösszehasonlítást."""

    print("=" * 72)
    print("ERA5 – ÉVSZAKOS FELMELEGEDÉSI TRENDEK ÖSSZEHASONLÍTÁSA")
    print("=" * 72)

    data = load_data()

    results = []

    for first, second, label in COMPARISONS:
        result = calculate_comparison(
            data,
            first,
            second,
            label,
        )

        results.append(result)

    adjusted_p_values = holm_adjustment([
        result["p_value"]
        for result in results
    ])

    print("\nPárosított trendkülönbségek:\n")

    for result, adjusted_p in zip(
        results,
        adjusted_p_values,
    ):
        result["adjusted_p_value"] = float(adjusted_p)

        result["significant"] = bool(
            adjusted_p < ALPHA
        )

        print(result["comparison"])

        print(
            "  Trendkülönbség: "
            f"{result['difference_c_per_decade']:+.4f} "
            "°C/évtized"
        )

        print(
            "  HAC(3) 95% CI: "
            f"[{result['ci_lower']:+.4f}; "
            f"{result['ci_upper']:+.4f}]"
        )

        print(
            f"  Nyers p-érték: {result['p_value']:.6g}"
        )

        print(
            f"  Holm-korrigált p: {adjusted_p:.6g}"
        )

        print(
            "  Kimutatható különbség: "
            f"{'IGEN' if result['significant'] else 'NEM'}\n"
        )

    save_results(results)
    create_chart(results)

    print("Elkészült fájlok:")

    print(
        OUTPUT_CSV.relative_to(ROOT)
    )

    print(
        OUTPUT_PNG.relative_to(ROOT)
    )

    print("\nSikeres elemzés!")


if __name__ == "__main__":
    main()
