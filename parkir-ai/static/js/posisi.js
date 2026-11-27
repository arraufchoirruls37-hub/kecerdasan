"use strict";

P.halaman.posisi = function (akar) {
  let berhenti = false;
  const daftar = h("div", { class: "daftar-posisi", style: { borderTop: "1.5px solid var(--teks)" } });
  const nama = h("input", { type: "text", id: "namaPosisi", maxlength: 20, placeholder: "mis. A", style: { width: "9rem" }, "aria-describedby": "bantuNama" });
  const galatNama = h("span", { class: "tipis", id: "bantuNama" }, "Huruf, angka, - dan _ saja (maks. 20).");
  const tambahForm = h("form", { class: "baris", onsubmit: async (e) => {
    e.preventDefault();
    const n = nama.value.trim();
    if (!/^[A-Za-z0-9_-]{1,20}$/.test(n)) { toast("Nama posisi hanya boleh huruf, angka, - dan _ (maks. 20 karakter).", true); return; }
    try { await api("POST", "/api/posisi", { nama: n }); nama.value = ""; toast(`Posisi ${n} dibuat.`); muat(); } catch (er) { galatKe(er); }
  } }, h("label", { for: "namaPosisi", style: { fontWeight: 600 } }, "Nama posisi baru"), nama, h("button", { class: "tombol utama", type: "submit" }, "Tambah posisi"), galatNama);
  akar.append(h("div", { class: "kepala" },
    h("div", null, h("h1", null, "Posisi"), h("p", { class: "tipis" }, "Satu posisi = satu lokasi parkir dengan satu foto, video, atau kamera. Alamat kamera jaringan boleh memuat nama pengguna dan kata sandi kamera; keduanya disimpan di database lokal komputer ini dan disamarkan di layar.")), P.jamEl()),
    h("div", { class: "panel", style: { marginBottom: "1.4rem" } }, tambahForm), daftar);

  const sumberTeks = (p) => ({ foto: `Foto · ${p.sumber.nama}`, video: `Video · ${p.sumber.nama}`, kamera: /^\d$/.test(String(p.sumber.kamera)) ? `Kamera ${p.sumber.kamera}` : `Kamera jaringan · ${p.sumber.kamera}` }[p.sumber.tipe] || "Belum ada sumber");

  function baris(p) {
    const status = h("span", { class: "tipis" });
    const berkas = h("input", { type: "file", accept: "image/*,video/*,.mp4,.avi,.mov,.mkv,.webm", class: "sr", id: `f${p.id}`, onchange: async (e) => {
      const f = e.target.files[0]; if (!f) return;
      if (p.sumber.tipe && !confirm(`Sumber lama posisi ${p.nama} akan diganti. Lanjut?`)) { e.target.value = ""; return; }
      status.textContent = "Mengunggah 0%";
      try {
        const d = await unggah(`/api/posisi/${p.id}/berkas`, f, (r) => { status.textContent = `Mengunggah ${Math.round(r * 100)}%`; });
        toast(d.peringatan || `Sumber posisi ${p.nama} diperbarui.`, false);
      } catch (er) { galatKe(er); }
      e.target.value = ""; muat();
    } });
    const kam = h("select", { "aria-label": `Sumber kamera untuk posisi ${p.nama}`, style: { width: "auto" },
      onchange: (e) => { alamat.hidden = e.target.value !== "url"; } },
      Array.from({ length: 10 }, (_, i) => h("option", { value: i, selected: String(p.sumber.kamera) === String(i) }, `Kamera ${i}`)),
      h("option", { value: "url" }, "Alamat jaringan (RTSP atau HTTP)"));
    const alamat = h("input", { type: "text", placeholder: "rtsp://nama:sandi@alamat:554/jalur atau http://alamat/video", hidden: true,
      "aria-label": `Alamat kamera jaringan untuk posisi ${p.nama}`, style: { width: "22rem", maxWidth: "100%" } });
    return h("div", { class: "baris-posisi", style: { gridTemplateColumns: "4.5rem 1fr", cursor: "default" } },
      h("span", { class: "nama" }, p.nama),
      h("div", { style: { display: "grid", gap: "0.6rem" } },
        h("div", null, h("b", null, sumberTeks(p)), h("div", { class: "tipis" }, `${p.jumlah_slot} slot`, " ", status)),
        h("div", { class: "baris" },
          berkas, h("label", { class: "tombol kecil", for: `f${p.id}`, tabindex: "0", onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); berkas.click(); } } }, "Unggah foto atau video"),
          kam, alamat, h("button", { class: "tombol kecil", onclick: async () => {
            if (p.sumber.tipe && p.sumber.tipe !== "kamera" && !confirm(`Sumber lama posisi ${p.nama} akan diganti. Lanjut?`)) return;
            const sumber = kam.value === "url" ? alamat.value.trim() : +kam.value;
            if (kam.value === "url" && !/^(rtsp|http):\/\/\S+$/i.test(sumber)) { toast("Alamat kamera harus diawali rtsp:// atau http://.", true); return; }
            status.textContent = "Membuka kamera…";
            try { await api("POST", `/api/posisi/${p.id}/kamera`, { sumber }); toast(`Posisi ${p.nama} memakai kamera ${kam.value === "url" ? "jaringan" : kam.value}.`); } catch (er) { galatKe(er); }
            muat();
          } }, "Pakai kamera"),
          h("a", { class: "tombol kecil", href: "#/studio", onclick: () => { P.studioPosisi = p.id; } }, "Buka di Studio"),
          h("button", { class: "tombol kecil bahaya", onclick: async () => {
            if (!confirm(`Hapus posisi ${p.nama} beserta slot, kantong, dan historisnya? Tidak dapat dibatalkan.`)) return;
            try { await api("DELETE", `/api/posisi/${p.id}`); toast(`Posisi ${p.nama} dihapus.`); muat(); } catch (er) { galatKe(er); }
          } }, "Hapus posisi"))));
  }
  async function muat() {
    try { P.S.posisi = await api("GET", "/api/posisi"); } catch (e) { galatKe(e); return; }
    if (berhenti) return;
    daftar.replaceChildren(...(P.S.posisi.length ? P.S.posisi.map(baris) : [h("div", { class: "kosongan" }, h("h2", null, "Belum ada posisi"), h("p", null, "Tambah posisi di atas, lalu unggah foto atau video untuk posisi itu."))]));
  }
  muat();
  return () => { berhenti = true; };
};
