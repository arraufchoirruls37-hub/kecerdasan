from __future__ import annotations

import contextlib
import copy
import json
import sqlite3
from typing import Any, Iterable

from . import config

SKEMA = """
CREATE TABLE IF NOT EXISTS pengguna(
    id INTEGER PRIMARY KEY,
    nama TEXT NOT NULL UNIQUE COLLATE NOCASE,
    sandi TEXT NOT NULL,
    dibuat REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS setelan(
    kunci TEXT PRIMARY KEY,
    nilai TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS posisi(
    id INTEGER PRIMARY KEY,
    nama TEXT NOT NULL UNIQUE COLLATE NOCASE,
    sumber_tipe TEXT,
    sumber_berkas TEXT,
    sumber_nama TEXT,
    kamera_sumber TEXT,
    param TEXT NOT NULL DEFAULT '{}',
    dibuat REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS kantong(
    id INTEGER PRIMARY KEY,
    posisi_id INTEGER NOT NULL REFERENCES posisi(id) ON DELETE CASCADE,
    no INTEGER NOT NULL,
    tertutup INTEGER NOT NULL DEFAULT 0,
    UNIQUE(posisi_id, no)
);
CREATE TABLE IF NOT EXISTS slot(
    id INTEGER PRIMARY KEY,
    posisi_id INTEGER NOT NULL REFERENCES posisi(id) ON DELETE CASCADE,
    no INTEGER NOT NULL,
    poligon TEXT NOT NULL,
    kantong_id INTEGER REFERENCES kantong(id) ON DELETE SET NULL,
    UNIQUE(posisi_id, no)
);
CREATE TABLE IF NOT EXISTS pindaian(
    id INTEGER PRIMARY KEY,
    posisi_id INTEGER NOT NULL REFERENCES posisi(id) ON DELETE CASCADE,
    waktu REAL NOT NULL,
    sumber_tipe TEXT NOT NULL,
    total INTEGER NOT NULL,
    tertutup INTEGER NOT NULL,
    terisi INTEGER NOT NULL,
    kosong INTEGER NOT NULL,
    tidak_diketahui INTEGER NOT NULL,
    okupansi REAL,
    skenario TEXT NOT NULL,
    keyakinan_rata REAL,
    keyakinan_min REAL,
    detail TEXT NOT NULL,
    waktu_media REAL,
    waktu_ket TEXT
);
CREATE INDEX IF NOT EXISTS ix_pindaian ON pindaian(posisi_id, waktu);
CREATE TABLE IF NOT EXISTS perubahan_slot(
    id INTEGER PRIMARY KEY,
    posisi_id INTEGER NOT NULL REFERENCES posisi(id) ON DELETE CASCADE,
    slot_no INTEGER NOT NULL,
    waktu REAL NOT NULL,
    status TEXT NOT NULL,
    keyakinan REAL,
    sebelumnya TEXT
);
CREATE INDEX IF NOT EXISTS ix_perubahan ON perubahan_slot(posisi_id, slot_no, id);
"""

KOLOM_POSISI = {"nama", "sumber_tipe", "sumber_berkas", "sumber_nama", "kamera_sumber", "param"}


@contextlib.contextmanager
def koneksi():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(config.DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA busy_timeout=5000")
    c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def init_db() -> None:
    for d in (config.DATA_DIR, config.UPLOAD_DIR, config.FRAME_DIR):
        d.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(config.DB_PATH, timeout=30)
    try:
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA busy_timeout=5000")
        c.execute("PRAGMA foreign_keys=ON")
        c.executescript(SKEMA)
        kolom = {r[1] for r in c.execute("PRAGMA table_info(posisi)")}
        if "kamera_indeks" in kolom and "kamera_sumber" not in kolom:
            c.execute("ALTER TABLE posisi RENAME COLUMN kamera_indeks TO kamera_sumber")
        kolom = {r[1] for r in c.execute("PRAGMA table_info(pindaian)")}
        for nama, tipe in (("waktu_media", "REAL"), ("waktu_ket", "TEXT")):
            if nama not in kolom:
                c.execute(f"ALTER TABLE pindaian ADD COLUMN {nama} {tipe}")
        c.commit()
    finally:
        c.close()


def jumlah_pengguna() -> int:
    with koneksi() as c:
        return c.execute("SELECT COUNT(*) FROM pengguna").fetchone()[0]


def tambah_pengguna(nama: str, sandi_hash: str, waktu: float) -> int:
    with koneksi() as c:
        try:
            cur = c.execute("INSERT INTO pengguna(nama, sandi, dibuat) VALUES(?,?,?)", (nama, sandi_hash, waktu))
        except sqlite3.IntegrityError as e:
            raise ValueError("Nama pengguna sudah dipakai.") from e
        return cur.lastrowid


def buat_akun_pertama(nama: str, sandi_hash: str, waktu: float) -> int | None:
    with koneksi() as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT COUNT(*) FROM pengguna").fetchone()[0] > 0:
            return None
        return c.execute("INSERT INTO pengguna(nama, sandi, dibuat) VALUES(?,?,?)", (nama, sandi_hash, waktu)).lastrowid


def ambil_pengguna(nama: str) -> dict | None:
    with koneksi() as c:
        r = c.execute("SELECT * FROM pengguna WHERE nama = ?", (nama,)).fetchone()
        return dict(r) if r else None


def ambil_setelan() -> dict:
    s = copy.deepcopy(config.SETELAN_BAWAAN)
    with koneksi() as c:
        for r in c.execute("SELECT kunci, nilai FROM setelan"):
            if r["kunci"] in s:
                s[r["kunci"]] = json.loads(r["nilai"])
    return s


def simpan_setelan(baru: dict) -> dict:
    with koneksi() as c:
        for k in config.SETELAN_BAWAAN:
            if k in baru:
                c.execute(
                    "INSERT INTO setelan(kunci, nilai) VALUES(?,?) "
                    "ON CONFLICT(kunci) DO UPDATE SET nilai=excluded.nilai",
                    (k, json.dumps(baru[k])),
                )
    return ambil_setelan()


def _posisi(r) -> dict:
    d = dict(r)
    d["param_ubahan"] = json.loads(d.get("param") or "{}")
    d["param"] = {**config.PARAM_BAWAAN, **d["param_ubahan"]}
    return d


def daftar_posisi() -> list[dict]:
    with koneksi() as c:
        return [_posisi(r) for r in c.execute("SELECT * FROM posisi ORDER BY id")]


def ambil_posisi(pid: int) -> dict | None:
    with koneksi() as c:
        r = c.execute("SELECT * FROM posisi WHERE id = ?", (pid,)).fetchone()
        return _posisi(r) if r else None


def buat_posisi(nama: str, waktu: float) -> int:
    with koneksi() as c:
        try:
            cur = c.execute("INSERT INTO posisi(nama, dibuat) VALUES(?,?)", (nama, waktu))
        except sqlite3.IntegrityError as e:
            raise ValueError(f"Posisi {nama} sudah ada.") from e
        return cur.lastrowid


def ubah_posisi(pid: int, **kolom: Any) -> None:
    sets, args = [], []
    for k, v in kolom.items():
        if k not in KOLOM_POSISI:
            raise KeyError(k)
        if k == "param":
            v = json.dumps(v)
        sets.append(f"{k} = ?")
        args.append(v)
    if not sets:
        return
    with koneksi() as c:
        try:
            c.execute(f"UPDATE posisi SET {', '.join(sets)} WHERE id = ?", (*args, pid))
        except sqlite3.IntegrityError as e:
            raise ValueError("Nama posisi sudah dipakai.") from e


def hapus_posisi(pid: int) -> bool:
    with koneksi() as c:
        return c.execute("DELETE FROM posisi WHERE id = ?", (pid,)).rowcount > 0


def daftar_slot(pid: int) -> list[dict]:
    with koneksi() as c:
        rows = c.execute(
            "SELECT s.no, s.poligon, s.kantong_id, k.no AS kantong_no, COALESCE(k.tertutup, 0) AS tertutup "
            "FROM slot s LEFT JOIN kantong k ON k.id = s.kantong_id WHERE s.posisi_id = ? ORDER BY s.no",
            (pid,),
        ).fetchall()
        return [
            {
                "no": r["no"],
                "poligon": json.loads(r["poligon"]),
                "kantong_no": r["kantong_no"],
                "tertutup": bool(r["tertutup"]),
            }
            for r in rows
        ]


def simpan_slot(pid: int, daftar: Iterable[dict]) -> None:
    daftar = list(daftar)
    nomor = {d["no"] for d in daftar}
    with koneksi() as c:
        ada = {r["no"] for r in c.execute("SELECT no FROM slot WHERE posisi_id = ?", (pid,))}
        for n in ada - nomor:
            c.execute("DELETE FROM slot WHERE posisi_id = ? AND no = ?", (pid, n))
        for d in daftar:
            poli = json.dumps(d["poligon"])
            if d["no"] in ada:
                c.execute("UPDATE slot SET poligon = ? WHERE posisi_id = ? AND no = ?", (poli, pid, d["no"]))
            else:
                c.execute("INSERT INTO slot(posisi_id, no, poligon) VALUES(?,?,?)", (pid, d["no"], poli))


def simpan_slot_tetap(pid: int, slots: list[dict], kantong_id: int | None) -> int:
    with koneksi() as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM slot WHERE posisi_id = ? LIMIT 1", (pid,)).fetchone():
            raise ValueError("Posisi ini sudah punya slot tersimpan.")
        if kantong_id is not None:
            k = c.execute("SELECT id FROM kantong WHERE id = ? AND posisi_id = ?", (kantong_id, pid)).fetchone()
            if not k:
                raise ValueError("Kantong tidak ditemukan pada posisi ini.")
            kid = k["id"]
        else:
            k = c.execute("SELECT id FROM kantong WHERE posisi_id = ? ORDER BY no LIMIT 1", (pid,)).fetchone()
            kid = k["id"] if k else c.execute(
                "INSERT INTO kantong(posisi_id, no) VALUES(?,?)", (pid, _nomor_kantong_kosong(c, pid))).lastrowid
        for s in slots:
            c.execute("INSERT INTO slot(posisi_id, no, poligon, kantong_id) VALUES(?,?,?,?)",
                      (pid, s["no"], json.dumps(s["poligon"]), kid))
        return kid


def daftar_kantong(pid: int) -> list[dict]:
    with koneksi() as c:
        ks = c.execute("SELECT id, no, tertutup FROM kantong WHERE posisi_id = ? ORDER BY no", (pid,)).fetchall()
        hasil = []
        for k in ks:
            nos = [r["no"] for r in c.execute("SELECT no FROM slot WHERE kantong_id = ? ORDER BY no", (k["id"],))]
            hasil.append({"id": k["id"], "no": k["no"], "tertutup": bool(k["tertutup"]), "slot": nos})
        return hasil


def ambil_kantong(kid: int) -> dict | None:
    with koneksi() as c:
        k = c.execute("SELECT id, posisi_id, no, tertutup FROM kantong WHERE id = ?", (kid,)).fetchone()
        if not k:
            return None
        nos = [r["no"] for r in c.execute("SELECT no FROM slot WHERE kantong_id = ? ORDER BY no", (kid,))]
        return {"id": k["id"], "posisi_id": k["posisi_id"], "no": k["no"], "tertutup": bool(k["tertutup"]), "slot": nos}


def _nomor_kantong_kosong(c, pid: int) -> int:
    dipakai = {r["no"] for r in c.execute("SELECT no FROM kantong WHERE posisi_id = ?", (pid,))}
    n = 1
    while n in dipakai:
        n += 1
    return n


def _pastikan_slot_ada(c, pid: int, nos: list[int]) -> None:
    ada = {r["no"] for r in c.execute("SELECT no FROM slot WHERE posisi_id = ?", (pid,))}
    hilang = sorted(set(nos) - ada)
    if hilang:
        raise ValueError("Slot belum ada di posisi ini: " + ", ".join(str(n) for n in hilang))


def _pindahkan_slot(c, pid: int, kid: int, nos: list[int]) -> None:
    for n in nos:
        c.execute("UPDATE slot SET kantong_id = ? WHERE posisi_id = ? AND no = ?", (kid, pid, n))


def buat_kantong(pid: int, nos: list[int]) -> int:
    nos = sorted(set(nos))
    with koneksi() as c:
        _pastikan_slot_ada(c, pid, nos)
        no = _nomor_kantong_kosong(c, pid)
        kid = c.execute("INSERT INTO kantong(posisi_id, no) VALUES(?,?)", (pid, no)).lastrowid
        _pindahkan_slot(c, pid, kid, nos)
        return kid


def ubah_kantong(kid: int, nos: list[int] | None = None, tertutup: bool | None = None) -> bool:
    with koneksi() as c:
        k = c.execute("SELECT posisi_id FROM kantong WHERE id = ?", (kid,)).fetchone()
        if not k:
            return False
        pid = k["posisi_id"]
        if tertutup is not None:
            c.execute("UPDATE kantong SET tertutup = ? WHERE id = ?", (1 if tertutup else 0, kid))
        if nos is not None:
            nos = sorted(set(nos))
            _pastikan_slot_ada(c, pid, nos)
            c.execute("UPDATE slot SET kantong_id = NULL WHERE kantong_id = ?", (kid,))
            _pindahkan_slot(c, pid, kid, nos)
        return True


def hapus_kantong(kid: int) -> bool:
    with koneksi() as c:
        return c.execute("DELETE FROM kantong WHERE id = ?", (kid,)).rowcount > 0


def kantong_otomatis(pid: int, per: int) -> list[int]:
    dibuat = []
    with koneksi() as c:
        bebas = [r["no"] for r in c.execute(
            "SELECT no FROM slot WHERE posisi_id = ? AND kantong_id IS NULL ORDER BY no", (pid,))]
        for i in range(0, len(bebas), per):
            no = _nomor_kantong_kosong(c, pid)
            kid = c.execute("INSERT INTO kantong(posisi_id, no) VALUES(?,?)", (pid, no)).lastrowid
            _pindahkan_slot(c, pid, kid, bebas[i:i + per])
            dibuat.append(kid)
    return dibuat


def simpan_pindaian(pid: int, waktu: float, tipe: str, hasil: dict) -> int:
    with koneksi() as c:
        cur = c.execute(
            "INSERT INTO pindaian(posisi_id, waktu, sumber_tipe, total, tertutup, terisi, kosong, tidak_diketahui,"
            " okupansi, skenario, keyakinan_rata, keyakinan_min, detail, waktu_media, waktu_ket)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                pid, waktu, tipe, hasil["total"], hasil["tertutup"], hasil["terisi"], hasil["kosong"],
                hasil["tidak_diketahui"], hasil["okupansi"], hasil["skenario"], hasil["keyakinan_rata"],
                hasil["keyakinan_min"], json.dumps(hasil), hasil.get("waktu"), hasil.get("waktu_ket"),
            ),
        )
        return cur.lastrowid


def _ringkas_pindaian(r) -> dict:
    d = dict(r)
    d.pop("detail", None)
    return d


def _pola_cari(cari: str | None) -> str | None:
    teks = (cari or "").strip().lower()
    if not teks:
        return None
    aman = teks.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{aman}%"


def _filter_pindaian(
    pid: int | None,
    dari: float | None,
    sampai: float | None,
    sumber: str | None = None,
    skenario: str | None = None,
    cari: str | None = None,
) -> tuple[str, list[Any]]:
    where, args = [], []
    if pid:
        where.append("p.posisi_id = ?")
        args.append(pid)
    if dari is not None:
        where.append("p.waktu >= ?")
        args.append(dari)
    if sampai is not None:
        where.append("p.waktu <= ?")
        args.append(sampai)
    if sumber:
        where.append("p.sumber_tipe = ?")
        args.append(sumber)
    if skenario:
        where.append("p.skenario = ?")
        args.append(skenario)
    pola = _pola_cari(cari)
    if pola:
        where.append(
            "(LOWER(po.nama) LIKE ? ESCAPE '\\' OR LOWER(p.sumber_tipe) LIKE ? ESCAPE '\\' "
            "OR LOWER(p.skenario) LIKE ? ESCAPE '\\' OR LOWER(COALESCE(p.waktu_ket, '')) LIKE ? ESCAPE '\\')"
        )
        args.extend([pola, pola, pola, pola])
    return ("WHERE " + " AND ".join(where)) if where else "", args


def daftar_pindaian(
    pid: int | None,
    dari: float | None,
    sampai: float | None,
    batas: int,
    mulai: int,
    sumber: str | None = None,
    skenario: str | None = None,
    cari: str | None = None,
):
    w, args = _filter_pindaian(pid, dari, sampai, sumber, skenario, cari)
    with koneksi() as c:
        total = c.execute(
            f"SELECT COUNT(*) FROM pindaian p JOIN posisi po ON po.id = p.posisi_id {w}", args
        ).fetchone()[0]
        rows = c.execute(
            f"SELECT p.*, po.nama AS posisi_nama FROM pindaian p JOIN posisi po ON po.id = p.posisi_id "
            f"{w} ORDER BY p.waktu DESC, p.id DESC LIMIT ? OFFSET ?",
            (*args, batas, mulai),
        ).fetchall()
    return total, [_ringkas_pindaian(r) for r in rows]


def semua_pindaian(
    pid: int | None,
    dari: float | None,
    sampai: float | None,
    sumber: str | None = None,
    skenario: str | None = None,
    cari: str | None = None,
) -> list[dict]:
    w, args = _filter_pindaian(pid, dari, sampai, sumber, skenario, cari)
    with koneksi() as c:
        rows = c.execute(
            "SELECT p.id, p.waktu, p.waktu_media, p.waktu_ket, p.sumber_tipe, p.total, p.tertutup, p.terisi, p.kosong, "
            "p.tidak_diketahui, p.okupansi, p.skenario, p.keyakinan_rata, p.keyakinan_min, p.detail, "
            f"po.nama AS posisi_nama FROM pindaian p JOIN posisi po ON po.id = p.posisi_id {w} "
            "ORDER BY p.waktu, p.id",
            args,
        ).fetchall()
    hasil = []
    for r in rows:
        d = dict(r)
        d["mode"] = json.loads(d.pop("detail")).get("mode", "slot_tetap")
        hasil.append(d)
    return hasil


def ambil_pindaian(pindaian_id: int) -> dict | None:
    with koneksi() as c:
        r = c.execute(
            "SELECT p.*, po.nama AS posisi_nama FROM pindaian p JOIN posisi po ON po.id = p.posisi_id WHERE p.id = ?",
            (pindaian_id,),
        ).fetchone()
        if not r:
            return None
        d = dict(r)
        d["detail"] = json.loads(d["detail"])
        return d


def pindaian_terakhir(pid: int) -> dict | None:
    with koneksi() as c:
        r = c.execute("SELECT id, waktu, detail FROM pindaian WHERE posisi_id = ? ORDER BY waktu DESC, id DESC LIMIT 1",
                      (pid,)).fetchone()
        if not r:
            return None
        return {"id": r["id"], "waktu": r["waktu"], "hasil": json.loads(r["detail"])}


def seri_okupansi(sejak: float, maks_titik: int = 600) -> dict[int, list[list[float]]]:
    with koneksi() as c:
        rows = c.execute(
            "SELECT posisi_id, waktu, okupansi FROM pindaian WHERE waktu >= ? AND sumber_tipe IN ('video','kamera') "
            "AND okupansi IS NOT NULL ORDER BY waktu", (sejak,)).fetchall()
    seri: dict[int, list[list[float]]] = {}
    for r in rows:
        seri.setdefault(r["posisi_id"], []).append([r["waktu"], r["okupansi"]])
    for pid, titik in seri.items():
        if len(titik) > maks_titik:
            langkah = -(-len(titik) // maks_titik)
            seri[pid] = titik[::langkah] + ([titik[-1]] if (len(titik) - 1) % langkah else [])
    return seri


def status_terakhir(pid: int) -> dict[int, str]:
    with koneksi() as c:
        rows = c.execute(
            "SELECT p.slot_no, p.status FROM perubahan_slot p JOIN ("
            "SELECT slot_no, MAX(id) AS mid FROM perubahan_slot WHERE posisi_id = ? GROUP BY slot_no) m "
            "ON p.id = m.mid", (pid,)).fetchall()
        return {r["slot_no"]: r["status"] for r in rows}


def simpan_perubahan(pid: int, items: list[tuple]) -> None:
    if not items:
        return
    with koneksi() as c:
        c.executemany(
            "INSERT INTO perubahan_slot(posisi_id, slot_no, waktu, status, keyakinan, sebelumnya) VALUES(?,?,?,?,?,?)",
            [(pid, *it) for it in items],
        )


def daftar_perubahan(
    pid: int | None,
    slot_no: int | None,
    batas: int,
    mulai: int,
    status: str | None = None,
    dari: float | None = None,
    sampai: float | None = None,
    cari: str | None = None,
):
    where, args = [], []
    if pid:
        where.append("p.posisi_id = ?")
        args.append(pid)
    if slot_no is not None:
        where.append("p.slot_no = ?")
        args.append(slot_no)
    if status:
        where.append("p.status = ?")
        args.append(status)
    if dari is not None:
        where.append("p.waktu >= ?")
        args.append(dari)
    if sampai is not None:
        where.append("p.waktu <= ?")
        args.append(sampai)
    pola = _pola_cari(cari)
    if pola:
        where.append(
            "(LOWER(po.nama) LIKE ? ESCAPE '\\' OR CAST(p.slot_no AS TEXT) LIKE ? ESCAPE '\\' "
            "OR LOWER(p.status) LIKE ? ESCAPE '\\' OR LOWER(COALESCE(p.sebelumnya, '')) LIKE ? ESCAPE '\\')"
        )
        args.extend([pola, pola, pola, pola])
    w = ("WHERE " + " AND ".join(where)) if where else ""
    with koneksi() as c:
        total = c.execute(
            f"SELECT COUNT(*) FROM perubahan_slot p JOIN posisi po ON po.id = p.posisi_id {w}", args
        ).fetchone()[0]
        rows = c.execute(
            f"SELECT p.id, p.posisi_id, po.nama AS posisi_nama, p.slot_no, p.waktu, p.status, p.keyakinan, p.sebelumnya "
            f"FROM perubahan_slot p JOIN posisi po ON po.id = p.posisi_id {w} ORDER BY p.id DESC LIMIT ? OFFSET ?",
            (*args, batas, mulai),
        ).fetchall()
    return total, [dict(r) for r in rows]


def hapus_historis(pid: int | None) -> None:
    with koneksi() as c:
        if pid:
            c.execute("DELETE FROM pindaian WHERE posisi_id = ?", (pid,))
            c.execute("DELETE FROM perubahan_slot WHERE posisi_id = ?", (pid,))
        else:
            c.execute("DELETE FROM pindaian")
            c.execute("DELETE FROM perubahan_slot")