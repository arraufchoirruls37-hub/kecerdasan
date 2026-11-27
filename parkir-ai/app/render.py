from __future__ import annotations

import cv2
import numpy as np

from . import geometry as geo
from .occupancy import kode_slot

WARNA = {
    "kosong": (99, 157, 31),
    "terisi": (43, 65, 217),
    "tidak_diketahui": (160, 160, 160),
    "tutup": (110, 110, 110),
}


def _teks(img, teks, xy, skala, tebal, warna):
    x, y = int(xy[0]), int(xy[1])
    cv2.putText(img, teks, (x, y), cv2.FONT_HERSHEY_SIMPLEX, skala, (0, 0, 0), tebal + 2, cv2.LINE_AA)
    cv2.putText(img, teks, (x, y), cv2.FONT_HERSHEY_SIMPLEX, skala, warna, tebal, cv2.LINE_AA)


def garis_arsir(pts) -> list[tuple[tuple[int, int], tuple[int, int]]]:
    n = len(pts)
    if n == 3:
        garis = []
        for i in range(3):
            t = geo.titik_tengah_sisi(pts[(i + 1) % 3], pts[(i + 2) % 3])
            garis.append(((int(pts[i][0]), int(pts[i][1])), (int(round(t[0])), int(round(t[1])))))
        return garis
    j = n // 2
    return [
        ((int(pts[0][0]), int(pts[0][1])), (int(pts[j][0]), int(pts[j][1]))),
        ((int(pts[1][0]), int(pts[1][1])), (int(pts[(1 + j) % n][0]), int(pts[(1 + j) % n][1]))),
    ]


def gambar(frame, slot_px: list[dict], final: dict[int, dict], kendaraan: list[dict],
           lebar_maks: int = 1280, mutu: int = 82) -> bytes:
    h, w = frame.shape[:2]
    skala = min(1.0, lebar_maks / float(w))
    out = cv2.resize(frame, (int(w * skala), int(h * skala)), interpolation=cv2.INTER_AREA) if skala < 1 else frame.copy()
    W = out.shape[1]
    tebal = max(1, W // 700)
    fs = max(0.38, W / 1800.0)

    lapis = out.copy()
    titik = []
    for s in slot_px:
        pts = (s["poli"] * skala).astype(np.int32)
        f = final.get(s["no"], {"status": "tidak_diketahui", "conf": None})
        warna = WARNA["tutup"] if s["tertutup"] else WARNA.get(f["status"], WARNA["tidak_diketahui"])
        cv2.fillPoly(lapis, [pts], warna)
        titik.append((s, pts, warna, f))
    out = cv2.addWeighted(lapis, 0.30, out, 0.70, 0)

    for s, pts, warna, f in titik:
        cv2.polylines(out, [pts], True, warna, tebal + 1, cv2.LINE_AA)
        if s["tertutup"]:
            for a, b in garis_arsir(pts):
                cv2.line(out, a, b, warna, tebal, cv2.LINE_AA)
        cx, cy = pts[:, 0].mean(), pts[:, 1].mean()
        label = kode_slot(s["no"])
        if f["conf"] is not None and not s["tertutup"]:
            label += f" {int(round(f['conf'] * 100))}%"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, fs, tebal)
        _teks(out, label, (cx - tw / 2, cy + th / 2), fs, tebal, (255, 255, 255))

    for v in kendaraan:
        x1, y1, x2, y2 = [int(c * skala) for c in v["kotak"]]
        cv2.rectangle(out, (x1, y1), (x2, y2), (255, 255, 255), max(1, tebal))
        _teks(out, f"{v['kelas']} {int(round(v['conf'] * 100))}%", (x1 + 2, max(10, y1 - 3)), fs * 0.8, max(1, tebal - 1),
              (255, 255, 255))

    ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, mutu])
    if not ok:
        raise RuntimeError("Gagal menyandikan JPEG.")
    return buf.tobytes()


def jpeg_polos(frame, lebar_maks: int = 1280, mutu: int = 85) -> bytes:
    h, w = frame.shape[:2]
    if w > lebar_maks:
        frame = cv2.resize(frame, (lebar_maks, int(h * lebar_maks / w)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, mutu])
    if not ok:
        raise RuntimeError("Gagal menyandikan JPEG.")
    return buf.tobytes()
