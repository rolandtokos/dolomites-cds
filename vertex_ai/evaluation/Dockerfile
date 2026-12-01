
# ============================================================
# DOLOMITES WEATHER
# Vertex AI Custom Evaluation - T+1
#
# Feladat:
# A korábban betanított T+1 modell független
# tesztelése a 2021-2025 közötti ERA5-adatokon.
#
# Python: 3.12
# ============================================================

# 1. Python-alapkörnyezet.
FROM python:3.12-slim

# 2. Python futtatási beállítások.
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1

# 3. Munkakönyvtár.
WORKDIR /app

# 4. Függőségek bemásolása.
COPY requirements.txt /app/requirements.txt

# 5. Python-könyvtárak telepítése.
RUN python -m pip install --no-cache-dir \
    -r /app/requirements.txt

# 6. Tesztelőprogram bemásolása.
COPY evaluate_t1.py /app/evaluate_t1.py

# 7. Nem root felhasználó létrehozása.
RUN useradd --create-home --uid 10001 evaluator \
    && chown -R evaluator:evaluator /app

USER evaluator

# 8. A Vertex AI Custom Job indulásakor
# a független tesztelőprogram fut le.
CMD ["python", "-u", "/app/evaluate_t1.py"]
