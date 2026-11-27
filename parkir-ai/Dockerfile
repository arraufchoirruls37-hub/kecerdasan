# Parkir AI — image untuk deploy ke server (Oracle Cloud / VPS mana pun)
FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PARKIR_HOST=0.0.0.0 \
    PARKIR_PORT=8000 \
    PARKIR_DATA=/app/data

# Lib yang dibutuhkan OpenCV (libGL/glib), OpenMP (torch), dan FFmpeg untuk video
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
        ffmpeg \
        libgl1 \
        libglib2.0-0 \
        libgomp1 \
        libsm6 \
        libxext6 \
        libxrender1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Torch versi CPU saja (jauh lebih kecil dari wheel CUDA bawaan ultralytics)
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch torchvision

# Dependensi lain; torch sudah terpasang sehingga tidak diunduh ulang
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Folder data dibuat dulu + di-ownership ke user non-root,
# supaya Docker volume yang dipasang di /app/data ikut punya izin tulis.
RUN mkdir -p /app/data/unggahan /app/data/bingkai \
    && useradd --create-home --uid 1000 parkir \
    && chown -R parkir:parkir /app/data \
    && rm -rf /app/app/__pycache__

USER parkir
EXPOSE 8000

# /api/sesi adalah endpoint publik, aman dipakai untuk healthcheck
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=5 \
    CMD curl -fsS http://127.0.0.1:8000/api/sesi || exit 1

# Satu proses saja: state deteksi (Mesin/Detektor) hidup di memori proses itu
CMD ["python", "run.py"]
