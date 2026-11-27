"use strict";

const NAMA_STATUS_POSISI = { tanpa_sumber: "Belum ada sumber", siap: "Siap", berjalan: "Berjalan", jeda: "Dijeda", selesai: "Selesai", galat: "Galat" };
const WARNA_GRAFIK = ["#0a5bb5", "#d9412b", "#1f9d63", "#b8700f", "#7a4bd0", "#0b8c99", "#c2306b", "#5a626a"];

function infoModel(m) {
  if (!m) return "–";
  if (!m.ada) return `belum ada (${m.berkas} harus diletakkan di folder weights)`;
  const dasar = m.dimuat ? "siap dipakai" : "ada, dimuat saat pertama dipakai";
  return dasar + (m.galat ? ` – ${m.galat}` : "");
}

P.halaman.dasbor = function (akar) {
  let dipilih = null, sigDaftar = "", sigRinci = "", sigJalur = "", sigTombol = "", versiHasil = null, menit = 60, grafik = null;
  let berhenti = false, sedangMuat = false, ref = {}, sigMode = "";
  const peringatanPutus = h("div", { class: "pesan galat", role: "alert", hidden: true }, "Koneksi ke server terputus. Angka di layar mungkin sudah usang. Mencoba menyambung kembali…");
  const wadahDaftar = h("div", { class: "bagian" });
  const wadahRinci = h("div");
  const wadahGrafik = h("div", { class: "bagian" });
  akar.append(
    h("div", { class: "kepala" },
      h("div", null, h("h1", null, "Dasbor"), h("p", { class: "tipis" }, "Kondisi parkir saat ini, dibaca dari foto, video, atau kamera.")),
      P.jamEl()),
    peringatanPutus, wadahDaftar, wadahRinci, wadahGrafik);

  const posisi = () => P.S.posisi;
  const aktif = () => posisi().find((p) => p.id === dipilih) || null;

  function render() {
    const ps = posisi();
    if (!ps.length) {
      lepasAliran(); sigDaftar = ""; kosongkan(wadahDaftar); kosongkan(wadahRinci); kosongkan(wadahGrafik);
      wadahDaftar.append(h("div", { class: "kosongan" }, h("h2", null, "Belum ada posisi parkir"),
        h("p", null, "Buat posisi, unggah foto atau video, lalu gambar slot di Studio."),
        h("div", null, h("a", { class: "tombol utama", href: "#/posisi" }, "Buat posisi"))));
      return;
    }
    if (!ps.some((p) => p.id === dipilih)) dipilih = ps[0].id;
    const sd = ps.map((p) => `${p.id}:${p.nama}`).join("|");
    if (sd !== sigDaftar) { sigDaftar = sd; sigRinci = ""; bangunDaftar(); }
    perbaruiDaftar();
    const p = aktif();
    const sr = `${p.id}:${p.sumber.tipe}:${p.jumlah_slot}`;
    if (sr !== sigRinci) { sigRinci = sr; sigJalur = ""; sigTombol = ""; versiHasil = null; bangunRinci(p); }
    perbaruiRinci(p);
    atasiGrafik(ps);
  }

  function bangunDaftar() {
    kosongkan(wadahDaftar); ref.baris = {};
    wadahDaftar.append(h("h2", { style: { marginBottom: "0.9rem" } }, "Posisi"));
    const daftar = h("div", { class: "daftar-posisi" });
    for (const p of posisi()) {
      const r = { chip: h("span"), batang: h("i"), teks: h("span", { class: "tipis" }), kanan: h("div", { class: "kanan" }) };
      const b = h("button", { class: "baris-posisi", type: "button", "aria-pressed": "false", onclick: () => { dipilih = p.id; sigRinci = ""; render(); } },
        h("span", { class: "nama" }, p.nama), r.chip,
        h("div", { class: "info" }, h("div", { class: "batang" }, r.batang), r.teks), r.kanan);
      r.tombol = b; ref.baris[p.id] = r; daftar.append(b);
    }
    wadahDaftar.append(daftar);
  }
  function perbaruiDaftar() {
    for (const p of posisi()) {
      const r = ref.baris[p.id]; if (!r) continue;
      const k = p.hasil;
      r.tombol.setAttribute("aria-pressed", p.id === dipilih ? "true" : "false");
      r.chip.replaceWith(r.chip = chipSkenario(k ? k.skenario : "tanpa_data"));
      r.batang.style.width = `${k && k.okupansi != null ? k.okupansi : 0}%`;
      r.teks.textContent = k ? `${k.terisi} dari ${k.aktif} ${k.mode === "langsung" ? "petak" : "slot"} terisi` : (p.jumlah_slot ? "Belum dipindai" : "Belum ada slot");
      r.kanan.textContent = `${NAMA_STATUS_POSISI[p.status] || p.status}${p.waktu ? " · " + waktuPecah(p.waktu).jam : ""}`;
    }
  }

  function lepasAliran() {
    const el = ref.r && ref.r.hasil;
    if (el) { el.dataset.lepas = "1"; el.src = ""; }
  }
  const simpanTetap = (p) => async () => {
    try {
      const d = await api("POST", `/api/posisi/${p.id}/slot/tetap`, { kantong_id: null });
      toast(`${d.jumlah} slot disimpan (S-01 sampai ${kodeSlot(d.jumlah)}).` + (d.dilewati ? ` ${d.dilewati} petak dilewati karena bentuknya tidak layak.` : ""));
      await muat();
    } catch (e) { galatKe(e); }
  };

  function bangunRinci(p) {
    lepasAliran();
    sigMode = "";
    kosongkan(wadahRinci); ref.r = {};
    const r = ref.r;
    r.media = h("div", { class: "media" });
    if (!p.sumber.tipe) {
      r.media.append(h("div", { class: "kosongan", style: { color: "#c5cbd1" } }, h("p", null, "Posisi ini belum punya sumber."),
        h("a", { class: "tombol utama", href: "#/posisi" }, "Pilih foto, video, atau kamera")));
    } else {
      r.dasar = h("img", { alt: "Bingkai acuan", src: `/api/posisi/${p.id}/acuan.jpg?v=${Date.now()}`, style: { position: "absolute", inset: 0 }, onerror: (e) => { e.target.style.display = "none"; } });
      r.media.append(r.dasar);
      const sembunyi = (e) => { if (!e.target.dataset.lepas) e.target.style.display = "none"; };
      const tampil = (e) => { if (!e.target.dataset.lepas) e.target.style.display = ""; };
      if (p.sumber.tipe === "foto") r.hasil = h("img", { alt: "Hasil deteksi", style: { position: "absolute", inset: 0 }, onerror: sembunyi, onload: tampil });
      else {
        const urlAliran = () => `/api/posisi/${p.id}/aliran?v=${Date.now()}`;
        r.hasil = h("img", { alt: "Hasil deteksi langsung", style: { position: "absolute", inset: 0 },
          onerror: (e) => {
            sembunyi(e);
            const el = e.target;
            setTimeout(() => { if (!berhenti && !el.dataset.lepas) el.src = urlAliran(); }, 3000);
          },
          onload: tampil });
        r.hasil.src = urlAliran();
      }
      r.media.append(r.hasil);
    }
    r.persen = h("div", { class: "persen stensil angka" });
    r.chip = h("span");
    r.cap = h("p", { class: "tipis" });
    r.modeBox = h("div", { style: { display: "grid", gap: "0.5rem", marginTop: "0.8rem" } });
    r.angka = h("div", { class: "angka-baris" });
    r.kual = h("dl", { class: "kualitas" });
    r.pesan = h("div", { style: { display: "grid", gap: "0.5rem", marginTop: "0.8rem" } });
    r.kendali = h("div", { class: "kendali" });
    r.jalurIsi = h("div", { class: "jalur-isi" });
    const jalur = h("div", { class: "jalur" }, r.jalurIsi,
      h("div", { class: "legenda" }, h("span", { class: "t" }, "Terisi"), h("span", { class: "k" }, "Kosong"), h("span", { class: "x" }, "Kantong ditutup")));
    r.kantong = h("div");
    wadahRinci.append(h("div", { class: "bagian" },
      h("h2", { style: { marginBottom: "0.9rem" } }, `Posisi ${p.nama}`),
      h("div", { class: "rincian", style: { paddingTop: 0 } },
        h("div", null, r.media, jalur),
        h("div", null, h("div", { class: "baris", style: { alignItems: "baseline" } }, r.persen, r.chip), r.cap, r.modeBox, r.angka, r.kual, r.pesan, r.kendali)),
      r.kantong));
  }

  const angka = (judul, nilai) => h("div", null, h("span", { class: "tipis" }, judul), h("b", { class: "angka" }, nilai));

  function perbaruiRinci(p) {
    const r = ref.r, k = p.hasil, m = P.S.model || {};
    r.persen.replaceChildren(k && k.okupansi != null ? Math.round(k.okupansi) : "–", h("small", null, k && k.okupansi != null ? "%" : ""));
    r.chip.replaceWith(r.chip = chipSkenario(k ? k.skenario : "tanpa_data"));
    r.cap.textContent = p.waktu ? `Pindaian terakhir: ${waktuKet(p.waktu, p.waktu_ket)}` : "Belum ada pindaian.";
    const modeLangsung = p.sumber.tipe && !p.jumlah_slot && p.hasil;
    const sm = modeLangsung ? `langsung:${p.petak_langsung}` : "";
    if (sm !== sigMode) {
      sigMode = sm;
      r.modeBox.replaceChildren(modeLangsung ? [
        h("span", { class: "tipis" }, `${p.petak_langsung} petak terdeteksi pada pindaian terakhir. Slot belum tersimpan.`),
        h("div", null, h("button", { class: "tombol utama", onclick: simpanTetap(p) }, "Simpan sebagai Slot Tetap"))] : []);
    }
    r.angka.replaceChildren(
      angka("Terisi", k ? k.terisi : "–"), angka("Kosong", k ? k.kosong : "–"),
      angka("Ditutup", k ? k.tertutup : "–"), angka("Tidak diketahui", k ? k.tidak_diketahui : "–"),
      angka("Keyakinan rata-rata", k ? yakin(k.keyakinan_rata) : "–"), angka("Keyakinan terendah", k ? yakin(k.keyakinan_min) : "–"));

    if (r.hasil && p.sumber.tipe === "foto" && p.versi !== versiHasil) {
      versiHasil = p.versi;
      if (k) r.hasil.src = `/api/posisi/${p.id}/hasil.jpg?v=${p.versi}`; else r.hasil.style.display = "none";
    }

    const tipeTeks = { foto: "Foto", video: "Video", kamera: `Kamera ${p.sumber.kamera}` }[p.sumber.tipe] || "–";
    r.kual.replaceChildren(
      h("dt", null, "Sumber"), h("dd", null, tipeTeks + (p.sumber.nama ? ` · ${p.sumber.nama}` : "")),
      h("dt", null, "Status"), h("dd", null, NAMA_STATUS_POSISI[p.status] || p.status),
      p.sumber.tipe !== "foto" ? [h("dt", null, "Kecepatan"), h("dd", null, `${p.fps} bingkai/detik`)] : null,
      h("dt", null, "Waktu deteksi"), h("dd", null, p.latensi_ms ? `${p.latensi_ms} ms` : "–"),
      k && k.kendaraan ? [h("dt", null, "Kendaraan terdeteksi"), h("dd", null, `mobil ${k.kendaraan.mobil || 0}, motor ${k.kendaraan.motor || 0}, truk ${k.kendaraan.truk || 0}, bis ${k.kendaraan.bis || 0}`)] : null,
      k && k.kendaraan_luar != null ? [h("dt", null, "Kendaraan di luar petak"), h("dd", null, String(k.kendaraan_luar))] : null,
      h("dt", null, "Model slot"), h("dd", null, infoModel(m.slot)),
      h("dt", null, "Model kendaraan"), h("dd", null, infoModel(m.kendaraan)),
      h("dt", null, "Perangkat"), h("dd", null, m.perangkat || "–"));
    const pesan = [];
    if (p.galat) pesan.push(h("div", { class: "pesan galat" }, p.galat));
    for (const t of p.pesan || []) pesan.push(h("div", { class: "pesan" }, t));
    if (p.usang) pesan.push(h("div", { class: "pesan" }, "Jumlah slot berubah sejak pindaian terakhir. Pindai ulang atau mulai lagi."));
    if (!p.jumlah_slot && p.sumber.tipe && !k) pesan.push(h("div", { class: "pesan" }, "Belum ada hasil. Pindai atau mulai untuk deteksi langsung, atau gambar slot di Studio."));
    r.pesan.replaceChildren(...pesan);

    const st = `${p.sumber.tipe}:${p.status}`;
    if (st !== sigTombol) { sigTombol = st; bangunTombol(p); }

    const sj = k ? k.slot.map((s) => `${s.no}${s.status}${s.tertutup ? "x" : ""}`).join(",") : "";
    if (sj !== sigJalur) {
      sigJalur = sj;
      r.jalurIsi.replaceChildren(...(k ? k.slot.map((s) => h("div", {
        class: "bidang " + (s.tertutup ? "tertutup" : s.status), role: "img",
        "aria-label": `Slot ${kodeSlot(s.no)}: ${s.tertutup ? "ditutup" : NAMA_STATUS[s.status]}${s.conf != null ? ", keyakinan " + yakin(s.conf) : ""}`,
        title: `Slot ${kodeSlot(s.no)} · ${s.tertutup ? "ditutup" : NAMA_STATUS[s.status]}${s.conf != null ? " · " + yakin(s.conf) : ""}`,
      }, kodeSlot(s.no))) : []));
    }

    if (k && k.kantong.length) {
      r.kantong.replaceChildren(h("h3", { style: { margin: "1.2rem 0 0.6rem" } }, "Kantong"),
        h("table", { class: "tabel" }, h("thead", null, h("tr", null, ["Kantong", "Slot", "Terisi", "Kosong", "Kondisi"].map((t) => h("th", null, t)))),
          h("tbody", null, k.kantong.map((q) => h("tr", null,
            h("td", null, `Kantong ${q.no}`), h("td", { class: "angka" }, q.total), h("td", { class: "angka" }, q.terisi), h("td", { class: "angka" }, q.kosong),
            h("td", null, q.tertutup ? "Ditutup" : "Dibuka"))))));
    } else r.kantong.replaceChildren();
  }

  function bangunTombol(p) {
    const jalankan = (aksi, pesanOk) => async () => {
      try { await api("POST", `/api/posisi/${p.id}/kontrol`, { aksi }); if (pesanOk) toast(pesanOk); await muat(); } catch (e) { galatKe(e); }
    };
    const t = [];
    if (p.sumber.tipe === "foto") t.push(h("button", { class: "tombol utama", onclick: jalankan("pindai") }, "Pindai ulang"));
    else if (p.sumber.tipe) {
      if (p.status === "berjalan") t.push(h("button", { class: "tombol", onclick: jalankan("jeda") }, "Jeda"));
      else if (p.status === "selesai") t.push(h("button", { class: "tombol utama", onclick: async () => { try { await api("POST", `/api/posisi/${p.id}/kontrol`, { aksi: "reset" }); await api("POST", `/api/posisi/${p.id}/kontrol`, { aksi: "mulai" }); await muat(); } catch (e) { galatKe(e); } } }, "Putar ulang"));
      else t.push(h("button", { class: "tombol utama", onclick: jalankan("mulai") }, p.status === "jeda" ? "Lanjutkan" : "Mulai"));
      if (p.sumber.tipe === "video" && p.status !== "selesai") t.push(h("button", { class: "tombol", onclick: jalankan("reset") }, "Ulangi dari awal"));
    }
    ref.r.kendali.replaceChildren(...t);
  }

  async function atasiGrafik(ps) {
    const ada = ps.some((p) => p.sumber.tipe === "video" || p.sumber.tipe === "kamera");
    if (!ada) { if (grafik) { grafik.destroy(); grafik = null; } kosongkan(wadahGrafik); ref.g = null; return; }
    if (!ref.g) {
      ref.g = { cv: h("canvas", { role: "img", "aria-label": "Grafik perbandingan okupansi antar posisi" }), pesan: h("p", { class: "tipis" }) };
      const sel = h("select", { "aria-label": "Rentang waktu", style: { width: "auto" }, onchange: (e) => { menit = +e.target.value; muatGrafik(); } },
        [[15, "15 menit terakhir"], [60, "1 jam terakhir"], [360, "6 jam terakhir"], [1440, "24 jam terakhir"]].map(([v, t]) => h("option", { value: v, selected: v === menit }, t)));
      kosongkan(wadahGrafik).append(h("div", { class: "baris", style: { justifyContent: "space-between", marginBottom: "0.9rem" } }, h("h2", null, "Perbandingan okupansi"), sel),
        h("div", { class: "panel" }, h("div", { class: "grafik" }, ref.g.cv), ref.g.pesan));
      muatGrafik();
    }
  }
  let tGrafik = 0;
  async function muatGrafik() {
    tGrafik = Date.now();
    let d; try { d = await api("GET", `/api/okupansi?menit=${menit}`); } catch (e) { return; }
    if (berhenti || !ref.g || !d.ada_video) return;
    const sekarang = Date.now() / 1000;
    const warnaTeks = getComputedStyle(document.documentElement).getPropertyValue("--teks-2").trim() || "#5a626a";
    const warnaGaris = getComputedStyle(document.documentElement).getPropertyValue("--garis").trim() || "#d3d6d1";
    const set = d.posisi.map((q, i) => ({ label: `Posisi ${q.nama}`, data: q.titik.map(([x, y]) => ({ x, y })), borderColor: WARNA_GRAFIK[i % WARNA_GRAFIK.length],
      backgroundColor: WARNA_GRAFIK[i % WARNA_GRAFIK.length], borderWidth: 2, pointRadius: 0, tension: 0.2 }));
    ref.g.pesan.textContent = set.every((s) => !s.data.length) ? "Belum ada data. Grafik terisi saat video atau kamera berjalan." : "";
    if (!grafik) {
      grafik = new Chart(ref.g.cv, { type: "line", data: { datasets: set }, options: {
        parsing: false, animation: false, responsive: true, maintainAspectRatio: false, interaction: { mode: "nearest", intersect: false, axis: "x" },
        scales: { x: { type: "linear", min: sekarang - menit * 60, max: sekarang, ticks: { color: warnaTeks, maxTicksLimit: 7, callback: (v) => waktuPecah(v).jam }, grid: { color: warnaGaris } },
                  y: { min: 0, max: 100, ticks: { color: warnaTeks, callback: (v) => v + "%" }, grid: { color: warnaGaris }, title: { display: true, text: "Okupansi", color: warnaTeks } } },
        plugins: { legend: { labels: { color: warnaTeks } }, tooltip: { callbacks: { title: (it) => waktuLengkap(it[0].parsed.x), label: (it) => `${it.dataset.label}: ${it.parsed.y.toFixed(1)}%` } } } } });
    } else {
      grafik.data.datasets = set; grafik.options.scales.x.min = sekarang - menit * 60; grafik.options.scales.x.max = sekarang; grafik.update("none");
    }
  }

  async function muat() {
    if (sedangMuat || berhenti) return;
    sedangMuat = true;
    try { const d = await api("GET", "/api/keadaan"); P.S.posisi = d.posisi; P.S.model = d.model; peringatanPutus.hidden = true; if (!berhenti) render(); }
    catch (e) { if (e.status !== 401) peringatanPutus.hidden = false; }
    finally { sedangMuat = false; }
  }
  muat();
  const t1 = setInterval(muat, 1000);
  const t2 = setInterval(() => { if (ref.g && Date.now() - tGrafik > 5000) muatGrafik(); }, 2000);
  return () => { berhenti = true; clearInterval(t1); clearInterval(t2); lepasAliran(); if (grafik) grafik.destroy(); };
};
