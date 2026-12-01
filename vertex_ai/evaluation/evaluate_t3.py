
"""
Dolomites Weather
Vertex AI - T+3 modell független tesztelése.

Feladatok:
1. A korábban betanított modell betöltése GCS-ből.
2. A 2021-2025 közötti tesztadatok beolvasása.
3. Persistence baseline kiértékelése.
4. HistGradientBoosting-modell kiértékelése.
5. MAE, RMSE és R2 összehasonlítása.
6. A teszteredmények mentése Cloud Storage-ba.

FONTOS:
Ez a program NEM tanít új modellt.
A kiértékelést a Google Cloudban fogjuk futtatni.
"""

import io
import json
import logging
import math
import sys
import time
import uuid

from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd
import sklearn

from google.cloud import storage

from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score,
)


# ============================================================
# 1. KONFIGURÁCIÓ
# ============================================================

PROJECT_ID = "dolomites-weather-thesis-2026"

BUCKET_NAME = "dolomites-weather-thesis-2026-data"

# A korábban sikeresen betanított modell azonosítója.
MODEL_RUN_ID = "20261124T180646Z_e524793e"

MODEL_PREFIX = f"vertex-ai/models/t3/{MODEL_RUN_ID}"

TEST_PREFIX = "vertex-ai/datasets/t3/test/"

EVALUATION_PREFIX = "vertex-ai/evaluations/t3"

EXPECTED_TEST_RECORDS = 90950

TEST_START_DATE = pd.Timestamp("2021-01-01")
TEST_END_DATE = pd.Timestamp("2025-12-24")


# ============================================================
# 2. NAPLÓZÁS
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    stream=sys.stdout,
)

logger = logging.getLogger(__name__)


# ============================================================
# 3. METRIKÁK SZÁMÍTÁSA
# ============================================================

def calculate_metrics(y_true, y_pred):
    """
    Regressziós metrikák számítása.

    MAE:
        Átlagos abszolút hiba.

    RMSE:
        Négyzetes középhiba gyöke.

    R2:
        Determinációs együttható.
    """

    mae = mean_absolute_error(y_true, y_pred)

    mse = mean_squared_error(y_true, y_pred)

    rmse = math.sqrt(mse)

    r2 = r2_score(y_true, y_pred)

    return {
        "mae_c": float(mae),
        "rmse_c": float(rmse),
        "r2": float(r2),
    }


# ============================================================
# 4. MODELL ÉS METAADATOK BETÖLTÉSE
# ============================================================

def load_model_and_metadata(bucket):
    """
    A korábban mentett model.joblib és metrics.json
    fájlok betöltése Cloud Storage-ból.
    """

    logger.info("Korábban tanított modell betöltése...")

    model_blob = bucket.blob(
        f"{MODEL_PREFIX}/model.joblib"
    )

    metrics_blob = bucket.blob(
        f"{MODEL_PREFIX}/metrics.json"
    )

    # Csak saját, megbízható forrásból származó
    # joblib fájlt töltünk be.
    model_bytes = model_blob.download_as_bytes()

    artifact = joblib.load(io.BytesIO(model_bytes))

    # Támogatjuk a közvetlenül mentett estimatort,
    # illetve a modellt tartalmazó szótárat is.
    if hasattr(artifact, "predict"):
        model = artifact

    elif isinstance(artifact, dict):
        model = artifact.get("model")

        if model is None:
            model = artifact.get("estimator")

        if model is None or not hasattr(model, "predict"):
            raise ValueError(
                "A mentett objektumban nincs használható modell."
            )

    else:
        raise TypeError(
            "A betöltött modellformátum nem támogatott."
        )

    metadata = json.loads(
        metrics_blob.download_as_text()
    )

    if metadata.get("run_id") != MODEL_RUN_ID:
        raise ValueError(
            "A modell metaadatainak run_id értéke eltér."
        )

    if metadata.get("forecast_horizon_days") != 3:
        raise ValueError(
            "Nem T+3 modell metaadatait kaptuk."
        )

    feature_columns = metadata["feature_columns"]

    if len(feature_columns) != 21:
        raise ValueError(
            "Nem a várt 21 bemeneti feature szerepel."
        )

    logger.info("Modell betöltve: %s", MODEL_RUN_ID)

    logger.info(
        "Feature-ök száma: %d",
        len(feature_columns),
    )

    return model, feature_columns, metadata


# ============================================================
# 5. TESZTADATOK BETÖLTÉSE
# ============================================================

def load_test_data(client, feature_columns):
    """
    A BigQuery-ből korábban exportált
    test-*.csv állományok beolvasása GCS-ből.
    """

    logger.info("Tesztadatok beolvasása Cloud Storage-ból...")

    required_columns = list(feature_columns) + [
        "date",
        "grid_id",
        "target_temp_c",
    ]

    required_columns = list(dict.fromkeys(required_columns))

    numeric_columns = list(feature_columns) + [
        "target_temp_c",
    ]

    numeric_columns = list(dict.fromkeys(numeric_columns))

    dtypes = {
        column: "float32"
        for column in numeric_columns
    }

    dtypes["date"] = "string"
    dtypes["grid_id"] = "string"

    blobs = sorted(
        (
            blob
            for blob in client.list_blobs(
                BUCKET_NAME,
                prefix=TEST_PREFIX,
            )
            if blob.name.endswith(".csv")
            and blob.name.split("/")[-1].startswith("test-")
        ),
        key=lambda blob: blob.name,
    )

    if not blobs:
        raise RuntimeError(
            "Nem találhatók teszt CSV-fájlok a GCS-ben."
        )

    logger.info("CSV-fájlok száma: %d", len(blobs))

    dataframes = []

    for index, blob in enumerate(blobs, start=1):

        csv_bytes = blob.download_as_bytes()

        dataframe = pd.read_csv(
            io.BytesIO(csv_bytes),
            usecols=required_columns,
            dtype=dtypes,
        )

        # A BigQuery exportjában lehetnek
        # csak fejlécet tartalmazó CSV-fájlok.
        if dataframe.empty:
            continue

        dataframes.append(dataframe)

        if index % 20 == 0:
            logger.info(
                "Feldolgozott CSV-fájlok: %d/%d",
                index,
                len(blobs),
            )

    if not dataframes:
        raise RuntimeError(
            "A teszt CSV-fájlok nem tartalmaznak adatokat."
        )

    test_df = pd.concat(
        dataframes,
        ignore_index=True,
    )

    test_df["date"] = pd.to_datetime(
        test_df["date"],
        errors="raise",
    )

    # --------------------------------------------------------
    # Adatminőség-ellenőrzések
    # --------------------------------------------------------

    if len(test_df) != EXPECTED_TEST_RECORDS:
        raise ValueError(
            f"Hibás tesztrekordszám: {len(test_df)}. "
            f"Elvárt: {EXPECTED_TEST_RECORDS}."
        )

    if test_df[required_columns].isna().any().any():
        raise ValueError(
            "Hiányzó érték található a tesztadatokban."
        )

    if test_df.duplicated(
        subset=["date", "grid_id"]
    ).any():
        raise ValueError(
            "Duplikált dátum-grid_id kombináció található."
        )

    if test_df["date"].min() != TEST_START_DATE:
        raise ValueError(
            "A tesztidőszak kezdete nem megfelelő."
        )

    if test_df["date"].max() != TEST_END_DATE:
        raise ValueError(
            "A tesztidőszak vége nem megfelelő."
        )

    if test_df["grid_id"].nunique() != 50:
        raise ValueError(
            "Nem pontosan 50 földrajzi rácspont szerepel."
        )

    if not np.isfinite(
        test_df[numeric_columns].to_numpy()
    ).all():
        raise ValueError(
            "Végtelen vagy nem véges numerikus érték található."
        )

    logger.info(
        "Tesztadatok sikeresen betöltve: %d rekord.",
        len(test_df),
    )

    logger.info(
        "Időszak: %s - %s",
        test_df["date"].min().date(),
        test_df["date"].max().date(),
    )

    return test_df


# ============================================================
# 6. KIÉRTÉKELÉS
# ============================================================

def evaluate_model(model, test_df, feature_columns):
    """
    Persistence baseline és ML-modell kiértékelése
    pontosan ugyanazon a tesztadathalmazon.
    """

    logger.info("Független T+3 tesztelés indul...")

    X_test = test_df[feature_columns]

    y_test = test_df["target_temp_c"].to_numpy()

    # --------------------------------------------------------
    # 6.1 Persistence baseline
    # --------------------------------------------------------

    # Feltételezés:
    # a holnapi átlaghőmérséklet megegyezik
    # a mai átlaghőmérséklettel.

    baseline_predictions = test_df[
        "avg_temp_c"
    ].to_numpy()

    baseline_metrics = calculate_metrics(
        y_test,
        baseline_predictions,
    )

    logger.info(
        "Baseline MAE: %.4f °C",
        baseline_metrics["mae_c"],
    )

    # --------------------------------------------------------
    # 6.2 Betanított ML-modell
    # --------------------------------------------------------

    # FONTOS:
    # Itt nincs model.fit().
    # A modellt nem tanítjuk újra!

    model_predictions = model.predict(X_test)

    model_metrics = calculate_metrics(
        y_test,
        model_predictions,
    )

    logger.info(
        "ML-modell MAE: %.4f °C",
        model_metrics["mae_c"],
    )

    # --------------------------------------------------------
    # 6.3 Javulás kiszámítása
    # --------------------------------------------------------

    mae_improvement_pct = (
        (
            baseline_metrics["mae_c"]
            - model_metrics["mae_c"]
        )
        / baseline_metrics["mae_c"]
    ) * 100

    rmse_improvement_pct = (
        (
            baseline_metrics["rmse_c"]
            - model_metrics["rmse_c"]
        )
        / baseline_metrics["rmse_c"]
    ) * 100

    logger.info(
        "MAE javulás: %.2f%%",
        mae_improvement_pct,
    )

    logger.info(
        "RMSE javulás: %.2f%%",
        rmse_improvement_pct,
    )

    return {
        "baseline_metrics": baseline_metrics,
        "model_metrics": model_metrics,
        "mae_improvement_pct": float(
            mae_improvement_pct
        ),
        "rmse_improvement_pct": float(
            rmse_improvement_pct
        ),
    }


# ============================================================
# 7. EREDMÉNYEK MENTÉSE
# ============================================================

def save_results(bucket, results):
    """
    Új, egyedi kiértékelési futás létrehozása.

    A korábban mentett modellt és a tanítási
    metrikákat nem írjuk felül.
    """

    timestamp = datetime.now(
        timezone.utc
    ).strftime("%Y%m%dT%H%M%SZ")

    run_id = f"{timestamp}_{uuid.uuid4().hex[:8]}"

    output_path = (
        f"{EVALUATION_PREFIX}/"
        f"{run_id}/metrics_test.json"
    )

    blob = bucket.blob(output_path)

    results["evaluation_run_id"] = run_id

    blob.upload_from_string(
        json.dumps(
            results,
            indent=2,
            ensure_ascii=False,
        ),
        content_type="application/json",
        if_generation_match=0,
    )

    logger.info(
        "Teszteredmények elmentve: gs://%s/%s",
        BUCKET_NAME,
        output_path,
    )


# ============================================================
# 8. FŐPROGRAM
# ============================================================

def main():

    start_time = time.perf_counter()

    logger.info("=" * 60)
    logger.info("DOLOMITES WEATHER - T+3 FÜGGETLEN TESZT")
    logger.info("=" * 60)

    client = storage.Client(project=PROJECT_ID)

    bucket = client.bucket(BUCKET_NAME)

    # Korábban betanított modell.
    model, feature_columns, training_metadata = (
        load_model_and_metadata(bucket)
    )

    # Eddig nem használt tesztadatok.
    test_df = load_test_data(
        client,
        feature_columns,
    )

    # Kiértékelés.
    evaluation = evaluate_model(
        model,
        test_df,
        feature_columns,
    )

    elapsed_seconds = time.perf_counter() - start_time

    # Reprodukálhatósághoz szükséges metaadatok.
    results = {
        "project": PROJECT_ID,
        "model_name": training_metadata["model_name"],
        "model_run_id": MODEL_RUN_ID,
        "forecast_horizon_days": 3,
        "test_records": int(len(test_df)),
        "test_first_date": str(
            test_df["date"].min().date()
        ),
        "test_last_date": str(
            test_df["date"].max().date()
        ),
        "feature_columns": feature_columns,
        "sklearn_version": sklearn.__version__,
        **evaluation,
        "evaluation_seconds": float(elapsed_seconds),
    }

    # Eredmények mentése Google Cloud Storage-ba.
    save_results(bucket, results)

    logger.info("=" * 60)
    logger.info("T+3 FÜGGETLEN TESZT SIKERESEN BEFEJEZVE")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
