# ============================================================
# DOLOMITES WEATHER
# Vertex AI Custom Evaluation - T+7
#
# Független teszt: 2021-2025
# Modell: HistGradientBoostingRegressor
# Elorejelzesi horizont: 7 nap
# Python: 3.12
# ============================================================

FROM python:3.12-slim

# Python futtatasi beallitasok
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1

WORKDIR /app

# Python-fuggosegek telepitese
COPY requirements.txt /app/requirements.txt

RUN python -m pip install --no-cache-dir \
    -r /app/requirements.txt

# T+7 fuggetlen kiertekeloprogram
COPY evaluate_t7.py /app/evaluate_t7.py

# Nem root felhasznalo
RUN useradd --create-home --uid 10001 evaluator \
    && chown -R evaluator:evaluator /app

USER evaluator

# Kiértékelés indítása
CMD ["python", "-u", "/app/evaluate_t7.py"]
