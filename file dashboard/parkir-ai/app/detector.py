from __future__ import annotations

import threading
import time
from pathlib import Path

from . import config

PETUNJUK = {
    "slot": "Letakkan hasil pelatihan notebook 01 sebagai weights/slot.pt.",
    "kendaraan": "Letakkan hasil pelatihan notebook 02 sebagai weights/vehicle.pt.",
}


class ModelTidakTersedia(RuntimeError):
    pass


def _perangkat():
    try:
        import torch

        return 0 if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


def peta_kelas_slot(names: dict) -> dict[int, str]:
    peta: dict[int, str] = {}
    for i, n in names.items():
        s = str(n).lower()
        if any(k in s for k in config.KATA_SLOT_KOSONG):
            peta[int(i)] = "kosong"
        elif any(k in s for k in config.KATA_SLOT_TERISI):
            peta[int(i)] = "terisi"
    return peta


def peta_kelas_kendaraan(names: dict) -> dict[int, str]:
    peta: dict[int, str] = {}
    for i, n in names.items():
        kategori = config.KELAS_KENDARAAN.get(str(n).lower())
        if kategori:
            peta[int(i)] = kategori
    return peta


class Detektor:
    def __init__(self, bobot_dir: Path | str | None = None):
        self.bobot_dir = Path(bobot_dir or config.WEIGHTS_DIR)
        self.perangkat = _perangkat()
        self._inferensi = threading.Lock()
        self._muat_kunci = threading.Lock()
        self._model: dict[str, dict] = {}
        self._galat: dict[str, str] = {}

    def _jalur(self, jenis: str) -> Path:
        return self.bobot_dir / (config.BOBOT_SLOT if jenis == "slot" else config.BOBOT_KENDARAAN)

    def info(self) -> dict:
        hasil = {"perangkat": "cuda" if self.perangkat != "cpu" else "cpu", "folder": str(self.bobot_dir)}
        for jenis in ("slot", "kendaraan"):
            p = self._jalur(jenis)
            hasil[jenis] = {
                "berkas": p.name,
                "ada": p.exists(),
                "dimuat": jenis in self._model,
                "galat": self._galat.get(jenis),
            }
        return hasil

    def _muat(self, jenis: str) -> dict:
        if jenis in self._model:
            return self._model[jenis]
        with self._muat_kunci:
            if jenis in self._model:
                return self._model[jenis]
            p = self._jalur(jenis)
            if not p.exists():
                raise FileNotFoundError(f"Berkas {p.name} belum ada di folder {self.bobot_dir}. {PETUNJUK[jenis]}")
            from ultralytics import YOLO

            model = YOLO(str(p))
            peta = peta_kelas_slot(model.names) if jenis == "slot" else peta_kelas_kendaraan(model.names)
            if not peta:
                raise ValueError(f"Nama kelas di {p.name} tidak dikenali: {dict(model.names)}")
            self._model[jenis] = {"model": model, "peta": peta, "berkas": p.name}
            self._galat.pop(jenis, None)
            return self._model[jenis]

    def deteksi(self, frame, param: dict, metode: str) -> dict:
        perlu = {
            "auto": ("slot", "kendaraan"),
            "langsung": ("slot", "kendaraan"),
            "slot": ("slot",),
            "kendaraan": ("kendaraan",),
        }[metode]
        hasil: dict = {"slot": [], "kendaraan": [], "pakai": {"slot": False, "kendaraan": False}, "pesan": [], "ms": 0.0}
        t0 = time.perf_counter()
        for jenis in perlu:
            try:
                info = self._muat(jenis)
            except Exception as e:
                self._galat[jenis] = str(e)
                hasil["pesan"].append(f"Model {jenis} tidak dapat dipakai: {e}")
                continue
            conf = param["conf_slot"] if jenis == "slot" else param["conf_kendaraan"]
            argumen = {
                "imgsz": int(param["imgsz"]),
                "conf": float(conf),
                "device": self.perangkat,
                "verbose": False,
                "max_det": int(param["max_det"]),
                "classes": list(info["peta"].keys()),
            }
            if jenis == "slot":
                argumen["agnostic_nms"] = True
                argumen["iou"] = config.IOU_NMS_SLOT
            with self._inferensi:
                r = info["model"].predict(frame, **argumen)[0]
            b = r.boxes
            if b is not None and len(b):
                xyxy = b.xyxy.cpu().numpy()
                cf = b.conf.cpu().numpy()
                cl = b.cls.cpu().numpy().astype(int)
                for k in range(len(cf)):
                    kelas = info["peta"].get(int(cl[k]))
                    if kelas:
                        hasil[jenis].append(
                            {"kotak": [float(v) for v in xyxy[k]], "kelas": kelas, "conf": float(cf[k])})
            hasil["pakai"][jenis] = True
        hasil["ms"] = (time.perf_counter() - t0) * 1000.0
        if metode == "langsung" and not hasil["pakai"]["slot"]:
            raise ModelTidakTersedia(" ".join(hasil["pesan"]) or "Model slot tidak tersedia.")
        if not any(hasil["pakai"].values()):
            raise ModelTidakTersedia(" ".join(hasil["pesan"]) or "Tidak ada model yang tersedia.")
        return hasil
