
# Dolomites Weather – Cloud Run napi pipeline
FROM python:3.12-slim

# Python naplózás és átmeneti fájlok kezelése.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Csak a napi pipeline függőségeit telepítjük.
COPY requirements.txt /app/requirements.txt

RUN python -m pip install \
    --no-cache-dir \
    -r /app/requirements.txt

# Csak az öt szükséges Python-script kerül a képfájlba.
COPY scripts/ /app/scripts/

# A helyi, átmeneti Silver- és Bronze-fájlok mappái.
# Ezek futtatásonként ideiglenesek.
RUN python -m compileall -q /app/scripts \
    && mkdir -p \
       /app/data/processed/daily \
       /app/data/processed/daily_bronze \
    && useradd --create-home --uid 10001 pipeline \
    && chown -R pipeline:pipeline /app/data

# Nem root felhasználóként fut a feldolgozás.
USER pipeline

# A vezérlőprogram alapértelmezésben dry run módban indul.
# Az éles futtatásnál külön adjuk meg a --apply kapcsolót.
ENTRYPOINT ["python", "-u", "/app/scripts/run_cloud_daily_job.py"]

