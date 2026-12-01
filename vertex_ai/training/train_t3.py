
"""
Dolomites Weather
Vertex AI Custom Training - T+3 hőmérséklet-előrejelzés.

Feladatok:
1. Tanító- és validációs CSV-k beolvasása Cloud Storage-ból.
2. A bemeneti feature-ök ellenőrzése.
3. Referenciamodell kiértékelése.
4. HistGradientBoostingRegressor betanítása.
5. Validációs metrikák kiszámítása.
6. Modell és metrikák mentése Cloud Storage-ba.

FONTOS:
A programot Vertex AI Custom Jobban fogjuk futtatni.
A laptopon nem végzünk modelltanítást.
"""

import io
import json
import logging
import math
import tempfile
import time
import uuid

from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn

from google.cloud import storage

from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score,
)


# ============================================================
# 1. GOOGLE CLOUD KONFIGURÁCIÓ
# ============================================================

PROJECT_ID = "dolomites-weather-thesis-2026"

BUCKET_NAME = "dolomites-weather-thesis-2026-data"

DATASET_PREFIX = "vertex-ai/datasets/t3"

MODEL_PREFIX = "vertex-ai/models/t3"

TARGET_COLUMN = "target_temp_c"

RANDOM_STATE = 42

EXPECTED_TRAIN_ROWS = 728700
EXPECTED_VALIDATION_ROWS = 91000

EXPECTED_GRID_COUNT = 50


# ============================================================
# 2. MODELLBEMENETEK
#
# Kizárólag az előrejelzés napján ismert változók.
#
# A date, grid_id és target_temp_c oszlopok
# NEM szerepelnek a bemeneti feature-listában.
# ============================================================

FEATURE_COLUMNS = [
    # Földrajzi jellemzők.
    "latitude",
    "longitude",

    # Aktuális napi meteorológia.
    "avg_temp_c",
    "min_temp_c",
    "max_temp_c",
    "daily_precipitation_mm",
    "avg_wind_speed_10m",
    "avg_surface_pressure_pa",

    # Késleltetett hőmérséklet.
    "temp_lag_1",
    "temp_lag_3",
    "temp_lag_7",
    "temp_lag_29",

    # Késleltetett csapadék.
    "precip_lag_1",
    "precip_lag_7",

    # Késleltetett szélsebesség.
    "wind_lag_1",

    # Gördülő statisztikák.
    "temp_mean_7d",
    "temp_mean_30d",
    "precip_sum_7d",

    # Szezonális változók.
    "day_of_year_sin",
    "day_of_year_cos",
    "year",
]

METADATA_COLUMNS = [
    "date",
    "grid_id",
]

REQUIRED_COLUMNS = (
    METADATA_COLUMNS
    + FEATURE_COLUMNS
    + [TARGET_COLUMN]
)

# A numerikus adatokat FLOAT32 formában olvassuk.
# Ez csökkenti a memóriaterhelést.
CSV_DTYPES = {
    column: "float32"
    for column in FEATURE_COLUMNS + [TARGET_COLUMN]
}

CSV_DTYPES.update({
    "date": "string",
    "grid_id": "string",
})


# ============================================================
# 3. NAPLÓZÁS
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format=(
        "%(asctime)s | "
        "%(levelname)s | "
        "%(message)s"
    ),
)

logger = logging.getLogger("dolomites_vertex_t3")


# ============================================================
# 4. CLOUD STORAGE CSV-FÁJLOK BETÖLTÉSE
# ============================================================

def load_dataset(
    client: storage.Client,
    split: str,
    expected_rows: int,
) -> pd.DataFrame:
    """
    Beolvassa az adott adathalmaz CSV-fájljait.

    A CSV-fájlok a Google Cloud Storage-ban vannak.

    A Vertex AI futtatókörnyezetének memóriájába
    töltjük őket, nem a felhasználó laptopjára.

    A csak fejlécet tartalmazó fájlokat kihagyjuk.
    """

    prefix = f"{DATASET_PREFIX}/{split}/"

    logger.info(
        "Adathalmaz betöltése: gs://%s/%s",
        BUCKET_NAME,
        prefix,
    )

    blobs = sorted(
        (
            blob
            for blob in client.list_blobs(
                BUCKET_NAME,
                prefix=prefix,
            )
            if blob.name.endswith(".csv")
            and blob.name.rsplit("/", 1)[-1].startswith(
                f"{split}-"
            )
        ),
        key=lambda blob: blob.name,
    )

    if not blobs:
        raise RuntimeError(
            f"Nem találhatók CSV-fájlok: {prefix}"
        )

    logger.info(
        "Talált CSV-fájlok száma: %s",
        len(blobs),
    )

    frames = []

    for index, blob in enumerate(blobs, start=1):

        # Az adott CSV beolvasása a felhőbeli
        # futtatókörnyezet memóriájába.
        content = blob.download_as_bytes()

        dataframe = pd.read_csv(
            io.BytesIO(content),
            usecols=REQUIRED_COLUMNS,
            dtype=CSV_DTYPES,
        )

        # A BigQuery több olyan CSV-shardot is
        # létrehozhat, amely csak fejlécet tartalmaz.
        if not dataframe.empty:
            frames.append(dataframe)

        if index % 100 == 0:
            logger.info(
                "%s: %s / %s CSV feldolgozva",
                split,
                index,
                len(blobs),
            )

    if not frames:
        raise RuntimeError(
            f"Az adathalmaz üres: {split}"
        )

    data = pd.concat(
        frames,
        ignore_index=True,
    )

    # Memória felszabadítása.
    del frames

    logger.info(
        "%s: beolvasott rekordok: %s",
        split,
        len(data),
    )

    if len(data) != expected_rows:
        raise ValueError(
            f"Hibás rekordszám ({split}): "
            f"{len(data)}, várt: {expected_rows}"
        )

    return data


# ============================================================
# 5. ADATMINŐSÉG-ELLENŐRZÉS
# ============================================================

def validate_dataset(
    data: pd.DataFrame,
    split: str,
) -> None:
    """
    Ellenőrzi a tanítás előtti alapfeltételeket.
    """

    missing_columns = (
        set(REQUIRED_COLUMNS)
        - set(data.columns)
    )

    if missing_columns:
        raise ValueError(
            f"Hiányzó oszlopok ({split}): "
            f"{sorted(missing_columns)}"
        )

    if data[REQUIRED_COLUMNS].isna().any().any():
        raise ValueError(
            f"Hiányzó érték található: {split}"
        )

    duplicate_count = data.duplicated(
        subset=["date", "grid_id"]
    ).sum()

    if duplicate_count != 0:
        raise ValueError(
            f"Duplikált rekordok ({split}): "
            f"{duplicate_count}"
        )

    grid_count = data["grid_id"].nunique()

    if grid_count != EXPECTED_GRID_COUNT:
        raise ValueError(
            f"Hibás rácspontszám ({split}): "
            f"{grid_count}"
        )

    numeric_values = data[
        FEATURE_COLUMNS + [TARGET_COLUMN]
    ].to_numpy(dtype=np.float64)

    if not np.isfinite(numeric_values).all():
        raise ValueError(
            f"Nem véges numerikus érték: {split}"
        )

    logger.info(
        "%s: adatminőség rendben | "
        "rekordok=%s | grid=%s | dátum=%s...%s",
        split,
        len(data),
        grid_count,
        data["date"].min(),
        data["date"].max(),
    )


# ============================================================
# 6. REGRESSZIÓS METRIKÁK
# ============================================================

def calculate_metrics(
    actual: np.ndarray,
    predicted: np.ndarray,
) -> dict:
    """
    MAE, RMSE és R2 kiszámítása.

    MAE:
        Átlagos abszolút előrejelzési hiba.

    RMSE:
        A nagyobb hibákat erősebben bünteti.

    R2:
        A magyarázott variancia mérőszáma.
    """

    mae = mean_absolute_error(
        actual,
        predicted,
    )

    mse = mean_squared_error(
        actual,
        predicted,
    )

    rmse = math.sqrt(mse)

    r2 = r2_score(
        actual,
        predicted,
    )

    return {
        "mae_c": float(mae),
        "rmse_c": float(rmse),
        "r2": float(r2),
    }


# ============================================================
# 7. CLOUD STORAGE ARTIFAKTUMMENTÉS
# ============================================================

def upload_artifact(
    client: storage.Client,
    local_file: Path,
    object_name: str,
    content_type: str,
) -> str:
    """
    A modell vagy metrika feltöltése Cloud Storage-ba.

    Csak új objektumot hozunk létre.
    Meglévő fájlt nem írunk felül.
    """

    bucket = client.bucket(BUCKET_NAME)

    blob = bucket.blob(object_name)

    blob.upload_from_filename(
        str(local_file),
        content_type=content_type,
        if_generation_match=0,
    )

    uri = f"gs://{BUCKET_NAME}/{object_name}"

    logger.info(
        "Feltöltött fájl: %s",
        uri,
    )

    return uri


# ============================================================
# 8. MODELLTANÍTÁS
# ============================================================

def main() -> None:

    logger.info(
        "Dolomites Weather - Vertex AI T+3 Training"
    )

    logger.info(
        "Google Cloud projekt: %s",
        PROJECT_ID,
    )

    logger.info(
        "scikit-learn verzió: %s",
        sklearn.__version__,
    )

    logger.info(
        "Bemeneti feature-ök száma: %s",
        len(FEATURE_COLUMNS),
    )

    start_time = time.monotonic()

    # --------------------------------------------------------
    # Cloud Storage kliens.
    #
    # Vertex AI Custom Jobban a hozzárendelt
    # Service Account hitelesítését használjuk.
    # --------------------------------------------------------

    storage_client = storage.Client(
        project=PROJECT_ID
    )

    # --------------------------------------------------------
    # Tanítóadatok betöltése.
    # --------------------------------------------------------

    train_data = load_dataset(
        client=storage_client,
        split="train",
        expected_rows=EXPECTED_TRAIN_ROWS,
    )

    validate_dataset(
        train_data,
        "train",
    )

    # --------------------------------------------------------
    # Validációs adatok betöltése.
    # --------------------------------------------------------

    validation_data = load_dataset(
        client=storage_client,
        split="validation",
        expected_rows=EXPECTED_VALIDATION_ROWS,
    )

    validate_dataset(
        validation_data,
        "validation",
    )

    # --------------------------------------------------------
    # Időbeli elkülönítés ellenőrzése.
    # --------------------------------------------------------

    if (
        train_data["date"].max()
        >= validation_data["date"].min()
    ):
        raise ValueError(
            "A train és validation időszak átfed!"
        )

    # --------------------------------------------------------
    # X: bemeneti feature-ök
    # y: előrejelzendő célérték
    #
    # Nincs véletlenszerű train/test split!
    # --------------------------------------------------------

    x_train = train_data[FEATURE_COLUMNS]
    y_train = train_data[TARGET_COLUMN]

    x_validation = validation_data[FEATURE_COLUMNS]
    y_validation = validation_data[TARGET_COLUMN]

    # --------------------------------------------------------
    # Referenciamodell: persistence forecast.
    #
    # A holnapi átlaghőmérséklet = mai átlaghőmérséklet.
    #
    # Ez egyszerű, de fontos összehasonlítási alap.
    # --------------------------------------------------------

    baseline_predictions = validation_data[
        "avg_temp_c"
    ].to_numpy()

    baseline_metrics = calculate_metrics(
        y_validation.to_numpy(),
        baseline_predictions,
    )

    logger.info(
        "Persistence baseline: %s",
        json.dumps(baseline_metrics),
    )

    # --------------------------------------------------------
    # HistGradientBoostingRegressor.
    #
    # A modellt kizárólag a train adatokon tanítjuk.
    # Az automatikus, véletlenszerű belső
    # validációt kikapcsoljuk.
    # --------------------------------------------------------

    model = HistGradientBoostingRegressor(
        loss="squared_error",
        learning_rate=0.07,
        max_iter=180,
        max_leaf_nodes=31,
        min_samples_leaf=40,
        l2_regularization=1.0,
        early_stopping=False,
        random_state=RANDOM_STATE,
    )

    logger.info(
        "Modelltanítás indítása..."
    )

    training_start = time.monotonic()

    model.fit(
        x_train,
        y_train,
    )

    training_seconds = (
        time.monotonic() - training_start
    )

    logger.info(
        "Modelltanítás befejeződött: %.2f másodperc",
        training_seconds,
    )

    # --------------------------------------------------------
    # Validációs előrejelzések.
    # --------------------------------------------------------

    predictions = model.predict(
        x_validation
    )

    model_metrics = calculate_metrics(
        y_validation.to_numpy(),
        predictions,
    )

    logger.info(
        "ML-model validáció: %s",
        json.dumps(model_metrics),
    )

    # --------------------------------------------------------
    # Baseline-hoz viszonyított MAE-javulás.
    # --------------------------------------------------------

    baseline_mae = baseline_metrics["mae_c"]

    model_mae = model_metrics["mae_c"]

    improvement_pct = (
        100.0
        * (baseline_mae - model_mae)
        / baseline_mae
        if baseline_mae > 0
        else None
    )

    # --------------------------------------------------------
    # Futásazonosító.
    #
    # Minden tanítás külön Cloud Storage útvonalra
    # kerül, így nem írjuk felül a korábbi modellt.
    # --------------------------------------------------------

    run_id = (
        datetime.now(timezone.utc).strftime(
            "%Y%m%dT%H%M%SZ"
        )
        + "_"
        + uuid.uuid4().hex[:8]
    )

    run_prefix = (
        f"{MODEL_PREFIX}/{run_id}"
    )

    # --------------------------------------------------------
    # Metrikák és reprodukálhatósági adatok.
    # --------------------------------------------------------

    metrics = {
        "project": PROJECT_ID,
        "model_name": "dolomites_era5_t3_hgbr",
        "run_id": run_id,
        "forecast_horizon_days": 3,
        "target": TARGET_COLUMN,
        "feature_columns": FEATURE_COLUMNS,
        "training_records": len(train_data),
        "validation_records": len(validation_data),
        "training_first_date": str(
            train_data["date"].min()
        ),
        "training_last_date": str(
            train_data["date"].max()
        ),
        "validation_first_date": str(
            validation_data["date"].min()
        ),
        "validation_last_date": str(
            validation_data["date"].max()
        ),
        "baseline_metrics": baseline_metrics,
        "model_metrics": model_metrics,
        "mae_improvement_pct": improvement_pct,
        "training_seconds": training_seconds,
        "total_seconds": (
            time.monotonic() - start_time
        ),
        "sklearn_version": sklearn.__version__,
        "model_parameters": model.get_params(),
    }

    # --------------------------------------------------------
    # Modell és metrikák helyi, ideiglenes mentése
    # A VERTEX AI FUTTATÓKÖRNYEZETÉBEN.
    #
    # Utána feltöltjük őket a Cloud Storage-ba.
    # --------------------------------------------------------

    with tempfile.TemporaryDirectory() as temp_dir:

        temp_path = Path(temp_dir)

        model_file = temp_path / "model.joblib"
        metrics_file = temp_path / "metrics.json"

        # A modell és a feature-sorrend együtt kerül
        # elmentésre a későbbi előrejelzésekhez.
        joblib.dump(
            {
                "model": model,
                "feature_columns": FEATURE_COLUMNS,
                "target_column": TARGET_COLUMN,
            },
            model_file,
            compress=3,
        )

        with open(
            metrics_file,
            "w",
            encoding="utf-8",
        ) as file:
            json.dump(
                metrics,
                file,
                indent=2,
                ensure_ascii=False,
            )

        model_uri = upload_artifact(
            client=storage_client,
            local_file=model_file,
            object_name=f"{run_prefix}/model.joblib",
            content_type="application/octet-stream",
        )

        metrics_uri = upload_artifact(
            client=storage_client,
            local_file=metrics_file,
            object_name=f"{run_prefix}/metrics.json",
            content_type="application/json",
        )

    # --------------------------------------------------------
    # Végső naplózás.
    # --------------------------------------------------------

    logger.info(
        "=========================================="
    )

    logger.info(
        "T+3 Vertex AI Training sikeres!"
    )

    logger.info(
        "Baseline MAE: %.4f Celsius",
        baseline_mae,
    )

    logger.info(
        "ML MAE: %.4f Celsius",
        model_mae,
    )

    logger.info(
        "MAE javulás: %s",
        (
            f"{improvement_pct:.2f}%"
            if improvement_pct is not None
            else "nem számítható"
        ),
    )

    logger.info(
        "Modell: %s",
        model_uri,
    )

    logger.info(
        "Metrikák: %s",
        metrics_uri,
    )

    logger.info(
        "=========================================="
    )


# ============================================================
# 9. BELÉPÉSI PONT
# ============================================================

if __name__ == "__main__":
    main()
