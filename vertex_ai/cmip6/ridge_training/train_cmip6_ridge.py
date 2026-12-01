
# ============================================================
# DOLOMITES WEATHER - VERTEX AI
# CMIP6 klimatologiai hibakorrekcio Ridge-regresszioval
#
# Train:      1985-1994
# Validation: 1995-2004
# Test:       2005-2014
#
# A tesztadatokat NEM hasznaljuk modellvalasztasra.
# A modell nem oteves idojaras-elorejelzo rendszer,
# hanem a CMIP6 klimatologiai eltéréseit korrigalja.
# ============================================================

import io
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import joblib
import numpy as np
import pandas as pd

from google.cloud import storage

from sklearn.compose import ColumnTransformer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import (
    OneHotEncoder,
    PolynomialFeatures,
    StandardScaler,
)


PROJECT_ID = "dolomites-weather-thesis-2026"
BUCKET = "dolomites-weather-thesis-2026-data"

INPUT_OBJECT = (
    "vertex-ai/cmip6/ml/datasets/"
    "historical_aligned_10_models.csv"
)

RUNS_PREFIX = "vertex-ai/cmip6/ml/runs"

NUMERIC_FEATURES = [
    "latitude",
    "longitude",
    "cmip6_mean_temp_c",
]

CATEGORICAL_FEATURES = ["model"]

TARGET = "target_correction_c"

ALPHAS = [0.01, 0.1, 1.0, 10.0, 100.0, 1000.0]

EXPECTED_MODELS = 10
EXPECTED_GRIDS = 50


def load_and_split(client):
    """Historikus adatok betoltese es ellenorzese."""

    blob = client.bucket(BUCKET).blob(INPUT_OBJECT)

    df = pd.read_csv(
        io.BytesIO(blob.download_as_bytes()),
        dtype={
            "model": str,
            "grid_id": str,
            "period_type": str,
        },
    )

    required = set(
        NUMERIC_FEATURES
        + CATEGORICAL_FEATURES
        + [
            "grid_id",
            "period_type",
            "era5_mean_temp_c",
            "raw_error_c",
        ]
    )

    if required - set(df.columns):
        raise ValueError(
            f"Hianyzo oszlopok: {required - set(df.columns)}"
        )

    if len(df) != 1500 or df[list(required)].isna().any().any():
        raise ValueError("Hianyos vagy hibas bemeneti adatok.")

    if df.duplicated(
        ["model", "period_type", "grid_id"]
    ).any():
        raise ValueError("Duplikalt historikus rekord.")

    if set(df["period_type"]) != {
        "train", "validation", "test"
    }:
        raise ValueError("Hibas idoszakok.")

    numeric = NUMERIC_FEATURES + [
        "era5_mean_temp_c",
        "raw_error_c",
    ]

    if not np.isfinite(
        df[numeric].to_numpy(dtype=float)
    ).all():
        raise ValueError("Nem veges numerikus ertek.")

    if not np.allclose(
        df["cmip6_mean_temp_c"]
        - df["era5_mean_temp_c"],
        df["raw_error_c"],
        atol=1e-5,
        rtol=0,
    ):
        raise ValueError("Hibas historikus CMIP6-ERA5 elteres.")

    # A felugyelt tanulas celvaltozoja.
    # Az ERA5-et nem adjuk at bemeneti feature-kent.
    df[TARGET] = (
        df["era5_mean_temp_c"]
        - df["cmip6_mean_temp_c"]
    )

    splits = {}

    for period in ("train", "validation", "test"):
        frame = df.loc[
            df["period_type"] == period
        ].copy()

        if (
            len(frame) != EXPECTED_MODELS * EXPECTED_GRIDS
            or frame["model"].nunique() != EXPECTED_MODELS
            or frame["grid_id"].nunique() != EXPECTED_GRIDS
        ):
            raise ValueError(
                f"{period}: hibas modell- vagy racspontlefedettseg."
            )

        splits[period] = frame

    # Minden idoszakban pontosan ugyanazok a modell-
    # racspont kombinaciok szerepeljenek.
    keys = set(
        zip(
            splits["train"]["model"],
            splits["train"]["grid_id"],
        )
    )

    for period in ("validation", "test"):
        other_keys = set(
            zip(
                splits[period]["model"],
                splits[period]["grid_id"],
            )
        )

        if other_keys != keys:
            raise ValueError(
                f"{period}: eltero modell-racspont keszlet."
            )

    return (
        splits["train"],
        splits["validation"],
        splits["test"],
    )


def pipeline_for_alpha(alpha):
    """A Ridge ML-pipeline letrehozasa."""

    # Nemlinearis terbeli es homersekleti
    # kolcsonhatasok polinom feature-okkal.
    numeric_pipeline = Pipeline([
        (
            "polynomial",
            PolynomialFeatures(
                degree=2,
                include_bias=False,
            ),
        ),
        ("scale", StandardScaler()),
    ])

    # Modellazonosito kategoriak kezelese.
    features = ColumnTransformer([
        (
            "numeric",
            numeric_pipeline,
            NUMERIC_FEATURES,
        ),
        (
            "model",
            OneHotEncoder(
                handle_unknown="ignore",
                sparse_output=False,
            ),
            CATEGORICAL_FEATURES,
        ),
    ])

    return Pipeline([
        ("features", features),
        ("ridge", Ridge(alpha=float(alpha))),
    ])


def metrics(y_true, y_pred):
    """Homersekleti hibamutatok."""

    errors = (
        np.asarray(y_pred, dtype=float)
        - np.asarray(y_true, dtype=float)
    )

    return {
        "bias_c": float(np.mean(errors)),
        "mae_c": float(
            mean_absolute_error(y_true, y_pred)
        ),
        "rmse_c": float(
            np.sqrt(mean_squared_error(y_true, y_pred))
        ),
    }


def predictions_for_period(
    frame,
    model,
    grid_bias,
    period,
):
    """Ridge, nyers CMIP6 es grid-bias osszehasonlitasa."""

    baseline = frame.merge(
        grid_bias,
        on=["model", "grid_id"],
        how="left",
        validate="one_to_one",
    )

    if baseline["grid_train_correction_c"].isna().any():
        raise ValueError(
            f"{period}: hianyzo baseline-parameter."
        )

    actual_correction = baseline[
        TARGET
    ].to_numpy(dtype=float)

    raw_correction = np.zeros(
        len(frame),
        dtype=float,
    )

    grid_correction = baseline[
        "grid_train_correction_c"
    ].to_numpy(dtype=float)

    ridge_correction = model.predict(frame)

    scores = {
        "raw": metrics(
            actual_correction,
            raw_correction,
        ),
        "grid_bias": metrics(
            actual_correction,
            grid_correction,
        ),
        "ridge": metrics(
            actual_correction,
            ridge_correction,
        ),
    }

    predictions = frame[
        [
            "model",
            "grid_id",
            "latitude",
            "longitude",
            "cmip6_mean_temp_c",
            TARGET,
        ]
    ].copy()

    predictions["period_type"] = period

    predictions["raw_pred_temp_c"] = (
        frame["cmip6_mean_temp_c"].to_numpy()
    )

    predictions["grid_bias_pred_temp_c"] = (
        predictions["raw_pred_temp_c"]
        + grid_correction
    )

    predictions["ridge_pred_temp_c"] = (
        predictions["raw_pred_temp_c"]
        + ridge_correction
    )

    predictions["era5_actual_temp_c"] = (
        predictions["raw_pred_temp_c"]
        + actual_correction
    )

    return scores, predictions


def upload_text(client, key, content, content_type):
    """Szoveges eredmeny feltoltese a GCS-be."""

    client.bucket(BUCKET).blob(key).upload_from_string(
        content,
        content_type=content_type,
    )


def main():

    print("=" * 65)
    print("DOLOMITES WEATHER - VERTEX AI CMIP6 RIDGE")
    print("=" * 65)

    client = storage.Client(project=PROJECT_ID)

    train, validation, test = load_and_split(client)

    print(
        "Adatellenorzes: "
        "500 train / 500 validation / 500 test - PASS",
        flush=True,
    )

    # --------------------------------------------------------
    # 1. Hyperparameter-optimalizalas csak a validacion
    # --------------------------------------------------------

    tuning = []
    best_model = None
    best_alpha = None
    best_key = None

    for alpha in ALPHAS:

        candidate = pipeline_for_alpha(alpha)

        candidate.fit(
            train,
            train[TARGET],
        )

        score = metrics(
            validation[TARGET],
            candidate.predict(validation),
        )

        tuning.append({
            "alpha": alpha,
            **score,
        })

        print(
            f"Ridge alpha={alpha:g}: "
            f"validation MAE={score['mae_c']:.4f} C",
            flush=True,
        )

        selection_key = (
            score["mae_c"],
            score["rmse_c"],
            alpha,
        )

        if best_key is None or selection_key < best_key:
            best_key = selection_key
            best_model = candidate
            best_alpha = alpha

    # --------------------------------------------------------
    # 2. Eros baseline: modellenkenti racspont-bias
    #    Kizarolag az 1985-1994-es train adatokbol!
    # --------------------------------------------------------

    grid_bias = train[
        ["model", "grid_id", TARGET]
    ].rename(
        columns={
            TARGET: "grid_train_correction_c"
        }
    )

    # --------------------------------------------------------
    # 3. A kivalasztott modell ertekelese
    # --------------------------------------------------------

    all_predictions = []
    results = {}

    for period, frame in (
        ("train", train),
        ("validation", validation),
        ("test", test),
    ):

        scores, predictions = predictions_for_period(
            frame,
            best_model,
            grid_bias,
            period,
        )

        results[period] = scores
        all_predictions.append(predictions)

        print(
            f"{period} | "
            f"Ridge MAE={scores['ridge']['mae_c']:.4f} | "
            f"Grid-bias MAE={scores['grid_bias']['mae_c']:.4f} | "
            f"Raw MAE={scores['raw']['mae_c']:.4f} C",
            flush=True,
        )

    # --------------------------------------------------------
    # 4. Modell es metrikak mentese a GCS-be
    # --------------------------------------------------------

    run_id = (
        datetime.now(timezone.utc).strftime(
            "%Y%m%dT%H%M%SZ"
        )
        + "_"
        + uuid4().hex[:8]
    )

    prefix = f"{RUNS_PREFIX}/ridge_{run_id}"

    manifest = {
        "project": PROJECT_ID,
        "run_id": run_id,
        "description": (
            "Ridge correction for 10-year CMIP6 "
            "climatologies; not 5-year weather prediction"
        ),
        "selected_by": "validation_mae_only",
        "selected_alpha": best_alpha,
        "train_period": "1985-1994",
        "validation_period": "1995-2004",
        "test_period": "2005-2014",
        "features": (
            NUMERIC_FEATURES + CATEGORICAL_FEATURES
        ),
        "target": TARGET,
        "data_source": (
            f"gs://{BUCKET}/{INPUT_OBJECT}"
        ),
        "tuning_validation": tuning,
        "metrics": results,
        "limitations": [
            "Spatially correlated grid points",
            "NEX-GDDP-CMIP6 already bias adjusted",
            "Earlier spatial analysis partly used test years",
            "One training decade limits generalization",
        ],
    }

    local_model = Path(
        "/tmp/cmip6_ridge_model.joblib"
    )

    joblib.dump(
        {
            "pipeline": best_model,
            "train_grid_bias": grid_bias,
            "manifest": manifest,
        },
        local_model,
    )

    client.bucket(BUCKET).blob(
        f"{prefix}/model.joblib"
    ).upload_from_filename(
        str(local_model)
    )

    upload_text(
        client,
        f"{prefix}/metrics.json",
        json.dumps(
            manifest,
            ensure_ascii=False,
            indent=2,
        ),
        "application/json",
    )

    combined_predictions = pd.concat(
        all_predictions,
        ignore_index=True,
    )

    upload_text(
        client,
        f"{prefix}/predictions.csv",
        combined_predictions.to_csv(index=False),
        "text/csv",
    )

    print()
    print("Kivalasztott alpha:", best_alpha)
    print(
        "Modell es eredmenyek:",
        f"gs://{BUCKET}/{prefix}/",
        flush=True,
    )

    print("VERTEX CMIP6 RIDGE TRAINING: PASS")


if __name__ == "__main__":
    main()
