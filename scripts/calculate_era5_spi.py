#!/usr/bin/env python3

"""
DOLOMITOK ERA5 – SPI-3 ÉS SPI-6
================================

Időszak: 1976–2025
Referencia: 1991–2020
Rácspontok: 50

Módszer:
- 3/6 havi gördülő csapadékösszeg
- Gamma-eloszlás MLE illesztéssel
- Illesztés naptári hónaponként és rácspontonként
- Nulla csapadék valószínűségének kezelése
- Standard normális kvantilis transzformáció

A BigQuery-táblát kizárólag olvassa.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from scipy.stats import gamma, norm
from google.cloud import bigquery


# ============================================================
# 1. KONFIGURÁCIÓ
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

PROJECT = "dolomites-weather-thesis-2026"
DATASET = "weather_dolomites"
TABLE = "gold_era5_monthly_grid_1976_2025"

TABLE_ID = f"{PROJECT}.{DATASET}.{TABLE}"

REFERENCE_START = 1991
REFERENCE_END = 2020

SCALES = [3, 6]

OUTPUT_GRID = (
    ROOT / "reports/data"
    / "era5_spi3_spi6_grid_monthly_1976_2025.csv"
)

OUTPUT_REGIONAL = (
    ROOT / "reports/data"
    / "era5_spi3_spi6_regional_monthly_1976_2025.csv"
)

OUTPUT_PARAMETERS = (
    ROOT / "reports/validation"
    / "era5_spi_gamma_fit_parameters.csv"
)

# Kizárólag a numerikus stabilitás miatt.
PROBABILITY_EPSILON = 1e-6


# ============================================================
# 2. BIGQUERY-ADATOK
# ============================================================

def load_monthly_data():

    print("\nBigQuery havi adatok lekérése...")

    client = bigquery.Client(
        project=PROJECT,
        location="EU",
    )

    sql = f"""
        SELECT
            month_start_date,
            latitude,
            longitude,
            total_precipitation_mm
        FROM `{TABLE_ID}`
        ORDER BY
            latitude,
            longitude,
            month_start_date
    """

    df = client.query(
        sql,
        location="EU",
    ).to_dataframe(
        create_bqstorage_client=False
    )

    df["month_start_date"] = pd.to_datetime(
        df["month_start_date"]
    )

    df["total_precipitation_mm"] = pd.to_numeric(
        df["total_precipitation_mm"]
    )

    if len(df) != 30000:
        raise ValueError(
            f"30000 rekordot vártunk, kapott: {len(df)}"
        )

    if df.isna().any().any():
        raise ValueError(
            "Hiányzó érték a havi Gold táblában."
        )

    key = [
        "month_start_date",
        "latitude",
        "longitude",
    ]

    if df.duplicated(key).any():
        raise ValueError(
            "Duplikált hónap/rácspont kombináció."
        )

    points = df[
        ["latitude", "longitude"]
    ].drop_duplicates()

    if len(points) != 50:
        raise ValueError(
            f"Nem 50 rácspont: {len(points)}"
        )

    expected_dates = pd.date_range(
        "1976-01-01",
        "2025-12-01",
        freq="MS",
    )

    for point, group in df.groupby(
        ["latitude", "longitude"]
    ):

        actual_dates = group[
            "month_start_date"
        ].sort_values().reset_index(drop=True)

        if (
            actual_dates.dt.strftime("%Y-%m-%d").tolist()
            != expected_dates.strftime("%Y-%m-%d").tolist()
        ):
            raise ValueError(
                f"Hiányos havi idősor: {point}"
            )

    minimum = df[
        "total_precipitation_mm"
    ].min()

    if minimum < -1e-8:
        raise ValueError(
            f"Érdemi negatív havi csapadék: {minimum}"
        )

    # Numerikus kerekítésből eredő apró negatív
    # értékek védelmi korrekciója.
    df["total_precipitation_mm"] = (
        df["total_precipitation_mm"].clip(lower=0)
    )

    print("Adatellenőrzés sikeres.")
    print("Havi rekordok: 30000")
    print("Rácspontok: 50")
    print("Hónapok: 600")

    return df


# ============================================================
# 3. SPI KATEGÓRIÁK
# ============================================================

def classify_spi(value):

    if value <= -2.0:
        return "Rendkívül száraz"

    if value <= -1.5:
        return "Súlyosan száraz"

    if value <= -1.0:
        return "Mérsékelten száraz"

    if value >= 2.0:
        return "Rendkívül nedves"

    if value >= 1.5:
        return "Nagyon nedves"

    if value >= 1.0:
        return "Mérsékelten nedves"

    return "Normál tartomány"


# ============================================================
# 4. SPI SZÁMÍTÁSA RÁCSPONTONKÉNT
# ============================================================

def calculate_spi_for_point(group, scale):

    group = group.sort_values(
        "month_start_date"
    ).copy().reset_index(drop=True)

    dates = group["month_start_date"]

    years = dates.dt.year.to_numpy()
    months = dates.dt.month.to_numpy()

    precipitation = group[
        "total_precipitation_mm"
    ].to_numpy(dtype=float)

    # 3 vagy 6 egymást követő hónap összege.
    accumulated = (
        pd.Series(precipitation)
        .rolling(
            window=scale,
            min_periods=scale,
        )
        .sum()
        .to_numpy()
    )

    spi = np.full(
        len(group),
        np.nan,
        dtype=float,
    )

    reference_mask = (
        (years >= REFERENCE_START)
        & (years <= REFERENCE_END)
    )

    parameters = []

    # Minden naptári hónap külön eloszlást kap.
    for calendar_month in range(1, 13):

        month_mask = months == calendar_month

        calibration = accumulated[
            reference_mask & month_mask
        ]

        calibration = calibration[
            np.isfinite(calibration)
        ]

        if len(calibration) != 30:
            raise ValueError(
                "Nincs 30 referenciaérték: "
                f"hónap={calendar_month}, "
                f"SPI-{scale}"
            )

        zero_probability = float(
            np.mean(calibration == 0)
        )

        positive = calibration[
            calibration > 0
        ]

        if len(positive) < 20:
            raise ValueError(
                "Túl kevés pozitív referenciaérték: "
                f"hónap={calendar_month}, "
                f"SPI-{scale}"
            )

        if np.allclose(
            positive,
            positive[0],
            rtol=1e-12,
            atol=1e-12,
        ):
            raise ValueError(
                "Nem illeszthető Gamma-eloszlás: "
                f"hónap={calendar_month}, "
                f"SPI-{scale}"
            )

        # Kétparaméteres Gamma; loc=0 rögzítve.
        shape, loc, gamma_scale = gamma.fit(
            positive,
            floc=0,
        )

        if not (
            np.isfinite(shape)
            and np.isfinite(gamma_scale)
            and shape > 0
            and gamma_scale > 0
        ):
            raise ValueError(
                "Érvénytelen Gamma-paraméter."
            )

        target_mask = (
            month_mask
            & np.isfinite(accumulated)
        )

        values = accumulated[target_mask]

        # A Gamma-CDF önmagában nem kezeli
        # a nulla csapadék valószínűségét.
        gamma_probability = gamma.cdf(
            values,
            a=shape,
            loc=0,
            scale=gamma_scale,
        )

        cumulative_probability = (
            zero_probability
            + (1 - zero_probability)
            * gamma_probability
        )

        # A norm.ppf(0) és norm.ppf(1)
        # végtelen volna.
        cumulative_probability = np.clip(
            cumulative_probability,
            PROBABILITY_EPSILON,
            1 - PROBABILITY_EPSILON,
        )

        spi[target_mask] = norm.ppf(
            cumulative_probability
        )

        parameters.append({
            "latitude": float(
                group["latitude"].iloc[0]
            ),
            "longitude": float(
                group["longitude"].iloc[0]
            ),
            "scale_months": scale,
            "calendar_month": calendar_month,
            "reference_samples": len(calibration),
            "zero_probability": zero_probability,
            "gamma_shape": shape,
            "gamma_scale_mm": gamma_scale,
        })

    result = group[
        [
            "month_start_date",
            "latitude",
            "longitude",
        ]
    ].copy()

    result["scale_months"] = scale
    result["accumulated_precipitation_mm"] = accumulated
    result["spi"] = spi

    # Az idősor elején még nincs elegendő
    # megelőző hónap a gördülő összeghez.
    result = result.dropna(
        subset=["spi"]
    ).copy()

    result["drought_category"] = (
        result["spi"].map(classify_spi)
    )

    return result, parameters


# ============================================================
# 5. TELJES RÁCSPONTOS SZÁMÍTÁS
# ============================================================

def calculate_all(df):

    result_parts = []
    all_parameters = []

    grouped = list(
        df.groupby(
            ["latitude", "longitude"],
            sort=True,
        )
    )

    for scale in SCALES:

        print(f"\nSPI-{scale} számítása...")

        for number, (point, group) in enumerate(
            grouped,
            start=1,
        ):

            result, parameters = (
                calculate_spi_for_point(
                    group,
                    scale,
                )
            )

            result_parts.append(result)
            all_parameters.extend(parameters)

            if number % 10 == 0:
                print(
                    f"  Feldolgozva: {number}/50 rácspont"
                )

    output = pd.concat(
        result_parts,
        ignore_index=True,
    )

    output = output.sort_values(
        [
            "scale_months",
            "month_start_date",
            "latitude",
            "longitude",
        ]
    ).reset_index(drop=True)

    param_df = pd.DataFrame(
        all_parameters
    )

    expected_rows = (
        (600 - 2) * 50
        + (600 - 5) * 50
    )

    if len(output) != expected_rows:
        raise ValueError(
            f"SPI-rekordszám eltérés: {len(output)}"
        )

    if len(param_df) != 1200:
        raise ValueError(
            "Nem pontosan 1200 Gamma-illesztés történt."
        )

    if not np.isfinite(
        output["spi"]
    ).all():
        raise ValueError(
            "Nem véges SPI-érték található."
        )

    print("\nSPI számítás ellenőrzése: OK")

    return output, param_df


# ============================================================
# 6. REGIONÁLIS ÖSSZESÍTÉS
# ============================================================

def create_regional_summary(grid_df):

    """
    A rácsponti SPI-értékek területi átlagát
    és a száraz rácspontok arányát számolja.

    Fontos: a mean_grid_spi nem azonos
    a területileg aggregált csapadék
    önálló SPI-indexével.
    """

    regional = (
        grid_df.groupby(
            [
                "scale_months",
                "month_start_date",
            ],
            as_index=False,
        )
        .agg(
            grid_points=("spi", "size"),
            mean_grid_spi=("spi", "mean"),
            dry_grid_points=(
                "spi",
                lambda values: int(
                    (values <= -1.0).sum()
                ),
            ),
            severely_dry_grid_points=(
                "spi",
                lambda values: int(
                    (values <= -1.5).sum()
                ),
            ),
        )
    )

    if regional["grid_points"].ne(50).any():
        raise ValueError(
            "Hiányos rácsponti lefedettség."
        )

    regional["dry_grid_fraction"] = (
        regional["dry_grid_points"]
        / regional["grid_points"]
    )

    regional["severely_dry_grid_fraction"] = (
        regional["severely_dry_grid_points"]
        / regional["grid_points"]
    )

    return regional.sort_values(
        [
            "scale_months",
            "month_start_date",
        ]
    )


# ============================================================
# 7. EREDMÉNYEK MENTÉSE
# ============================================================

def save_results(grid, regional, params):

    for path in [
        OUTPUT_GRID,
        OUTPUT_REGIONAL,
        OUTPUT_PARAMETERS,
    ]:
        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

    grid.to_csv(
        OUTPUT_GRID,
        index=False,
    )

    regional.to_csv(
        OUTPUT_REGIONAL,
        index=False,
    )

    params.to_csv(
        OUTPUT_PARAMETERS,
        index=False,
    )

    print("\nElkészült fájlok:")

    for path in [
        OUTPUT_GRID,
        OUTPUT_REGIONAL,
        OUTPUT_PARAMETERS,
    ]:
        print(
            f"  {path.relative_to(ROOT)}"
        )


# ============================================================
# 8. FŐPROGRAM
# ============================================================

def main():

    print("=" * 72)
    print("DOLOMITOK – SPI-3 ÉS SPI-6, 1976–2025")
    print("=" * 72)

    df = load_monthly_data()

    grid, params = calculate_all(df)

    regional = create_regional_summary(
        grid
    )

    save_results(
        grid,
        regional,
        params,
    )

    print("\n" + "=" * 72)
    print("EREDMÉNYEK")
    print("=" * 72)

    for scale in SCALES:

        subset = grid.loc[
            grid["scale_months"] == scale
        ]

        summary = regional.loc[
            regional["scale_months"] == scale
        ]

        dry = (
            subset["spi"] <= -1.0
        ).sum()

        severe = (
            subset["spi"] <= -1.5
        ).sum()

        print(f"\nSPI-{scale}")
        print(f"  Rácsponti rekordok: {len(subset)}")
        print(f"  SPI-átlag: {subset['spi'].mean():+.4f}")
        print(f"  SPI-szórás: {subset['spi'].std():.4f}")
        print(f"  Mérsékelten vagy jobban száraz: {dry}")
        print(f"  Súlyosan vagy jobban száraz: {severe}")

        print("\n  Öt legalacsonyabb területi átlag:")

        driest = summary.nsmallest(
            5,
            "mean_grid_spi",
        )

        for row in driest.itertuples():

            print(
                f"    {row.month_start_date:%Y-%m}: "
                f"{row.mean_grid_spi:+.3f} "
                f"({row.dry_grid_points}/50 "
                "száraz rácspont)"
            )

    print("\nGamma-illesztések:", len(params))
    print("\nSPI-3 és SPI-6 számítás sikeres!")


if __name__ == "__main__":
    main()