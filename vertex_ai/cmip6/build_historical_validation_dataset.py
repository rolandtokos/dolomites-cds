# ============================================================
# DOLOMITES WEATHER
# Historikus CMIP6 - ERA5 adatok osszekapcsolasa
#
# Idoszakok:
#   train:      1985-1994
#   validation: 1995-2004
#   test:       2005-2014
#
# A program:
#   - csak a mar validalt helyi CMIP6 CSV-ket hasznalja
#   - modellenkent 600 nyers rekordot ellenoriz
#   - negy szomszedos pixelbol atlagot szamit
#   - hozzarendeli az ERA5-referenciaadatokat
#   - historikus diagnostikai hibamutatokat szamit
#
# Nem indit uj exportot es nem tanit ML-modellt.
# ============================================================

from pathlib import Path

import numpy as np
import pandas as pd

import sync_historical_validation as sync


BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "historical_raw"
OUTPUT_DIR = BASE_DIR / "historical_aligned"

ERA5_FILE = (
    BASE_DIR / "era5_climatology_decades_1985_2014.csv"
)

EXPECTED_PERIODS = {
    "train": 3652,
    "validation": 3653,
    "test": 3652,
}


def load_era5():
    """Az ERA5 referenciak teljes ellenorzese."""

    data = pd.read_csv(
        ERA5_FILE,
        dtype={"grid_id": str},
    )

    required = {
        "period_type",
        "grid_id",
        "latitude",
        "longitude",
        "years_present",
        "days_present",
        "era5_mean_temp_c",
    }

    if not required.issubset(data.columns):
        raise ValueError(
            f"Hianyzo ERA5-oszlopok: "
            f"{required - set(data.columns)}"
        )

    if len(data) != 150:
        raise ValueError("Nem 150 ERA5-rekord.")

    if data[list(required)].isna().any().any():
        raise ValueError("Hianyzo ERA5-ertek.")

    if data.duplicated(
        ["period_type", "grid_id"]
    ).any():
        raise ValueError("Duplikalt ERA5-referencia.")

    for period, expected_days in EXPECTED_PERIODS.items():

        subset = data[
            data["period_type"] == period
        ]

        if (
            len(subset) != 50
            or subset["grid_id"].nunique() != 50
        ):
            raise ValueError(
                f"Hianyos ERA5-idoszak: {period}"
            )

        if not (
            (subset["years_present"] == 10).all()
            and (
                subset["days_present"] == expected_days
            ).all()
        ):
            raise ValueError(
                f"Hibas ERA5-naplefedettseg: {period}"
            )

    if set(data["period_type"]) != set(EXPECTED_PERIODS):
        raise ValueError("Nem vart ERA5-idoszak.")

    numeric = [
        "latitude",
        "longitude",
        "era5_mean_temp_c",
    ]

    if not np.isfinite(
        data[numeric].to_numpy(dtype=float)
    ).all():
        raise ValueError("Nem veges ERA5-ertek.")

    return data


def process_model(model, filename, reference_points):
    """Egy klimamodell har historikus idoszakanak feldolgozasa."""

    # Ujrahasznaljuk a korabbi reszletes
    # CSV-validacios fuggvenyt.
    count = sync.validate_csv(
        filename,
        model,
        reference_points,
    )

    if count != 600:
        raise ValueError(
            f"{model}: hibas nyers rekordszam."
        )

    raw = pd.read_csv(
        filename,
        dtype={"grid_id": str},
    )

    numeric_columns = [
        "latitude",
        "longitude",
        "mean_temp_c",
        "precipitation_mm",
    ]

    for column in numeric_columns:
        raw[column] = pd.to_numeric(
            raw[column],
            errors="raise",
        )

    # Negy CMIP6-cellakozeppont azonos sulyu atlaga.
    result = (
        raw.groupby(
            ["model", "period_type", "grid_id"],
            as_index=False,
        )
        .agg(
            latitude=("latitude", "first"),
            longitude=("longitude", "first"),
            cmip6_mean_temp_c=("mean_temp_c", "mean"),
            cmip6_precip_mm=(
                "precipitation_mm", "mean"
            ),
            sampled_cells=("direction", "count"),
        )
    )

    if len(result) != 150:
        raise ValueError(
            f"{model}: nem 150 osszevont rekord."
        )

    if not (result["sampled_cells"] == 4).all():
        raise ValueError(
            f"{model}: hianyos terbeli mintavetelezes."
        )

    print(
        f"{model}: 600 -> 150 rekord | PASS"
    )

    return result


def build_aligned_dataset(models, era5):
    """CMIP6- es ERA5-adatok osszekapcsolasa."""

    reference_points = sync.load_reference_points()

    frames = []

    for model, filename in models.items():
        frames.append(
            process_model(
                model,
                filename,
                reference_points,
            )
        )

    cmip6 = pd.concat(
        frames,
        ignore_index=True,
    )

    aligned = cmip6.merge(
        era5[
            [
                "period_type",
                "grid_id",
                "latitude",
                "longitude",
                "era5_mean_temp_c",
            ]
        ],
        on=["period_type", "grid_id"],
        how="left",
        validate="many_to_one",
        suffixes=("", "_era5"),
    )

    expected_count = len(models) * 150

    if len(aligned) != expected_count:
        raise ValueError(
            "Hibas osszekapcsolt rekordszam."
        )

    if aligned.isna().any().any():
        raise ValueError(
            "Hianyzo ertek az ERA5-illesztes utan."
        )

    # Ellenorizzuk, hogy ugyanazokat a
    # foldrajzi koordinatakat kapcsoltuk ossze.
    for coordinate in ("latitude", "longitude"):

        if not np.allclose(
            aligned[coordinate].to_numpy(dtype=float),
            aligned[f"{coordinate}_era5"].to_numpy(
                dtype=float
            ),
            atol=1e-8,
            rtol=0,
        ):
            raise ValueError(
                f"Terbeli illesztesi hiba: {coordinate}"
            )

    aligned = aligned.drop(
        columns=[
            "latitude_era5",
            "longitude_era5",
        ]
    )

    # CMIP6 historikus klimatologiai elteres az ERA5-tol.
    aligned["raw_error_c"] = (
        aligned["cmip6_mean_temp_c"]
        - aligned["era5_mean_temp_c"]
    )

    return aligned.sort_values(
        ["model", "period_type", "grid_id"]
    )


def calculate_diagnostics(data):
    """Leiro hibamutatok modellenkent es idoszakonkent."""

    rows = []

    for (model, period), subset in data.groupby(
        ["model", "period_type"]
    ):

        errors = subset[
            "raw_error_c"
        ].to_numpy(dtype=float)

        rows.append({
            "model": model,
            "period_type": period,
            "points": len(subset),
            "bias_c": float(np.mean(errors)),
            "mae_c": float(
                np.mean(np.abs(errors))
            ),
            "rmse_c": float(
                np.sqrt(np.mean(errors ** 2))
            ),
        })

    return pd.DataFrame(rows).sort_values(
        ["period_type", "model"]
    )


def main():

    print("=" * 65)
    print("DOLOMITES WEATHER - HISTORICAL CMIP6 / ERA5")
    print("=" * 65)

    models = {}

    for model in sync.MODELS:

        slug = model.lower().replace("-", "_")

        filename = (
            RAW_DIR / f"{slug}_historical.csv"
        )

        if filename.is_file():
            models[model] = filename

    if not models:
        raise RuntimeError(
            "Nincs elerheto historikus CMIP6 CSV."
        )

    print("Elerheto modellek:", len(models))
    print()

    era5 = load_era5()

    aligned = build_aligned_dataset(
        models,
        era5,
    )

    diagnostics = calculate_diagnostics(aligned)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    model_count = len(models)

    aligned_file = (
        OUTPUT_DIR
        / f"historical_aligned_{model_count:02d}_models.csv"
    )

    diagnostics_file = (
        OUTPUT_DIR
        / f"historical_diagnostics_{model_count:02d}_models.csv"
    )

    aligned.to_csv(
        aligned_file,
        index=False,
        float_format="%.8f",
    )

    diagnostics.to_csv(
        diagnostics_file,
        index=False,
        float_format="%.8f",
    )

    print()
    print("HISTORIKUS KLIMATOLOGIAI HIBAMUTATOK:")

    print(
        diagnostics.to_string(
            index=False,
            float_format=lambda value: f"{value:.4f}",
        )
    )

    print()
    print("Modellek:", model_count)
    print("Osszekapcsolt rekordok:", len(aligned))
    print("ERA5-referenciarekordok:", len(era5))

    print()
    print("Kimeneti fajlok:")
    print(aligned_file)
    print(diagnostics_file)

    print()
    print("HISTORICAL CMIP6 / ERA5 ALIGNMENT: PASS")


if __name__ == "__main__":
    main()