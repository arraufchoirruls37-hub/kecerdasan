
"use strict";
const P = { halaman: {}, S: { posisi: [], model: null, pengguna: null }, tick: [], onKeluar: null };

function tambah(e, anak) {
  for (const k of anak.flat(Infinity)) {
    if (k == null || k === false) continue;
    e.append(k.nodeType ? k : document.createTextNode(String(k)));
  }
}
function h(tag, a, ...anak) {
  const e = document.createElement(tag);
  if (a) for (const [k, v] of Object.entries(a)) {
    if (v == null || v === false) continue;
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "style" && typeof v === "object") Object.assign(e.style, v);
    else if (v === true) e.setAttribute(k, "");
    else e.setAttribute(k, v);
  }
  tambah(e, anak);
  return e;
}

(function () {
  const asli = Element.prototype.replaceChildren;
  Element.prototype.replaceChildren = function (...anak) {
    asli.call(this, ...anak.flat(Infinity).filter((k) => k != null && k !== false).map((k) => (k.nodeType ? k : document.createTextNode(String(k)))));
  };
})();
function kosongkan(e) { while (e.firstChild) e.removeChild(e.firstChild); return e; }

const IKON = {
  dasbor: "M3 3h7v7H3zM14 3h7v7h-7zM14 14h7v7h-7zM3 14h7v7H3z",
  historis: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7v5l3 2",
  kantong: "M4 20V8l8-4 8 4v12M9 20v-6h6v6",
  posisi: "M4 7h3l2-2h6l2 2h3v12H4zM12 17a4 4 0 1 0 0-8 4 4 0 0 0 0 8z",
  studio: "M4 20l4-1 11-11-3-3L5 16zM14 6l3 3",
};
function ikon(nama) {
  const NS = "http://www.w3.org/2000/svg";
  const s = document.createElementNS(NS, "svg");
  s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("fill", "none"); s.setAttribute("stroke", "currentColor");
  s.setAttribute("stroke-width", "2"); s.setAttribute("stroke-linecap", "round"); s.setAttribute("stroke-linejoin", "round");
  s.setAttribute("aria-hidden", "true");
  const p = document.createElementNS(NS, "path"); p.setAttribute("d", IKON[nama]); s.appendChild(p);
  return s;
}

async function api(metode, url, badan) {
  const o = { method: metode, headers: {}, credentials: "same-origin" };
  if (badan !== undefined) { o.headers["Content-Type"] = "application/json"; o.body = JSON.stringify(badan); }
  const r = await fetch(url, o);
  const t = await r.text();
  let d = null;
  try { d = t ? JSON.parse(t) : null; } catch (_) { d = null; }
  if (!r.ok) {
    if (r.status === 401 && !url.startsWith("/api/masuk") && P.onKeluar) P.onKeluar();
    let m = `Galat ${r.status}`;
    if (d && typeof d.detail === "string") m = d.detail;
    else if (d && Array.isArray(d.detail) && d.detail[0]) m = "Isian tidak valid: " + (d.detail[0].msg || "periksa kembali.");
    const e = new Error(m); e.status = r.status; throw e;
  }
  return d;
}

function unggah(url, berkas, saatProgres) {
  return new Promise((ok, gagal) => {
    const x = new XMLHttpRequest();
    x.open("POST", url);
    x.upload.onprogress = (e) => { if (e.lengthComputable && saatProgres) saatProgres(e.loaded / e.total); };
    x.onerror = () => gagal(new Error("Koneksi terputus saat mengunggah."));
    x.onload = () => {
      let d = null; try { d = JSON.parse(x.responseText); } catch (_) { d = null; }
      if (x.status >= 200 && x.status < 300) ok(d);
      else gagal(new Error(d && typeof d.detail === "string" ? d.detail : `Galat ${x.status}`));
    };
    const f = new FormData(); f.append("berkas", berkas);
    x.send(f);
  });
}

const HARI = ["Minggu", "Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu"];
const BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"];
const dua = (n) => String(n).padStart(2, "0");
function zona(d) {
  const o = -d.getTimezoneOffset() / 60;
  return o === 7 ? "WIB" : o === 8 ? "WITA" : o === 9 ? "WIT" : "UTC" + (o >= 0 ? "+" : "") + o;
}
function waktuPecah(epoch) {
  const d = new Date(epoch * 1000);
  return { hari: HARI[d.getDay()], tanggal: `${d.getDate()} ${BULAN[d.getMonth()]} ${d.getFullYear()}`,
           jam: `${dua(d.getHours())}:${dua(d.getMinutes())}:${dua(d.getSeconds())}`, zona: zona(d) };
}
function waktuLengkap(epoch) {
  if (epoch == null) return "Belum ada pindaian";
  const w = waktuPecah(epoch);
  return `${w.hari}, ${w.tanggal} ${w.jam} ${w.zona}`;
}
function waktuKet(epoch, ket) { return waktuLengkap(epoch) + (ket ? ` (${ket})` : ""); }
const persen = (v, d = 1) => (v == null ? "–" : `${Number(v).toFixed(d)}%`);
const yakin = (v) => (v == null ? "–" : `${(v * 100).toFixed(1)}%`);
const NAMA_SKENARIO = { sepi: "Sepi", sedang: "Sedang", padat: "Padat", penuh: "Penuh", tanpa_data: "Belum ada data" };
const NAMA_STATUS = { terisi: "terisi", kosong: "kosong", tidak_diketahui: "tidak diketahui" };
const chipSkenario = (s) => h("span", { class: "skenario " + (s || "tanpa_data") }, NAMA_SKENARIO[s] || "Belum ada data");

let kotakToast = null;
function toast(teks, galat) {
  if (!kotakToast) { kotakToast = h("div", { class: "toast", role: "status", "aria-live": "polite" }); document.body.append(kotakToast); }
  const e = h("div", { class: galat ? "galat" : "" }, teks);
  kotakToast.append(e);
  setTimeout(() => e.remove(), galat ? 7000 : 3500);
}
const galatKe = (e) => toast(e && e.message ? e.message : String(e), true);

function titikDalam(poli, x, y) {
  let d = false;
  for (let i = 0, j = poli.length - 1; i < poli.length; j = i++) {
    const [xi, yi] = poli[i], [xj, yj] = poli[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) d = !d;
  }
  return d;
}
function cembung(p) {
  let tanda = 0;
  for (let i = 0; i < p.length; i++) {
    const a = p[i], b = p[(i + 1) % p.length], c = p[(i + 2) % p.length];
    const z = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]);
    if (Math.abs(z) < 1e-9) continue;
    const t = z > 0 ? 1 : -1;
    if (tanda && t !== tanda) return false;
    tanda = t;
  }
  return tanda !== 0;
}
const jepit = (v) => Math.min(1, Math.max(0, v));
const pusat = (p) => [p.reduce((a, q) => a + q[0], 0) / p.length, p.reduce((a, q) => a + q[1], 0) / p.length];
const kotakKePoli = (k) => [[k[0], k[1]], [k[2], k[1]], [k[2], k[3]], [k[0], k[3]]];
const kodeSlot = (no) => "S-" + String(no).padStart(2, "0");
function luasPoli(p) {
  let a = 0;
  for (let i = 0; i < p.length; i++) { const [x1, y1] = p[i], [x2, y2] = p[(i + 1) % p.length]; a += x1 * y2 - x2 * y1; }
  return Math.abs(a) / 2;
}
function putaranPenuh(p) {
  let t = 0;
  for (let i = 0; i < p.length; i++) {
    const a = p[i], b = p[(i + 1) % p.length], c = p[(i + 2) % p.length];
    const v1 = [b[0] - a[0], b[1] - a[1]], v2 = [c[0] - b[0], c[1] - b[1]];
    t += Math.atan2(v1[0] * v2[1] - v1[1] * v2[0], v1[0] * v2[0] + v1[1] * v2[1]);
  }
  return Math.abs(Math.abs(t) - 2 * Math.PI) < 1e-3;
}
function galatPoli(p) {
  if (p.length < 3 || p.length > 8) return "Slot harus memiliki 3 sampai 8 titik.";
  if (luasPoli(p) < 1e-5) return "Slot terlalu kecil.";
  if (!cembung(p)) return "Bentuk slot harus cembung (tidak boleh menyilang atau menekuk ke dalam).";
  if (!putaranPenuh(p)) return "Sisi slot tidak boleh berpotongan sendiri.";
  return null;
}
function nomorBebas(daftar) {
  const dipakai = new Set(daftar.map((s) => s.no));
  let n = 1; while (dipakai.has(n)) n++;
  return n;
}

function SlotCanvas(opsi) {
  const st = { slot: [], kotak: [], pilih: null, mode: "lihat", titik: [], seret: null, pratinjau: null, kursor: null };
  const img = h("img", { alt: "Bingkai acuan posisi parkir", draggable: "false" });
  const cv = h("canvas", { "aria-label": "Kanvas slot parkir", tabindex: "0" });
  const akar = h("div", { class: "kanvas" }, img, cv);
  const ctx = cv.getContext("2d");

  function ukur() {
    const w = img.clientWidth, hh = img.clientHeight, dpr = window.devicePixelRatio || 1;
    if (!w || !hh) return;
    cv.width = Math.round(w * dpr); cv.height = Math.round(hh * dpr);
    gambar();
  }
  new ResizeObserver(ukur).observe(akar);
  img.addEventListener("load", ukur);

  function jalur(poli, W, H) {
    ctx.beginPath();
    poli.forEach(([x, y], i) => (i ? ctx.lineTo(x * W, y * H) : ctx.moveTo(x * W, y * H)));
    ctx.closePath();
  }
  function gambar() {
    const W = cv.width, H = cv.height;
    ctx.clearRect(0, 0, W, H);
    if (!W) return;
    const u = Math.max(1, W / 900);
    for (const s of st.slot) {
      const w = opsi.warna ? opsi.warna(s, s.no === st.pilih) : { isi: "rgba(244,194,13,.25)", garis: "#f4c20d" };
      jalur(s.poli, W, H);
      ctx.fillStyle = w.isi; ctx.fill();
      if (w.hatch) {
        ctx.save(); ctx.clip(); ctx.strokeStyle = "rgba(244,194,13,.9)"; ctx.lineWidth = 3 * u;
        for (let k = -H; k < W + H; k += 14 * u) { ctx.beginPath(); ctx.moveTo(k, 0); ctx.lineTo(k + H, H); ctx.stroke(); }
        ctx.restore();
      }
      jalur(s.poli, W, H);
      ctx.lineWidth = (w.tebal || 2) * u; ctx.strokeStyle = w.garis;
      ctx.setLineDash(w.garis_putus ? [6 * u, 4 * u] : []); ctx.stroke(); ctx.setLineDash([]);
      const [cx, cy] = pusat(s.poli);
      ctx.font = `${Math.round(15 * u)}px "Saira Stencil One", Arial Narrow, sans-serif`;
      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.lineWidth = 4 * u; ctx.strokeStyle = "rgba(0,0,0,.75)"; ctx.strokeText(kodeSlot(s.no), cx * W, cy * H);
      ctx.fillStyle = "#fff"; ctx.fillText(kodeSlot(s.no), cx * W, cy * H);
    }
    for (const k of st.kotak) {
      const [x1, y1, x2, y2] = k.kotak;
      ctx.lineWidth = 2 * u; ctx.strokeStyle = k.tipe === "slot" ? "#5aa2ff" : "#ff9f1c";
      ctx.setLineDash([7 * u, 4 * u]); ctx.strokeRect(x1 * W, y1 * H, (x2 - x1) * W, (y2 - y1) * H); ctx.setLineDash([]);
      ctx.font = `${Math.round(11 * u)}px "Plus Jakarta Sans", sans-serif`; ctx.textAlign = "left"; ctx.textBaseline = "bottom";
      const t = `${k.kelas} ${(k.conf * 100).toFixed(0)}%`;
      ctx.fillStyle = "rgba(0,0,0,.7)"; ctx.fillRect(x1 * W, y1 * H - 15 * u, ctx.measureText(t).width + 8 * u, 15 * u);
      ctx.fillStyle = "#fff"; ctx.fillText(t, x1 * W + 4 * u, y1 * H - 1 * u);
    }
    if (st.mode === "pilih" && st.pilih != null) {
      const s = st.slot.find((q) => q.no === st.pilih);
      if (s) for (const [x, y] of s.poli) { ctx.beginPath(); ctx.arc(x * W, y * H, 6 * u, 0, 7); ctx.fillStyle = "#fff"; ctx.fill(); ctx.lineWidth = 2.5 * u; ctx.strokeStyle = "#0a5bb5"; ctx.stroke(); }
    }
    if (st.pratinjau) { jalur(st.pratinjau, W, H); ctx.setLineDash([6 * u, 4 * u]); ctx.lineWidth = 2.5 * u; ctx.strokeStyle = "#fff"; ctx.stroke(); ctx.setLineDash([]); }
    if ((st.mode === "kuad" || st.mode === "poligon") && st.titik.length) {
      ctx.lineWidth = 2.5 * u; ctx.strokeStyle = "#f4c20d"; ctx.beginPath();
      st.titik.forEach(([x, y], i) => (i ? ctx.lineTo(x * W, y * H) : ctx.moveTo(x * W, y * H)));
      if (st.kursor) ctx.lineTo(st.kursor[0] * W, st.kursor[1] * H);
      ctx.stroke();
      for (const [x, y] of st.titik) { ctx.beginPath(); ctx.arc(x * W, y * H, 5 * u, 0, 7); ctx.fillStyle = "#f4c20d"; ctx.fill(); }
    }
  }
  const posisiPtr = (e) => {
    const r = cv.getBoundingClientRect();
    return [jepit((e.clientX - r.left) / r.width), jepit((e.clientY - r.top) / r.height), r];
  };
  const hitSlot = (x, y) => { for (let i = st.slot.length - 1; i >= 0; i--) if (titikDalam(st.slot[i].poli, x, y)) return st.slot[i]; return null; };
  function selesaiPoligon() {
    const p = st.titik; st.titik = []; st.kursor = null;
    if (p.length < 3) { tolak("Slot membutuhkan minimal 3 titik."); gambar(); return; }
    slotBaru(p);
  }
  function tolak(teks) { if (opsi.onGalat) opsi.onGalat(teks); }
  function slotBaru(poli) {
    if (st.slot.length >= 2000) return tolak("Jumlah slot maksimum 2000.");
    const g = galatPoli(poli);
    if (g) return tolak(g);
    const no = opsi.noBaru ? opsi.noBaru(st.slot) : nomorBebas(st.slot);
    st.slot.push({ no, poli }); st.pilih = no;
    gambar(); if (opsi.onUbah) opsi.onUbah();
  }

  cv.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 && e.pointerType === "mouse") return;
    const [x, y, r] = posisiPtr(e);
    if (st.mode === "kantong") { const s = hitSlot(x, y); if (s && opsi.onPilih) opsi.onPilih(s.no); return; }
    if (st.mode === "persegi") { cv.setPointerCapture(e.pointerId); st.seret = { tipe: "persegi", x, y }; return; }
    if (st.mode === "kuad") {
      st.titik.push([x, y]);
      if (st.titik.length === 4) { const p = st.titik; st.titik = []; st.kursor = null; slotBaru(p); } else gambar();
      return;
    }
    if (st.mode === "poligon") {
      cv.focus();
      st.titik.push([x, y]);
      if (st.titik.length === 8) selesaiPoligon(); else gambar();
      return;
    }
    if (st.mode === "pilih") {
      const s = st.slot.find((q) => q.no === st.pilih);
      if (s) {
        const i = s.poli.findIndex(([px, py]) => Math.hypot((px - x) * r.width, (py - y) * r.height) < 14);
        if (i >= 0) { cv.setPointerCapture(e.pointerId); st.seret = { tipe: "titik", s, i, asal: s.poli.map((q) => q.slice()) }; return; }
      }
      const k = hitSlot(x, y);
      st.pilih = k ? k.no : null;
      if (k) { cv.setPointerCapture(e.pointerId); st.seret = { tipe: "geser", s: k, x, y, asal: k.poli.map((q) => q.slice()) }; }
      gambar(); if (opsi.onPilih) opsi.onPilih(st.pilih);
    }
  });
  cv.addEventListener("pointermove", (e) => {
    const [x, y] = posisiPtr(e);
    const d = st.seret;
    if (st.mode === "kuad" || st.mode === "poligon") { st.kursor = [x, y]; gambar(); return; }
    if (!d) return;
    if (d.tipe === "persegi") { st.pratinjau = kotakKePoli([Math.min(d.x, x), Math.min(d.y, y), Math.max(d.x, x), Math.max(d.y, y)]); gambar(); }
    else if (d.tipe === "titik") { d.s.poli[d.i] = [x, y]; gambar(); }
    else if (d.tipe === "geser") {
      let dx = x - d.x, dy = y - d.y;
      for (const [px, py] of d.asal) { dx = Math.min(Math.max(dx, -px), 1 - px); dy = Math.min(Math.max(dy, -py), 1 - py); }
      d.s.poli = d.asal.map(([px, py]) => [px + dx, py + dy]); gambar();
    }
  });
  function lepas(e) {
    const d = st.seret; if (!d) return;
    st.seret = null; st.pratinjau = null;
    const [x, y] = posisiPtr(e);
    if (d.tipe === "persegi") {
      const k = [Math.min(d.x, x), Math.min(d.y, y), Math.max(d.x, x), Math.max(d.y, y)];
      if (k[2] - k[0] > 0.008 && k[3] - k[1] > 0.008) slotBaru(kotakKePoli(k)); else gambar();
    } else if (d.tipe === "titik") {
      const g = galatPoli(d.s.poli);
      if (g) { d.s.poli = d.asal; tolak("Perubahan dibatalkan: " + g); gambar(); }
      else if (opsi.onUbah) opsi.onUbah();
    } else if (d.tipe === "geser") {
      if (opsi.onUbah && d.asal.some((q, i) => q[0] !== d.s.poli[i][0] || q[1] !== d.s.poli[i][1])) opsi.onUbah();
    }
  }
  cv.addEventListener("pointerup", lepas);
  cv.addEventListener("dblclick", () => {
    if (st.mode !== "poligon") return;
    if (st.titik.length > 3) st.titik.pop();
    selesaiPoligon();
  });
  cv.addEventListener("pointercancel", () => { const d = st.seret; if (d && d.asal) d.s.poli = d.asal; st.seret = null; st.pratinjau = null; gambar(); });
  cv.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && st.mode === "poligon") { e.preventDefault(); selesaiPoligon(); return; }
    if (e.key === "Escape") { st.titik = []; st.kursor = null; st.seret = null; st.pratinjau = null; gambar(); }
    if ((e.key === "Delete" || e.key === "Backspace") && st.mode === "pilih" && st.pilih != null) { e.preventDefault(); api_.hapus(st.pilih); }
  });

  const api_ = {
    akar,
    atur(src) { if (img.getAttribute("src") !== src) img.src = src; },
    slot(daftar) { st.slot = daftar; if (st.pilih != null && !daftar.some((s) => s.no === st.pilih)) st.pilih = null; gambar(); },
    kotak(k) { st.kotak = k || []; gambar(); },
    mode(m) { st.mode = m; st.titik = []; st.kursor = null; st.seret = null; st.pratinjau = null; cv.style.cursor = m === "lihat" ? "default" : m === "pilih" ? "pointer" : "crosshair"; gambar(); },
    pilih(no) { st.pilih = no; gambar(); },
    terpilih() { return st.pilih; },
    ambil() { return st.slot; },
    tambahPoli(poli) { slotBaru(poli); },
    selesai: selesaiPoligon,
    hapus(no) { st.slot = st.slot.filter((s) => s.no !== no); if (st.pilih === no) st.pilih = null; gambar(); if (opsi.onUbah) opsi.onUbah(); },
    gambar,
  };
  return api_;
}
