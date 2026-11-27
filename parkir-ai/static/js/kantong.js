"use strict";

const WARNA_KANTONG = ["#0a5bb5", "#7a4bd0", "#0b8c99", "#c2306b", "#b8700f", "#3b7d23", "#a3441a", "#2f5f9e"];
const warnaK = (no) => WARNA_KANTONG[(no - 1) % WARNA_KANTONG.length];

function uraiNomor(teks) {
  const hasil = new Set();
  for (const t of teks.split(/[\s,;]+/).filter(Boolean)) {
    const m = t.match(/^(\d+)(?:-(\d+))?$/);
    if (!m) return null;
    const a = +m[1], b = m[2] ? +m[2] : a;
    if (a < 1 || b < a || b - a > 2000) return null;
    for (let i = a; i <= b; i++) hasil.add(i);
  }
  return [...hasil].sort((x, y) => x - y);
}

P.halaman.kantong = function (akar) {
  let pid = null, slot = [], kantong = [], aktif = null, berhenti = false;
  const tab = h("div", { class: "tab" });
  const badan = h("div");
  akar.append(h("div", { class: "kepala" },
    h("div", null, h("h1", null, "Kantong"), h("p", { class: "tipis" }, "Kelompokkan slot ke dalam kantong, lalu tutup atau buka kantong sesuai kebutuhan.")), P.jamEl()), tab, badan);

  const kanvas = SlotCanvas({
    warna(s, terpilih) {
      const kn = s.kantong_no, tutup = s.tertutup;
      if (kn == null) return { isi: "rgba(139,147,154,.25)", garis: "#8b939a", garis_putus: true, tebal: 2 };
      const a = kantong.find((k) => k.id === aktif);
      const sedang = a && a.no === kn;
      return { isi: warnaK(kn) + (sedang ? "88" : "55"), garis: warnaK(kn), tebal: sedang ? 4 : 2, hatch: tutup };
    },
    onPilih: async (no) => {
      const a = kantong.find((k) => k.id === aktif);
      if (!a) { toast("Pilih kantong di sebelah kanan dulu, atau buat kantong baru.", true); return; }
      const baru = a.slot.includes(no) ? a.slot.filter((n) => n !== no) : [...a.slot, no].sort((x, y) => x - y);
      await ubah(a.id, { nomor_slot: baru });
    },
  });
  kanvas.mode("kantong");

  async function muatData() {
    try {
      const [s, k] = await Promise.all([api("GET", `/api/posisi/${pid}/slot`), api("GET", `/api/posisi/${pid}/kantong`)]);
      slot = s.map((q) => ({ no: q.no, poli: q.poligon, kantong_no: q.kantong_no, tertutup: q.tertutup })); kantong = k;
      if (!kantong.some((q) => q.id === aktif)) aktif = kantong.length ? kantong[0].id : null;
      kanvas.slot(slot); bangunSamping();
    } catch (e) { galatKe(e); }
  }
  async function ubah(kid, isiBody) {
    try { kantong = await api("PATCH", `/api/kantong/${kid}`, isiBody); await muatData(); } catch (e) { galatKe(e); await muatData(); }
  }

  const samping = h("div", { class: "samping" });
  function bangunSamping() {
    const per = h("input", { type: "number", min: 1, max: 1000, value: 10, "aria-label": "Jumlah slot per kantong", style: { width: "6rem" } });
    const dari = h("input", { type: "text", inputmode: "numeric", placeholder: "mis. 1-10 atau 1, 5", "aria-label": "Slot untuk kantong baru" });
    const bebas = slot.filter((s) => s.kantong_no == null).length;
    const kartu = kantong.map((k) => {
      const masukan = h("input", { type: "text", value: k.slot.join(", "), "aria-label": `Slot di kantong ${k.no}`, placeholder: "mis. 1-10 atau 1, 5" });
      return h("div", { class: "kartu-kantong" + (k.id === aktif ? " aktif" : "") + (k.tertutup ? " tutup" : "") },
        h("div", { class: "baris", style: { justifyContent: "space-between" } },
          h("b", null, h("span", { class: "garis-warna", style: { background: warnaK(k.no) } }), `Kantong ${k.no}`),
          h("span", { class: "tipis" }, k.tertutup ? "Ditutup" : "Dibuka")),
        h("div", { class: "tipis" }, k.slot.length ? `${k.slot.length} slot` : "Belum ada slot"),
        h("div", { class: "baris", style: { flexWrap: "nowrap" } }, masukan,
          h("button", { class: "tombol kecil", onclick: () => {
            const n = uraiNomor(masukan.value);
            if (n === null) { toast("Format slot tidak valid. Contoh: 1-10 atau 1, 5, 7.", true); return; }
            ubah(k.id, { nomor_slot: n });
          } }, "Simpan")),
        h("div", { class: "baris" },
          h("button", { class: "tombol kecil", "aria-pressed": String(k.id === aktif), onclick: () => { aktif = k.id; kanvas.gambar(); bangunSamping(); } }, k.id === aktif ? "Dipilih" : "Pilih untuk klik slot"),
          h("button", { class: "tombol kecil", onclick: () => ubah(k.id, { tertutup: !k.tertutup }) }, k.tertutup ? "Buka kantong" : "Tutup kantong"),
          h("button", { class: "tombol kecil bahaya", onclick: async () => {
            if (!confirm(`Hapus Kantong ${k.no}? Slotnya tetap ada, hanya tidak punya kantong.`)) return;
            try { await api("DELETE", `/api/kantong/${k.id}`); await muatData(); } catch (e) { galatKe(e); }
          } }, "Hapus")));
    });
    samping.replaceChildren(
      h("div", { class: "panel", style: { display: "grid", gap: "0.7rem" } },
        h("h3", null, "Tambah kantong"),
        h("div", { class: "kolom" }, h("label", null, "Slot di dalamnya (boleh kosong)"), dari),
        h("button", { class: "tombol utama", onclick: async () => {
          const n = dari.value.trim() ? uraiNomor(dari.value) : [];
          if (n === null) { toast("Format slot tidak valid. Contoh: 1-10 atau 1, 5, 7.", true); return; }
          try {
            const sebelum = new Set(kantong.map((q) => q.id));
            const daftarBaru = await api("POST", `/api/posisi/${pid}/kantong`, { nomor_slot: n });
            const tambahan = daftarBaru.find((q) => !sebelum.has(q.id));
            kantong = daftarBaru;
            if (tambahan) aktif = tambahan.id;
            await muatData();
          } catch (e) { galatKe(e); }
        } }, "Tambah kantong"),
        h("h3", { style: { marginTop: "0.4rem" } }, "Bagi otomatis"),
        h("p", { class: "tipis" }, `${bebas} slot belum punya kantong. Slot yang sudah punya kantong tidak diubah.`),
        h("div", { class: "baris" }, h("span", null, "Per"), per, h("span", null, "slot"),
          h("button", { class: "tombol", disabled: !bebas, onclick: async () => {
            try { kantong = await api("POST", `/api/posisi/${pid}/kantong/otomatis`, { per: Math.max(1, +per.value || 1) }); await muatData(); } catch (e) { galatKe(e); }
          } }, "Bagi"))),
      kartu.length ? kartu : h("p", { class: "tipis" }, "Belum ada kantong."));
  }

  async function pilihPosisi(id) {
    pid = id; aktif = null; renderTab();
    const p = P.S.posisi.find((q) => q.id === id);
    if (!p || !p.sumber.tipe) { badan.replaceChildren(h("div", { class: "kosongan" }, h("h2", null, "Posisi ini belum punya sumber"),
      h("p", null, "Kantong digambar di atas bingkai foto atau video, jadi unggah sumbernya dulu."), h("a", { class: "tombol utama", href: "#/posisi" }, "Buka halaman Posisi"))); return; }
    if (!p.jumlah_slot) { badan.replaceChildren(h("div", { class: "kosongan" }, h("h2", null, "Belum ada slot"),
      h("p", null, "Gambar slot di Studio, atau simpan hasil deteksi langsung dari Dasbor, lalu kembali ke sini untuk mengelompokkannya."), h("a", { class: "tombol utama", href: "#/studio" }, "Buka Studio"))); return; }
    kanvas.atur(`/api/posisi/${id}/acuan.jpg?v=${encodeURIComponent(p.sumber.nama || p.sumber.kamera)}`);
    badan.replaceChildren(h("div", { class: "dua-kolom" }, h("div", null, kanvas.akar, h("p", { class: "tipis", style: { marginTop: "0.6rem" } }, "Pilih kantong di kanan, lalu klik slot di gambar untuk memasukkan atau mengeluarkannya.")), samping));
    await muatData();
  }
  function renderTab() {
    tab.replaceChildren(...P.S.posisi.map((p) => h("button", { type: "button", "aria-pressed": String(p.id === pid), onclick: () => pilihPosisi(p.id) }, `Posisi ${p.nama}`)));
  }
  api("GET", "/api/posisi").then((l) => {
    if (berhenti) return;
    P.S.posisi = l;
    if (!l.length) { badan.replaceChildren(h("div", { class: "kosongan" }, h("h2", null, "Belum ada posisi parkir"), h("a", { class: "tombol utama", href: "#/posisi" }, "Buat posisi"))); return; }
    pilihPosisi(l[0].id);
  }).catch(galatKe);
  return () => { berhenti = true; };
};
