FROM python:3.12-slim

# Python davranışını container içinde daha temiz hale getirir
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_SERVER_PORT=8501

WORKDIR /app

# Önce requirements kopyalanır; böylece Docker layer cache daha verimli çalışır
COPY requirements.txt /app/requirements.txt

RUN pip install --upgrade pip && \
    pip install -r /app/requirements.txt

# Sonra proje dosyaları kopyalanır
COPY . /app

EXPOSE 8501

# Önce arama modeli ve indeks hazırlanır, sonra arayüz açılır
CMD ["sh", "-c", "python -m src.hazirla && exec streamlit run app.py"]
