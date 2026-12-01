
# ============================================================
# DOLOMITES WEATHER
# CMIP6 - 10 klimamodell bizonytalansagi elemzese
#
# Idoszak: 2027-2031
# Forgatokonyvek: SSP2-4.5 es SSP5-8.5
# Terulet: 50 ERA5-racspont
#
# Modszerek:
#   - modellekenkenti oteves regionalis atlag
#   - modellkozi szoras es percentilisek
#   - forgatokonyvek osszehasonlitasa
#   - leave-one-model-out erzekenysegvizsgalat
#
# A percentilisek a modellensemble leiro mutatoi,
# NEM 80%-os vagy 95%-os konfidenciaintervallumok.
#
# Nem vegez Vertex AI-tanitast vagy GEE-exportot.
# ============================================================

from pathlib import Path

import numpy as np
import pandas as pd


BASE_DIR = Path(__file__).resolve().parent

OUTPUT_DIR = (
    BASE_DIR / "ensemble_results_10_models"
)

INPUT_FILE = (
    OUTPUT_DIR / "cmip6_per_model_2027_2031.csv"
)

SCENARIOS = ("ssp245", "ssp585")
YEARS = set(range(2027, 2032))
EXPECTED_MODELS = 10

REQUIRED_COLUMNS = {
    "model",
    "scenario",
    "year",
    "grid_id",
    "era5_mean_temp_c",
    "era5_adjusted_temp_c",
    "temperature_delta_c",
    "cmip6_precip_mm",
}


def load_and_validate():
    """A tizmodell-es eredmenyfajl ellenorzese."""

    data = pd.read_csv(
        INPUT_FILE,
        dtype={
            "grid_id": str,
            "model": str,
            "scenario": str,
        },
    )

    missing = REQUIRED_COLUMNS - set(data.columns)

    if missing:
        raise ValueError(
            f"Hianyzo oszlopok: {sorted(missing)}"
        )

    if len(data) != EXPECTED_MODELS * 500:
        raise ValueError(
            f"Hibas rekordszam: {len(data)}"
        )

    if data[list(REQUIRED_COLUMNS)].isna().any().any():
        raise ValueError(
            "Hianyzo ertek a szukseges oszlopokban."
        )

    number_cols = [
        "year",
        "era5_mean_temp_c",
        "era5_adjusted_temp_c",
        "temperature_delta_c",
        "cmip6_precip_mm",
    ]

    for column in number_cols:
        data[column] = pd.to_numeric(
            data[column],
            errors="raise",
        )

    if not np.isfinite(
        data[number_cols].to_numpy(dtype=float)
    ).all():
        raise ValueError(
            "Nem veges numerikus ertek."
        )

    if not np.all(
        data["year"].to_numpy()
        == data["year"].astype(int).to_numpy()
    ):
        raise ValueError(
            "Nem egesz everték."
        )

    data["year"] = data["year"].astype(int)

    if (
        set(data["scenario"]) != set(SCENARIOS)
        or set(data["year"]) != YEARS
    ):
        raise ValueError(
            "Hibas forgatokonyv- vagy evlefedettseg."
        )

    models = sorted(data["model"].unique())

    if len(models) != EXPECTED_MODELS:
        raise ValueError(
            f"Nem {EXPECTED_MODELS} modell: {models}"
        )

    if data.duplicated(
        ["model", "scenario", "year", "grid_id"]
    ).any():
        raise ValueError(
            "Duplikalt modell-forgatokonyv-ev-racspont."
        )

    grid_ids = set(data["grid_id"])

    if len(grid_ids) != 50:
        raise ValueError(
            "Nem 50 racspont."
        )

    counts = data.groupby(
        ["model", "scenario", "year"]
    ).agg(
        n=("grid_id", "nunique")
    )

    expected_blocks = (
        EXPECTED_MODELS
        * len(SCENARIOS)
        * len(YEARS)
    )

    if (
        len(counts) != expected_blocks
        or not (counts["n"] == 50).all()
    ):
        raise ValueError(
            "Hianyos modell-forgatokonyv-ev blokk."
        )

    # Minden modell ugyanazt az 50 racspontot hasznalja.
    for _, group in data.groupby(
        ["model", "scenario", "year"]
    ):
        if set(group["grid_id"]) != grid_ids:
            raise ValueError(
                "Eltero racspontkeszlet."
            )

    # A delta-modszer azonossaganak ellenorzese.
    expected_temperature = (
        data["era5_mean_temp_c"]
        + data["temperature_delta_c"]
    )

    if not np.allclose(
        data["era5_adjusted_temp_c"].to_numpy(),
        expected_temperature.to_numpy(),
        atol=1e-5,
        rtol=0,
    ):
        raise ValueError(
            "ERA5 + CMIP6 delta azonossag serul."
        )

    if (data["cmip6_precip_mm"] < 0).any():
        raise ValueError(
            "Negativ csapadekadat."
        )

    # Egy grid_id-hoz egyetlen ERA5-referencia tartozik.
    ref_ranges = (
        data.groupby("grid_id")["era5_mean_temp_c"].max()
        - data.groupby("grid_id")["era5_mean_temp_c"].min()
    )

    if (ref_ranges > 1e-5).any():
        raise ValueError(
            "Eltero ERA5-referencia ugyanarra a pontra."
        )

    return data, models


def main():

    print("=" * 65)
    print("DOLOMITES WEATHER - CMIP6 MODEL SPREAD")
    print("=" * 65)

    data, models = load_and_validate()

    print("Bemeneti rekordok:", len(data))
    print("Klimamodellek:", len(models))
    print("VALIDATION: PASS")

    # --------------------------------------------------------
    # 1. Modellenkenti oteves regionalis atlagok
    # --------------------------------------------------------

    per_model = (
        data.groupby(
            ["model", "scenario"],
            as_index=False,
        )
        .agg(
            five_year_temp_c=(
                "era5_adjusted_temp_c", "mean"
            ),
            five_year_delta_c=(
                "temperature_delta_c", "mean"
            ),
            five_year_raw_precip_mm=(
                "cmip6_precip_mm", "mean"
            ),
        )
        .sort_values(["scenario", "model"])
    )

    # --------------------------------------------------------
    # 2. Modellkozi szorodas es percentilisek
    # --------------------------------------------------------

    spread_rows = []
    leave_one_out_rows = []

    for scenario in SCENARIOS:

        model_rows = per_model[
            per_model["scenario"] == scenario
        ]

        temps = model_rows[
            "five_year_temp_c"
        ].to_numpy(dtype=float)

        deltas = model_rows[
            "five_year_delta_c"
        ].to_numpy(dtype=float)

        full_mean = float(np.mean(temps))

        spread_rows.append({
            "scenario": scenario,
            "models": len(temps),
            "mean_temp_c": full_mean,
            "median_temp_c": float(
                np.median(temps)
            ),
            "std_between_models_c": float(
                np.std(temps, ddof=1)
            ),
            "p10_model_temp_c": float(
                np.quantile(temps, 0.10)
            ),
            "p90_model_temp_c": float(
                np.quantile(temps, 0.90)
            ),
            "min_model_temp_c": float(
                np.min(temps)
            ),
            "max_model_temp_c": float(
                np.max(temps)
            ),
            "mean_delta_c": float(
                np.mean(deltas)
            ),
        })

        # ----------------------------------------------------
        # 3. Leave-one-model-out erzekenysegvizsgalat
        #
        # Minden modellt sorban kihagyunk, majd
        # ujraszamoljuk a fennmarado kilenc atlagat.
        # ----------------------------------------------------

        for _, model_row in model_rows.iterrows():

            without_model = (
                float(np.sum(temps))
                - float(model_row["five_year_temp_c"])
            ) / (len(temps) - 1)

            leave_one_out_rows.append({
                "scenario": scenario,
                "left_out_model": model_row["model"],
                "mean_without_model_c": without_model,
                "change_vs_full_mean_c": (
                    without_model - full_mean
                ),
            })

    spread = pd.DataFrame(spread_rows)

    leave_one_out = (
        pd.DataFrame(leave_one_out_rows)
        .sort_values(
            ["scenario", "left_out_model"]
        )
    )

    # --------------------------------------------------------
    # 4. SSP-forgatokonyvek modellenkenti kulonbsege
    # --------------------------------------------------------

    wide = per_model.pivot(
        index="model",
        columns="scenario",
        values="five_year_temp_c",
    )

    scenario_difference = (
        wide["ssp585"] - wide["ssp245"]
    ).rename(
        "ssp585_minus_ssp245_c"
    )

    # --------------------------------------------------------
    # 5. Eredmenyek mentese
    # --------------------------------------------------------

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    per_model.to_csv(
        OUTPUT_DIR / "cmip6_model_five_year_means.csv",
        index=False,
        float_format="%.8f",
    )

    spread.to_csv(
        OUTPUT_DIR / "cmip6_model_spread_summary.csv",
        index=False,
        float_format="%.8f",
    )

    leave_one_out.to_csv(
        OUTPUT_DIR / "cmip6_leave_one_model_out.csv",
        index=False,
        float_format="%.8f",
    )

    scenario_difference.to_csv(
        OUTPUT_DIR / "cmip6_model_scenario_differences.csv",
        header=True,
        float_format="%.8f",
    )

    # --------------------------------------------------------
    # 6. Konzolos eredmenyek
    # --------------------------------------------------------

    print()
    print("MODELLENKENTI OTEVES HOMERSEKLETEK (C):")
    print(wide.round(3).to_string())

    print()
    print("MODELLKOZI SZORODAS (C):")
    print(
        spread.round(3).to_string(index=False)
    )

    print()
    print("SSP585 - SSP245 MODELLENKENT (C):")
    print(
        scenario_difference.round(3).to_string()
    )

    print()
    print("LEAVE-ONE-MODEL-OUT MAXIMALIS ELTERES (C):")

    for scenario in SCENARIOS:

        deviations = leave_one_out.loc[
            leave_one_out["scenario"] == scenario,
            "change_vs_full_mean_c",
        ].abs()

        print(
            f"  {scenario}: {deviations.max():.4f}"
        )

    print()
    print("Eredmenykonyvtar:", OUTPUT_DIR)

    print()
    print("CMIP6 MODEL SPREAD: PASS")


if __name__ == "__main__":
    main()
