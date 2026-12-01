
# ============================================================
# DOLOMITES WEATHER
# Historikus CMIP6 -> ERA5 klimatologiai bias baseline-ok
#
# Train: 1985-1994 (a korrekcio becslese)
# Validation: 1995-2004 (a modszer valasztasa)
# Test: 2005-2014 (zarolt, leiro ertekeles)
#
# A CMIP6 historikus futasai nem naptari evre szolo
# idojaras-elorejelzesek; csak evtizedes klimatologiai
# atlagokat hasonlitunk ossze.
# ============================================================

import json
from pathlib import Path

import numpy as np
import pandas as pd


BASE_DIR = Path(__file__).resolve().parent
INPUT_DIR = BASE_DIR / "historical_aligned"

METHODS = (
    "raw",
    "model_mean_bias",
    "grid_bias",
)

PERIODS = (
    "train",
    "validation",
    "test",
)


def load_latest():
    """A legtobb modellt tartalmazo historikus CSV betoltese."""

    files = list(
        INPUT_DIR.glob("historical_aligned_*_models.csv")
    )

    if not files:
        raise FileNotFoundError(
            "Nincs historikus osszekapcsolt CSV."
        )

    source = max(
        files,
        key=lambda p: int(p.stem.split("_")[-2]),
    )

    df = pd.read_csv(
        source,
        dtype={
            "model": str,
            "period_type": str,
            "grid_id": str,
        },
    )

    required = {
        "model",
        "period_type",
        "grid_id",
        "cmip6_mean_temp_c",
        "era5_mean_temp_c",
        "raw_error_c",
    }

    if required - set(df.columns):
        raise ValueError(
            f"Hianyzo oszlopok: {required - set(df.columns)}"
        )

    if df[list(required)].isna().any().any():
        raise ValueError("Hianyzo adat.")

    if df.duplicated(
        ["model", "period_type", "grid_id"]
    ).any():
        raise ValueError(
            "Duplikalt modell-idoszak-racspont."
        )

    if set(df["period_type"]) != set(PERIODS):
        raise ValueError("Nem vart idoszakok.")

    n_models = df["model"].nunique()

    if len(df) != n_models * 150:
        raise ValueError(
            "Nem teljes a 3x50 rekord minden modellnel."
        )

    grids = set(df["grid_id"])

    if len(grids) != 50:
        raise ValueError("Nem 50 racspont.")

    for (_, _), group in df.groupby(
        ["model", "period_type"]
    ):
        if set(group["grid_id"]) != grids:
            raise ValueError(
                "Eltero vagy hianyos racspontkeszlet."
            )

    nums = [
        "cmip6_mean_temp_c",
        "era5_mean_temp_c",
        "raw_error_c",
    ]

    if not np.isfinite(
        df[nums].to_numpy(dtype=float)
    ).all():
        raise ValueError(
            "Nem veges homersekleti adat."
        )

    if not np.allclose(
        df["cmip6_mean_temp_c"]
        - df["era5_mean_temp_c"],
        df["raw_error_c"],
        atol=1e-5,
        rtol=0,
    ):
        raise ValueError(
            "Az eredeti hibaoszlop hibas."
        )

    return source, df, n_models


def calculate_metrics(actual, predicted):
    """Bias, MAE es RMSE szamitasa."""

    errors = (
        np.asarray(predicted, dtype=float)
        - np.asarray(actual, dtype=float)
    )

    return {
        "bias_c": float(np.mean(errors)),
        "mae_c": float(
            np.mean(np.abs(errors))
        ),
        "rmse_c": float(
            np.sqrt(np.mean(errors ** 2))
        ),
    }


def main():

    print("=" * 65)
    print("DOLOMITES WEATHER - HISTORICAL BIAS BASELINES")
    print("=" * 65)

    source, data, n_models = load_latest()

    print("Bemenet:", source)
    print("Modellek:", n_models)
    print("Rekordok:", len(data))

    # --------------------------------------------------------
    # 1. A korrekcios parameterek kizarolag a train
    #    idoszakbol szarmaznak.
    # --------------------------------------------------------

    train = data.loc[
        data["period_type"] == "train"
    ].copy()

    train["train_bias_c"] = (
        train["cmip6_mean_temp_c"]
        - train["era5_mean_temp_c"]
    )

    # Egyetlen atlagos eltolasi parameter modellenkent.
    per_model_bias = (
        train.groupby(
            "model",
            as_index=False,
        )
        .agg(
            model_train_bias_c=(
                "train_bias_c", "mean"
            )
        )
    )

    # Kulon eltolasi parameter minden modell-racspont
    # kombinaciohoz.
    per_grid_bias = train[
        ["model", "grid_id", "train_bias_c"]
    ].copy()

    # --------------------------------------------------------
    # 2. A tanitoidoszaki korrekciok hozzarendelese
    #    minden idoszakhoz.
    # --------------------------------------------------------

    predictions = data.merge(
        per_model_bias,
        on="model",
        how="left",
        validate="many_to_one",
    )

    predictions = predictions.merge(
        per_grid_bias,
        on=["model", "grid_id"],
        how="left",
        validate="many_to_one",
    )

    if predictions[
        ["model_train_bias_c", "train_bias_c"]
    ].isna().any().any():
        raise ValueError(
            "Hianyzo tanitoidoszaki bias."
        )

    # --------------------------------------------------------
    # 3. Har baseline predikcio
    # --------------------------------------------------------

    # Korrekcio nelkuli CMIP6.
    predictions["pred_raw_c"] = (
        predictions["cmip6_mean_temp_c"]
    )

    # Modellenkenti atlagos hibakorrekcio.
    predictions["pred_model_mean_bias_c"] = (
        predictions["cmip6_mean_temp_c"]
        - predictions["model_train_bias_c"]
    )

    # Racspontonkénti hibakorrekcio.
    predictions["pred_grid_bias_c"] = (
        predictions["cmip6_mean_temp_c"]
        - predictions["train_bias_c"]
    )

    # --------------------------------------------------------
    # 4. Hibamutatok minden idoszakra
    # --------------------------------------------------------

    rows = []

    for period in PERIODS:

        subset = predictions[
            predictions["period_type"] == period
        ]

        for method in METHODS:

            metrics = calculate_metrics(
                subset["era5_mean_temp_c"],
                subset[f"pred_{method}_c"],
            )

            rows.append({
                "period_type": period,
                "method": method,
                "n_model_grid_pairs": len(subset),
                **metrics,
            })

    overall = pd.DataFrame(rows)

    # --------------------------------------------------------
    # 5. Modellvalasztas csak a validation idoszakon
    # --------------------------------------------------------

    validation = overall[
        overall["period_type"] == "validation"
    ]

    selected = str(
        validation.sort_values(
            ["mae_c", "rmse_c", "method"]
        ).iloc[0]["method"]
    )

    # --------------------------------------------------------
    # 6. Modellenkenti hibamutatok
    # --------------------------------------------------------

    model_rows = []

    for (model, period), subset in predictions.groupby(
        ["model", "period_type"]
    ):

        for method in METHODS:

            model_rows.append({
                "model": model,
                "period_type": period,
                "method": method,
                "n_grid_points": len(subset),
                **calculate_metrics(
                    subset["era5_mean_temp_c"],
                    subset[f"pred_{method}_c"],
                ),
            })

    per_model_metrics = pd.DataFrame(model_rows)

    # --------------------------------------------------------
    # 7. Eredmenyek mentese
    # --------------------------------------------------------

    output_dir = (
        BASE_DIR
        / f"historical_baselines_{n_models:02d}_models"
    )

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    predictions.to_csv(
        output_dir / "baseline_predictions.csv",
        index=False,
        float_format="%.8f",
    )

    overall.to_csv(
        output_dir / "baseline_metrics.csv",
        index=False,
        float_format="%.8f",
    )

    per_model_metrics.to_csv(
        output_dir / "baseline_per_model_metrics.csv",
        index=False,
        float_format="%.8f",
    )

    selected_validation = overall[
        (overall["period_type"] == "validation")
        & (overall["method"] == selected)
    ].iloc[0]

    selected_test = overall[
        (overall["period_type"] == "test")
        & (overall["method"] == selected)
    ].iloc[0]

    with (
        output_dir / "baseline_selection.json"
    ).open(
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            {
                "selected_by": "validation_mae_only",
                "selected_method": selected,
                "n_models": n_models,
                "train_period": "1985-1994",
                "validation_period": "1995-2004",
                "test_period": "2005-2014",
                "validation_mae_c": float(
                    selected_validation["mae_c"]
                ),
                "test_mae_c": float(
                    selected_test["mae_c"]
                ),
            },
            file,
            indent=2,
            ensure_ascii=False,
        )

    # --------------------------------------------------------
    # 8. Eredmenyek megjelenitese
    # --------------------------------------------------------

    print()
    print(
        "OSSZESITETT HIBAK "
        "(modellek es racspontok menten):"
    )

    print(
        overall.to_string(
            index=False,
            float_format=lambda x: f"{x:.4f}",
        )
    )

    print()
    print(
        "VALIDACION ALAPJAN KIVALASZTOTT MODSZER:",
        selected,
    )

    print(
        "Teszt MAE (2005-2014):",
        f"{selected_test['mae_c']:.4f} C",
    )

    print(
        "Teszt RMSE (2005-2014):",
        f"{selected_test['rmse_c']:.4f} C",
    )

    print()
    print("Kimenet:", output_dir)

    print()
    print("HISTORICAL BIAS BASELINES: PASS")


if __name__ == "__main__":
    main()
