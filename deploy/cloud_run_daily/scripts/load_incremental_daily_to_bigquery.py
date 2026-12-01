
"""Dolomites Weather – egy ellenőrzött napi Silver Parquet betöltése BigQuery-be.

A historikus (1976–2025) táblát nem módosítja.
Alapértelmezett futás: helyi ellenőrzés, felhőművelet nélkül.
Az --apply kapcsoló engedélyezi a BigQuery-műveleteket.
"""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from google.cloud import bigquery


PROJECT = "dolomites-weather-thesis-2026"
DATASET = "weather_dolomites"
TABLE = "gold_era5_daily_grid_incremental"
TABLE_ID = f"{PROJECT}.{DATASET}.{TABLE}"
PROJECT_ROOT = Path(__file__).resolve().parents[1]

FLOAT_COLUMNS = [
    "latitude", "longitude", "avg_temp_c", "min_temp_c", "max_temp_c",
    "daily_precipitation_mm", "avg_wind_speed_10m", "max_wind_speed_10m",
    "avg_u10", "avg_v10", "avg_surface_pressure_pa",
]
COLUMNS = ["date", *FLOAT_COLUMNS, "hour_count"]

# Pontosan a historikus napi Gold-tábla 13 mezője.
SCHEMA = [
    bigquery.SchemaField("date", "DATE", mode="REQUIRED"),
    bigquery.SchemaField("latitude", "FLOAT64", mode="REQUIRED"),
    bigquery.SchemaField("longitude", "FLOAT64", mode="REQUIRED"),
    *[
        bigquery.SchemaField(name, "FLOAT64")
        for name in FLOAT_COLUMNS
        if name not in {"latitude", "longitude"}
    ],
    bigquery.SchemaField("hour_count", "INT64"),
]


def arguments() -> argparse.Namespace:
    """Parancssori paraméterek feldolgozása."""
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--date",
        required=True,
        help="Feldolgozandó UTC-nap: YYYY-MM-DD",
    )

    parser.add_argument(
        "--input-file",
        help="A napi Silver Parquet-fájl pontos útvonala",
    )

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Valódi BigQuery-betöltés engedélyezése",
    )

    parser.add_argument(
        "--replace-existing",
        action="store_true",
        help="Eltérő tartalmú napi partíció cseréjének engedélyezése",
    )

    return parser.parse_args()


def load_and_validate(day: date, filename: Path) -> pd.DataFrame:
    """A napi Silver-fájl betöltése és teljes ellenőrzése."""

    if not filename.is_file():
        raise FileNotFoundError(
            f"Nem található a napi Silver-fájl: {filename}"
        )

    raw = pd.read_parquet(filename)

    missing = set(COLUMNS) - set(raw.columns)
    if missing:
        raise ValueError(
            f"Hiányzó Silver-mezők: {sorted(missing)}"
        )

    # A Silver 17 oszlopából a Gold 13 mezőjét tartjuk meg.
    df = raw[COLUMNS].copy()

    df["date"] = pd.to_datetime(
        df["date"],
        utc=True,
        errors="raise",
    ).dt.date

    for column in FLOAT_COLUMNS + ["hour_count"]:
        df[column] = pd.to_numeric(
            df[column],
            errors="raise",
        )

    # Egy napra 50 rácspontos rekordot várunk.
    if len(df) != 50:
        raise ValueError(
            f"Hibás rekordszám: {len(df)}; várt: 50"
        )

    if df["date"].isna().any() or not df["date"].eq(day).all():
        raise ValueError(
            "A fájlban nem kizárólag a kért nap rekordjai vannak."
        )

    numeric = df[
        FLOAT_COLUMNS + ["hour_count"]
    ].to_numpy(dtype=float)

    if not np.isfinite(numeric).all():
        raise ValueError(
            "Hiányzó vagy nem véges numerikus érték."
        )

    if df.duplicated(
        ["date", "latitude", "longitude"]
    ).any():
        raise ValueError(
            "Duplikált dátum–rácspont kombináció."
        )

    if not df["hour_count"].eq(24).all():
        raise ValueError(
            "Nem minden rácspont 24 órából készült."
        )

    # Az eredeti, 5 × 10 elemű ERA5-rács ellenőrzése.
    expected_grid = {
        (
            round(46.75 - i * 0.25, 6),
            round(10.75 + j * 0.25, 6),
        )
        for i in range(5)
        for j in range(10)
    }

    actual_grid = {
        (round(float(lat), 6), round(float(lon), 6))
        for lat, lon in zip(
            df["latitude"],
            df["longitude"],
        )
    }

    if actual_grid != expected_grid:
        raise ValueError(
            "A rácspontkészlet eltér az eredeti "
            "5 × 10-es ERA5-rácstól."
        )

    # Meteorológiai konzisztencia-ellenőrzések.
    incorrect_temperature = (
        (df["min_temp_c"] > df["avg_temp_c"])
        | (df["avg_temp_c"] > df["max_temp_c"])
    )

    if incorrect_temperature.any():
        raise ValueError(
            "Hibás minimum/átlag/maximum hőmérséklet."
        )

    if (df["daily_precipitation_mm"] < 0).any():
        raise ValueError(
            "Negatív napi csapadék a Silver-fájlban."
        )

    incorrect_wind = (
        (df["avg_wind_speed_10m"] < 0)
        | (
            df["max_wind_speed_10m"]
            < df["avg_wind_speed_10m"] - 1e-6
        )
    )

    if incorrect_wind.any():
        raise ValueError(
            "Hibás napi szélsebességértékek."
        )

    if (df["avg_surface_pressure_pa"] <= 0).any():
        raise ValueError(
            "Nem pozitív felszíni légnyomás."
        )

    df["hour_count"] = df["hour_count"].astype("int64")

    return (
        df.sort_values(
            ["date", "latitude", "longitude"]
        )
        .reset_index(drop=True)
    )



def ensure_target(client: bigquery.Client) -> bigquery.Table:
    """
    Létrehozza vagy ellenőrzi az inkrementális
    napi BigQuery Gold-táblát.

    A tábla:
      - a historikus Gold-dal azonos 13 mezőt használ,
      - DATE mező szerint napi particionálású,
      - nem használ klaszterezést.

    A koordináták FLOAT64 típusúak, ezért
    BigQuery-ben nem használhatók clustering mezőként.
    """

    table = bigquery.Table(
        TABLE_ID,
        schema=SCHEMA,
    )

    # A napi particionálás megmarad.
    # Ez lehetővé teszi egy adott nap célzott kezelését.
    table.time_partitioning = bigquery.TimePartitioning(
        type_=bigquery.TimePartitioningType.DAY,
        field="date",
    )

    # FONTOS:
    # Nem állítunk be clustering_fields értéket.
    # A latitude és longitude FLOAT64 mezők,
    # amelyekre a BigQuery nem támogat klaszterezést.

    # Ha a tábla még nem létezik, létrehozzuk.
    # Ha már létezik, nem írjuk felül.
    client.create_table(
        table,
        exists_ok=True,
    )

    # A tényleges táblaadatok lekérdezése.
    actual = client.get_table(TABLE_ID)

    # A BigQuery a típusnevek rövid változatát
    # is visszaadhatja.
    aliases = {
        "FLOAT": "FLOAT64",
        "INTEGER": "INT64",
    }

    def signature(fields):
        return [
            (
                field.name,
                aliases.get(
                    field.field_type.upper(),
                    field.field_type.upper(),
                ),
                field.mode,
            )
            for field in fields
        ]

    # A tábla sémájának összevetése
    # a historikus Gold-adatmodell alapján.
    if signature(actual.schema) != signature(SCHEMA):
        raise RuntimeError(
            "A céltábla sémája eltér "
            "a várt 13 mezőtől."
        )

    # A napi DATE-particionálás ellenőrzése.
    if (
        not actual.time_partitioning
        or actual.time_partitioning.field != "date"
        or actual.time_partitioning.type_ != "DAY"
    ):
        raise RuntimeError(
            "A céltábla nem napi "
            "DATE-particionálást használ."
        )

    # Nem szükséges klaszterezés:
    # naponta mindössze 50 rekordot tárolunk.
    print(
        "BigQuery céltábla ellenőrizve: "
        "napi particionálás, 13 mező."
    )

    return actual



def read_existing(
    client: bigquery.Client,
    day: date,
    location: str,
) -> pd.DataFrame:
    """Az adott nap BigQuery-rekordjainak visszaolvasása."""

    query = (
        f"SELECT {', '.join(COLUMNS)} "
        f"FROM `{TABLE_ID}` "
        "WHERE date = @requested_day"
    )

    config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter(
                "requested_day",
                "DATE",
                day,
            )
        ]
    )

    result = client.query(
        query,
        job_config=config,
        location=location,
    ).result()

    records = [
        dict(row.items())
        for row in result
    ]

    if not records:
        return pd.DataFrame(columns=COLUMNS)

    return (
        pd.DataFrame(
            records,
            columns=COLUMNS,
        )
        .sort_values(
            ["date", "latitude", "longitude"]
        )
        .reset_index(drop=True)
    )


def same_rows(
    actual: pd.DataFrame,
    expected: pd.DataFrame,
) -> bool:
    """Két napi adatkészlet összehasonlítása."""

    try:
        pd.testing.assert_frame_equal(
            actual[COLUMNS],
            expected[COLUMNS],
            check_dtype=False,
            check_exact=False,
            rtol=0,
            atol=1e-9,
        )
        return True

    except AssertionError:
        return False


def main() -> None:
    args = arguments()
    day = date.fromisoformat(args.date)

    # A historikus időszakra nem engedélyezünk betöltést.
    if day < date(2026, 1, 1):
        raise ValueError(
            "A historikus időszak kizárva: "
            "csak 2026-tól lehet adatot betölteni."
        )

    if args.replace_existing and not args.apply:
        raise ValueError(
            "A --replace-existing csak --apply mellett használható."
        )

    # Alapértelmezett napi Silver-fájl.
    if args.input_file:
        filename = (
            Path(args.input_file)
            .expanduser()
            .resolve()
        )
    else:
        filename = (
            PROJECT_ROOT
            / "data"
            / "processed"
            / "daily"
            / (
                "silver_era5_dolomites_daily_"
                f"{day:%Y_%m_%d}.parquet"
            )
        )

    # A helyi ellenőrzés minden futásnál megtörténik.
    df = load_and_validate(day, filename)

    print("=" * 65)
    print("DOLOMITES WEATHER – NAPI BIGQUERY-BETÖLTÉS")
    print("=" * 65)
    print(f"Napi Silver: {filename}")
    print("Validálva: 50 rekord, 50 rácspont, 24 óra/rácspont")
    print(f"BigQuery cél: {TABLE_ID}")
    print(f"Feldolgozandó nap: {day}")

    # Alapértelmezett: nem módosítunk semmit a felhőben.
    if not args.apply:
        print("-" * 65)
        print("DRY RUN RENDBEN")
        print("Nem történt felhőművelet.")
        return

    # --------------------------------------------------------
    # BIGQUERY KAPCSOLAT
    # --------------------------------------------------------

    client = bigquery.Client(project=PROJECT)

    dataset = client.get_dataset(
        f"{PROJECT}.{DATASET}"
    )

    location = dataset.location

    ensure_target(client)

    # --------------------------------------------------------
    # MEGLÉVŐ NAPI REKORDOK ELLENŐRZÉSE
    # --------------------------------------------------------

    old = read_existing(
        client,
        day,
        location,
    )

    if not old.empty and same_rows(old, df):
        print(
            "Ez a nap már létezik, és az 50 rekord azonos."
        )
        print("BigQuery-betöltés kihagyva.")
        return

    if not old.empty and not args.replace_existing:
        raise RuntimeError(
            "A napi BigQuery-partíció már létezik, "
            "de eltér a bemeneti adatoktól. "
            "A cseréhez külön engedély szükséges: "
            "--apply --replace-existing"
        )

    # --------------------------------------------------------
    # NAPI PARTÍCIÓ BETÖLTÉSE
    # --------------------------------------------------------

    # A $YYYYMMDD partíciódekorátor miatt a művelet
    # kizárólag a kiválasztott nap adatait írja.
    partition_id = (
        f"{TABLE_ID}${day:%Y%m%d}"
    )

    job_config = bigquery.LoadJobConfig(
        schema=SCHEMA,
        source_format=bigquery.SourceFormat.PARQUET,
        write_disposition=(
            bigquery.WriteDisposition.WRITE_TRUNCATE
        ),
    )

    job = client.load_table_from_dataframe(
        df,
        partition_id,
        job_config=job_config,
        location=location,
    )

    job.result()

    # --------------------------------------------------------
    # BIGQUERY UTÓELLENŐRZÉS
    # --------------------------------------------------------

    verified = read_existing(
        client,
        day,
        location,
    )

    if len(verified) != 50 or not same_rows(verified, df):
        raise RuntimeError(
            "A betöltés lefutott, de a "
            "BigQuery-utóellenőrzés hibát talált."
        )

    print("-" * 65)
    print("BIGQUERY BETÖLTÉS SIKERES")
    print(f"Dátum: {day}")
    print("Ellenőrzött rekordok: 50")
    print(f"Job ID: {job.job_id}")
    print("A historikus táblák változatlanok maradtak.")
    print("=" * 65)


if __name__ == "__main__":
    main()
