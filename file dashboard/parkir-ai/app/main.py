from __future__ import annotations

import asyncio
import contextlib
import csv
import io
import re
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Iterator, Literal

import cv2
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.sessions import SessionMiddleware

from . import auth, config, db, geometry as geo
from .detector import Detektor, ModelTidakTersedia
from .worker import Mesin, baca_gambar, normalkan_sumber_kamera, samarkan_sumber

BATAS_PARAM = {
    "conf_slot": (0.01, 0.99), "conf_kendaraan": (0.01, 0.99), "iou_cocok": (0.05, 0.95),
    "jangkar_y": (0.0, 1.0), "stabil": (1, 30), "max_det": (10, 3000), "imgsz": (320, 2560),
}

KOLOM_CSV = [
    "id", "posisi", "waktu_pindai", "waktu_tampil", "keterangan_waktu", "sumber", "mode", "total_slot",
    "slot_tertutup", "terisi", "kosong", "tidak_diketahui", "okupansi_persen", "skenario",
    "keyakinan_rata", "keyakinan_min",
]


class MasukIn(BaseModel):
    nama: str = Field(max_length=64)
    sandi: str = Field(max_length=256)


class PosisiIn(BaseModel):
    nama: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_-]+$")


class PosisiUbah(BaseModel):
    nama: str | None = Field(default=None, min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_-]+$")
    param: dict | None = None


class KameraIn(BaseModel):
    sumber: int | str


class KontrolIn(BaseModel):
    aksi: Literal["mulai", "jeda", "reset", "pindai"]


class AcuanIn(BaseModel):
    t: float = Field(default=0.0, ge=0.0, le=86400.0)


class SlotIn(BaseModel):
    no: int = Field(ge=1, le=9999)
    poligon: list[list[float]] = Field(min_length=3, max_length=8)


class SlotSimpan(BaseModel):
    slot: list[SlotIn] = Field(max_length=2000)


class SlotTetapIn(BaseModel):
    kantong_id: int | None = Field(default=None, ge=1)


class KantongBaru(BaseModel):
    nomor_slot: list[int] | None = None
    dari: int | None = Field(default=None, ge=1)
    sampai: int | None = Field(default=None, ge=1)


class KantongUbah(BaseModel):
    nomor_slot: list[int] | None = None
    tertutup: bool | None = None


class KantongOtomatis(BaseModel):
    per: int = Field(ge=1, le=1000)


class SetelanIn(BaseModel):
    batas_skenario: dict[str, float] | None = None
    interval_simpan: int | None = Field(default=None, ge=1, le=3600)


class DeteksiIn(BaseModel):
    param: dict | None = None


def bersihkan_param(p: dict) -> dict:
    hasil = {}
    for k, v in p.items():
        if k == "metode":
            if v not in ("auto", "slot", "kendaraan"):
                raise ValueError("Metode harus auto, slot, atau kendaraan.")
            hasil[k] = v
        elif k in BATAS_PARAM:
            lo, hi = BATAS_PARAM[k]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
                raise ValueError(f"Nilai {k} harus antara {lo} dan {hi}.")
            hasil[k] = int(v) if k in ("stabil", "max_det", "imgsz") else float(v)
        else:
            raise ValueError(f"Parameter tidak dikenal: {k}")
    return hasil


def periksa_poligon(poli: list[list[float]]) -> None:
    galat = geo.galat_poligon(poli)
    if galat:
        raise ValueError(galat)


def aman_csv(nilai) -> str:
    teks = "" if nilai is None else str(nilai)
    return "'" + teks if teks[:1] in ("=", "+", "-", "@", "\t", "\r") else teks


def waktu_iso(epoch) -> str:
    if epoch is None:
        return ""
    return datetime.fromtimestamp(epoch).astimezone().isoformat(timespec="seconds")


def baris_csv(rows: list[dict]) -> Iterator[str]:
    def satu(kolom: list) -> str:
        buf = io.StringIO()
        csv.writer(buf, delimiter=";", lineterminator="\r\n").writerow(kolom)
        return buf.getvalue()

    yield "\ufeff" + satu(KOLOM_CSV)
    for r in rows:
        tampil = r["waktu_media"] if r["waktu_media"] is not None else r["waktu"]
        ket = r["waktu_ket"] or "Waktu Pindai"
        yield satu([
            r["id"], aman_csv(r["posisi_nama"]), waktu_iso(r["waktu"]), waktu_iso(tampil), aman_csv(ket),
            r["sumber_tipe"], r["mode"], r["total"], r["tertutup"], r["terisi"], r["kosong"],
            r["tidak_diketahui"], "" if r["okupansi"] is None else r["okupansi"], r["skenario"],
            "" if r["keyakinan_rata"] is None else r["keyakinan_rata"],
            "" if r["keyakinan_min"] is None else r["keyakinan_min"],
        ])


def create_app(detektor: Detektor | None = None) -> FastAPI:
    db.init_db()
    detektor = detektor or Detektor()
    mesin = Mesin(detektor)
    pembatas = auth.PembatasMasuk()

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        yield
        await asyncio.to_thread(mesin.hentikan_semua)

    app = FastAPI(title="Parkir AI", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.add_middleware(SessionMiddleware, secret_key=auth.kunci_sesi(config.SECRET_PATH),
                       session_cookie="parkir_sesi", max_age=12 * 3600, same_site="lax", https_only=False)
    app.state.mesin, app.state.detektor = mesin, detektor

    @app.middleware("http")
    async def header_aman(request: Request, call_next):
        resp = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "same-origin"
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; font-src 'self'; connect-src 'self'; frame-ancestors 'none'")
        resp.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api") else "no-cache"
        return resp

    @app.exception_handler(ValueError)
    async def galat_nilai(_r, e):
        return JSONResponse({"detail": str(e)}, status_code=400)

    @app.exception_handler(LookupError)
    async def galat_cari(_r, e):
        return JSONResponse({"detail": str(e) or "Tidak ditemukan."}, status_code=404)

    @app.exception_handler(ModelTidakTersedia)
    async def galat_model(_r, e):
        return JSONResponse({"detail": str(e)}, status_code=503)

    def wajib_masuk(request: Request):
        if not request.session.get("pengguna"):
            raise HTTPException(401, "Belum masuk.")
        return request.session["pengguna"]

    publik = APIRouter(prefix="/api")
    privat = APIRouter(prefix="/api", dependencies=[Depends(wajib_masuk)])

    def posisi_atau_404(pid: int) -> dict:
        p = db.ambil_posisi(pid)
        if not p:
            raise HTTPException(404, "Posisi tidak ditemukan.")
        return p

    @publik.get("/sesi")
    def sesi(request: Request):
        return {"masuk": bool(request.session.get("pengguna")), "pengguna": request.session.get("pengguna"),
                "ada_pengguna": db.jumlah_pengguna() > 0}

    def _alamat(request: Request) -> str:
        return request.client.host if request.client else "?"

    @publik.post("/masuk")
    def masuk(request: Request, d: MasukIn):
        nama = d.nama.strip()
        sisa = pembatas.terkunci(_alamat(request), nama)
        if sisa:
            raise HTTPException(429, f"Terlalu banyak percobaan. Coba lagi dalam {int(sisa) + 1} detik.")
        u = db.ambil_pengguna(nama)
        if u and auth.cek_sandi(d.sandi, u["sandi"]):
            pembatas.reset(_alamat(request), nama)
            request.session.clear()
            request.session["pengguna"] = u["nama"]
            return {"pengguna": u["nama"]}
        if not u:
            auth.cek_sandi_palsu(d.sandi)
        pembatas.catat_gagal(_alamat(request), nama)
        raise HTTPException(401, "Nama pengguna atau kata sandi salah.")

    @publik.post("/akun-pertama")
    def akun_pertama(request: Request, d: MasukIn):
        pesan_ditutup = "Akun pertama sudah dibuat. Tambah pengguna lewat: python run.py --buat-pengguna NAMA"
        if db.jumlah_pengguna() > 0:
            raise HTTPException(403, pesan_ditutup)
        nama = d.nama.strip()
        galat = auth.periksa_kredensial(nama, d.sandi)
        if galat:
            raise HTTPException(400, galat)
        if db.buat_akun_pertama(nama, auth.hash_sandi(d.sandi), time.time()) is None:
            raise HTTPException(403, pesan_ditutup)
        request.session.clear()
        request.session["pengguna"] = nama
        return {"pengguna": nama}

    @publik.post("/keluar")
    def keluar(request: Request):
        request.session.clear()
        return {"ok": True}

    @privat.get("/sistem")
    def sistem():
        return {"model": detektor.info(), "setelan": db.ambil_setelan(), "param_bawaan": config.PARAM_BAWAAN}

    @privat.put("/setelan")
    def ubah_setelan(d: SetelanIn):
        baru = {}
        if d.batas_skenario is not None:
            b = d.batas_skenario
            if set(b) != {"sepi", "sedang", "padat"} or not (0 < b["sepi"] < b["sedang"] < b["padat"] <= 100):
                raise ValueError("Batas harus berurutan: sepi < sedang < padat, semuanya antara 0 dan 100.")
            baru["batas_skenario"] = b
        if d.interval_simpan is not None:
            baru["interval_simpan"] = d.interval_simpan
        s = db.simpan_setelan(baru)
        for p in db.daftar_posisi():
            mesin.hitung_ulang(p["id"])
        return s

    def ringkas_posisi(p: dict) -> dict:
        ks = mesin.keadaan(p["id"])
        n_slot = len(db.daftar_slot(p["id"]))
        status = ks.status if p["sumber_tipe"] else "tanpa_sumber"
        hasil = ks.hasil
        mode = hasil.get("mode", "slot_tetap") if hasil else None
        kamera = samarkan_sumber(p["kamera_sumber"]) if p["kamera_sumber"] not in (None, "") else None
        return {
            "id": p["id"], "nama": p["nama"], "param": p["param"],
            "sumber": {"tipe": p["sumber_tipe"], "nama": p["sumber_nama"], "kamera": kamera},
            "status": status, "galat": ks.galat, "fps": round(ks.fps, 2), "latensi_ms": round(ks.latensi_ms, 1),
            "pesan": ks.pesan, "jumlah_slot": n_slot, "hasil": hasil, "waktu": ks.waktu,
            "waktu_ket": hasil.get("waktu_ket") if hasil else None, "mode": mode,
            "petak_langsung": len(ks.petak) if ks.petak and n_slot == 0 else 0,
            "versi": ks.versi,
            "usang": bool(hasil and mode == "slot_tetap" and hasil["total"] != n_slot),
        }

    @privat.get("/keadaan")
    def keadaan():
        return {"posisi": [ringkas_posisi(p) for p in db.daftar_posisi()], "model": detektor.info()}

    @privat.get("/posisi")
    def daftar_posisi():
        return [ringkas_posisi(p) for p in db.daftar_posisi()]

    @privat.post("/posisi")
    def buat_posisi(d: PosisiIn):
        pid = db.buat_posisi(d.nama.strip(), time.time())
        return ringkas_posisi(db.ambil_posisi(pid))

    @privat.patch("/posisi/{pid}")
    def ubah_posisi(pid: int, d: PosisiUbah):
        p = posisi_atau_404(pid)
        kolom = {}
        if d.nama:
            kolom["nama"] = d.nama.strip()
        if d.param is not None:
            kolom["param"] = {**p["param_ubahan"], **bersihkan_param(d.param)}
        db.ubah_posisi(pid, **kolom)
        mesin.keadaan(pid).penstabil.reset()
        return ringkas_posisi(db.ambil_posisi(pid))

    def hapus_berkas_sumber(p: dict) -> None:
        if p["sumber_berkas"]:
            (config.UPLOAD_DIR / p["sumber_berkas"]).unlink(missing_ok=True)

    @privat.delete("/posisi/{pid}")
    def hapus_posisi(pid: int):
        p = posisi_atau_404(pid)
        mesin.lupakan(pid)
        hapus_berkas_sumber(p)
        db.hapus_posisi(pid)
        return {"ok": True}

    def terapkan_sumber(pid: int, lama: dict, **kolom):
        mesin.hentikan(pid)
        db.ubah_posisi(pid, **kolom)
        hapus_berkas_sumber(lama)
        mesin.terapkan_sumber(pid)

    @privat.post("/posisi/{pid}/berkas")
    def unggah(pid: int, berkas: UploadFile, pindai: bool = True):
        p = posisi_atau_404(pid)
        nama_asli = Path(berkas.filename or "").name
        ext = Path(nama_asli).suffix.lower()
        if ext in config.EKSTENSI_FOTO:
            tipe = "foto"
        elif ext in config.EKSTENSI_VIDEO:
            tipe = "video"
        else:
            raise HTTPException(400, "Format tidak didukung. Foto: " + ", ".join(sorted(config.EKSTENSI_FOTO)) +
                                ". Video: " + ", ".join(sorted(config.EKSTENSI_VIDEO)) + ".")
        nama_baru = f"{pid}_{uuid.uuid4().hex}{ext}"
        tujuan = config.UPLOAD_DIR / nama_baru
        ukuran = 0
        with open(tujuan, "wb") as f:
            while True:
                potong = berkas.file.read(1024 * 1024)
                if not potong:
                    break
                ukuran += len(potong)
                if ukuran > config.BATAS_UNGGAH_BYTE:
                    f.close()
                    tujuan.unlink(missing_ok=True)
                    raise HTTPException(413, "Berkas terlalu besar.")
                f.write(potong)
        if tipe == "foto":
            terbaca = baca_gambar(tujuan) is not None
        else:
            cap = cv2.VideoCapture(str(tujuan))
            terbaca = cap.isOpened() and cap.read()[0]
            cap.release()
        if not terbaca:
            tujuan.unlink(missing_ok=True)
            raise HTTPException(400, f"Berkas tidak dapat dibaca sebagai {tipe}.")
        nama_tampil = re.sub(r"[^\w .()-]", "_", nama_asli)[:120] or nama_baru
        terapkan_sumber(pid, p, sumber_tipe=tipe, sumber_berkas=nama_baru, sumber_nama=nama_tampil, kamera_sumber=None)
        mesin.bingkai_acuan(pid)
        peringatan = None
        if tipe == "foto" and pindai:
            try:
                mesin.pindai_foto(pid)
            except (ModelTidakTersedia, ValueError) as e:
                peringatan = str(e)
        return {"posisi": ringkas_posisi(db.ambil_posisi(pid)), "peringatan": peringatan}

    @privat.post("/posisi/{pid}/kamera")
    def pilih_kamera(pid: int, d: KameraIn):
        p = posisi_atau_404(pid)
        sumber = normalkan_sumber_kamera(d.sumber)
        frame = mesin.acuan_dari_kamera(sumber)
        terapkan_sumber(pid, p, sumber_tipe="kamera", sumber_berkas=None, sumber_nama=None, kamera_sumber=str(sumber))
        mesin._simpan_acuan(pid, frame, None)
        return {"posisi": ringkas_posisi(db.ambil_posisi(pid)), "peringatan": None}

    @privat.post("/posisi/{pid}/kontrol")
    def kontrol(pid: int, d: KontrolIn):
        p = posisi_atau_404(pid)
        if not p["sumber_tipe"]:
            raise ValueError("Posisi belum punya sumber.")
        if d.aksi == "pindai":
            mesin.pindai_foto(pid)
        elif d.aksi == "mulai":
            mesin.mulai(pid)
        elif d.aksi == "jeda":
            mesin.jeda(pid)
        else:
            if p["sumber_tipe"] == "foto":
                raise ValueError("Foto tidak punya reset. Gunakan pindai ulang.")
            mesin.reset(pid)
        return ringkas_posisi(db.ambil_posisi(pid))

    @privat.post("/posisi/{pid}/acuan")
    def acuan(pid: int, d: AcuanIn):
        posisi_atau_404(pid)
        return mesin.bingkai_acuan(pid, d.t)

    def kirim_jpeg(jalur: Path | None, data: bytes | None = None):
        if data is None and (jalur is None or not jalur.exists()):
            raise HTTPException(404, "Gambar belum tersedia.")
        return Response(data if data is not None else jalur.read_bytes(), media_type="image/jpeg",
                        headers={"Cache-Control": "no-store"})

    @privat.get("/posisi/{pid}/acuan.jpg")
    def acuan_jpg(pid: int):
        posisi_atau_404(pid)
        return kirim_jpeg(config.FRAME_DIR / f"acuan_{pid}.jpg")

    @privat.get("/posisi/{pid}/hasil.jpg")
    def hasil_jpg(pid: int):
        posisi_atau_404(pid)
        return kirim_jpeg(None, mesin.keadaan(pid).jpeg)

    @privat.get("/posisi/{pid}/aliran")
    async def aliran(pid: int, request: Request):
        posisi_atau_404(pid)
        ks = mesin.keadaan(pid)

        async def gen():
            versi = -1
            putaran = 0
            while not await request.is_disconnected():
                if putaran % 10 == 0:
                    p = await asyncio.to_thread(db.ambil_posisi, pid)
                    if p is None or p["sumber_tipe"] not in ("video", "kamera"):
                        break
                putaran += 1
                jpeg = ks.jpeg
                if jpeg and ks.versi != versi:
                    versi = ks.versi
                    yield (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(jpeg)).encode() +
                           b"\r\n\r\n" + jpeg + b"\r\n")
                await asyncio.sleep(0.1)

        return StreamingResponse(gen(), media_type="multipart/x-mixed-replace; boundary=frame",
                                 headers={"Cache-Control": "no-store"})

    @privat.post("/posisi/{pid}/deteksi")
    def deteksi(pid: int, d: DeteksiIn):
        posisi_atau_404(pid)
        return mesin.deteksi_acuan(pid, bersihkan_param(d.param or {}))

    @privat.get("/posisi/{pid}/slot")
    def daftar_slot(pid: int):
        posisi_atau_404(pid)
        return db.daftar_slot(pid)

    @privat.put("/posisi/{pid}/slot")
    def simpan_slot(pid: int, d: SlotSimpan):
        posisi_atau_404(pid)
        nomor = [s.no for s in d.slot]
        if len(set(nomor)) != len(nomor):
            raise ValueError("Nomor slot ganda.")
        for s in d.slot:
            periksa_poligon(s.poligon)
        db.simpan_slot(pid, [{"no": s.no, "poligon": s.poligon} for s in d.slot])
        mesin.hitung_ulang(pid)
        return db.daftar_slot(pid)

    @privat.post("/posisi/{pid}/slot/tetap")
    def simpan_slot_tetap(pid: int, d: SlotTetapIn):
        posisi_atau_404(pid)
        hasil = mesin.simpan_slot_tetap(pid, d.kantong_id)
        return {**hasil, "slot": db.daftar_slot(pid), "kantong": db.daftar_kantong(pid)}

    @privat.get("/posisi/{pid}/kantong")
    def daftar_kantong(pid: int):
        posisi_atau_404(pid)
        return db.daftar_kantong(pid)

    @privat.post("/posisi/{pid}/kantong")
    def buat_kantong(pid: int, d: KantongBaru):
        posisi_atau_404(pid)
        if d.nomor_slot is not None:
            nos = d.nomor_slot
        elif d.dari and d.sampai and d.dari <= d.sampai:
            nos = [s["no"] for s in db.daftar_slot(pid) if d.dari <= s["no"] <= d.sampai]
        else:
            nos = []
        db.buat_kantong(pid, nos)
        mesin.hitung_ulang(pid)
        return db.daftar_kantong(pid)

    @privat.post("/posisi/{pid}/kantong/otomatis")
    def kantong_otomatis(pid: int, d: KantongOtomatis):
        posisi_atau_404(pid)
        db.kantong_otomatis(pid, d.per)
        mesin.hitung_ulang(pid)
        return db.daftar_kantong(pid)

    @privat.patch("/kantong/{kid}")
    def ubah_kantong(kid: int, d: KantongUbah):
        k = db.ambil_kantong(kid)
        if not k:
            raise HTTPException(404, "Kantong tidak ditemukan.")
        db.ubah_kantong(kid, d.nomor_slot, d.tertutup)
        mesin.hitung_ulang(k["posisi_id"])
        return db.daftar_kantong(k["posisi_id"])

    @privat.delete("/kantong/{kid}")
    def hapus_kantong(kid: int):
        k = db.ambil_kantong(kid)
        if not k:
            raise HTTPException(404, "Kantong tidak ditemukan.")
        db.hapus_kantong(kid)
        mesin.hitung_ulang(k["posisi_id"])
        return db.daftar_kantong(k["posisi_id"])

    @privat.get("/okupansi")
    def okupansi(menit: int = 60):
        menit = max(1, min(menit, 7 * 24 * 60))
        posisi = db.daftar_posisi()
        seri = db.seri_okupansi(time.time() - menit * 60)
        return {
            "ada_video": any(p["sumber_tipe"] in ("video", "kamera") for p in posisi),
            "posisi": [{"id": p["id"], "nama": p["nama"], "tipe": p["sumber_tipe"], "titik": seri.get(p["id"], [])}
                       for p in posisi if p["sumber_tipe"] in ("video", "kamera")],
        }

    @privat.get("/historis/pindaian")
    def historis_pindaian(
        posisi: int | None = None,
        dari: float | None = None,
        sampai: float | None = None,
        sumber: str | None = None,
        skenario: str | None = None,
        cari: str | None = None,
        batas: int = 50,
        mulai: int = 0,
    ):
        total, baris = db.daftar_pindaian(
            posisi, dari, sampai, max(1, min(batas, 200)), max(0, mulai), sumber, skenario, cari
        )
        return {"total": total, "baris": baris}

    @privat.get("/historis/ekspor")
    def historis_ekspor(
        posisi: int | None = None,
        dari: float | None = None,
        sampai: float | None = None,
        sumber: str | None = None,
        skenario: str | None = None,
        cari: str | None = None,
    ):
        rows = db.semua_pindaian(posisi, dari, sampai, sumber, skenario, cari)
        nama = "historis_parkir_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".csv"
        return StreamingResponse(
            baris_csv(rows),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{nama}"'},
        )

    @privat.get("/historis/pindaian/{pindaian_id}")
    def historis_detail(pindaian_id: int):
        d = db.ambil_pindaian(pindaian_id)
        if not d:
            raise HTTPException(404, "Pindaian tidak ditemukan.")
        return d

    @privat.get("/historis/perubahan")
    def historis_perubahan(
        posisi: int | None = None,
        slot: int | None = None,
        status: str | None = None,
        dari: float | None = None,
        sampai: float | None = None,
        cari: str | None = None,
        batas: int = 100,
        mulai: int = 0,
    ):
        total, baris = db.daftar_perubahan(
            posisi, slot, max(1, min(batas, 500)), max(0, mulai), status, dari, sampai, cari
        )
        return {"total": total, "baris": baris}

    @privat.delete("/historis")
    def hapus_historis(posisi: int | None = None):
        db.hapus_historis(posisi)
        return {"ok": True}

    app.include_router(publik)
    app.include_router(privat)
    app.mount("/static", StaticFiles(directory=config.STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def beranda():
        return FileResponse(config.STATIC_DIR / "index.html")

    return app