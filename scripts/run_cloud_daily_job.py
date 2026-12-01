
"""
Dolomites Weather – automatikus napi pipeline vezérlő.

Feladata:
1. Megállapítja a következő feldolgozandó napot.
2. Ellenőrzi, hogy megvan-e mind a 24 ERA5 órás adat.
3. Ellenőrzi az 50 rácspont előállíthatóságát.
4. Elindítja a GEE -> GCS -> Silver feldolgozást.
5. Betölti a Silver-adatokat a BigQuery Gold-táblába.

Alapértelmezés: ellenőrzési mód, írás nélkül.
Az --apply kapcsoló engedélyezi a feldolgozást.

Cloud Run Jobban és helyileg is futtatható.
"""

from __future__ import annotations

import argparse
import subprocess
import sys

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import ee
from google.cloud import bigquery
from google.api_core.exceptions import NotFound

from export_gee_era5_daily_period import (
    GCP_PROJECT,
    GEE_DATASET,
    create_daily_features,
    create_grid_points,
    initialize_earth_engine,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]

DATASET_ID = (
    f"{GCP_PROJECT}.weather_dolomites"
)

TABLE_ID = (
    f"{DATASET_ID}.gold_era5_daily_grid_incremental"
)

FIRST_INCREMENTAL_DATE = date(2026, 11, 10)


def parse_arguments() -> argparse.Namespace:
    """Parancssori paraméterek feldolgozása."""

    parser = argparse.ArgumentParser(
        description="Dolomites Weather napi Cloud Job"
    )

    parser.add_argument(
        "--date",
        default=None,
        help=(
            "Adott UTC-nap kézi feldolgozása. "
            "Ha hiányzik, a BigQuery alapján "
            "a következő napot választjuk."
        ),
    )

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Engedélyezi a GCS- és BigQuery-műveleteket.",
    )

    return parser.parse_args()


def get_next_date(client: bigquery.Client) -> date:
    """
    Lekéri az utolsó feldolgozott napot.

    A következő dátumot szigorúan sorban dolgozzuk fel,
    így nem ugrunk át egy még hiányzó napot.
    """

    try:
        dataset = client.get_dataset(DATASET_ID)

        query = (
            f"SELECT MAX(date) AS last_date "
            f"FROM `{TABLE_ID}`"
        )

        result = client.query(
            query,
            location=dataset.location,
        ).result()

        last_date = next(iter(result)).last_date

    except NotFound:
        # Új telepítésnél még hiányozhat a céltábla.
        return FIRST_INCREMENTAL_DATE

    if last_date is None:
        return FIRST_INCREMENTAL_DATE

    return max(
        last_date + timedelta(days=1),
        FIRST_INCREMENTAL_DATE,
    )


def run_script(script_name: str, args: list[str]) -> None:
    """Meglévő Python-script futtatása ugyanabban a konténerben."""

    command = [
        sys.executable,
        "-u",
        str(PROJECT_ROOT / "scripts" / script_name),
        *args,
    ]

    print(
        f"\nScript indítása: {script_name}",
        flush=True,
    )

    subprocess.run(
        command,
        cwd=PROJECT_ROOT,
        check=True,
    )


def main() -> None:
    args = parse_arguments()

    print("=" * 65)
    print("DOLOMITES WEATHER – AUTOMATIKUS NAPI CLOUD JOB")
    print("=" * 65)

    # --------------------------------------------------------
    # 1. A FELDOLGOZANDÓ NAP KIVÁLASZTÁSA
    # --------------------------------------------------------

    if args.date:
        target_day = date.fromisoformat(args.date)
        print("Kézzel megadott dátum.")

    else:
        client = bigquery.Client(project=GCP_PROJECT)
        target_day = get_next_date(client)

        print("Automatikus dátumválasztás a BigQuery alapján.")

    print(f"Feldolgozandó nap: {target_day}")

    if target_day < FIRST_INCREMENTAL_DATE:
        raise ValueError(
            "A historikus időszak nem dolgozható fel "
            "ezzel a pipeline-nal."
        )

    today_utc = datetime.now(timezone.utc).date()

    if target_day >= today_utc:
        print(
            "Nincs feldolgozható múltbeli nap. "
            "A job változtatás nélkül befejeződik."
        )
        return

    # --------------------------------------------------------
    # 2. EARTH ENGINE-ADATOK ELÉRHETŐSÉGE
    # --------------------------------------------------------

    initialize_earth_engine()

    next_day = target_day + timedelta(days=1)

    collection = (
        ee.ImageCollection(GEE_DATASET)
        .filterDate(
            str(target_day),
            str(next_day),
        )
    )

    hour_count = int(collection.size().getInfo())

    print(f"ERA5 órás képek: {hour_count}/24")

    if hour_count < 24:
        print(
            "A nap még nem teljes az Earth Engine-ben. "
            "Nem indítunk adatbetöltést."
        )
        return

    if hour_count != 24:
        raise ValueError(
            "Váratlan ERA5 órás rekordszám."
        )

    # --------------------------------------------------------
    # 3. RÁCSPONTOK ELLENŐRZÉSE
    # --------------------------------------------------------

    grid_points = create_grid_points()

    daily_features = create_daily_features(
        ee.Date(str(target_day)),
        grid_points,
    )

    grid_count = int(
        daily_features.size().getInfo()
    )

    print(f"Mintavételezett rácspontok: {grid_count}/50")

    if grid_count != 50:
        raise ValueError(
            "Nem sikerült mind az 50 rácspontot előállítani."
        )

    # --------------------------------------------------------
    # 4. ELLENŐRZÉSI MÓD
    # --------------------------------------------------------

    if not args.apply:
        print("-" * 65)
        print("CLOUD JOB DRY RUN RENDBEN")
        print("Nem történt GCS-export vagy BigQuery-betöltés.")
        return

    # --------------------------------------------------------
    # 5. GEE -> GCS -> SILVER
    # --------------------------------------------------------

    run_script(
        "run_incremental_gee_pipeline.py",
        [
            "--date",
            str(target_day),
        ],
    )

    # --------------------------------------------------------
    # 6. SILVER -> BIGQUERY
    # --------------------------------------------------------

    run_script(
        "load_incremental_daily_to_bigquery.py",
        [
            "--date",
            str(target_day),
            "--apply",
        ],
    )

    print("=" * 65)
    print("CLOUD DAILY JOB SIKERES")
    print(f"Feldolgozott nap: {target_day}")
    print("ERA5 -> GCS -> Silver -> BigQuery: RENDBEN")
    print("=" * 65)


if __name__ == "__main__":
    main()
