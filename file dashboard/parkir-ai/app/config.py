from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("PARKIR_DATA", BASE_DIR / "data"))
WEIGHTS_DIR = Path(os.environ.get("PARKIR_WEIGHTS", BASE_DIR / "weights"))
STATIC_DIR = BASE_DIR / "static"

UPLOAD_DIR = DATA_DIR / "unggahan"
FRAME_DIR = DATA_DIR / "bingkai"
DB_PATH = DATA_DIR / "parkir.db"
SECRET_PATH = DATA_DIR / "rahasia.key"

HOST = os.environ.get("PARKIR_HOST", "127.0.0.1")
PORT = int(os.environ.get("PARKIR_PORT", "8000"))

BOBOT_SLOT = "slot.pt"
BOBOT_KENDARAAN = "vehicle.pt"
BOBOT_CADANGAN = None

EKSTENSI_FOTO = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
EKSTENSI_VIDEO = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v"}
BATAS_UNGGAH_BYTE = int(float(os.environ.get("PARKIR_BATAS_UNGGAH_GB", "4")) * 1024**3)

KELAS_KENDARAAN = {
    "car": "mobil",
    "van": "mobil",
    "motorcycle": "motor",
    "motor": "motor",
    "truck": "truk",
    "bus": "bis",
}

KATA_SLOT_KOSONG = ("empty", "free", "vacant", "kosong", "unoccup")
KATA_SLOT_TERISI = ("occup", "busy", "terisi")

IOU_NMS_SLOT = 0.45
SILANG_IOU = 0.45
SILANG_CONF = 0.50
KENDARAAN_IOU_MIN = 0.15

PARAM_BAWAAN = {
    "metode": "auto",
    "conf_slot": 0.25,
    "conf_kendaraan": 0.25,
    "imgsz": 640,
    "iou_cocok": 0.30,
    "jangkar_y": 0.50,
    "stabil": 3,
    "max_det": 1000,
}

SETELAN_BAWAAN = {
    "batas_skenario": {"sepi": 40, "sedang": 70, "padat": 95},
    "interval_simpan": 10,
}

LANGKAH_VIDEO_DETIK = 0.5
JEDA_LOG_DETIK = 10.0
