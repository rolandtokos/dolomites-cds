
# ============================================================
# DOLOMITES WEATHER
# Vertex AI Custom Training - T+1
#
# Python: 3.12
# Modell: HistGradientBoostingRegressor
#
# A konténer a Google Cloudban fog futni.
# ============================================================

# 1. Python-alapkörnyezet.
FROM python:3.12-slim

# 2. Python futtatási beállítások.
#
# PYTHONDONTWRITEBYTECODE:
# Nem hoz létre .pyc fájlokat.
#
# PYTHONUNBUFFERED:
# A naplóüzenetek azonnal megjelennek
# a Vertex AI / Cloud Logging rendszerben.

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1

# 3. Munkakönyvtár a konténeren belül.
WORKDIR /app

# 4. Függőségek bemásolása.
COPY requirements.txt /app/requirements.txt

# 5. Python-könyvtárak telepítése.
RUN python -m pip install --no-cache-dir \
    -r /app/requirements.txt

# 6. ML-tanítóprogram bemásolása.
COPY train_t1.py /app/train_t1.py

# 7. Nem root felhasználó létrehozása.
RUN useradd --create-home --uid 10001 trainer \
    && chown -R trainer:trainer /app

USER trainer

# 8. A Vertex AI Custom Job indulásakor
# automatikusan ez a program fut le.
CMD ["python", "-u", "/app/train_t1.py"]
