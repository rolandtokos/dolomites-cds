# ------------------------------------------------------------
# GCP FELTÖLTŐ PIPELINE LÉPÉS
# ------------------------------------------------------------
# Ez a script a lokális pipeline által előállított Silver és Gold
# CSV fájlokat feltölti Google Cloud Storage-ba, majd betölti őket
# BigQuery táblákba.
#
# Bemenetek:
#   - data/processed/silver_era5_hourly_grid.csv
#   - data/processed/gold_era5_daily_weather.csv
#
# Kimenetek:
#   - Cloud Storage objektumok
#   - BigQuery silver és gold táblák
# ------------------------------------------------------------

from pathlib import Path
from datetime import datetime
import json

from google.cloud import storage
from google.cloud import bigquery


# ------------------------------------------------------------
# Projekt útvonalak
# ------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parents[1]
CONFIG_PATH = BASE_DIR / "config" / "pipeline_config.json"


# ------------------------------------------------------------
# Logoló segédfüggvény
# ------------------------------------------------------------

def log(message: str) -> None:
    now = datetime.now().strftime("%H:%M:%S")
    print(f"[{now}] {message}", flush=True)


# ------------------------------------------------------------
# Config beolvasása
# ------------------------------------------------------------

def load_config() -> dict:
    """
    Beolvassa a pipeline_config.json fájlt.

    Ebben vannak:
      - GCP project ID
      - bucket név
      - BigQuery dataset és tábla nevek
      - lokális CSV útvonalak
      - GCS objektum útvonalak
    """

    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"Hiányzó config fájl: {CONFIG_PATH}")

    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


# ------------------------------------------------------------
# Lokális fájlok ellenőrzése
# ------------------------------------------------------------

def validate_local_file(file_path: Path) -> None:
    """
    Ellenőrzi, hogy a lokális CSV fájl létezik-e.
    Ha nem, akkor a pipeline itt megáll.
    """

    if not file_path.exists():
        raise FileNotFoundError(
            f"Hiányzó lokális fájl: {file_path}\n"
            f"Először futtasd: python scripts/run_daily_pipeline.py"
        )

    log(f"Lokális fájl megvan: {file_path}")


# ------------------------------------------------------------
# Feltöltés Cloud Storage-ba
# ------------------------------------------------------------

def upload_file_to_gcs(
    bucket_name: str,
    local_file: Path,
    gcs_object_name: str,
) -> str:
    """
    Feltölt egy lokális fájlt a megadott Cloud Storage bucketbe.

    Visszatérési érték:
      gs://bucket-name/path/to/file.csv
    """

    log(f"Cloud Storage feltöltés indul: {local_file}")

    storage_client = storage.Client()
    bucket = storage_client.bucket(bucket_name)

    blob = bucket.blob(gcs_object_name)
    blob.upload_from_filename(local_file)

    gcs_uri = f"gs://{bucket_name}/{gcs_object_name}"

    log(f"Feltöltve ide: {gcs_uri}")

    return gcs_uri


# ------------------------------------------------------------
# CSV betöltése BigQuery táblába
# ------------------------------------------------------------

def load_csv_to_bigquery(
    project_id: str,
    dataset_id: str,
    table_id: str,
    gcs_uri: str,
) -> None:
    """
    Betölt egy Cloud Storage-ban lévő CSV fájlt BigQuery táblába.

    WRITE_TRUNCATE:
      minden futásnál újraírja a táblát.
      Ez demo / prototípus esetén jó, mert tiszta eredményt kapunk.

    Később napi pipeline esetén ezt módosíthatjuk:
      - WRITE_APPEND
      - partícionált táblák
      - deduplikáció
    """

    table_ref = f"{project_id}.{dataset_id}.{table_id}"

    log(f"BigQuery load indul: {gcs_uri} -> {table_ref}")

    bq_client = bigquery.Client(project=project_id)

    job_config = bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.CSV,
        skip_leading_rows=1,
        autodetect=True,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
    )

    load_job = bq_client.load_table_from_uri(
        gcs_uri,
        table_ref,
        job_config=job_config,
    )

    load_job.result()

    table = bq_client.get_table(table_ref)

    log(f"BigQuery tábla betöltve: {table_ref}")
    log(f"Sorok száma a táblában: {table.num_rows}")


# ------------------------------------------------------------
# Main
# ------------------------------------------------------------

def main() -> None:
    log("GCP feltöltő pipeline lépés indítása...")

    config = load_config()

    project_id = config["gcp"]["project_id"]
    bucket_name = config["gcp"]["bucket_name"]
    dataset_id = config["gcp"]["dataset_id"]

    silver_table = config["gcp"]["silver_table"]
    gold_table = config["gcp"]["gold_table"]

    silver_local = BASE_DIR / config["local_outputs"]["silver_csv"]
    gold_local = BASE_DIR / config["local_outputs"]["gold_csv"]

    silver_gcs_object = config["gcs_paths"]["silver_object"]
    gold_gcs_object = config["gcs_paths"]["gold_object"]

    # 1. Lokális fájlok ellenőrzése
    validate_local_file(silver_local)
    validate_local_file(gold_local)

    # 2. Silver CSV feltöltése Cloud Storage-ba
    silver_gcs_uri = upload_file_to_gcs(
        bucket_name=bucket_name,
        local_file=silver_local,
        gcs_object_name=silver_gcs_object,
    )

    # 3. Gold CSV feltöltése Cloud Storage-ba
    gold_gcs_uri = upload_file_to_gcs(
        bucket_name=bucket_name,
        local_file=gold_local,
        gcs_object_name=gold_gcs_object,
    )

    # 4. Silver CSV betöltése BigQuery-be
    load_csv_to_bigquery(
        project_id=project_id,
        dataset_id=dataset_id,
        table_id=silver_table,
        gcs_uri=silver_gcs_uri,
    )

    # 5. Gold CSV betöltése BigQuery-be
    load_csv_to_bigquery(
        project_id=project_id,
        dataset_id=dataset_id,
        table_id=gold_table,
        gcs_uri=gold_gcs_uri,
    )

    log("GCP feltöltő pipeline lépés sikeresen lefutott.")


if __name__ == "__main__":
    main()