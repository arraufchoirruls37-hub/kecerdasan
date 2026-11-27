#!/usr/bin/env bash
# Dijalankan berkala oleh cron di VM Oracle supaya instance tidak dianggap idle
# (Oracle bisa menarik instance Always Free yang menganggur total).
# Pakai: bash deploy/jaga-awake.sh   (dari folder parkir-ai)
set -euo pipefail

docker compose exec -T parkir python - <<'PY'
import time

import numpy as np
from ultralytics import YOLO

img = np.random.randint(0, 255, (720, 1280, 3), dtype=np.uint8)
mulai = time.time()
for bobot in ("/app/weights/slot.pt", "/app/weights/vehicle.pt"):
    m = YOLO(bobot)
    for _ in range(5):
        m.predict(img, imgsz=640, conf=0.25, verbose=False)
print(f"keep-awake selesai dalam {time.time() - mulai:.1f} detik")
PY
