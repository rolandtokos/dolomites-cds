
# ============================================================
# DOLOMITES WEATHER
# CMIP6 tobbmodell-es ensemble + ERA5 delta-modszer
#
# Bemenet: 3 vagy 4 klimamodell, modellenkent 2200 rekord
# Historikus referencia: 1995-2014
# Projekcio: 2027-2031
# Forgatokonyvek: SSP2-4.5, SSP5-8.5
#
# Kimenetek:
#   1. Modellenkenti projekciok
#   2. Ensemble-atlagok es modellkozi szorodasok
#   3. Regionalis osszefoglalo
#
# A modellkozi szorodas nem konfidenciaintervallum!
# ============================================================

from pathlib import Path

import numpy as np
import pandas as pd


BASE = Path(__file__).resolve().parent
RAW_DIR = BASE / "ensemble_raw"
OUTPUT_DIR = BASE / "ensemble_results"

GRID_FILE = BASE / "grid_points.csv"
ERA5_FILE = BASE / "era5_climatology_1995_2014.csv"

MODEL_FILES = {
    "ACCESS-CM2": "access_cm2.csv",
    "MIROC6": "miroc6.csv",
    "MPI-ESM1-2-LR": "mpi_esm1_2_lr.csv",
    "MRI-ESM2-0": "mri_esm2_0.csv",
}

REQUIRED = {
    "model",
    "scenario",
    "period_type",
    "year",
    "grid_id",
    "latitude",
    "longitude",
    "direction",
    "mean_temp_c",
    "precipitation_mm",
}

DIRECTIONS = {"NW", "NE", "SW", "SE"}
SCENARIOS = ("ssp245", "ssp585")
YEARS = range(2027, 2032)


def load_references():
    """Az 50 ERA5-racspont es klimatologia ellenorzese."""

    grids = pd.read_csv(GRID_FILE)
    era5 = pd.read_csv(ERA5_FILE)

    references = (
        (
            grids,
            {"grid_id", "latitude", "longitude"},
            "grid",
        ),
        (
            era5,
            {"grid_id", "era5_mean_temp_c"},
            "ERA5",
        ),
    )

    for df, columns, label in references:

        if not columns.issubset(df.columns):
            raise ValueError(
                f"Hianyzo {label}-oszlopok: "
                f"{columns - set(df.columns)}"
            )

        if len(df) != 50 or df["grid_id"].duplicated().any():
            raise ValueError(
                f"Hibas {label}-racspontszam vagy duplikatum."
            )

    if set(grids["grid_id"]) != set(era5["grid_id"]):
        raise ValueError(
            "Az ERA5 es a grid referenciak elternek."
        )

    if not np.isfinite(
        era5["era5_mean_temp_c"].to_numpy(dtype=float)
    ).all():
        raise ValueError("Hibas ERA5-homerseklet.")

    return grids, era5


def process_model(model, filename, grids):
    """
    Egy CMIP6-modell teljes ellenorzese.

    A 4 szomszedos cellakozeppontbol bilinearis
    atlagot kepez az eredeti ERA5-racspontra.
    """

    raw = pd.read_csv(RAW_DIR / filename)

    if not REQUIRED.issubset(raw.columns):
        raise ValueError(
            f"{model}: hianyzo oszlopok: "
            f"{REQUIRED - set(raw.columns)}"
        )

    if len(raw) != 2200 or set(raw["model"]) != {model}:
        raise ValueError(
            f"{model}: hibas rekordszam vagy modellnev."
        )

    if raw[list(REQUIRED)].isna().any().any():
        raise ValueError(f"{model}: hianyzo ertek.")

    for column in (
        "latitude",
        "longitude",
        "mean_temp_c",
        "precipitation_mm",
    ):
        raw[column] = pd.to_numeric(
            raw[column],
            errors="raise",
        )

        if not np.isfinite(
            raw[column].to_numpy(dtype=float)
        ).all():
            raise ValueError(
                f"{model}: nem veges ertek: {column}"
            )

    if (raw["precipitation_mm"] < 0).any():
        raise ValueError(f"{model}: negativ csapadek.")

    if set(raw["grid_id"]) != set(grids["grid_id"]):
        raise ValueError(
            f"{model}: eltero racspontazonositok."
        )

    # Eredeti ERA5-koordinatak ellenorzese.
    checked = raw.merge(
        grids[["grid_id", "latitude", "longitude"]],
        on="grid_id",
        how="left",
        validate="many_to_one",
        suffixes=("", "_era5"),
    )

    for column in ("latitude", "longitude"):

        if not np.allclose(
            checked[column].to_numpy(dtype=float),
            checked[f"{column}_era5"].to_numpy(
                dtype=float
            ),
            rtol=0,
            atol=1e-8,
        ):
            raise ValueError(
                f"{model}: eltero koordinata: {column}"
            )

    # Historikus referencia: 200 nyers minta.
    expected_blocks = {
        ("historical", "reference_1995_2014", 0): 200
    }

    # 2 forgatokonyv * 5 ev * 200 minta.
    expected_blocks.update({
        (scenario, "projection", year): 200
        for scenario in SCENARIOS
        for year in YEARS
    })

    actual_blocks = {
        tuple(keys): int(len(group))
        for keys, group in raw.groupby(
            ["scenario", "period_type", "year"]
        )
    }

    if actual_blocks != expected_blocks:
        raise ValueError(
            f"{model}: hianyos SSP- vagy evlefedettseg."
        )

    group_columns = [
        "model",
        "scenario",
        "period_type",
        "year",
        "grid_id",
    ]

    groups = raw.groupby(group_columns)

    if groups.ngroups != 550:
        raise ValueError(
            f"{model}: 550 helyett {groups.ngroups} csoport."
        )

    for key, group in groups:

        if (
            len(group) != 4
            or set(group["direction"]) != DIRECTIONS
        ):
            raise ValueError(
                f"{model}: hianyos negycellas minta: {key}"
            )

    # Az ERA5-racspontok a negy CMIP6-cella
    # kozos sarkan helyezkednek el.
    # Itt az interpolacio 4 azonos sulyu atlag.
    aggregated = groups.agg(
        latitude=("latitude", "first"),
        longitude=("longitude", "first"),
        cmip6_temp_c=("mean_temp_c", "mean"),
        cmip6_precip_mm=("precipitation_mm", "mean"),
    ).reset_index()

    print(
        f"{model}: 2200 -> "
        f"{len(aggregated)} bilinearis rekord | PASS"
    )

    return aggregated


def create_adjusted_projection(aggregated, era5):
    """A CMIP6-valtozas ERA5-referenciahoz illesztese."""

    historical = aggregated[
        (aggregated["scenario"] == "historical")
        & (
            aggregated["period_type"]
            == "reference_1995_2014"
        )
        & (aggregated["year"] == 0)
    ][
        [
            "model",
            "grid_id",
            "cmip6_temp_c",
            "cmip6_precip_mm",
        ]
    ].rename(
        columns={
            "cmip6_temp_c": "cmip6_reference_temp_c",
            "cmip6_precip_mm":
                "cmip6_reference_precip_mm",
        }
    )

    future = aggregated[
        aggregated["period_type"] == "projection"
    ].copy()

    model_count = aggregated["model"].nunique()

    if (
        len(historical) != 50 * model_count
        or len(future) != 500 * model_count
    ):
        raise ValueError(
            "Hianyos historikus vagy jovobeli adatok."
        )

    future = future.merge(
        historical,
        on=["model", "grid_id"],
        how="left",
        validate="many_to_one",
    )

    future = future.merge(
        era5[["grid_id", "era5_mean_temp_c"]],
        on="grid_id",
        how="left",
        validate="many_to_one",
    )

    reference_columns = [
        "cmip6_reference_temp_c",
        "cmip6_reference_precip_mm",
        "era5_mean_temp_c",
    ]

    if future[reference_columns].isna().any().any():
        raise ValueError(
            "Hianyzo referencia az ERA5-illesztesnel."
        )

    # CMIP6 jovo es CMIP6 historikus referencia
    # kulonbsege, modellenkent es racspontonként.
    future["temperature_delta_c"] = (
        future["cmip6_temp_c"]
        - future["cmip6_reference_temp_c"]
    )

    # A modellezett valtozas atvitele az ERA5
    # 1995-2014-es klimatologiai szintjere.
    future["era5_adjusted_temp_c"] = (
        future["era5_mean_temp_c"]
        + future["temperature_delta_c"]
    )

    # Csapadeknal egyelore csak a CMIP6 sajat
    # referenciajahoz kepesti valtozasat szamoljuk.
    # Ez NEM ERA5-korrigalt csapadekprojekcio.
    future["precip_delta_mm"] = (
        future["cmip6_precip_mm"]
        - future["cmip6_reference_precip_mm"]
    )

    return future.sort_values(
        ["model", "scenario", "year", "grid_id"]
    )


def make_ensemble(future, model_count):
    """
    A klimamodellek atlaganak es szorodasanak
    meghatarozasa minden racspontra es evre.
    """

    group_columns = [
        "scenario",
        "year",
        "grid_id",
        "latitude",
        "longitude",
    ]

    ensemble = future.groupby(
        group_columns,
        as_index=False,
    ).agg(
        models=("model", "nunique"),

        temp_adjusted_mean_c=(
            "era5_adjusted_temp_c", "mean"
        ),
        temp_adjusted_median_c=(
            "era5_adjusted_temp_c", "median"
        ),
        temp_model_std_c=(
            "era5_adjusted_temp_c", "std"
        ),
        temp_model_min_c=(
            "era5_adjusted_temp_c", "min"
        ),
        temp_model_max_c=(
            "era5_adjusted_temp_c", "max"
        ),

        delta_mean_c=(
            "temperature_delta_c", "mean"
        ),

        precip_raw_mean_mm=(
            "cmip6_precip_mm", "mean"
        ),
        precip_model_std_mm=(
            "cmip6_precip_mm", "std"
        ),
        precip_delta_mean_mm=(
            "precip_delta_mm", "mean"
        ),
    )

    if (
        len(ensemble) != 500
        or not (ensemble["models"] == model_count).all()
    ):
        raise ValueError(
            "Nem teljes az 50 * 5 * 2 ensemble lefedettseg."
        )

    return ensemble.sort_values(group_columns)


def main():

    print("=" * 65)
    print("DOLOMITES WEATHER - CMIP6 ENSEMBLE + ERA5 DELTA")
    print("=" * 65)

    grids, era5 = load_references()

    # Csak a tenylegesen letezo CSV-ket dolgozzuk fel.
    available = {
        model: filename
        for model, filename in MODEL_FILES.items()
        if (RAW_DIR / filename).is_file()
    }

    if len(available) < 3:
        raise RuntimeError(
            "Legalabb harom modell CSV-je szukseges."
        )

    print("Elerheto modellek:", ", ".join(available))

    aggregated = pd.concat(
        [
            process_model(model, filename, grids)
            for model, filename in available.items()
        ],
        ignore_index=True,
    )

    future = create_adjusted_projection(
        aggregated,
        era5,
    )

    ensemble = make_ensemble(
        future,
        model_count=len(available),
    )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    model_file = (
        OUTPUT_DIR / "cmip6_per_model_2027_2031.csv"
    )

    ensemble_file = (
        OUTPUT_DIR / "cmip6_ensemble_2027_2031.csv"
    )

    summary_file = (
        OUTPUT_DIR / "cmip6_ensemble_regional_summary.csv"
    )

    future.to_csv(
        model_file,
        index=False,
        float_format="%.8f",
    )

    ensemble.to_csv(
        ensemble_file,
        index=False,
        float_format="%.8f",
    )

    # Egyszeru szamtani atlag az 50 ERA5-racsponton.
    # Nem terulet- vagy magassagsulyozott atlag.
    summary = ensemble.groupby(
        ["scenario", "year"],
        as_index=False,
    ).agg(
        points=("grid_id", "count"),

        temp_era5_adjusted_c=(
            "temp_adjusted_mean_c", "mean"
        ),
        temp_delta_c=(
            "delta_mean_c", "mean"
        ),

        precip_cmip6_raw_mm=(
            "precip_raw_mean_mm", "mean"
        ),
        precip_delta_mm=(
            "precip_delta_mean_mm", "mean"
        ),

        mean_spatial_model_std_c=(
            "temp_model_std_c", "mean"
        ),
    )

    summary.to_csv(
        summary_file,
        index=False,
        float_format="%.8f",
    )

    print()
    print("EVES, 50 PONTOS REGIONALIS ATLAGOK:")

    print(
        summary.to_string(
            index=False,
            float_format=lambda x: f"{x:.3f}",
        )
    )

    print()
    print("2027-2031 OTEVES ATLAGOK:")

    five_year = summary.groupby("scenario")[
        [
            "temp_era5_adjusted_c",
            "temp_delta_c",
            "precip_cmip6_raw_mm",
        ]
    ].mean()

    print(
        five_year.to_string(
            float_format=lambda x: f"{x:.3f}"
        )
    )

    print()
    print("Modellek:", len(available))
    print("Modellenkenti jovobeli rekordok:", len(future))
    print("Ensemble racsponti rekordok:", len(ensemble))

    print()
    print("Kimeneti fajlok:")
    print(model_file)
    print(ensemble_file)
    print(summary_file)

    print()
    print("CMIP6 ENSEMBLE: PASS")


if __name__ == "__main__":
    main()
