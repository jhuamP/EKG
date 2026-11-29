FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY ecg/ ./ecg/
COPY web/ ./web/
COPY server.py .
RUN useradd --system --create-home ecg && mkdir -p /data/demo && chown ecg /data/demo
USER ecg
ENV ECG_HOSTED_DEMO=1 ECG_DEMO_DATA=/data/demo
CMD ["python","server.py","--no-browser"]
