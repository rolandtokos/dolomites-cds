# ============================================================
# DOLOMITES WEATHER
# Vertex AI Ridge - modellenkenti teszteredmenyek
#
# A 2005-2014-es historikus tesztidoszakon
# osszehasonlitjuk a kovetkezo modszereket:
#   1. Nyers CMIP6
#   2. Ridge ML
#   3. Grid-bias
# ============================================================

from pathlib import Path

import numpy as np
import pandas as pd


BASE_DIR = Path(__file__).resolve().parent
RESULTS_DIR = BASE_DIR / "results"

INPUT_FILE = RESULTS_DIR / "predictions.csv"
OUTPUT_FILE = RESULTS_DIR / "per_model_test_metrics.csv"


def mae(actual, prediction):
    return float(
        np.mean(
            np.abs(
                np.asarray(actual)
                - np.asarray(prediction)
            )
        )
    )


def rmse(actual, prediction):
    error = (
        np.asarray(actual)
        - np.asarray(prediction)
    )
    return float(np.sqrt(np.mean(error ** 2)))


def main():

    print("=" * 65)
    print("DOLOMITES WEATHER - RIDGE MODEL ANALYSIS")
    print("=" * 65)

    df = pd.read_csv(INPUT_FILE)

    required = {
        "model",
        "grid_id",
        "period_type",
        "era5_actual_temp_c",
        "raw_pred_temp_c",
        "ridge_pred_temp_c",
        "grid_bias_pred_temp_c",
    }

    missing = required - set(df.columns)

    if missing:
        raise ValueError(f"Hianyzo oszlopok: {missing}")

    test = df[
        df["period_type"] == "test"
    ].copy()

    if len(test) != 500:
        raise ValueError("Nem 500 tesztrekord.")

    if test["model"].nunique() != 10:
        raise ValueError("Nem 10 klimamodell.")

    if test.duplicated(["model", "grid_id"]).any():
        raise ValueError("Duplikalt tesztrekord.")

    numeric = [
        "era5_actual_temp_c",
        "raw_pred_temp_c",
        "ridge_pred_temp_c",
        "grid_bias_pred_temp_c",
    ]

    if not np.isfinite(
        test[numeric].to_numpy(dtype=float)
    ).all():
        raise ValueError("Ervenytelen numerikus adat.")

    rows = []

    for model, group in test.groupby("model"):

        if len(group) != 50:
            raise ValueError(
                f"{model}: nem 50 racspont."
            )

        actual = group["era5_actual_temp_c"]

        raw_mae = mae(
            actual,
            group["raw_pred_temp_c"],
        )

        ridge_mae = mae(
            actual,
            group["ridge_pred_temp_c"],
        )

        grid_mae = mae(
            actual,
            group["grid_bias_pred_temp_c"],
        )

        rows.append({
            "model": model,
            "raw_mae_c": raw_mae,
            "ridge_mae_c": ridge_mae,
            "grid_bias_mae_c": grid_mae,
            "ridge_rmse_c": rmse(
                actual,
                group["ridge_pred_temp_c"],
            ),
            "grid_bias_rmse_c": rmse(
                actual,
                group["grid_bias_pred_temp_c"],
            ),
            "ridge_vs_grid_mae_c": ridge_mae - grid_mae,
            "ridge_beats_grid": ridge_mae < grid_mae,
        })

    results = pd.DataFrame(rows)

    results = results.sort_values(
        "ridge_vs_grid_mae_c"
    )

    results.to_csv(
        OUTPUT_FILE,
        index=False,
        float_format="%.6f",
    )

    print()
    print("MODELLENKENTI TESZT MAE (C):")

    print(
        results[
            [
                "model",
                "raw_mae_c",
                "ridge_mae_c",
                "grid_bias_mae_c",
                "ridge_vs_grid_mae_c",
            ]
        ].to_string(
            index=False,
            float_format=lambda value: f"{value:.4f}",
        )
    )

    print()
    print(
        "Ridge jobb, mint a grid-bias:",
        int(results["ridge_beats_grid"].sum()),
        "/ 10 modell",
    )

    print()
    print("Eredmenyfajl:", OUTPUT_FILE)
    print("RIDGE MODEL ANALYSIS: PASS")


if __name__ == "__main__":
    main()