from __future__ import annotations

import math

import cv2
import numpy as np

TITIK_MIN = 3
TITIK_MAKS = 8
LUAS_MIN = 1e-5
TOLERANSI_BELOK = 1e-3


def ke_array(poly) -> np.ndarray:
    return np.asarray(poly, dtype=np.float32).reshape(-1, 2)


def luas(poly) -> float:
    p = ke_array(poly)
    x, y = p[:, 0], p[:, 1]
    return float(abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2.0)


def cembung(poly) -> bool:
    p = ke_array(poly)
    n = len(p)
    if n < 3:
        return False
    tanda = 0
    for i in range(n):
        a, b, c = p[i], p[(i + 1) % n], p[(i + 2) % n]
        z = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
        if abs(z) < 1e-12:
            continue
        s = 1 if z > 0 else -1
        if tanda == 0:
            tanda = s
        elif s != tanda:
            return False
    return tanda != 0


def total_belok(poly) -> float:
    p = np.asarray(poly, dtype=np.float64).reshape(-1, 2)
    n = len(p)
    total = 0.0
    for i in range(n):
        v1 = p[(i + 1) % n] - p[i]
        v2 = p[(i + 2) % n] - p[(i + 1) % n]
        total += math.atan2(v1[0] * v2[1] - v1[1] * v2[0], v1[0] * v2[0] + v1[1] * v2[1])
    return total


def putaran_penuh(poly) -> bool:
    return abs(abs(total_belok(poly)) - 2.0 * math.pi) < TOLERANSI_BELOK


def galat_poligon(poli) -> str | None:
    if not isinstance(poli, (list, tuple)) or not TITIK_MIN <= len(poli) <= TITIK_MAKS:
        return f"Slot harus memiliki {TITIK_MIN} sampai {TITIK_MAKS} titik."
    for p in poli:
        if not isinstance(p, (list, tuple)) or len(p) != 2:
            return "Format titik slot tidak valid."
        for c in p:
            if isinstance(c, bool) or not isinstance(c, (int, float)) or not math.isfinite(c) or c < 0.0 or c > 1.0:
                return "Titik slot harus berada di dalam gambar (nilai 0 sampai 1)."
    if luas(poli) < LUAS_MIN:
        return "Slot terlalu kecil."
    if not cembung(poli):
        return "Bentuk slot harus cembung (sisi tidak boleh bersilangan)."
    if not putaran_penuh(poli):
        return "Sisi slot tidak boleh berpotongan sendiri."
    return None


def _ccw(p: np.ndarray) -> np.ndarray:
    x, y = p[:, 0], p[:, 1]
    bertanda = np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))
    return p if bertanda >= 0 else p[::-1].copy()


def titik_dalam(poly, x: float, y: float) -> bool:
    return cv2.pointPolygonTest(ke_array(poly).reshape(-1, 1, 2), (float(x), float(y)), False) >= 0


def kotak_ke_poligon(kotak) -> np.ndarray:
    x1, y1, x2, y2 = kotak
    return np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], dtype=np.float32)


def luas_irisan(a, b) -> float:
    pa, pb = _ccw(ke_array(a)), _ccw(ke_array(b))
    try:
        luas_i, _ = cv2.intersectConvexConvex(pa, pb)
    except cv2.error:
        return 0.0
    return float(max(luas_i, 0.0))


def iou_poligon_kotak(poly, kotak) -> float:
    pb = kotak_ke_poligon(kotak)
    irisan = luas_irisan(poly, pb)
    gabungan = luas(poly) + luas(pb) - irisan
    return irisan / gabungan if gabungan > 0 else 0.0


def rasio_irisan_terkecil(poly, kotak) -> float:
    pb = kotak_ke_poligon(kotak)
    terkecil = min(luas(poly), luas(pb))
    return luas_irisan(poly, pb) / terkecil if terkecil > 0 else 0.0


def kecocokan(poly, kotak) -> float:
    return max(iou_poligon_kotak(poly, kotak), rasio_irisan_terkecil(poly, kotak))


def iou_kotak(a, b) -> float:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    irisan = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    gabungan = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - irisan
    return irisan / gabungan if gabungan > 0 else 0.0


def titik_dalam_kotak(kotak, x: float, y: float) -> bool:
    return kotak[0] <= x <= kotak[2] and kotak[1] <= y <= kotak[3]


def titik_jangkar(kotak, jangkar_y: float) -> tuple[float, float]:
    x1, y1, x2, y2 = kotak
    return (x1 + x2) / 2.0, y1 + jangkar_y * (y2 - y1)


def pusat(poly) -> tuple[float, float]:
    p = ke_array(poly)
    return float(p[:, 0].mean()), float(p[:, 1].mean())


def titik_tengah_sisi(a, b) -> tuple[float, float]:
    return (float(a[0]) + float(b[0])) / 2.0, (float(a[1]) + float(b[1])) / 2.0


def kotak_ke_normal(kotak, lebar: int, tinggi: int) -> list[list[float]]:
    x1, y1, x2, y2 = kotak
    x1, x2 = sorted((min(max(x1 / lebar, 0.0), 1.0), min(max(x2 / lebar, 0.0), 1.0)))
    y1, y2 = sorted((min(max(y1 / tinggi, 0.0), 1.0), min(max(y2 / tinggi, 0.0), 1.0)))
    return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]


def urut_spasial(kotak_list: list) -> list[int]:
    if not kotak_list:
        return []
    pusat_y = [(k[1] + k[3]) / 2.0 for k in kotak_list]
    tinggi = sorted(k[3] - k[1] for k in kotak_list)
    ambang = 0.5 * tinggi[len(tinggi) // 2]
    urut = sorted(range(len(kotak_list)), key=lambda i: pusat_y[i])
    baris: list[list[int]] = []
    acuan = 0.0
    for i in urut:
        if baris and pusat_y[i] - acuan <= ambang:
            baris[-1].append(i)
            acuan = sum(pusat_y[j] for j in baris[-1]) / len(baris[-1])
        else:
            baris.append([i])
            acuan = pusat_y[i]
    hasil: list[int] = []
    for b in baris:
        hasil.extend(sorted(b, key=lambda i: (kotak_list[i][0] + kotak_list[i][2]) / 2.0))
    return hasil
