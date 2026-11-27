from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
import threading
import time

ITERASI = 600_000
POLA_NAMA = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
SANDI_MIN = 8
SANDI_MAKS = 128


def periksa_kredensial(nama: str, sandi: str) -> str | None:
    if not POLA_NAMA.match(nama or ""):
        return "Nama pengguna 3-32 karakter: huruf, angka, titik, garis bawah, atau strip."
    if len(sandi or "") < SANDI_MIN:
        return f"Kata sandi minimal {SANDI_MIN} karakter."
    if len(sandi) > SANDI_MAKS:
        return f"Kata sandi maksimal {SANDI_MAKS} karakter."
    return None


def hash_sandi(sandi: str, iterasi: int = ITERASI) -> str:
    garam = os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", sandi.encode("utf-8"), garam, iterasi)
    return "pbkdf2_sha256${}${}${}".format(
        iterasi, base64.b64encode(garam).decode(), base64.b64encode(h).decode())


def cek_sandi(sandi: str, tersimpan: str) -> bool:
    try:
        algo, iterasi, garam, h = tersimpan.split("$")
        if algo != "pbkdf2_sha256":
            return False
        asli = base64.b64decode(h)
        hitung = hashlib.pbkdf2_hmac("sha256", sandi.encode("utf-8"), base64.b64decode(garam), int(iterasi))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(asli, hitung)


_HASH_PALSU = hash_sandi(secrets.token_hex(8))


def cek_sandi_palsu(sandi: str) -> None:
    cek_sandi(sandi, _HASH_PALSU)


class PembatasMasuk:
    def __init__(self, maks: int = 5, jendela: float = 300.0, selang_bersih: float = 60.0):
        self.maks, self.jendela, self.selang_bersih = maks, jendela, selang_bersih
        self._gagal: dict[tuple[str, str], list[float]] = {}
        self._kunci = threading.Lock()
        self._bersih_terakhir = time.time()

    def _sapu(self, sekarang: float) -> None:
        if sekarang - self._bersih_terakhir < self.selang_bersih:
            return
        self._bersih_terakhir = sekarang
        for kunci in list(self._gagal):
            sisa = [t for t in self._gagal[kunci] if sekarang - t < self.jendela]
            if sisa:
                self._gagal[kunci] = sisa
            else:
                del self._gagal[kunci]

    def terkunci(self, alamat: str, nama: str) -> float:
        kunci, sekarang = (alamat, nama.lower()), time.time()
        with self._kunci:
            self._sapu(sekarang)
            percobaan = [t for t in self._gagal.get(kunci, []) if sekarang - t < self.jendela]
            if percobaan:
                self._gagal[kunci] = percobaan
            else:
                self._gagal.pop(kunci, None)
            if len(percobaan) >= self.maks:
                return max(0.0, self.jendela - (sekarang - percobaan[0]))
        return 0.0

    def catat_gagal(self, alamat: str, nama: str) -> None:
        sekarang = time.time()
        with self._kunci:
            self._sapu(sekarang)
            self._gagal.setdefault((alamat, nama.lower()), []).append(sekarang)

    def reset(self, alamat: str, nama: str) -> None:
        with self._kunci:
            self._gagal.pop((alamat, nama.lower()), None)

    def jumlah_entri(self) -> int:
        with self._kunci:
            return len(self._gagal)


def kunci_sesi(path) -> str:
    if path.exists():
        return path.read_text().strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    k = secrets.token_hex(32)
    path.write_text(k)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return k
