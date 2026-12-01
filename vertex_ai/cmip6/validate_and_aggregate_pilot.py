
# ============================================================
# DOLOMITES WEATHER
# CMIP6 pilotexport validalasa es bilinearis osszevonasa
#
# Modell: ACCESS-CM2
# Historikus referencia: 1995-2014
# Projekcio: 2027-2031, SSP2-4.5 es SSP5-8.5
#
# Bemenet: 2200 mintaveteli rekord
# Kimenet: 550 osszevont rekord
#
# Ez a lepes meg NEM vegez ERA5-hibakorrekciot.
# ============================================================

from pathlib import Path

import numpy as np
import pandas as pd


BASE_DIR = Path("vertex_ai/cmip6")

INPUT_FILE = BASE_DIR / "access_cm2_pilot_raw.csv"
GRID_FILE = BASE_DIR / "grid_points.csv"

OUTPUT_FILE = BASE_DIR / "access_cm2_pilot_bilinear.csv"

EXPECTED_DIRECTIONS = {"NW", "NE", "SW", "SE"}

REQUIRED_COLUMNS = {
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


def load_and_validate():
    """A nyers CMIP6 pilotadatok ellenorzese."""

    data = pd.read_csv(INPUT_FILE)
    grids = pd.read_csv(GRID_FILE)

    print("Nyers CMIP6-rekordok:", len(data))

    missing_columns = REQUIRED_COLUMNS - set(data.columns)

    if missing_columns:
        raise ValueError(
            f"Hianyzo oszlopok: {missing_columns}"
        )

    if len(data) != 2200:
        raise ValueError(
            f"2200 rekord helyett {len(data)} talalhato."
        )

    if data[list(REQUIRED_COLUMNS)].isna().any().any():
        raise ValueError("Hianyzo ertek a CMIP6-adatokban.")

    if len(grids) != 50:
        raise ValueError("Nem pontosan 50 ERA5-racspont.")

    if grids["grid_id"].duplicated().any():
        raise ValueError("Duplikalt ERA5-racspontazonosito.")

    if set(data["grid_id"]) != set(grids["grid_id"]):
        raise ValueError(
            "A CMIP6-es ERA5-racspontok elternek."
        )

    if set(data["model"]) != {"ACCESS-CM2"}:
        raise ValueError("Nem vart CMIP6-modell.")

    if set(data["direction"]) != EXPECTED_DIRECTIONS:
        raise ValueError("Hibas mintaveteli iranyok.")

    numeric_columns = [
        "latitude",
        "longitude",
        "mean_temp_c",
        "precipitation_mm",
    ]

    if not np.isfinite(
        data[numeric_columns].to_numpy(dtype=float)
    ).all():
        raise ValueError(
            "Nem veges numerikus ertek talalhato."
        )

    if (data["precipitation_mm"] < 0).any():
        raise ValueError("Negativ csapadekosszeg.")

    # Az eredeti ERA5-koordinatak ellenorzese.
    reference_coords = grids.set_index("grid_id")[
        ["latitude", "longitude"]
    ]

    for row in data.itertuples(index=False):
        expected = reference_coords.loc[row.grid_id]

        if (
            abs(row.latitude - expected["latitude"]) > 1e-8
            or abs(
                row.longitude - expected["longitude"]
            ) > 1e-8
        ):
            raise ValueError(
                f"Eltero koordinata: {row.grid_id}"
            )

    # Pontosan 11 idoszak-forgatokonyv kombinacio.
    expected_blocks = {
        ("historical", "reference_1995_2014", 0): 200
    }

    for scenario in ("ssp245", "ssp585"):
        for year in range(2027, 2032):
            expected_blocks[
                (scenario, "projection", year)
            ] = 200

    actual_blocks = {
        tuple(key): int(len(group))
        for key, group in data.groupby(
            ["scenario", "period_type", "year"]
        )
    }

    if actual_blocks != expected_blocks:
        raise ValueError(
            "Hibas forgatokonyv- vagy evlefedettseg.\n"
            f"Tenyleges: {actual_blocks}"
        )

    # Minden racspont minden idoszakban 4 mintat kap.
    group_columns = [
        "scenario",
        "period_type",
        "year",
        "grid_id",
    ]

    groups = data.groupby(group_columns)

    if groups.ngroups != 550:
        raise ValueError(
            f"550 helyett {groups.ngroups} csoport."
        )

    for key, group in groups:
        if (
            len(group) != 4
            or set(group["direction"])
            != EXPECTED_DIRECTIONS
        ):
            raise ValueError(
                f"Hibas mintacsoport: {key}"
            )

    print("Forgatokonyvek es evek: PASS")
    print("Racspontok: PASS")
    print("Negy mintaveteli irany: PASS")
    print("Hianyzo es hibas ertekek: PASS")

    return data


def aggregate_bilinear(data):
    """Negy szomszedos cella azonos sulyu atlagolasa."""

    columns = [
        "model",
        "scenario",
        "period_type",
        "year",
        "grid_id",
        "latitude",
        "longitude",
    ]

    result = (
        data.groupby(
            columns,
            as_index=False,
        )
        .agg(
            cmip6_mean_temp_c=(
                "mean_temp_c", "mean"
            ),
            cmip6_precipitation_mm=(
                "precipitation_mm", "mean"
            ),
        )
        .sort_values(
            ["scenario", "year", "grid_id"]
        )
        .reset_index(drop=True)
    )

    if len(result) != 550:
        raise ValueError(
            f"550 helyett {len(result)} osszevont rekord."
        )

    if result.duplicated(
        subset=["scenario", "year", "grid_id"]
    ).any():
        raise ValueError(
            "Duplikalt osszevont rekord."
        )

    return result


def main():
    print("=" * 60)
    print("DOLOMITES WEATHER - CMIP6 PILOT VALIDATION")
    print("=" * 60)

    data = load_and_validate()

    result = aggregate_bilinear(data)

    result.to_csv(
        OUTPUT_FILE,
        index=False,
        float_format="%.8f",
    )

    print()
    print("Osszevont rekordok:", len(result))
    print("Kimeneti fajl:", OUTPUT_FILE)

    print()
    print("FORGATOKONYVENKENTI OSSZESITES")

    summary = (
        result.groupby(
            ["scenario", "period_type", "year"],
            as_index=False,
        )
        .agg(
            records=("grid_id", "count"),
            regional_mean_temp_c=(
                "cmip6_mean_temp_c", "mean"
            ),
            regional_mean_precip_mm=(
                "cmip6_precipitation_mm", "mean"
            ),
        )
    )

    print(summary.to_string(index=False))

    print()
    print("CMIP6 PILOT VALIDATION: PASS")
    print("=" * 60)


if __name__ == "__main__":
    main()
