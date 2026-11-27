from __future__ import annotations

from . import config, geometry as geo

STATUS = ("terisi", "kosong", "tidak_diketahui")


def kode_slot(no: int) -> str:
    return f"S-{int(no):02d}"


def skenario(okupansi: float | None, batas: dict) -> str:
    if okupansi is None:
        return "tanpa_data"
    if okupansi < batas["sepi"]:
        return "sepi"
    if okupansi < batas["sedang"]:
        return "sedang"
    if okupansi < batas["padat"]:
        return "padat"
    return "penuh"


def _slot_cocok(poli, deteksi_slot: list[dict], ambang: float) -> dict | None:
    terbaik, skor_terbaik = None, ambang
    for d in deteksi_slot:
        skor = geo.kecocokan(poli, d["kotak"])
        if skor < ambang:
            continue
        if terbaik is None or skor > skor_terbaik + 1e-9 or (abs(skor - skor_terbaik) <= 1e-9 and d["conf"] > terbaik["conf"]):
            terbaik, skor_terbaik = d, skor
    return terbaik


def _kendaraan_di_slot(poli, kendaraan: list[dict], param: dict) -> list[dict]:
    ambang = max(config.KENDARAAN_IOU_MIN, param["iou_cocok"] * 0.5)
    hasil = []
    for v in kendaraan:
        x, y = geo.titik_jangkar(v["kotak"], param["jangkar_y"])
        if geo.titik_dalam(poli, x, y) or geo.iou_poligon_kotak(poli, v["kotak"]) >= ambang:
            hasil.append(v)
    return hasil


def status_mentah(slot_px: list[dict], dets: dict, param: dict, metode: str) -> dict[int, dict]:
    pakai = dets.get("pakai", {})
    hasil: dict[int, dict] = {}
    for s in slot_px:
        status, conf, sumber = "tidak_diketahui", None, "-"
        if metode in ("auto", "slot") and pakai.get("slot"):
            d = _slot_cocok(s["poli"], dets["slot"], param["iou_cocok"])
            if d is not None:
                status, conf, sumber = d["kelas"], d["conf"], "slot"
        if sumber == "-" and metode in ("auto", "kendaraan") and pakai.get("kendaraan"):
            kandidat = _kendaraan_di_slot(s["poli"], dets["kendaraan"], param)
            if kandidat:
                v = max(kandidat, key=lambda d: d["conf"])
                status, conf, sumber = "terisi", v["conf"], "kendaraan"
            else:
                status, conf, sumber = "kosong", None, "tanpa-kendaraan"
        hasil[s["no"]] = {"status": status, "conf": conf, "sumber": sumber}
    return hasil


def deteksi_langsung(dets: dict) -> dict:
    petak = dets.get("slot", [])
    kendaraan = dets.get("kendaraan", []) if dets.get("pakai", {}).get("kendaraan") else []
    urutan = geo.urut_spasial([p["kotak"] for p in petak])
    slot_px: list[dict] = []
    final: dict[int, dict] = {}
    for no, idx in enumerate(urutan, 1):
        p = petak[idx]
        status, conf, sumber = p["kelas"], p["conf"], "slot"
        if status == "kosong":
            penimpa = [
                v for v in kendaraan
                if v["conf"] >= config.SILANG_CONF and geo.iou_kotak(p["kotak"], v["kotak"]) >= config.SILANG_IOU
            ]
            if penimpa:
                v = max(penimpa, key=lambda d: d["conf"])
                status, conf, sumber = "terisi", v["conf"], "koreksi-kendaraan"
        slot_px.append({"no": no, "poli": geo.kotak_ke_poligon(p["kotak"]), "kotak": list(p["kotak"]),
                        "kantong": None, "tertutup": False})
        final[no] = {"status": status, "conf": conf, "sumber": sumber}
    luar = []
    for v in kendaraan:
        x, y = geo.titik_jangkar(v["kotak"], 0.5)
        di_dalam = any(
            geo.titik_dalam_kotak(s["kotak"], x, y) or geo.iou_kotak(s["kotak"], v["kotak"]) >= config.SILANG_IOU
            for s in slot_px
        )
        if not di_dalam:
            luar.append(v)
    return {"slot_px": slot_px, "final": final, "kendaraan_luar": luar}


class Penstabil:
    def __init__(self):
        self._s: dict[int, dict] = {}

    def terapkan(self, no: int, baru: dict, stabil: int) -> dict:
        st = self._s.get(no)
        if st is None or stabil <= 1:
            self._s[no] = {"nilai": dict(baru), "kandidat": None, "n": 0}
            return dict(baru)
        if baru["status"] == st["nilai"]["status"]:
            st["nilai"] = dict(baru)
            st["kandidat"], st["n"] = None, 0
        else:
            if st["kandidat"] == baru["status"]:
                st["n"] += 1
            else:
                st["kandidat"], st["n"] = baru["status"], 1
            if st["n"] >= stabil:
                st["nilai"] = dict(baru)
                st["kandidat"], st["n"] = None, 0
        return dict(st["nilai"])

    def reset(self) -> None:
        self._s.clear()


def ringkas(slot_px: list[dict], final: dict[int, dict], kendaraan: dict | None, batas: dict,
            mode: str = "slot_tetap") -> dict:
    total = len(slot_px)
    daftar, per_kantong = [], {}
    n_tutup = n_terisi = n_kosong = n_tidak = 0
    keyakinan = []
    for s in slot_px:
        f = final[s["no"]]
        daftar.append({
            "no": s["no"], "kode": kode_slot(s["no"]), "status": f["status"], "conf": f["conf"],
            "sumber": f["sumber"], "kantong": s["kantong"], "tertutup": s["tertutup"],
        })
        if s["kantong"] is not None:
            k = per_kantong.setdefault(s["kantong"], {
                "no": s["kantong"], "tertutup": s["tertutup"], "total": 0, "terisi": 0, "kosong": 0, "tidak_diketahui": 0})
            k["total"] += 1
            k[f["status"]] += 1
        if s["tertutup"]:
            n_tutup += 1
            continue
        if f["status"] == "terisi":
            n_terisi += 1
        elif f["status"] == "kosong":
            n_kosong += 1
        else:
            n_tidak += 1
        if f["conf"] is not None:
            keyakinan.append(f["conf"])
    diketahui = n_terisi + n_kosong
    okupansi = round(100.0 * n_terisi / diketahui, 1) if diketahui else None
    return {
        "mode": mode,
        "total": total, "tertutup": n_tutup, "aktif": total - n_tutup,
        "terisi": n_terisi, "kosong": n_kosong, "tidak_diketahui": n_tidak,
        "okupansi": okupansi, "skenario": skenario(okupansi, batas),
        "keyakinan_rata": round(sum(keyakinan) / len(keyakinan), 4) if keyakinan else None,
        "keyakinan_min": round(min(keyakinan), 4) if keyakinan else None,
        "slot": daftar,
        "kantong": [per_kantong[k] for k in sorted(per_kantong)],
        "kendaraan": kendaraan,
    }


def hitung_kendaraan(dets: dict) -> dict | None:
    if not dets.get("pakai", {}).get("kendaraan"):
        return None
    hitung = {"mobil": 0, "motor": 0, "truk": 0, "bis": 0}
    for v in dets["kendaraan"]:
        hitung[v["kelas"]] = hitung.get(v["kelas"], 0) + 1
    return hitung
