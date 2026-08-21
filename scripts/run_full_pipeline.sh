#!/usr/bin/env bash

# ------------------------------------------------------------
# TELJES ERA5 PIPELINE FUTTATÁSA
# ------------------------------------------------------------
# Ez a script egymás után futtatja:
#   1. Lokális ERA5 feldolgozó pipeline
#   2. GCP feltöltő pipeline lépés
#
# Eredmény:
#   - friss Silver CSV
#   - friss Gold CSV
#   - friss grafikonok
#   - friss GCS objektumok
#   - friss BigQuery táblák
# ------------------------------------------------------------

set -e

echo "============================================"
echo "ERA5 teljes pipeline indítása"
echo "============================================"

echo ""
echo "1/2 Lokális ERA5 pipeline futtatása..."
python scripts/run_daily_pipeline.py

echo ""
echo "2/2 GCP feltöltő pipeline futtatása..."
python scripts/upload_outputs_to_gcp.py

echo ""
echo "============================================"
echo "ERA5 teljes pipeline sikeresen lefutott"
echo "============================================"