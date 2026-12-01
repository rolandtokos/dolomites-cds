
"""
Dolomites Weather – inkrementális napi Silver-feldolgozás.

Egy nap ERA5 Bronze CSV-adataiból ellenőrzött,
50 rácspontos Silver Parquet-adatkészletet készít.

A historikus feldolgozással azonos oszlopokat használ.
Nem módosítja a korábbi historikus adatokat.
Nem végez GCS- vagy BigQuery-műveletet.
"""

from __future__ import annotations

import argparse
import glob
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------

EXPECTED_GRID_POINTS = 50
EXPECTED_HOURS = 24

# A historikus Silver-réteggel azonos tolerancia.
PRECIPITATION_TOLERANCE_MM = -0.001

METEOROLOGICAL_COLUMNS = [
    "avg_temp_c",
    "min_temp_c",
    "max_temp_c",
    "daily_precipitation_mm",
    "avg_wind_speed_10m",
    "max_wind_speed_10m",
    "avg_u10",
    "avg_v10",
    "avg_surface_pressure_pa",
]

BRONZE_COLUMNS = [
    "date",
    "latitude",
    "longitude",
    *METEOROLOGICAL_COLUMNS,
    "hour_count",
]

SILVER_COLUMNS = [
    "date",
    "year",
    "month",
    "day",
    "day_of_year",
    "latitude",
    "longitude",
    *METEOROLOGICAL_COLUMNS,
    "hour_count",
]


# ------------------------------------------------------------
# 2. PARANCSSORI ARGUMENTUMOK
# ------------------------------------------------------------

def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Egyetlen ERA5-nap ellenőrzött "
            "Silver Parquet-fájljának előállítása."
        )
    )

    parser.add_argument(
        "--date",
        required=True,
        help="A feldolgozandó UTC-nap: YYYY-MM-DD",
    )

    parser.add_argument(
        "--input-glob",
        required=True,
        help=(
            "A Bronze CSV-fájlok keresési mintája. "
            "A terminálban idézőjelek közé kell tenni."
        ),
    )

    parser.add_argument(
        "--output-dir",
        default="data/processed/daily",
        help="A napi Silver-fájlok célmappája.",
    )

    parser.add_argument(
        "--replace",
        action="store_true",
        help=(
            "Engedélyezi egy korábbi, eltérő tartalmú "
            "napi Silver-fájl felülírását."
        ),
    )

    return parser.parse_args()


def path_from_root(value: str) -> Path:
    """Relatív útvonal feloldása a munkakönyvtárból."""

    path = Path(value).expanduser()

    if path.is_absolute():
        return path

    return Path.cwd() / path


# ------------------------------------------------------------
# 3. NAPI ADATOK BETÖLTÉSE ÉS ELLENŐRZÉSE
# ------------------------------------------------------------

def main() -> None:
    args = arguments()
    target_day = date.fromisoformat(args.date)

    print("=" * 65)
    print("DOLOMITES WEATHER – NAPI SILVER PIPELINE")
    print("=" * 65)
    print(f"Feldolgozandó nap: {target_day}")

    # A megadott CSV-mintához tartozó fájlok keresése.
    matches = sorted(
        glob.glob(str(path_from_root(args.input_glob)))
    )

    if not matches:
        raise FileNotFoundError(
            f"Nem található Bronze CSV: {args.input_glob}"
        )

    parts = []

    for filename in matches:
        part = pd.read_csv(filename)

        # Ellenőrizzük a historikus Bronze-sémát.
        missing = sorted(
            set(BRONZE_COLUMNS) - set(part.columns)
        )

        if missing:
            raise ValueError(
                f"Hiányzó mezők a(z) {filename} fájlban: "
                f"{missing}"
            )

        part = part[BRONZE_COLUMNS].copy()

        # Az időpontokat UTC-ben értelmezzük.
        part["date"] = pd.to_datetime(
            part["date"],
            utc=True,
            errors="raise",
        )

        # Csak a kiválasztott nap rekordjai maradnak.
        part = part.loc[
            part["date"].dt.date == target_day
        ]

        if not part.empty:
            parts.append(part)

    if not parts:
        raise ValueError(
            f"Nincsenek rekordok erre a napra: {target_day}"
        )

    df = pd.concat(parts, ignore_index=True)

    numeric_columns = [
        "latitude",
        "longitude",
        *METEOROLOGICAL_COLUMNS,
        "hour_count",
    ]

    for column in numeric_columns:
        df[column] = pd.to_numeric(
            df[column],
            errors="raise",
        )

    # --------------------------------------------------------
    # 4. ADATMINŐSÉG-ELLENŐRZÉSEK
    # --------------------------------------------------------

    # Hiányzó, NaN vagy végtelen numerikus értékek.
    if not np.isfinite(
        df[numeric_columns].to_numpy(dtype=float)
    ).all():
        raise ValueError(
            "Hiányzó vagy nem véges numerikus érték."
        )

    # Pontosan 50 napi rekord szükséges.
    if len(df) != EXPECTED_GRID_POINTS:
        raise ValueError(
            f"Hibás napi rekordszám: {len(df)}; "
            f"várt: {EXPECTED_GRID_POINTS}"
        )

    # Azonos dátumhoz és koordinátához
    # nem tartozhat több rekord.
    if df.duplicated(
        subset=["date", "latitude", "longitude"]
    ).any():
        raise ValueError(
            "Duplikált nap/rácspont kombináció."
        )

    grid_count = (
        df[["latitude", "longitude"]]
        .drop_duplicates()
        .shape[0]
    )

    if grid_count != EXPECTED_GRID_POINTS:
        raise ValueError(
            f"Hibás rácspontszám: {grid_count}"
        )

    # Minden napi rekord 24 órából készüljön.
    if not df["hour_count"].eq(EXPECTED_HOURS).all():
        raise ValueError(
            "Nem minden rekord 24 órából készült."
        )

    # A kijelölt földrajzi mintaterület ellenőrzése.
    valid_latitude = df["latitude"].between(
        45.75, 46.75
    ).all()

    valid_longitude = df["longitude"].between(
        10.75, 13.00
    ).all()

    if not valid_latitude or not valid_longitude:
        raise ValueError(
            "A rácspontok a mintaterületen kívül esnek."
        )

    # Minimum <= átlag <= maximum hőmérséklet.
    incorrect_temperature = (
        (df["min_temp_c"] > df["avg_temp_c"])
        |
        (df["avg_temp_c"] > df["max_temp_c"])
    )

    if incorrect_temperature.any():
        raise ValueError(
            "Hibás min/átlag/max hőmérsékleti sorrend."
        )

    # Szélsebesség ellenőrzése.
    incorrect_wind = (
        (df["avg_wind_speed_10m"] < 0)
        |
        (df["max_wind_speed_10m"] < 0)
        |
        (
            df["avg_wind_speed_10m"]
            > df["max_wind_speed_10m"] + 1e-6
        )
    )

    if incorrect_wind.any():
        raise ValueError(
            "Hibás szélsebességértékek."
        )

    # A felszíni légnyomás legyen pozitív.
    if (
        df["avg_surface_pressure_pa"] <= 0
    ).any():
        raise ValueError(
            "Nem pozitív felszíni légnyomás."
        )

    # Érdemi negatív csapadékot nem engedünk át.
    significant_negative = (
        df["daily_precipitation_mm"]
        < PRECIPITATION_TOLERANCE_MM
    )

    if significant_negative.any():
        raise ValueError(
            "A megengedettnél nagyobb negatív "
            "csapadékérték található."
        )

    # Apró negatív numerikus zaj nullára állítása.
    cleaned_precipitation = int(
        (df["daily_precipitation_mm"] < 0).sum()
    )

    df["daily_precipitation_mm"] = (
        df["daily_precipitation_mm"].clip(lower=0)
    )

    # --------------------------------------------------------
    # 5. SILVER IDŐDIMENZIÓK
    # --------------------------------------------------------

    df["date"] = pd.Timestamp(target_day)
    df["year"] = target_day.year
    df["month"] = target_day.month
    df["day"] = target_day.day
    df["day_of_year"] = target_day.timetuple().tm_yday

    df["hour_count"] = (
        df["hour_count"].astype("int8")
    )

    # A historikus Silver-rel azonos oszlopsorrend.
    df = (
        df[SILVER_COLUMNS]
        .sort_values(
            ["date", "latitude", "longitude"]
        )
        .reset_index(drop=True)
    )

    # --------------------------------------------------------
    # 6. PARQUET MENTÉS ÉS ISMÉTELHETŐSÉG
    # --------------------------------------------------------

    output_dir = path_from_root(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    output_file = output_dir / (
        f"silver_era5_dolomites_daily_"
        f"{target_day:%Y_%m_%d}.parquet"
    )

    if output_file.exists() and not args.replace:
        # Ha már elkészült ez a nap, nem írjuk felül
        # ellenőrzés nélkül.
        old_df = pd.read_parquet(output_file)

        try:
            pd.testing.assert_frame_equal(
                old_df,
                df,
                check_dtype=False,
                check_exact=False,
                atol=1e-9,
                rtol=0,
            )
        except AssertionError as exc:
            raise FileExistsError(
                f"Eltérő tartalmú kimenet létezik: "
                f"{output_file}. "
                "A cseréhez használd a --replace kapcsolót."
            ) from exc

        print(
            "A napi kimenet már létezik, "
            "és az adatok megegyeznek."
        )

    else:
        # Előbb átmeneti fájlba írunk, majd
        # sikeres mentés után véglegesítjük.
        temporary_file = output_file.with_suffix(
            ".parquet.tmp"
        )

        try:
            df.to_parquet(
                temporary_file,
                index=False,
                compression="snappy",
            )

            temporary_file.replace(output_file)

        finally:
            temporary_file.unlink(missing_ok=True)

        print(f"Napi Silver mentve: {output_file}")

    # --------------------------------------------------------
    # 7. FUTÁSI ÖSSZEFOGLALÓ
    # --------------------------------------------------------

    print("-" * 65)
    print(f"Dátum: {target_day}")
    print(f"Rekordok / rácspontok: {len(df)}")
    print(f"Érvényes órák: {EXPECTED_HOURS} / rácspont")
    print(
        "Nullára javított apró negatív "
        f"csapadékértékek: {cleaned_precipitation}"
    )
    print("SILVER VALIDÁCIÓ: RENDBEN")
    print("=" * 65)


if __name__ == "__main__":
    main()
