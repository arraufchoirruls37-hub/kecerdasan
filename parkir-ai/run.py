from __future__ import annotations

import argparse
import getpass
import sys
import time

from app import auth, config, db


def buat_pengguna(nama: str) -> int:
    db.init_db()
    sandi = getpass.getpass("Kata sandi: ")
    if sandi != getpass.getpass("Ulangi kata sandi: "):
        print("Kata sandi tidak sama.")
        return 1
    galat = auth.periksa_kredensial(nama, sandi)
    if galat:
        print(galat)
        return 1
    try:
        db.tambah_pengguna(nama, auth.hash_sandi(sandi), time.time())
    except ValueError as e:
        print(e)
        return 1
    print(f"Pengguna {nama} dibuat.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Parkir AI")
    ap.add_argument("--buat-pengguna", metavar="NAMA")
    ap.add_argument("--host", default=config.HOST)
    ap.add_argument("--port", type=int, default=config.PORT)
    a = ap.parse_args()
    if a.buat_pengguna:
        return buat_pengguna(a.buat_pengguna)

    import uvicorn

    print(f"Dasbor: http://{a.host}:{a.port}  (Ctrl+C untuk berhenti)")
    uvicorn.run("app.main:create_app", factory=True, host=a.host, port=a.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
