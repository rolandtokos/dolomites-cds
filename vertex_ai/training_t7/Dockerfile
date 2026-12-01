
# ============================================================
# DOLOMITES WEATHER
# Vertex AI Custom Training - T+7
#
# Modell: HistGradientBoostingRegressor
# Elorejelzesi horizont: 7 nap
# Python: 3.12
#
# A tanitas a Google Cloud Vertex AI-ban fut.
# ============================================================

# Python-alapkornyezet
FROM python:3.12-slim

# Python futtatasi beallitasok
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1

# Munkakonyvtar
WORKDIR /app

# Fuggosegek telepitese
COPY requirements.txt /app/requirements.txt

RUN python -m pip install --no-cache-dir \
    -r /app/requirements.txt

# T+7 tanitoprogram
COPY train_t7.py /app/train_t7.py

# Nem root felhasznalo
RUN useradd --create-home --uid 10001 trainer \
    && chown -R trainer:trainer /app

USER trainer

# Vertex AI inditasi parancs
CMD ["python", "-u", "/app/train_t7.py"]
