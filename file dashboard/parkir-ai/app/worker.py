from __future__ import annotations

import io
import math
import re
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from . import config, db, geometry as geo, occupancy, render
from .detector import Detektor

TAG_EXIF_IFD = 0x8769
TAG_WAKTU_ASLI = 36867
SELISIH_EPOCH_MP4 = 2082844800
POLA_URL_KAMERA = re.compile(r"^(?:rtsp|http)://\S+$", re.IGNORECASE)
POLA_KREDENSIAL = re.compile(r"^((?:rtsp|http)://)[^/@]+@", re.IGNORECASE)


def normalkan_sumber_kamera(nilai) -> int | str:
    if isinstance(nilai, bool):
        raise ValueError("Sumber kamera tidak valid.")
    if isinstance(nilai, int):
        if 0 <= nilai <= 9:
            return nilai
        raise ValueError("Indeks kamera harus 0 sampai 9.")
    s = str(nilai).strip()
    if s.isdigit() and len(s) == 1:
        return int(s)
    if POLA_URL_KAMERA.match(s) and len(s) <= 1024:
        return s
    raise ValueError("Sumber kamera harus indeks 0 sampai 9 atau URL berawalan rtsp:// atau http://.")


def samarkan_sumber(nilai) -> str:
    s = str(nilai)
    return POLA_KREDENSIAL.sub(r"\1***@", s)


def _epoch_exif(img) -> float | None:
    try:
        exif = img.getexif()
        nilai = exif.get_ifd(TAG_EXIF_IFD).get(TAG_WAKTU_ASLI) or exif.get(TAG_WAKTU_ASLI)
        if isinstance(nilai, bytes):
            nilai = nilai.decode("ascii", "ignore")
        return datetime.strptime(str(nilai).strip(), "%Y:%m:%d %H:%M:%S").timestamp()
    except Exception:
        return None


def baca_gambar_meta(path) -> tuple[np.ndarray | None, float | None]:
    try:
        data = Path(path).read_bytes()
    except OSError:
        return None, None
    if not data:
        return None, None
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.load()
            epoch = _epoch_exif(img)
            tegak = ImageOps.exif_transpose(img)
            rgb = np.asarray(tegak.convert("RGB"))
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), epoch
    except Exception:
        arr = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
        return arr, None


def baca_gambar(path) -> np.ndarray | None:
    return baca_gambar_meta(path)[0]


def _cari_kotak(f, awal: int, akhir: int, nama: bytes):
    pos = awal
    while pos + 8 <= akhir:
        f.seek(pos)
        kepala = f.read(8)
        if len(kepala) < 8:
            return None
        ukuran = int.from_bytes(kepala[:4], "big")
        jenis = kepala[4:8]
        panjang_kepala = 8
        if ukuran == 1:
            ukuran = int.from_bytes(f.read(8), "big")
            panjang_kepala = 16
        elif ukuran == 0:
            ukuran = akhir - pos
        if ukuran < panjang_kepala:
            return None
        if jenis == nama:
            return pos + panjang_kepala, min(pos + ukuran, akhir)
        pos += ukuran
    return None


def waktu_pembuatan_video(path) -> float | None:
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            total = f.tell()
            moov = _cari_kotak(f, 0, total, b"moov")
            if not moov:
                return None
            mvhd = _cari_kotak(f, moov[0], moov[1], b"mvhd")
            if not mvhd:
                return None
            f.seek(mvhd[0])
            versi = f.read(1)
            f.read(3)
            if versi == b"\x01":
                dibuat = int.from_bytes(f.read(8), "big")
            else:
                dibuat = int.from_bytes(f.read(4), "big")
        if dibuat <= SELISIH_EPOCH_MP4:
            return None
        return float(dibuat - SELISIH_EPOCH_MP4)
    except Exception:
        return None


def _atur_buffer(cap) -> None:
    try:
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    except Exception:
        pass


def buka_kamera(sumber):
    sumber = normalkan_sumber_kamera(sumber)
    if isinstance(sumber, int):
        if sys.platform.startswith("win"):
            cap = cv2.VideoCapture(sumber, cv2.CAP_DSHOW)
            if cap.isOpened():
                _atur_buffer(cap)
                return cap
            cap.release()
        cap = cv2.VideoCapture(sumber)
    else:
        cap = cv2.VideoCapture(sumber, cv2.CAP_FFMPEG)
    if cap.isOpened():
        _atur_buffer(cap)
        return cap
    cap.release()
    return None


def pesan_kamera_gagal(sumber) -> str:
    return (f"Kamera {samarkan_sumber(sumber)} tidak dapat dibuka. Pastikan tidak dipakai aplikasi lain, "
            f"izin kamera aktif, dan URL benar.")


def ambil_bingkai_kamera(sumber):
    cap = buka_kamera(sumber)
    if cap is None:
        raise ValueError(pesan_kamera_gagal(sumber))
    try:
        frame = None
        for _ in range(8):
            ok, f = cap.read()
            if ok:
                frame = f
        if frame is None:
            raise ValueError(f"Kamera {samarkan_sumber(sumber)} terbuka tetapi tidak mengirim gambar.")
        return frame
    finally:
        cap.release()


class PembacaVideo:
    def __init__(self, path):
        self.cap = cv2.VideoCapture(str(path))
        if not self.cap.isOpened():
            raise OSError("Video tidak dapat dibuka.")
        fps = self.cap.get(cv2.CAP_PROP_FPS)
        if not fps or not math.isfinite(fps) or fps <= 0:
            self.cap.release()
            raise OSError("Video tidak memiliki informasi fps yang valid.")
        self.fps = float(fps)
        self.langkah = max(1, round(self.fps * config.LANGKAH_VIDEO_DETIK))
        self.pembuatan = waktu_pembuatan_video(path)
        self.nomor = -1

    def baca(self):
        if self.nomor < 0:
            ok, frame = self.cap.read()
            self.nomor = 0
        else:
            for _ in range(self.langkah - 1):
                if not self.cap.grab():
                    return "selesai", None
            ok, frame = self.cap.read()
            self.nomor += self.langkah
        if not ok or frame is None:
            return "selesai", None
        return "ok", frame

    def waktu_media(self):
        if self.pembuatan is None:
            return None, "Waktu Pindai, tanpa metadata"
        return self.pembuatan + self.nomor / self.fps, "Waktu Metadata Video"

    def tutup(self):
        self.cap.release()


class PembacaKamera(threading.Thread):
    def __init__(self, sumber):
        super().__init__(daemon=True)
        self.cap = buka_kamera(sumber)
        if self.cap is None:
            raise OSError(pesan_kamera_gagal(sumber))
        self._frame, self._ver, self.galat = None, 0, None
        self._kunci = threading.Lock()
        self._henti = threading.Event()
        self.start()

    def run(self):
        gagal = 0
        while not self._henti.is_set():
            ok, f = self.cap.read()
            if ok:
                gagal = 0
                with self._kunci:
                    self._frame, self._ver = f, self._ver + 1
            else:
                gagal += 1
                if gagal > 100:
                    self.galat = "Kamera berhenti mengirim gambar."
                    return
                time.sleep(0.05)

    def ambil(self):
        with self._kunci:
            return self._ver, self._frame

    def waktu_media(self):
        return None, "Waktu Pindai"

    def tutup(self):
        self._henti.set()
        if self.is_alive() and threading.current_thread() is not self:
            self.join(timeout=2)
        self.cap.release()


@dataclass
class KeadaanPosisi:
    status: str = "siap"
    galat: str | None = None
    hasil: dict | None = None
    waktu: float | None = None
    final: dict = field(default_factory=dict)
    jpeg: bytes | None = None
    versi: int = 0
    fps: float = 0.0
    latensi_ms: float = 0.0
    pesan: list = field(default_factory=list)
    penstabil: occupancy.Penstabil = field(default_factory=occupancy.Penstabil)
    status_terakhir: dict | None = None
    simpan_terakhir: float = 0.0
    tertunda: tuple | None = None
    sidik_terakhir: tuple | None = None
    bingkai: object | None = None
    kendaraan_kotak: list = field(default_factory=list)
    petak: list | None = None
    dimuat: bool = False
    kunci: threading.Lock = field(default_factory=threading.Lock)
    henti: threading.Event = field(default_factory=threading.Event)
    thread: threading.Thread | None = None
    pembaca: object | None = None


def _slot_px(slots: list[dict], w: int, h: int) -> list[dict]:
    skala = np.array([w, h], dtype=np.float32)
    return [{"no": s["no"], "poli": np.array(s["poligon"], dtype=np.float32) * skala,
             "kantong": s["kantong_no"], "tertutup": s["tertutup"]} for s in slots]


class Mesin:
    def __init__(self, detektor: Detektor):
        self.detektor = detektor
        self._ks: dict[int, KeadaanPosisi] = {}
        self._kunci = threading.Lock()

    def keadaan(self, pid: int) -> KeadaanPosisi:
        with self._kunci:
            ks = self._ks.setdefault(pid, KeadaanPosisi())
        if not ks.dimuat:
            ks.dimuat = True
            ult = db.pindaian_terakhir(pid)
            if ult:
                ks.hasil = ult["hasil"]
                ks.waktu = ult["hasil"].get("waktu", ult["waktu"])
                ks.final = {s["no"]: {"status": s["status"], "conf": s["conf"], "sumber": s["sumber"]}
                            for s in ult["hasil"]["slot"]}
            jalur = config.FRAME_DIR / f"hasil_{pid}.jpg"
            if jalur.exists():
                ks.jpeg = jalur.read_bytes()
                ks.versi += 1
        return ks

    def lupakan(self, pid: int) -> None:
        self.hentikan(pid)
        with self._kunci:
            self._ks.pop(pid, None)
        for nama in (f"hasil_{pid}.jpg", f"acuan_{pid}.jpg"):
            (config.FRAME_DIR / nama).unlink(missing_ok=True)

    def proses_bingkai(self, pid: int, frame, tipe: str, simpan: str,
                       waktu_media: float | None = None, ket: str | None = None) -> dict:
        ks = self.keadaan(pid)
        with ks.kunci:
            posisi = db.ambil_posisi(pid)
            if posisi is None:
                raise LookupError("Posisi tidak ditemukan.")
            param, setelan = posisi["param"], db.ambil_setelan()
            batas = setelan["batas_skenario"]
            h, w = frame.shape[:2]
            ts = time.time()
            tampil = waktu_media if waktu_media is not None else ts
            ket = ket or "Waktu Pindai"
            slot_px = _slot_px(db.daftar_slot(pid), w, h)
            petak = None
            if slot_px:
                mode = "slot_tetap"
                dets = self.detektor.deteksi(frame, param, param["metode"])
                mentah = occupancy.status_mentah(slot_px, dets, param, param["metode"])
                n = param["stabil"] if tipe in ("video", "kamera") else 1
                final = {s["no"]: ks.penstabil.terapkan(s["no"], mentah[s["no"]], n) for s in slot_px}
                veh = dets["kendaraan"] if dets["pakai"]["kendaraan"] else []
                luar = None
                pesan = list(dets["pesan"])
            else:
                mode = "langsung"
                dets = self.detektor.deteksi(frame, param, "langsung")
                langsung = occupancy.deteksi_langsung(dets)
                slot_px, final, veh = langsung["slot_px"], langsung["final"], langsung["kendaraan_luar"]
                luar = len(veh)
                petak = [{"no": s["no"], "poligon": geo.kotak_ke_normal(s["kotak"], w, h),
                          "status": final[s["no"]]["status"]} for s in slot_px]
                pesan = ["Mode deteksi langsung: slot belum disimpan. Gunakan Simpan sebagai Slot Tetap bila hasilnya sudah sesuai."]
                pesan += dets["pesan"]
            hasil = occupancy.ringkas(slot_px, final, occupancy.hitung_kendaraan(dets), batas, mode)
            hasil["waktu"], hasil["waktu_pindai"], hasil["waktu_ket"] = tampil, ts, ket
            if luar is not None:
                hasil["kendaraan_luar"] = luar
            jpeg = render.gambar(frame, slot_px, final, veh)

            if mode == "slot_tetap":
                if ks.status_terakhir is None:
                    ks.status_terakhir = db.status_terakhir(pid)
                perubahan = []
                for s in slot_px:
                    st = final[s["no"]]
                    lama = ks.status_terakhir.get(s["no"])
                    if st["status"] != lama:
                        perubahan.append((s["no"], ts, st["status"], st["conf"], lama))
                        ks.status_terakhir[s["no"]] = st["status"]
                db.simpan_perubahan(pid, perubahan)
                berubah = bool(perubahan)
            else:
                sidik = (hasil["terisi"], hasil["kosong"])
                berubah = sidik != ks.sidik_terakhir
                ks.sidik_terakhir = sidik

            sekarang = time.time()
            if (simpan == "selalu" or ks.simpan_terakhir == 0 or berubah
                    or sekarang - ks.simpan_terakhir >= setelan["interval_simpan"]):
                db.simpan_pindaian(pid, ts, tipe, hasil)
                (config.FRAME_DIR / f"hasil_{pid}.jpg").write_bytes(jpeg)
                ks.simpan_terakhir, ks.tertunda = sekarang, None
            else:
                ks.tertunda = (ts, tipe, hasil)

            ks.hasil, ks.waktu, ks.final, ks.jpeg = hasil, tampil, final, jpeg
            ks.bingkai, ks.kendaraan_kotak, ks.petak = frame, veh, petak
            ks.versi += 1
            ks.latensi_ms, ks.pesan = dets["ms"], pesan
            return hasil

    def _simpan_tertunda(self, pid: int) -> None:
        ks = self.keadaan(pid)
        if ks.tertunda:
            ts, tipe, hasil = ks.tertunda
            db.simpan_pindaian(pid, ts, tipe, hasil)
            ks.tertunda = None

    def _bingkai_dasar(self, pid: int, ks: KeadaanPosisi):
        if ks.bingkai is not None:
            return ks.bingkai
        posisi = db.ambil_posisi(pid)
        if posisi and posisi["sumber_tipe"] == "foto":
            return baca_gambar(config.UPLOAD_DIR / posisi["sumber_berkas"])
        return None

    def _hitung_ulang_terkunci(self, pid: int, ks: KeadaanPosisi) -> None:
        if ks.hasil is None:
            return
        slots = db.daftar_slot(pid)
        batas = db.ambil_setelan()["batas_skenario"]
        frame = self._bingkai_dasar(pid, ks)
        waktu = {k: ks.hasil.get(k) for k in ("waktu", "waktu_pindai", "waktu_ket")}
        if not slots:
            baru = occupancy.ringkas([], {}, ks.hasil.get("kendaraan"), batas, "langsung")
            ks.final, ks.petak, ks.kendaraan_kotak = {}, None, []
            veh, slot_px = [], []
        else:
            if frame is not None:
                h, w = frame.shape[:2]
                slot_px = _slot_px(slots, w, h)
            else:
                slot_px = [{"no": s["no"], "poli": None, "kantong": s["kantong_no"], "tertutup": s["tertutup"]}
                           for s in slots]
            final = {s["no"]: ks.final.get(s["no"], {"status": "tidak_diketahui", "conf": None, "sumber": "-"})
                     for s in slot_px}
            baru = occupancy.ringkas(slot_px, final, ks.hasil.get("kendaraan"), batas, "slot_tetap")
            ks.final, ks.petak = final, None
            ks.pesan = [m for m in ks.pesan if not m.startswith("Mode deteksi langsung")]
            veh = ks.kendaraan_kotak
        baru.update(waktu)
        ks.hasil = baru
        ks.penstabil.reset()
        if frame is not None and (not slots or slot_px[0]["poli"] is not None):
            jpeg = render.gambar(frame, slot_px, ks.final, veh) if slots else render.jpeg_polos(frame)
            ks.jpeg = jpeg
            (config.FRAME_DIR / f"hasil_{pid}.jpg").write_bytes(jpeg)
        ks.versi += 1

    def hitung_ulang(self, pid: int) -> None:
        ks = self.keadaan(pid)
        with ks.kunci:
            self._hitung_ulang_terkunci(pid, ks)

    def pindai_foto(self, pid: int) -> dict:
        posisi = db.ambil_posisi(pid)
        if not posisi or posisi["sumber_tipe"] != "foto":
            raise ValueError("Posisi ini tidak memakai foto.")
        frame, exif = baca_gambar_meta(config.UPLOAD_DIR / posisi["sumber_berkas"])
        if frame is None:
            raise ValueError("Berkas foto tidak dapat dibaca.")
        ks = self.keadaan(pid)
        ks.status, ks.galat = "siap", None
        ket = "Waktu EXIF Foto" if exif is not None else "Waktu Pindai, tanpa EXIF"
        return self.proses_bingkai(pid, frame, "foto", "selalu", exif, ket)

    def simpan_slot_tetap(self, pid: int, kantong_id: int | None) -> dict:
        posisi = db.ambil_posisi(pid)
        if posisi is None:
            raise LookupError("Posisi tidak ditemukan.")
        ks = self.keadaan(pid)
        with ks.kunci:
            if db.daftar_slot(pid):
                raise ValueError("Posisi ini sudah punya slot tersimpan. Hapus slot di Studio bila ingin menggantinya.")
            if not ks.petak or ks.bingkai is None:
                raise ValueError("Deteksi slot terakhir berjumlah 0. Tidak ada petak yang dapat disimpan.")
            total_petak = len(ks.petak)
            layak, lama = [], []
            for p in ks.petak:
                if geo.galat_poligon(p["poligon"]) is None:
                    layak.append(p)
                    lama.append(p["no"])
            if not layak:
                raise ValueError("Tidak ada petak hasil deteksi yang layak disimpan sebagai slot.")
            slots = [{"no": i, "poligon": p["poligon"]} for i, p in enumerate(layak, 1)]
            kid = db.simpan_slot_tetap(pid, slots, kantong_id)
            final_lama = ks.final
            ks.final = {i: final_lama[n] for i, n in enumerate(lama, 1) if n in final_lama}
            self._simpan_acuan(pid, ks.bingkai, None)
            self._hitung_ulang_terkunci(pid, ks)
            return {"jumlah": len(slots), "dilewati": total_petak - len(slots), "kantong_id": kid}

    def mulai(self, pid: int) -> None:
        posisi = db.ambil_posisi(pid)
        if not posisi or posisi["sumber_tipe"] not in ("video", "kamera"):
            raise ValueError("Posisi ini tidak memakai video atau kamera.")
        ks = self.keadaan(pid)
        if ks.status == "jeda" and ks.thread and ks.thread.is_alive():
            ks.status = "berjalan"
            return
        if ks.status == "berjalan" and ks.thread and ks.thread.is_alive():
            return
        self.hentikan(pid)
        if posisi["sumber_tipe"] == "video":
            pembaca = PembacaVideo(config.UPLOAD_DIR / posisi["sumber_berkas"])
        else:
            pembaca = PembacaKamera(posisi["kamera_sumber"])
        ks.pembaca, ks.galat, ks.fps = pembaca, None, 0.0
        ks.henti = threading.Event()
        ks.status = "berjalan"
        ks.thread = threading.Thread(target=self._putar, args=(pid, posisi["sumber_tipe"], pembaca, ks, ks.henti),
                                     daemon=True, name=f"posisi-{pid}")
        ks.thread.start()

    def _putar(self, pid, tipe, pembaca, ks, henti):
        ver = 0
        try:
            while not henti.is_set():
                if ks.status == "jeda":
                    time.sleep(0.1)
                    continue
                if tipe == "video":
                    st, frame = pembaca.baca()
                    if st == "selesai":
                        ks.status = "selesai"
                        break
                else:
                    if pembaca.galat:
                        raise OSError(pembaca.galat)
                    v, frame = pembaca.ambil()
                    if frame is None or v == ver:
                        time.sleep(0.01)
                        continue
                    ver = v
                waktu, ket = pembaca.waktu_media()
                t0 = time.perf_counter()
                self.proses_bingkai(pid, frame, tipe, "interval", waktu, ket)
                dt = max(time.perf_counter() - t0, 1e-6)
                ks.fps = (0.7 * ks.fps + 0.3 / dt) if ks.fps else 1.0 / dt
        except Exception as e:
            ks.status, ks.galat = "galat", str(e)
        finally:
            pembaca.tutup()
            if ks.status == "selesai":
                try:
                    self._simpan_tertunda(pid)
                except Exception:
                    pass

    def jeda(self, pid: int) -> None:
        ks = self.keadaan(pid)
        if ks.status == "berjalan":
            ks.status = "jeda"

    def hentikan(self, pid: int) -> None:
        ks = self._ks.get(pid)
        if not ks:
            return
        ks.henti.set()
        t = ks.thread
        if t and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=15)
        ks.thread, ks.pembaca = None, None
        if ks.status in ("berjalan", "jeda", "selesai", "galat"):
            ks.status = "siap"

    def _bersihkan(self, pid: int, ks: KeadaanPosisi) -> None:
        ks.hasil = None
        ks.waktu = None
        ks.final = {}
        ks.jpeg = None
        ks.status_terakhir = None
        ks.simpan_terakhir = 0.0
        ks.tertunda = None
        ks.pesan = []
        ks.latensi_ms = 0.0
        ks.penstabil.reset()
        ks.fps, ks.galat = 0.0, None
        ks.sidik_terakhir, ks.bingkai, ks.kendaraan_kotak, ks.petak = None, None, [], None
        ks.versi += 1
        (config.FRAME_DIR / f"hasil_{pid}.jpg").unlink(missing_ok=True)

    def reset(self, pid: int) -> None:
        self.hentikan(pid)
        ks = self.keadaan(pid)
        with ks.kunci:
            self._bersihkan(pid, ks)

    def terapkan_sumber(self, pid: int) -> None:
        self.reset(pid)

    def hentikan_semua(self) -> None:
        for pid in list(self._ks):
            self.hentikan(pid)

    def bingkai_acuan(self, pid: int, t: float = 0.0) -> dict:
        posisi = db.ambil_posisi(pid)
        tipe = posisi["sumber_tipe"] if posisi else None
        if not tipe:
            raise ValueError("Posisi belum punya sumber. Unggah foto atau video, atau pilih kamera dulu.")
        durasi = None
        if tipe == "foto":
            frame = baca_gambar(config.UPLOAD_DIR / posisi["sumber_berkas"])
        elif tipe == "video":
            cap = cv2.VideoCapture(str(config.UPLOAD_DIR / posisi["sumber_berkas"]))
            try:
                fps, n = cap.get(cv2.CAP_PROP_FPS) or 0.0, cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
                durasi = float(n / fps) if n > 0 and fps > 1 else None
                if t and t > 0:
                    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
                ok, frame = cap.read()
                frame = frame if ok else None
            finally:
                cap.release()
        else:
            frame = self._bingkai_kamera(pid, posisi["kamera_sumber"])
        if frame is None:
            raise ValueError("Bingkai tidak dapat dibaca dari sumber.")
        return self._simpan_acuan(pid, frame, durasi)

    def _bingkai_kamera(self, pid: int, sumber):
        ks = self.keadaan(pid)
        if isinstance(ks.pembaca, PembacaKamera):
            _, f = ks.pembaca.ambil()
            if f is not None:
                return f.copy()
        return ambil_bingkai_kamera(sumber)

    def _simpan_acuan(self, pid: int, frame, durasi) -> dict:
        h, w = frame.shape[:2]
        (config.FRAME_DIR / f"acuan_{pid}.jpg").write_bytes(render.jpeg_polos(frame, 2560, 90))
        return {"lebar": w, "tinggi": h, "durasi": durasi}

    def acuan_dari_kamera(self, sumber):
        return ambil_bingkai_kamera(sumber)

    def deteksi_acuan(self, pid: int, ubah: dict | None) -> dict:
        posisi = db.ambil_posisi(pid)
        if not posisi:
            raise LookupError("Posisi tidak ditemukan.")
        jalur = config.FRAME_DIR / f"acuan_{pid}.jpg"
        if not jalur.exists():
            self.bingkai_acuan(pid)
        frame = baca_gambar(jalur)
        h, w = frame.shape[:2]
        param = {**posisi["param"], **(ubah or {})}
        metode = param["metode"]
        dets = self.detektor.deteksi(frame, param, metode)
        slot_px = _slot_px(db.daftar_slot(pid), w, h)
        mentah = occupancy.status_mentah(slot_px, dets, param, metode)
        evaluasi = occupancy.ringkas(slot_px, mentah, occupancy.hitung_kendaraan(dets),
                                     db.ambil_setelan()["batas_skenario"])

        def norm(d):
            x1, y1, x2, y2 = d["kotak"]
            return {"kotak": [x1 / w, y1 / h, x2 / w, y2 / h], "kelas": d["kelas"], "conf": d["conf"]}

        return {"lebar": w, "tinggi": h, "slot": [norm(d) for d in dets["slot"]],
                "kendaraan": [norm(d) for d in dets["kendaraan"]], "pakai": dets["pakai"],
                "pesan": dets["pesan"], "ms": dets["ms"], "evaluasi": evaluasi}
