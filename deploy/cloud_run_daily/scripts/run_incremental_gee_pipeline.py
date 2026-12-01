
"""
Dolomites Weather – inkrementális ERA5 pipeline.

Felhasznált modulok:
- export_gee_era5_daily_period.py
- run_incremental_daily_silver.py

Adatfolyam:
ERA5 HOURLY
    -> Google Earth Engine
    -> Google Cloud Storage Bronze CSV
    -> Silver Parquet előállítása
    -> Silver Parquet tartós mentése GCS-be

A historikus adattáblákat nem módosítja.

A BigQuery Gold-betöltést a run_cloud_daily_job.py
külön lépésben, a Silver-feldolgozás után indítja.
"""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
import time

from datetime import date, timedelta
from pathlib import Path

import ee
from google.cloud import storage

from export_gee_era5_daily_period import (
    GCP_PROJECT,
    GCS_BUCKET,
    GEE_DATASET,
    create_daily_features,
    create_grid_points,
    initialize_earth_engine,
)

from run_incremental_daily_silver import BRONZE_COLUMNS


PROJECT_ROOT = Path(__file__).resolve().parents[1]

GRID_COUNT = 50
HOURS_PER_DAY = 24


def parse_arguments() -> argparse.Namespace:
    """Parancssori paraméterek feldolgozása."""

    parser = argparse.ArgumentParser(
        description=(
            "Napi ERA5 adatkinyerés és Silver-feldolgozás "
            "tartós GCS-mentéssel."
        )
    )

    parser.add_argument(
        "--date",
        required=True,
        help="Feldolgozandó UTC-nap: YYYY-MM-DD",
    )

    parser.add_argument(
        "--check-only",
        action="store_true",
        help=(
            "Csak az adatok elérhetőségét ellenőrzi. "
            "Nem indít exportot vagy fájlmentést."
        ),
    )

    return parser.parse_args()


def list_csv_blobs(
    client: storage.Client,
    prefix: str,
) -> list[storage.Blob]:
    """A megadott GCS-előtaghoz tartozó CSV-fájlok keresése."""

    return sorted(
        [
            blob
            for blob in client.list_blobs(
                GCS_BUCKET,
                prefix=prefix,
            )
            if blob.name.endswith(".csv")
        ],
        key=lambda blob: blob.name,
    )


def calculate_sha256(file_path: Path) -> str:
    """
    Helyi fájl SHA-256 ellenőrzőösszegének kiszámítása.

    A fájlt darabokban olvassuk, így nagyobb állományok
    esetén sem szükséges a teljes tartalmat memóriába tölteni.
    """

    digest = hashlib.sha256()

    with file_path.open("rb") as file:
        while True:
            chunk = file.read(1024 * 1024)

            if not chunk:
                break

            digest.update(chunk)

    return digest.hexdigest()


def upload_silver_to_gcs(
    client: storage.Client,
    target_day: date,
    local_silver_file: Path,
) -> None:
    """
    A validált napi Silver Parquet tartós GCS-mentése.

    Idempotens működés:
    - Új fájl esetén feltöltés.
    - Azonos meglévő fájl esetén feltöltés kihagyása.
    - Eltérő meglévő fájl esetén hiba.

    A meglévő adatokat nem írjuk felül automatikusan.
    """

    # --------------------------------------------------------
    # 1. A HELYI SILVER-FÁJL ELLENŐRZÉSE
    # --------------------------------------------------------

    if not local_silver_file.is_file():
        raise FileNotFoundError(
            "A Silver-feldolgozás után nem található "
            f"a Parquet-fájl: {local_silver_file}"
        )

    file_size = local_silver_file.stat().st_size

    if file_size == 0:
        raise RuntimeError(
            "A létrehozott Silver Parquet-fájl üres."
        )

    local_sha256 = calculate_sha256(local_silver_file)

    # --------------------------------------------------------
    # 2. TARTÓS GCS-ÚTVONAL ÖSSZEÁLLÍTÁSA
    # --------------------------------------------------------

    silver_blob_name = (
        "daily_incremental/silver/"
        f"{target_day:%Y/%m/%d}/"
        f"silver_era5_dolomites_daily_"
        f"{target_day:%Y_%m_%d}.parquet"
    )

    silver_gcs_uri = (
        f"gs://{GCS_BUCKET}/{silver_blob_name}"
    )

    bucket = client.bucket(GCS_BUCKET)

    blob = bucket.blob(silver_blob_name)

    print("-" * 65)
    print("SILVER PARQUET – TARTÓS GCS-MENTÉS")
    print(f"Helyi fájl: {local_silver_file}")
    print(f"Fájlméret: {file_size} bájt")
    print(f"GCS cél: {silver_gcs_uri}")

    # --------------------------------------------------------
    # 3. MEGLÉVŐ SILVER-FÁJL ELLENŐRZÉSE
    # --------------------------------------------------------

    if blob.exists(client=client):
        print(
            "Silver Parquet már létezik a GCS-ben. "
            "Egyezőség ellenőrzése..."
        )

        blob.reload(client=client)

        metadata = blob.metadata or {}

        existing_sha256 = metadata.get("sha256")

        # Régebbi, SHA-256 metaadat nélküli fájl esetén
        # közvetlenül ellenőrizzük a távoli tartalmat.
        if not existing_sha256:
            print(
                "Nincs SHA-256 metaadat. "
                "Távoli fájl ellenőrzése..."
            )

            remote_content = blob.download_as_bytes(
                client=client
            )

            existing_sha256 = hashlib.sha256(
                remote_content
            ).hexdigest()

        if existing_sha256 != local_sha256:
            raise RuntimeError(
                "A GCS-ben már létezik Silver Parquet "
                "erre a napra, de eltér a helyi fájltól. "
                "Automatikus felülírás nem történt. "
                f"GCS objektum: {silver_gcs_uri}"
            )

        print(
            "A GCS Silver Parquet és a helyi fájl azonos."
        )

        print(
            "Silver-feltöltés kihagyva: "
            "idempotens újrafuttatás."
        )

        return

    # --------------------------------------------------------
    # 4. ÚJ SILVER PARQUET FELTÖLTÉSE
    # --------------------------------------------------------

    # Az ellenőrzőösszeget GCS-objektum-metaadatként
    # is eltároljuk a későbbi összehasonlításokhoz.

    blob.metadata = {
        "sha256": local_sha256,
        "data_layer": "silver",
        "pipeline": "dolomites-daily-era5",
        "date": target_day.isoformat(),
    }

    print("Új Silver Parquet feltöltése a GCS-be...")

    # A 0 generációs előfeltétel garantálja, hogy
    # egy időközben létrejött objektumot sem írunk felül.

    blob.upload_from_filename(
        str(local_silver_file),
        content_type="application/octet-stream",
        if_generation_match=0,
    )

    # --------------------------------------------------------
    # 5. A FELTÖLTÉS ELLENŐRZÉSE
    # --------------------------------------------------------

    blob.reload(client=client)

    uploaded_metadata = blob.metadata or {}

    uploaded_sha256 = uploaded_metadata.get("sha256")

    if uploaded_sha256 != local_sha256:
        raise RuntimeError(
            "A Silver Parquet feltöltése után "
            "az SHA-256 metaadat nem egyezik."
        )

    if blob.size != file_size:
        raise RuntimeError(
            "A Silver Parquet GCS-fájlmérete eltér "
            "a helyi állomány méretétől."
        )

    print(f"Silver feltöltve: {silver_gcs_uri}")
    print("Silver GCS-ellenőrzés: RENDBEN")


def main() -> None:
    args = parse_arguments()

    target_day = date.fromisoformat(args.date)
    next_day = target_day + timedelta(days=1)

    print("=" * 65)
    print("DOLOMITES WEATHER – INKREMENTÁLIS GEE PIPELINE")
    print("=" * 65)
    print(f"Feldolgozandó UTC-nap: {target_day}")

    # --------------------------------------------------------
    # 1. EARTH ENGINE KAPCSOLAT
    # --------------------------------------------------------

    initialize_earth_engine()

    # --------------------------------------------------------
    # 2. ÓRÁS ADATOK TELJESSÉGÉNEK ELLENŐRZÉSE
    # --------------------------------------------------------

    hourly_images = (
        ee.ImageCollection(GEE_DATASET)
        .filterDate(
            str(target_day),
            str(next_day),
        )
    )

    hour_count = int(hourly_images.size().getInfo())

    print(
        f"Elérhető ERA5 órás képek: "
        f"{hour_count}/{HOURS_PER_DAY}"
    )

    if hour_count != HOURS_PER_DAY:
        raise RuntimeError(
            "Hiányos ERA5 nap. "
            "Nem indítunk exportot."
        )

    # --------------------------------------------------------
    # 3. AZ 50 RÁCSPONT ELŐÁLLÍTÁSA
    # --------------------------------------------------------

    grid_points = create_grid_points()

    daily_features = create_daily_features(
        ee.Date(str(target_day)),
        grid_points,
    )

    grid_count = int(daily_features.size().getInfo())

    print(
        f"Mintavételezett rácspontok: "
        f"{grid_count}/{GRID_COUNT}"
    )

    if grid_count != GRID_COUNT:
        raise RuntimeError(
            "Hibás rácspontszám. "
            "Az export nem indulhat el."
        )

    # --------------------------------------------------------
    # 4. ELLENŐRZÉSI MÓD
    # --------------------------------------------------------

    if args.check_only:
        print("-" * 65)
        print("ELLENŐRZÉS SIKERES")
        print("Nem indult export vagy adatbetöltés.")
        return

    # --------------------------------------------------------
    # 5. BRONZE GCS-ÚTVONAL
    # --------------------------------------------------------

    # Az inkrementális napi adatokat külön tároljuk.
    # A historikus állományok változatlanok maradnak.

    file_prefix = (
        "daily_incremental/era5/"
        f"{target_day:%Y/%m/%d}/"
        f"era5_dolomites_daily_{target_day:%Y_%m_%d}"
    )

    client = storage.Client(project=GCP_PROJECT)

    existing_blobs = list_csv_blobs(
        client,
        file_prefix,
    )

    # --------------------------------------------------------
    # 6. GEE EXPORT – CSAK HA MÉG NINCS BRONZE CSV
    # --------------------------------------------------------

    if existing_blobs:
        print(
            "Bronze CSV már létezik a GCS-ben. "
            "Az exportot kihagyjuk."
        )

    else:
        print("Új Earth Engine export indítása...")

        task = ee.batch.Export.table.toCloudStorage(
            collection=daily_features,
            description=(
                f"dolomites_daily_"
                f"{target_day:%Y_%m_%d}"
            ),
            bucket=GCS_BUCKET,
            fileNamePrefix=file_prefix,
            fileFormat="CSV",
            selectors=BRONZE_COLUMNS,
        )

        task.start()

        print(f"Earth Engine Task ID: {task.id}")

        previous_state = None

        while True:
            status = task.status()
            state = status.get("state", "UNKNOWN")

            if state != previous_state:
                print(
                    f"Earth Engine export: {state}",
                    flush=True,
                )

                previous_state = state

            if state == "COMPLETED":
                break

            if state in {"FAILED", "CANCELLED"}:
                raise RuntimeError(
                    "Earth Engine export sikertelen: "
                    f"{status.get('error_message', state)}"
                )

            time.sleep(10)

        print("Earth Engine export befejeződött.")

        existing_blobs = list_csv_blobs(
            client,
            file_prefix,
        )

        if not existing_blobs:
            raise RuntimeError(
                "Az export elkészült, de nem található "
                "CSV-fájl a Cloud Storage-ban."
            )

    # --------------------------------------------------------
    # 7. BRONZE CSV LETÖLTÉSE
    # --------------------------------------------------------

    local_bronze_dir = (
        PROJECT_ROOT
        / "data"
        / "processed"
        / "daily_bronze"
        / f"{target_day:%Y_%m_%d}"
    )

    local_bronze_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    for blob in existing_blobs:
        local_file = (
            local_bronze_dir
            / Path(blob.name).name
        )

        blob.download_to_filename(
            str(local_file)
        )

        print(f"Bronze letöltve: {local_file}")

    # --------------------------------------------------------
    # 8. NAPI SILVER-FELDOLGOZÁS
    # --------------------------------------------------------

    silver_script = (
        PROJECT_ROOT
        / "scripts"
        / "run_incremental_daily_silver.py"
    )

    input_pattern = str(
        local_bronze_dir
        / (
            f"era5_dolomites_daily_"
            f"{target_day:%Y_%m_%d}*.csv"
        )
    )

    print("Napi Silver-feldolgozás indítása...")

    subprocess.run(
        [
            sys.executable,
            str(silver_script),
            "--date",
            str(target_day),
            "--input-glob",
            input_pattern,
        ],
        cwd=str(PROJECT_ROOT),
        check=True,
    )

    # --------------------------------------------------------
    # 9. AZ ELŐÁLLÍTOTT SILVER PARQUET MEGKERESÉSE
    # --------------------------------------------------------

    local_silver_file = (
        PROJECT_ROOT
        / "data"
        / "processed"
        / "daily"
        / (
            f"silver_era5_dolomites_daily_"
            f"{target_day:%Y_%m_%d}.parquet"
        )
    )

    # --------------------------------------------------------
    # 10. SILVER PARQUET TARTÓS MENTÉSE A GCS-BE
    # --------------------------------------------------------

    upload_silver_to_gcs(
        client=client,
        target_day=target_day,
        local_silver_file=local_silver_file,
    )

    # --------------------------------------------------------
    # 11. ÖSSZEGZÉS
    # --------------------------------------------------------

    print("=" * 65)
    print("INKREMENTÁLIS NAPI FELDOLGOZÁS SIKERES")
    print(f"Feldolgozott nap: {target_day}")
    print("GCS Bronze: RENDBEN")
    print("Silver validáció: RENDBEN")
    print("GCS Silver Parquet: RENDBEN")
    print(
        "A BigQuery-betöltést a Cloud Job "
        "külön lépésben végzi."
    )
    print("=" * 65)


if __name__ == "__main__":
    main()
