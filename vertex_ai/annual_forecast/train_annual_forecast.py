
# ============================================================
# DOLOMITES WEATHER
# Vertex AI - Tobb eves homersekleti trendelorejelzes
#
# Historikus idoszak: 1976-2025
# Vegso becsles: 2026-2031
# Bemutatott celidoszak: 2027-2031
# Foldrajzi racspontok: 50
#
# Modellek:
#   1. 15 eves klimatologiai atlag (baseline)
#   2. LinearRegression
#   3. Ridge
#
# Ertekeles: idorendi, hateves rolling-origin backtesting.
#
# A program a Google Cloud Vertex AI-ban fut.
# ============================================================

import io
import json
import logging
import uuid

from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd

from google.cloud import storage
from sklearn.linear_model import LinearRegression, Ridge


# ============================================================
# 1. KONFIGURACIO
# ============================================================

PROJECT_ID = "dolomites-weather-thesis-2026"

BUCKET_NAME = "dolomites-weather-thesis-2026-data"

DATASET_PREFIX = (
    "vertex-ai/datasets/annual_forecast/v1/"
)

OUTPUT_PREFIX = (
    "vertex-ai/annual_forecast/runs"
)

FIRST_YEAR = 1976
LAST_YEAR = 2025

FORECAST_FIRST_YEAR = 2026
FORECAST_LAST_YEAR = 2031

EXPECTED_GRIDS = 50
EXPECTED_RECORDS = 2500

METHODS = (
    "climatology15",
    "linear_trend",
    "ridge_trend",
)

BACKTEST_CUTOFFS = (
    2001,
    2007,
    2013,
    2019,
)

FORECAST_HORIZON = 6

logging.basicConfig(
    level=logging.INFO,
    format=(
        "%(asctime)s | %(levelname)s | %(message)s"
    ),
)

logger = logging.getLogger(
    "dolomites_annual_forecast"
)


# ============================================================
# 2. CLOUD STORAGE KAPCSOLAT
# ============================================================

def create_storage_client():
    return storage.Client(project=PROJECT_ID)


def load_annual_data(client):
    """
    A historikus eves CSV-adatok betoltese
    Google Cloud Storage-bol.
    """

    bucket = client.bucket(BUCKET_NAME)

    blobs = sorted(
        (
            blob
            for blob in bucket.list_blobs(
                prefix=DATASET_PREFIX
            )
            if blob.name.endswith(".csv")
        ),
        key=lambda blob: blob.name,
    )

    if not blobs:
        raise RuntimeError(
            "Nem talalhato eves CSV-adatkeszlet."
        )

    logger.info(
        "Talalt CSV-fajlok szama: %d",
        len(blobs),
    )

    frames = []

    for blob in blobs:
        content = blob.download_as_bytes()

        frame = pd.read_csv(
            io.BytesIO(content),
            dtype={
                "year": "int32",
                "grid_id": "string",
                "latitude": "float64",
                "longitude": "float64",
                "target_temp_c": "float64",
            },
        )

        frames.append(frame)

    data = pd.concat(
        frames,
        ignore_index=True,
    )

    return data


# ============================================================
# 3. ADATMINOSEG-ELLENORZES
# ============================================================

def validate_annual_data(data):
    """
    Az eves idosorok ellenorzese.
    """

    expected_columns = {
        "year",
        "grid_id",
        "latitude",
        "longitude",
        "target_temp_c",
    }

    if not expected_columns.issubset(data.columns):
        raise ValueError(
            "Hianyzo CSV-oszlopok: "
            f"{expected_columns - set(data.columns)}"
        )

    if len(data) != EXPECTED_RECORDS:
        raise ValueError(
            "Hibas rekordszam: "
            f"{len(data)} != {EXPECTED_RECORDS}"
        )

    if data[list(expected_columns)].isna().any().any():
        raise ValueError(
            "Hianyzo ertek az eves adatokban."
        )

    numeric_columns = [
        "latitude",
        "longitude",
        "target_temp_c",
    ]

    if not np.isfinite(
        data[numeric_columns].to_numpy(
            dtype=np.float64
        )
    ).all():
        raise ValueError(
            "Nem veges numerikus ertek talalhato."
        )

    if data.duplicated(
        subset=["grid_id", "year"]
    ).any():
        raise ValueError(
            "Duplikalt racspont-ev rekord."
        )

    if data["grid_id"].nunique() != EXPECTED_GRIDS:
        raise ValueError(
            "Nem pontosan 50 racspont talalhato."
        )

    expected_years = list(
        range(FIRST_YEAR, LAST_YEAR + 1)
    )

    for grid_id, group in data.groupby("grid_id"):

        years = sorted(
            group["year"].astype(int).tolist()
        )

        if years != expected_years:
            raise ValueError(
                f"Hianyos idosor: {grid_id}"
            )

        if (
            group["latitude"].nunique() != 1
            or group["longitude"].nunique() != 1
        ):
            raise ValueError(
                f"Valtozo koordinatak: {grid_id}"
            )

    logger.info(
        "Adatminoseg rendben: %d rekord, %d racspont.",
        len(data),
        EXPECTED_GRIDS,
    )


# ============================================================
# 4. MODELLEK
# ============================================================

def fit_and_predict(
    history,
    prediction_years,
    method,
):
    """
    Egy racspontra vonatkozo modell tanitasa.

    A bemenetben csak a tanitasi idoszak
    adatai szerepelhetnek.
    """

    years = history["year"].to_numpy(
        dtype=np.float64
    )

    temperatures = history[
        "target_temp_c"
    ].to_numpy(dtype=np.float64)

    prediction_years = np.asarray(
        prediction_years,
        dtype=np.float64,
    )

    # 15 eves klimatologiai baseline.
    if method == "climatology15":

        recent = temperatures[-15:]

        estimate = float(recent.mean())

        predictions = np.full(
            len(prediction_years),
            estimate,
            dtype=np.float64,
        )

        return predictions, {
            "method": "climatology15",
            "mean_temp_c": estimate,
        }

    # Evszamok evtizedes skalara alakitasa.
    # Ez kulonosen a Ridge modellnel fontos.
    x_train = (
        (years - 2000.0) / 10.0
    ).reshape(-1, 1)

    x_future = (
        (prediction_years - 2000.0) / 10.0
    ).reshape(-1, 1)

    if method == "linear_trend":

        model = LinearRegression()

    elif method == "ridge_trend":

        model = Ridge(
            alpha=10.0,
            fit_intercept=True,
        )

    else:
        raise ValueError(
            f"Ismeretlen modell: {method}"
        )

    model.fit(
        x_train,
        temperatures,
    )

    predictions = model.predict(x_future)

    return predictions, model


# ============================================================
# 5. METRIKAK
# ============================================================

def calculate_metrics(frame):
    """
    MAE es RMSE szamitasa.
    """

    errors = (
        frame["actual_temp_c"].to_numpy()
        - frame["predicted_temp_c"].to_numpy()
    )

    return {
        "records": int(len(frame)),
        "mae_c": float(
            np.mean(np.abs(errors))
        ),
        "rmse_c": float(
            np.sqrt(np.mean(errors ** 2))
        ),
    }


# ============================================================
# 6. TORTENELMI VISSZATESZTELES
# ============================================================

def run_backtesting(data):
    """
    Idoalapu, hateves rolling-origin backtesting.

    A tesztevek adatai soha nem szerepelnek
    az adott modell tanitoadatai kozott.
    """

    results = []

    for cutoff in BACKTEST_CUTOFFS:

        test_years = list(
            range(
                cutoff + 1,
                cutoff + FORECAST_HORIZON + 1,
            )
        )

        logger.info(
            "Backtest: train <= %d | test = %d-%d",
            cutoff,
            test_years[0],
            test_years[-1],
        )

        for grid_id, group in data.groupby(
            "grid_id",
            sort=True,
        ):

            group = group.sort_values("year")

            history = group[
                group["year"] <= cutoff
            ]

            test = group[
                group["year"].isin(test_years)
            ].sort_values("year")

            if len(test) != FORECAST_HORIZON:
                raise ValueError(
                    f"Hianyos tesztidoszak: {grid_id}"
                )

            actual = test[
                "target_temp_c"
            ].to_numpy(dtype=np.float64)

            for method in METHODS:

                predictions, _ = fit_and_predict(
                    history,
                    test_years,
                    method,
                )

                for index, year in enumerate(
                    test_years
                ):

                    results.append({
                        "method": method,
                        "grid_id": str(grid_id),
                        "train_end_year": cutoff,
                        "forecast_year": year,
                        "lead_years": index + 1,
                        "actual_temp_c": float(
                            actual[index]
                        ),
                        "predicted_temp_c": float(
                            predictions[index]
                        ),
                    })

    backtests = pd.DataFrame(results)

    logger.info(
        "Backtesting befejezve: %d becsles.",
        len(backtests),
    )

    return backtests


# ============================================================
# 7. MODELL-OSSZEHASONLITAS
# ============================================================

def compare_models(backtests):
    """
    Modellvalasztas: 2002-2019 validacios idoszak.

    Fuggetlen vegso teszt: 2020-2025.

    A tesztidoszak eredmenyei nem befolyasoljak
    a modellvalasztast.
    """

    validation = backtests[
        backtests["train_end_year"] != 2019
    ].copy()

    holdout = backtests[
        backtests["train_end_year"] == 2019
    ].copy()

    if validation.empty or holdout.empty:
        raise ValueError(
            "Hianyzik a validacios vagy a fuggetlen tesztadat."
        )

    def evaluate_methods(frame, phase):
        results = {}

        for method in METHODS:
            subset = frame[frame["method"] == method]

            if subset.empty:
                raise ValueError(
                    f"Hianyzo modell: {method}"
                )

            results[method] = calculate_metrics(subset)

            logger.info(
                "%s | %s | MAE: %.4f C | RMSE: %.4f C",
                phase,
                method,
                results[method]["mae_c"],
                results[method]["rmse_c"],
            )

        return results

    # Kizarolag a korabbi idoszakokon valasztunk modellt.
    validation_scores = evaluate_methods(
        validation,
        "VALIDACIO",
    )

    best_method = min(
        METHODS,
        key=lambda method: (
            validation_scores[method]["mae_c"],
            validation_scores[method]["rmse_c"],
        ),
    )

    baseline_mae = validation_scores[
        "climatology15"
    ]["mae_c"]

    best_mae = validation_scores[
        best_method
    ]["mae_c"]

    improvement = (
        100.0 * (baseline_mae - best_mae) / baseline_mae
        if baseline_mae > 0
        else 0.0
    )

    logger.info(
        "Kivalasztott modell: %s",
        best_method,
    )

    # A fuggetlen teszt csak a modellvalasztas utan tortenik.
    holdout_scores = evaluate_methods(
        holdout,
        "FUGGETLEN TESZT 2020-2025",
    )

    logger.info(
        "Kivalasztott modell fuggetlen teszt MAE: %.4f C",
        holdout_scores[best_method]["mae_c"],
    )

    return (
        best_method,
        validation_scores,
        improvement,
        holdout_scores,
    )


# ============================================================
# 8. EMPIRIKUS HIBATARTOMANYOK
# ============================================================

def calculate_error_ranges(
    backtests,
    best_method,
):
    """
    Visszatesztelesi residualisok 10. es
    90. percentilise elorejelzesi horizontonkent.

    Ezek tapasztalati hibasavok, nem garantalt
    statisztikai konfidenciaintervallumok.
    """

    selected = backtests[
        backtests["method"] == best_method
    ].copy()

    selected["residual_c"] = (
        selected["actual_temp_c"]
        - selected["predicted_temp_c"]
    )

    ranges = {}

    for lead, group in selected.groupby(
        "lead_years"
    ):

        residuals = group[
            "residual_c"
        ].to_numpy()

        ranges[int(lead)] = {
            "lower": float(
                np.quantile(residuals, 0.10)
            ),
            "upper": float(
                np.quantile(residuals, 0.90)
            ),
            "samples": int(len(residuals)),
        }

    return ranges


# ============================================================
# 9. VEGSO MODELLTANITAS ES ELOREJELZES
# ============================================================

def create_final_forecasts(
    data,
    best_method,
    error_ranges,
):
    """
    Vegso modellek tanitasa 1976-2025 adatokon.

    Becsles: 2026-2031.
    Bemutatott celidoszak: 2027-2031.
    """

    future_years = list(
        range(
            FORECAST_FIRST_YEAR,
            FORECAST_LAST_YEAR + 1,
        )
    )

    results = []
    fitted_models = {}

    for grid_id, group in data.groupby(
        "grid_id",
        sort=True,
    ):

        group = group.sort_values("year")

        predictions, model = fit_and_predict(
            group,
            future_years,
            best_method,
        )

        fitted_models[str(grid_id)] = model

        latitude = float(
            group["latitude"].iloc[0]
        )

        longitude = float(
            group["longitude"].iloc[0]
        )

        for index, year in enumerate(
            future_years
        ):

            lead = year - LAST_YEAR

            point_prediction = float(
                predictions[index]
            )

            error_range = error_ranges[lead]

            results.append({
                "year": int(year),
                "grid_id": str(grid_id),
                "latitude": latitude,
                "longitude": longitude,
                "predicted_mean_temp_c": (
                    point_prediction
                ),
                "empirical_lower_c": (
                    point_prediction
                    + error_range["lower"]
                ),
                "empirical_upper_c": (
                    point_prediction
                    + error_range["upper"]
                ),
                "lead_years": int(lead),
                "model_method": best_method,
            })

    forecasts = pd.DataFrame(results)

    if len(forecasts) != 300:
        raise ValueError(
            "Hibas vegso elorejelzesi rekordszam."
        )

    return forecasts, fitted_models


# ============================================================
# 10. EREDMENYEK FELTOLTESE
# ============================================================

def upload_text(
    bucket,
    object_name,
    content,
    content_type,
):
    """
    Eredmeny feltoltese uj GCS-objektumkent.
    """

    blob = bucket.blob(object_name)

    blob.upload_from_string(
        content,
        content_type=content_type,
        if_generation_match=0,
    )

    logger.info(
        "Feltoltve: gs://%s/%s",
        BUCKET_NAME,
        object_name,
    )


# ============================================================
# 11. MAIN
# ============================================================

def main():

    logger.info("=" * 60)
    logger.info(
        "DOLOMITES WEATHER - ANNUAL FORECAST"
    )
    logger.info("=" * 60)

    client = create_storage_client()

    # Historikus adatok.
    data = load_annual_data(client)

    validate_annual_data(data)

    # Idorendi visszateszteles.
    backtests = run_backtesting(data)

    # Modellek osszehasonlitasa.
    (
        best_method,
        comparison,
        improvement,
        holdout_comparison,
    ) = compare_models(backtests)

    # Empirikus hibatartomanyok.
    validation_backtests = backtests[
        backtests["train_end_year"] != 2019
    ]

    error_ranges = calculate_error_ranges(
        validation_backtests,
        best_method,
    )

    # Vegso modellek es becslesek.
    forecasts, fitted_models = (
        create_final_forecasts(
            data,
            best_method,
            error_ranges,
        )
    )

    # Kert oteves idoszak.
    forecast_2027_2031 = forecasts[
        forecasts["year"].between(
            2027,
            2031,
        )
    ].copy()

    if len(forecast_2027_2031) != 250:
        raise ValueError(
            "A 2027-2031 kozotti becsles "
            "nem tartalmaz 250 rekordot."
        )

    # Eves teruleti atlagok.
    regional_forecast = (
        forecasts.groupby("year", as_index=False)
        .agg(
            regional_mean_temp_c=(
                "predicted_mean_temp_c",
                "mean",
            )
        )
    )

    # Egyedi futtatasazonosito.
    run_id = (
        datetime.now(timezone.utc).strftime(
            "%Y%m%dT%H%M%SZ"
        )
        + "_"
        + uuid.uuid4().hex[:8]
    )

    output_path = (
        f"{OUTPUT_PREFIX}/{run_id}"
    )

    # Eredmenyek metaadatai.
    report = {
        "project": PROJECT_ID,
        "model_name": (
            "dolomites_era5_annual_forecast"
        ),
        "run_id": run_id,
        "training_period": "1976-2025",
        "forecast_period": "2026-2031",
        "target_period": "2027-2031",
        "historical_records": int(len(data)),
        "grid_points": EXPECTED_GRIDS,
        "backtest_cutoffs": list(
            BACKTEST_CUTOFFS
        ),
        "backtest_horizon_years": (
            FORECAST_HORIZON
        ),
        "selected_model": best_method,
        "model_comparison": comparison,
        "model_selection_period": "2002-2019",
        "independent_test_period": "2020-2025",
        "independent_test_metrics": holdout_comparison,
        "independent_test_selected_model_mae_c": (
            holdout_comparison[best_method]["mae_c"]
        ),
        "mae_improvement_vs_baseline_pct": (
            float(improvement)
        ),
        "empirical_residual_ranges": (
            error_ranges
        ),
        "limitations": (
            "Historical ERA5-based statistical "
            "temperature trend extrapolation; "
            "not an operational weather forecast "
            "or a scenario-based climate projection. "
            "Empirical error ranges are exploratory."
        ),
    }

    # Mentés Google Cloud Storage-ba.
    bucket = client.bucket(BUCKET_NAME)

    upload_text(
        bucket,
        f"{output_path}/backtest_predictions.csv",
        backtests.to_csv(index=False),
        "text/csv",
    )

    upload_text(
        bucket,
        f"{output_path}/forecast_2026_2031.csv",
        forecasts.to_csv(index=False),
        "text/csv",
    )

    upload_text(
        bucket,
        f"{output_path}/forecast_2027_2031.csv",
        forecast_2027_2031.to_csv(
            index=False
        ),
        "text/csv",
    )

    upload_text(
        bucket,
        f"{output_path}/regional_forecast.csv",
        regional_forecast.to_csv(
            index=False
        ),
        "text/csv",
    )

    upload_text(
        bucket,
        f"{output_path}/metrics.json",
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
        ),
        "application/json",
    )

    # A vegso betanitott modellek mentese.
    model_buffer = io.BytesIO()

    joblib.dump(
        {
            "method": best_method,
            "models": fitted_models,
            "training_period": "1976-2025",
            "year_scaling": (
                "(year - 2000) / 10"
            ),
        },
        model_buffer,
    )

    upload_text(
        bucket,
        f"{output_path}/model.joblib",
        model_buffer.getvalue(),
        "application/octet-stream",
    )

    logger.info("=" * 60)
    logger.info(
        "EVE S HOMERSEKLETI MODELL ELKESZULT"
    )
    logger.info(
        "Kivalasztott modell: %s",
        best_method,
    )
    logger.info(
        "MAE-javulas a baseline-hoz kepest: %.2f%%",
        improvement,
    )
    logger.info(
        "2027-2031: %d elorejelzesi rekord",
        len(forecast_2027_2031),
    )
    logger.info(
        "Eredmenyek: gs://%s/%s/",
        BUCKET_NAME,
        output_path,
    )
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
