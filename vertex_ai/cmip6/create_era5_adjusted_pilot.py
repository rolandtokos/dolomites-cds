# ============================================================
# DOLOMITES WEATHER
# CMIP6 + ERA5 - homersekleti delta-modszer
#
# CMIP6-modell: ACCESS-CM2
# Referenciaidoszak: 1995-2014
# Celidoszak: 2027-2031
# Forgatokonyvek: SSP2-4.5 es SSP5-8.5
#
# Ez a program NEM tanit ML-modellt.
# A CMIP6-alapu projekciok ERA5-referenciahoz
# torteno illeszteset ellenorzi.
# ============================================================

from pathlib import Path

import numpy as np
import pandas as pd


BASE_DIR = Path("vertex_ai/cmip6")

CMIP6_FILE = (
    BASE_DIR / "access_cm2_pilot_bilinear.csv"
)

ERA5_FILE = (
    BASE_DIR / "era5_climatology_1995_2014.csv"
)

OUTPUT_FILE = (
    BASE_DIR / "access_cm2_era5_adjusted_2027_2031.csv"
)

SCENARIOS = {"ssp245", "ssp585"}
YEARS = set(range(2027, 2032))


def load_data():
    """A mar ellenorzott adatok beolvasasa."""

    cmip6 = pd.read_csv(CMIP6_FILE)
    era5 = pd.read_csv(ERA5_FILE)

    required_cmip6 = {
        "model",
        "scenario",
        "period_type",
        "year",
        "grid_id",
        "cmip6_mean_temp_c",
    }

    required_era5 = {
        "grid_id",
        "era5_mean_temp_c",
    }

    if not required_cmip6.issubset(cmip6.columns):
        raise ValueError(
            "Hianyzo CMIP6-oszlopok: "
            f"{required_cmip6 - set(cmip6.columns)}"
        )

    if not required_era5.issubset(era5.columns):
        raise ValueError(
            "Hianyzo ERA5-oszlopok: "
            f"{required_era5 - set(era5.columns)}"
        )

    if len(cmip6) != 550:
        raise ValueError("Nem 550 CMIP6-rekord.")

    if len(era5) != 50:
        raise ValueError("Nem 50 ERA5-referenciaertek.")

    if era5["grid_id"].duplicated().any():
        raise ValueError("Duplikalt ERA5-racspont.")

    if cmip6["grid_id"].nunique() != 50:
        raise ValueError("Nem 50 CMIP6-racspont.")

    if set(cmip6["grid_id"]) != set(era5["grid_id"]):
        raise ValueError(
            "Az ERA5 es CMIP6 racspontok elternek."
        )

    if set(cmip6["model"]) != {"ACCESS-CM2"}:
        raise ValueError("Nem vart klimamodell.")

    if (
        cmip6["cmip6_mean_temp_c"].isna().any()
        or era5["era5_mean_temp_c"].isna().any()
    ):
        raise ValueError("Hianyzo homersekleti adat.")

    for values in (
        cmip6["cmip6_mean_temp_c"],
        era5["era5_mean_temp_c"],
    ):
        if not np.isfinite(values.to_numpy()).all():
            raise ValueError("Nem veges homersekleti adat.")

    return cmip6, era5


def prepare_reference(cmip6):
    """1995-2014 CMIP6 klimatologiai referencia."""

    historical = cmip6[
        (cmip6["scenario"] == "historical")
        & (
            cmip6["period_type"]
            == "reference_1995_2014"
        )
        & (cmip6["year"] == 0)
    ].copy()

    if len(historical) != 50:
        raise ValueError(
            "Hibas historikus CMIP6-referencia."
        )

    if historical["grid_id"].duplicated().any():
        raise ValueError(
            "Duplikalt historikus CMIP6-racspont."
        )

    return historical[
        ["grid_id", "cmip6_mean_temp_c"]
    ].rename(
        columns={
            "cmip6_mean_temp_c":
                "cmip6_reference_temp_c"
        }
    )


def prepare_future(cmip6):
    """2027-2031 kozotti SSP-projekciok."""

    future = cmip6[
        cmip6["period_type"] == "projection"
    ].copy()

    if len(future) != 500:
        raise ValueError(
            "Nem 500 jovobeli CMIP6-rekord."
        )

    if set(future["scenario"]) != SCENARIOS:
        raise ValueError("Hibas SSP-forgatokonyvek.")

    if set(future["year"]) != YEARS:
        raise ValueError("Hibas jovobeli evlefedettseg.")

    if future.duplicated(
        ["scenario", "year", "grid_id"]
    ).any():
        raise ValueError(
            "Duplikalt jovobeli CMIP6-rekord."
        )

    coverage = future.groupby(
        ["scenario", "year"]
    ).size()

    if len(coverage) != 10 or not (
        coverage == 50
    ).all():
        raise ValueError(
            "Hibas racspontlefedettseg."
        )

    return future


def create_projection(cmip6, era5):
    """ERA5-referenciahoz illesztett CMIP6-projekcio."""

    reference = prepare_reference(cmip6)
    future = prepare_future(cmip6)

    result = future.merge(
        reference,
        on="grid_id",
        how="left",
        validate="many_to_one",
    )

    result = result.merge(
        era5[["grid_id", "era5_mean_temp_c"]],
        on="grid_id",
        how="left",
        validate="many_to_one",
    )

    if result[
        ["cmip6_reference_temp_c", "era5_mean_temp_c"]
    ].isna().any().any():
        raise ValueError(
            "Hianyzo referenciaertek az illesztes utan."
        )

    # CMIP6 jovobeli valtozas a sajat
    # 1995-2014-es historikus referenciajahoz kepest.
    result["cmip6_temperature_delta_c"] = (
        result["cmip6_mean_temp_c"]
        - result["cmip6_reference_temp_c"]
    )

    # A CMIP6 valtozasanak atvitele
    # az ERA5 historikus homersekleti szintjere.
    result["era5_adjusted_temp_c"] = (
        result["era5_mean_temp_c"]
        + result["cmip6_temperature_delta_c"]
    )

    result = result.sort_values(
        ["scenario", "year", "grid_id"]
    ).reset_index(drop=True)

    return result


def main():
    print("=" * 60)
    print("DOLOMITES WEATHER - ERA5 + CMIP6 DELTA")
    print("=" * 60)

    cmip6, era5 = load_data()

    result = create_projection(cmip6, era5)

    if len(result) != 500:
        raise ValueError(
            "A vegso projekcio rekordszama hibas."
        )

    result.to_csv(
        OUTPUT_FILE,
        index=False,
        float_format="%.8f",
    )

    summary = (
        result.groupby(
            ["scenario", "year"],
            as_index=False,
        )
        .agg(
            points=("grid_id", "count"),
            raw_cmip6_c=(
                "cmip6_mean_temp_c", "mean"
            ),
            delta_c=(
                "cmip6_temperature_delta_c", "mean"
            ),
            era5_adjusted_c=(
                "era5_adjusted_temp_c", "mean"
            ),
        )
    )

    print()
    print("2027-2031 REGIONÁLIS ÁTLAGOK:")
    print(
        summary.to_string(
            index=False,
            float_format=lambda value: f"{value:.4f}",
        )
    )

    five_year = (
        summary.groupby(
            "scenario",
            as_index=False,
        )
        .agg(
            five_year_delta_c=("delta_c", "mean"),
            five_year_adjusted_c=(
                "era5_adjusted_c", "mean"
            ),
        )
    )

    print()
    print("2027-2031 OTEVES ATLAGOK:")
    print(
        five_year.to_string(
            index=False,
            float_format=lambda value: f"{value:.4f}",
        )
    )

    print()
    print("Eredmeny:", OUTPUT_FILE)
    print("Rekordok:", len(result))
    print("ERA5 + CMIP6 DELTA: PASS")


if __name__ == "__main__":
    main()