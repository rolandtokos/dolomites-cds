# ============================================================
# DOLOMITES WEATHER
# Vertex AI - Annual Temperature Forecast
# Python 3.12
# ============================================================

FROM python:3.12-slim

# Python naplozas es fajlkezeles
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Munkakonyvtar
WORKDIR /app

# Python fuggosegek telepitese
COPY requirements.txt .

RUN python -m pip install \
    --no-cache-dir \
    -r requirements.txt

# Eves elorejelzo program
COPY train_annual_forecast.py .

# Vertex AI Custom Training belepesi pont
CMD ["python", "/app/train_annual_forecast.py"]