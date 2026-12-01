
# ============================================================
# DOLOMITES WEATHER
# Vertex AI Custom Evaluation - T+3
#
# Feladat:
# A korábban betanított T+3 modell
# független kiértékelése.
#
# Tesztidőszak: 2021-2025
# Python: 3.12
#
# FONTOS: Nem történik új modelltanítás.
# ============================================================

# Python-alapkörnyezet
FROM python:3.12-slim

# Python futtatási beállítások
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1

# Munkakönyvtár
WORKDIR /app

# Függőségek bemásolása
COPY requirements.txt /app/requirements.txt

# Python-könyvtárak telepítése
RUN python -m pip install --no-cache-dir \
    -r /app/requirements.txt

# T+3 kiértékelőprogram
COPY evaluate_t3.py /app/evaluate_t3.py

# Nem root felhasználó létrehozása
RUN useradd --create-home --uid 10001 evaluator \
    && chown -R evaluator:evaluator /app

USER evaluator

# A Vertex AI indulásakor ezt futtatjuk
CMD ["python", "-u", "/app/evaluate_t3.py"]
