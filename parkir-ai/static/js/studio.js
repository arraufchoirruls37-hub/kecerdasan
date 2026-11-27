"use strict";

const BANTUAN_ALAT = {
  pilih: "Klik slot untuk memilih. Seret titik sudut untuk mengubah bentuk, seret isi slot untuk menggeser. Delete menghapus slot terpilih.",
  persegi: "Seret di atas gambar untuk membuat slot persegi panjang.",
  kuad: "Klik empat sudut slot secara berurutan. Esc membatalkan.",
  poligon: "Klik 3 sampai 8 titik sudut. Klik dua kali atau tekan Enter untuk menutup bentuk. Esc membatalkan.",
};
const PARAM_FORM = [
  ["conf_slot", "Ambang keyakinan slot", "range", 0.01, 0.99, 0.01, "Deteksi slot dengan keyakinan di bawah angka ini diabaikan."],
  ["conf_kendaraan", "Ambang keyakinan kendaraan", "range", 0.01, 0.99, 0.01, "Kendaraan dengan keyakinan di bawah angka ini diabaikan."],
  ["iou_cocok", "Kecocokan kotak dengan slot", "range", 0.05, 0.95, 0.05, "Seberapa besar kotak deteksi harus menutupi slot buatan Anda."],
  ["jangkar_y", "Titik jangkar kendaraan", "range", 0, 1, 0.05, "0 = tepi atas kotak kendaraan, 1 = tepi bawah. Titik ini harus berada di dalam slot."],
  ["stabil", "Bingkai berturut-turut sebelum status berubah", "number", 1, 30, 1, "Hanya untuk video dan kamera; meredam kedipan."],
  ["max_det", "Deteksi maksimum per bingkai", "number", 10, 3000, 10, ""],
  ["imgsz", "Ukuran masukan model", "number", 320, 2560, 32, "Samakan dengan ukuran saat pelatihan."],
];
const iouKotak = (a, b) => {
  const iw = Math.min(a[2], b[2]) - Math.max(a[0], b[0]), ih = Math.min(a[3], b[3]) - Math.max(a[1], b[1]);
  if (iw <= 0 || ih <= 0) return 0;
  const i = iw * ih;
  return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i);
};
const kotakDariPoli = (p) => [Math.min(...p.map((q) => q[0])), Math.min(...p.map((q) => q[1])), Math.max(...p.map((q) => q[0])), Math.max(...p.map((q) => q[1]))];
const mmss = (d) => `${Math.floor(d / 60)}:${dua(Math.floor(d % 60))}`;

P.halaman.studio = function (akar) {
  let pid = null, tab = "manual", alat = "pilih", dirty = false, info = null, evalMap = null, deteksiAda = null;
  let param = null, sistem = null, berhenti = false;
  const pilihEl = h("div", { class: "tab" }), tabEl = h("div", { class: "segmen", style: { marginBottom: "1rem" } });
  const bar = h("div", { class: "baris", style: { marginBottom: "0.8rem", justifyContent: "space-between" } });
  const badan = h("div"), samping = h("div", { class: "samping" }), bawahKanvas = h("div", { style: { marginTop: "0.8rem" } });

  const kanvas = SlotCanvas({
    warna(s, t) {
      const st = evalMap && evalMap[s.no];
      if (st) {
        const c = { terisi: ["rgba(217,65,43,.38)", "#d9412b"], kosong: ["rgba(31,157,99,.33)", "#1f9d63"], tidak_diketahui: ["rgba(139,147,154,.33)", "#8b939a"] }[st.status];
        return { isi: c[0], garis: c[1], tebal: t ? 4 : 2 };
      }
      return t ? { isi: "rgba(10,91,181,.38)", garis: "#5aa2ff", tebal: 3 } : { isi: "rgba(244,194,13,.22)", garis: "#f4c20d", tebal: 2 };
    },
    onUbah() { dirty = true; evalMap = null; renderBar(); renderSamping(); },
    onPilih() { renderSamping(); },
    onGalat(m) { toast(m, true); },
  });

  akar.append(h("div", { class: "kepala" },
    h("div", null, h("h1", null, "Studio"), h("p", { class: "tipis" }, "Gambar slot parkir di atas foto atau video, atau biarkan AI mendeteksinya.")), P.jamEl()), pilihEl, badan);

  function renderPilih() {
    pilihEl.replaceChildren(...P.S.posisi.map((p) => h("button", { type: "button", "aria-pressed": String(p.id === pid), onclick: () => ganti(p.id) }, `Posisi ${p.nama}`)));
  }
  async function ganti(id) {
    if (dirty && id !== pid && !confirm("Ada perubahan slot yang belum disimpan. Buang perubahan?")) return;
    pid = id; dirty = false; evalMap = null; deteksiAda = null; kanvas.kotak([]); renderPilih();
    const p = P.S.posisi.find((q) => q.id === id);
    if (!p.sumber.tipe) {
      badan.replaceChildren(h("div", { class: "kosongan" }, h("h2", null, `Posisi ${p.nama} belum punya sumber`),
        h("p", null, "Unggah foto atau video, atau pilih kamera, lalu kembali ke Studio."), h("a", { class: "tombol utama", href: "#/posisi" }, "Buka halaman Posisi")));
      return;
    }
    try {
      info = await api("POST", `/api/posisi/${id}/acuan`, { t: 0 });
      const s = await api("GET", `/api/posisi/${id}/slot`);
      param = { ...p.param };
      kanvas.slot(s.map((q) => ({ no: q.no, poli: q.poligon })));
      kanvas.atur(`/api/posisi/${id}/acuan.jpg?v=${Date.now()}`);
    } catch (e) { galatKe(e); return; }
    if (berhenti) return;
    susunHalaman();
  }

  function susunHalaman() {
    tabEl.replaceChildren(...[["manual", "Manual"], ["otomatis", "Otomatis"], ["kalibrasi", "Kalibrasi"]].map(([k, t]) =>
      h("button", { type: "button", "aria-pressed": String(tab === k), onclick: () => { tab = k; susunHalaman(); } }, t)));
    atur();
    badan.replaceChildren(tabEl, bar, h("div", { class: "dua-kolom" }, h("div", null, kanvas.akar, bawahKanvas), samping));
    renderBar(); renderBawah(); renderSamping();
  }
  function atur() {
    kanvas.mode(tab === "manual" ? alat : "lihat");
    if (tab === "manual") kanvas.kotak([]); else kanvas.kotak(deteksiAda ? deteksiAda.kotak : []);
  }

  async function simpan() {
    try {
      const s = await api("PUT", `/api/posisi/${pid}/slot`, { slot: kanvas.ambil().map((q) => ({ no: q.no, poligon: q.poli })) });
      kanvas.slot(s.map((q) => ({ no: q.no, poli: q.poligon }))); dirty = false;
      const p = P.S.posisi.find((q) => q.id === pid); if (p) p.jumlah_slot = s.length;
      toast(`${s.length} slot tersimpan.`); renderBar(); renderSamping();
    } catch (e) { galatKe(e); }
  }
  function renderBar() {
    bar.replaceChildren(
      h("span", null, h("b", null, `${kanvas.ambil().length} slot`), dirty ? h("span", { class: "tipis" }, " · belum disimpan") : h("span", { class: "tipis" }, " · tersimpan")),
      h("div", { class: "baris" },
        h("button", { class: "tombol kecil", disabled: !dirty, onclick: async () => { dirty = false; evalMap = null; await ganti(pid); } }, "Batalkan perubahan"),
        h("button", { class: "tombol utama kecil", disabled: !dirty, onclick: simpan }, "Simpan slot")));
  }
  function renderBawah() {
    const k = [];
    if (info && info.durasi) {
      const sl = h("input", { type: "range", min: 0, max: Math.floor(info.durasi), step: 1, value: 0, "aria-label": "Posisi bingkai dalam video" });
      const lab = h("span", { class: "tipis angka" }, `0:00 / ${mmss(info.durasi)}`);
      sl.addEventListener("input", () => { lab.textContent = `${mmss(+sl.value)} / ${mmss(info.durasi)}`; });
      sl.addEventListener("change", async () => {
        const t = +sl.value;
        const kandidat = [...new Set([t, ...[0.5, 1, 2, 3, 5].map((d) => Math.max(0, t - d))])];
        let galatAkhir = null;
        for (const c of kandidat) {
          try {
            await api("POST", `/api/posisi/${pid}/acuan`, { t: c });
            kanvas.atur(`/api/posisi/${pid}/acuan.jpg?v=${Date.now()}`);
            if (c !== t) {
              sl.value = Math.floor(c); lab.textContent = `${mmss(c)} / ${mmss(info.durasi)}`;
              toast(`Bingkai pada ${mmss(t)} tidak terbaca. Dipakai bingkai pada ${mmss(c)}.`);
            }
            return;
          } catch (e) { galatAkhir = e; }
        }
        galatKe(galatAkhir);
      });
      k.push(h("div", { class: "kolom" }, h("label", null, "Pilih bingkai video sebagai acuan"), sl, lab));
    }
    const p = P.S.posisi.find((q) => q.id === pid);
    if (p && p.sumber.tipe === "kamera") k.push(h("button", { class: "tombol kecil", onclick: async () => {
      try { await api("POST", `/api/posisi/${pid}/acuan`, { t: 0 }); kanvas.atur(`/api/posisi/${pid}/acuan.jpg?v=${Date.now()}`); } catch (e) { galatKe(e); }
    } }, "Ambil bingkai baru dari kamera"));
    bawahKanvas.replaceChildren(...k);
  }

  function renderSamping() {
    if (tab === "manual") return samping.replaceChildren(...panelManual());
    if (tab === "otomatis") return samping.replaceChildren(...panelOtomatis());
    return samping.replaceChildren(...panelKalibrasi());
  }
  function panelManual() {
    const terpilih = kanvas.terpilih();
    const s = kanvas.ambil().find((q) => q.no === terpilih);
    const no = h("input", { type: "number", min: 1, max: 9999, value: s ? s.no : "", "aria-label": "Nomor slot terpilih", style: { width: "7rem" } });
    no.addEventListener("change", () => {
      const v = Math.round(+no.value);
      if (!(v >= 1 && v <= 9999) || kanvas.ambil().some((q) => q !== s && q.no === v)) { toast("Nomor harus 1–9999 dan belum dipakai slot lain.", true); no.value = s.no; return; }
      s.no = v; kanvas.pilih(v); kanvas.gambar(); dirty = true; evalMap = null; renderBar();
    });
    return [
      h("div", { class: "panel", style: { display: "grid", gap: "0.8rem" } },
        h("h3", null, "Alat"),
        h("div", { class: "segmen" }, [["pilih", "Pilih"], ["persegi", "Kotak"], ["kuad", "4 titik"], ["poligon", "3–8 titik"]].map(([k, t]) =>
          h("button", { type: "button", "aria-pressed": String(alat === k), onclick: () => { alat = k; kanvas.mode(alat); renderSamping(); } }, t))),
        h("p", { class: "tipis" }, BANTUAN_ALAT[alat]),
        alat === "poligon" ? h("button", { class: "tombol kecil", onclick: () => kanvas.selesai() }, "Tutup bentuk") : null),
      h("div", { class: "panel", style: { display: "grid", gap: "0.7rem" } },
        h("h3", null, s ? `Slot ${kodeSlot(s.no)}` : "Slot terpilih"),
        s ? h("div", { class: "baris" }, h("label", null, "Nomor"), no,
          h("button", { class: "tombol kecil bahaya", onclick: () => kanvas.hapus(s.no) }, "Hapus slot"))
          : h("p", { class: "tipis" }, "Belum ada slot terpilih. Pakai alat Pilih lalu klik sebuah slot."),
        h("button", { class: "tombol kecil bahaya", disabled: !kanvas.ambil().length, onclick: () => {
          if (confirm(`Hapus semua ${kanvas.ambil().length} slot di gambar ini? Perubahan baru berlaku setelah Anda menyimpan.`)) { kanvas.slot([]); dirty = true; evalMap = null; renderBar(); renderSamping(); }
        } }, "Hapus semua slot")),
    ];
  }

  async function jalankanDeteksi(paramUji) {
    try {
      const d = await api("POST", `/api/posisi/${pid}/deteksi`, { param: paramUji });
      deteksiAda = { ...d, kotak: [...d.slot.map((k) => ({ ...k, tipe: "slot" })), ...d.kendaraan.map((k) => ({ ...k, tipe: "kendaraan" }))] };
      evalMap = null;
      if (d.evaluasi && d.evaluasi.slot) { evalMap = {}; for (const s of d.evaluasi.slot) evalMap[s.no] = s; }
      atur(); renderSamping();
    } catch (e) { galatKe(e); }
  }
  function ringkasDeteksi() {
    const d = deteksiAda; if (!d) return null;
    const e = d.evaluasi;
    return h("div", { class: "panel", style: { display: "grid", gap: "0.5rem" } },
      h("h3", null, "Hasil deteksi"),
      h("p", null, `${d.slot.length} kotak slot, ${d.kendaraan.length} kendaraan · ${Math.round(d.ms)} ms · bingkai ${d.lebar}×${d.tinggi}`),
      e && e.total ? h("p", null, `Pada ${e.total} slot tersimpan: ${e.terisi} terisi, ${e.kosong} kosong, okupansi ${persen(e.okupansi)} `, chipSkenario(e.skenario)) : h("p", { class: "tipis" }, "Belum ada slot tersimpan untuk dinilai."),
      e && e.keyakinan_rata != null ? h("p", { class: "tipis" }, `Keyakinan rata-rata ${yakin(e.keyakinan_rata)}, terendah ${yakin(e.keyakinan_min)}.`) : null,
      ...d.pesan.map((t) => h("div", { class: "pesan" }, t)));
  }

  function panelOtomatis() {
    const d = deteksiAda;
    const jadikan = (kotakList) => {
      const ada = kanvas.ambil().map((s) => kotakDariPoli(s.poli));
      let baru = 0, lewat = 0;
      for (const k of kotakList) {
        if (ada.some((b) => iouKotak(b, k.kotak) > 0.5)) { lewat++; continue; }
        const n = kanvas.ambil().length;
        kanvas.tambahPoli(kotakKePoli(k.kotak));
        if (kanvas.ambil().length > n) { baru++; ada.push(k.kotak); }
      }
      if (lewat) toast(`${lewat} kotak dilewati karena sudah ada slot di tempat yang sama.`);
      if (baru) toast(`${baru} slot ditambahkan. Simpan jika sudah sesuai.`);
    };
    const daftar = d ? d.slot : [];
    return [
      h("div", { class: "panel", style: { display: "grid", gap: "0.7rem" } },
        h("h3", null, "Deteksi otomatis"),
        h("p", { class: "tipis" }, "AI mencari slot dan kendaraan pada bingkai ini. Hasilnya berupa kotak: biru untuk slot, oranye untuk kendaraan. Jadikan kotak sebagai slot, lalu rapikan di tab Manual."),
        h("button", { class: "tombol utama", onclick: () => jalankanDeteksi({}) }, "Deteksi sekarang")),
      ringkasDeteksi(),
      d && daftar.length ? h("div", { class: "panel", style: { display: "grid", gap: "0.6rem" } },
        h("button", { class: "tombol", onclick: () => jadikan(d.kotak.filter((k) => k.tipe === "slot")) }, `Jadikan semua ${daftar.length} kotak slot sebagai slot`),
        h("div", { style: { maxHeight: "16rem", overflowY: "auto" } }, h("table", { class: "tabel" }, h("tbody", null, d.kotak.filter((k) => k.tipe === "slot").map((k, i) =>
          h("tr", null, h("td", null, `${k.kelas} ${yakin(k.conf)}`), h("td", { style: { textAlign: "right" } }, h("button", { class: "tombol kecil", onclick: () => jadikan([k]) }, "Jadikan slot")))))))) : null,
    ].filter(Boolean);
  }

  function panelKalibrasi() {
    if (!sistem) { api("GET", "/api/sistem").then((s) => { sistem = s; if (!berhenti && tab === "kalibrasi") renderSamping(); }).catch(galatKe); return [h("p", { class: "tipis" }, "Memuat pengaturan…")]; }
    const nilai = {};
    const bidang = PARAM_FORM.map(([k, judul, tipe, mn, mx, st, bantu]) => {
      const out = h("span", { class: "angka" }, String(param[k]));
      const el = h("input", { type: tipe, min: mn, max: mx, step: st, value: param[k], "aria-label": judul });
      el.addEventListener("input", () => { nilai[k] = +el.value; out.textContent = el.value; });
      nilai[k] = +param[k];
      return h("div", { class: "kolom" }, h("label", null, judul, " ", out), el, bantu ? h("span", { class: "tipis" }, bantu) : null);
    });
    const metode = h("select", { "aria-label": "Metode deteksi" }, [["auto", "Otomatis (model slot, dilengkapi model kendaraan)"], ["slot", "Hanya model slot"], ["kendaraan", "Hanya model kendaraan"]].map(([v, t]) => h("option", { value: v, selected: param.metode === v }, t)));
    const ambilParam = () => ({ metode: metode.value, ...nilai });
    const b = sistem.setelan.batas_skenario;
    const bs = { sepi: h("input", { type: "number", min: 1, max: 100, step: 1, value: b.sepi }), sedang: h("input", { type: "number", min: 1, max: 100, step: 1, value: b.sedang }), padat: h("input", { type: "number", min: 1, max: 100, step: 1, value: b.padat }) };
    const intv = h("input", { type: "number", min: 1, max: 3600, step: 1, value: sistem.setelan.interval_simpan });
    const m = sistem.model || {};
    return [
      h("div", { class: "panel", style: { display: "grid", gap: "0.9rem" } },
        h("h3", null, "Parameter deteksi posisi ini"),
        h("div", { class: "kolom" }, h("label", null, "Metode"), metode), ...bidang,
        dirty ? h("div", { class: "pesan" }, "Simpan slot dulu supaya perubahan slot ikut diuji.") : null,
        h("div", { class: "baris" },
          h("button", { class: "tombol utama", onclick: () => { param = { ...param, ...ambilParam() }; jalankanDeteksi(ambilParam()); } }, "Uji deteksi"),
          h("button", { class: "tombol", onclick: async () => {
            try { const p = await api("PATCH", `/api/posisi/${pid}`, { param: ambilParam() }); param = { ...p.param }; const x = P.S.posisi.find((q) => q.id === pid); if (x) x.param = p.param; toast("Parameter posisi disimpan."); } catch (e) { galatKe(e); }
          } }, "Simpan ke posisi"),
          h("button", { class: "tombol", onclick: () => { param = { ...sistem.param_bawaan }; renderSamping(); } }, "Kembalikan ke bawaan"))),
      ringkasDeteksi(),
      h("div", { class: "panel", style: { display: "grid", gap: "0.7rem" } },
        h("h3", null, "Batas skenario (persen okupansi)"),
        h("p", { class: "tipis" }, "Di bawah batas Sepi = Sepi; sampai batas Sedang = Sedang; sampai batas Padat = Padat; selebihnya Penuh. Berlaku untuk semua posisi."),
        h("div", { class: "baris" }, [["sepi", "Sepi"], ["sedang", "Sedang"], ["padat", "Padat"]].map(([k, t]) => h("div", { class: "kolom", style: { width: "6rem" } }, h("label", null, t), bs[k]))),
        h("div", { class: "kolom" }, h("label", null, "Simpan riwayat video/kamera tiap (detik)"), intv),
        h("button", { class: "tombol", onclick: async () => {
          try { sistem.setelan = await api("PUT", "/api/setelan", { batas_skenario: { sepi: +bs.sepi.value, sedang: +bs.sedang.value, padat: +bs.padat.value }, interval_simpan: +intv.value }); toast("Pengaturan disimpan."); } catch (e) { galatKe(e); }
        } }, "Simpan pengaturan")),
      h("div", { class: "panel", style: { display: "grid", gap: "0.6rem" } },
        h("h3", null, "Model"),
        h("p", { class: "tipis" }, `Perangkat: ${m.perangkat || "–"}. Folder bobot: ${m.folder || "–"}`),
        h("p", null, `Slot: ${infoModel(m.slot)}`), h("p", null, `Kendaraan: ${infoModel(m.kendaraan)}`)),
    ].filter(Boolean);
  }

  api("GET", "/api/posisi").then((l) => {
    if (berhenti) return;
    P.S.posisi = l;
    if (!l.length) { badan.replaceChildren(h("div", { class: "kosongan" }, h("h2", null, "Belum ada posisi parkir"), h("a", { class: "tombol utama", href: "#/posisi" }, "Buat posisi"))); return; }
    const awal = l.find((p) => p.id === P.studioPosisi) || l[0];
    ganti(awal.id);
  }).catch(galatKe);
  return () => { berhenti = true; if (dirty) toast("Perubahan slot yang belum disimpan dibuang.", true); };
};
