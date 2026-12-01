FROM python:3.12-slim

# Python környezet
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Python-függőségek
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Streamlit főalkalmazás
COPY app.py .

# Streamlit aloldalak
COPY pages/ ./pages/

# Meteorológiai állomások adatai
COPY reports/ ./reports/

# Nem root felhasználó
RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app

USER appuser

# Cloud Run port
EXPOSE 8080

# Streamlit indítása
CMD ["sh", "-c", "exec streamlit run app.py --server.address=0.0.0.0 --server.port=${PORT:-8080} --server.headless=true --server.fileWatcherType=none"]
