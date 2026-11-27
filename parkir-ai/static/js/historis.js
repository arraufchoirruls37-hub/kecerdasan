"use strict";

P.halaman.historis = function (akar) {
  let tab = "pindaian", fPos = "", fSlot = "", mulai = 0, berhenti = false;
  const BATAS = 25;
  const isi = h("div");
  const kendali = h("div", { class: "baris", style: { marginBottom: "1rem" } });
  akar.append(h("div", { class: "kepala" },
    h("div", null, h("h1", null, "Historis"), h("p", { class: "tipis" }, "Pindaian dicatat dengan hari, tanggal, jam, dan zona waktu. Video dan kamera dicatat saat status slot berubah atau sesuai interval simpan.")), P.jamEl()), kendali, isi);

  function bangunKendali() {
    const selPos = h("select", { "aria-label": "Filter posisi", style: { width: "auto" }, onchange: (e) => { fPos = e.target.value; mulai = 0; muat(); } },
      h("option", { value: "" }, "Semua posisi"), P.S.posisi.map((p) => h("option", { value: p.id, selected: String(p.id) === fPos }, `Posisi ${p.nama}`)));
    const slot = h("input", { type: "number", min: 1, placeholder: "Nomor slot", "aria-label": "Filter nomor slot", value: fSlot, style: { width: "9rem" },
      onchange: (e) => { fSlot = e.target.value; mulai = 0; muat(); } });
    const hapus = h("button", { class: "tombol bahaya kecil", onclick: async () => {
      const ket = fPos ? `semua historis posisi ${P.S.posisi.find((p) => String(p.id) === fPos)?.nama}` : "SEMUA historis di semua posisi";
      if (!confirm(`Hapus ${ket}? Tindakan ini tidak dapat dibatalkan.`)) return;
      try { await api("DELETE", "/api/historis" + (fPos ? `?posisi=${fPos}` : "")); toast("Historis dihapus."); mulai = 0; muat(); } catch (e) { galatKe(e); }
    } }, "Hapus historis");
    const ekspor = h("button", { class: "tombol kecil", onclick: () => {
      window.location.assign("/api/historis/ekspor" + (fPos ? `?posisi=${encodeURIComponent(fPos)}` : ""));
    } }, "Unduh CSV");
    kendali.replaceChildren(
      h("div", { class: "tab", style: { margin: 0 } },
        [["pindaian", "Pindaian"], ["perubahan", "Perubahan slot"]].map(([k, t]) => h("button", { type: "button", "aria-pressed": String(tab === k), onclick: () => { tab = k; mulai = 0; bangunKendali(); muat(); } }, t))),
      selPos, tab === "perubahan" ? slot : null, h("span", { style: { flex: 1 } }), tab === "pindaian" ? ekspor : null, hapus);
  }

  const sumberTeks = (t) => ({ foto: "Foto", video: "Video", kamera: "Kamera" }[t] || t);
  function halaman(total) {
    const dari = total ? mulai + 1 : 0, sampai = Math.min(mulai + BATAS, total);
    return h("div", { class: "baris", style: { justifyContent: "space-between", marginTop: "1rem" } },
      h("span", { class: "tipis" }, `Menampilkan ${dari}–${sampai} dari ${total}`),
      h("div", { class: "baris" },
        h("button", { class: "tombol kecil", disabled: mulai === 0, onclick: () => { mulai = Math.max(0, mulai - BATAS); muat(); } }, "Sebelumnya"),
        h("button", { class: "tombol kecil", disabled: mulai + BATAS >= total, onclick: () => { mulai += BATAS; muat(); } }, "Berikutnya")));
  }
  const kosongPesan = () => h("div", { class: "kosongan" }, h("h2", null, "Belum ada catatan"),
    h("p", null, "Catatan muncul setelah ada pindaian. Foto dicatat saat dipindai; video dan kamera dicatat saat status slot berubah atau sesuai interval simpan."));

  async function muat() {
    const q = new URLSearchParams({ batas: BATAS, mulai });
    if (fPos) q.set("posisi", fPos);
    if (tab === "perubahan" && fSlot) q.set("slot", fSlot);
    let d;
    try { d = await api("GET", `/api/historis/${tab}?${q}`); } catch (e) { galatKe(e); return; }
    if (berhenti) return;
    if (!d.baris.length) { isi.replaceChildren(kosongPesan()); return; }
    if (tab === "pindaian") {
      const tbody = h("tbody");
      for (const r of d.baris) {
        const baris = h("tr", { class: "klik", tabindex: "0", "aria-expanded": "false" },
          h("td", null, waktuKet(r.waktu_media != null ? r.waktu_media : r.waktu, r.waktu_ket || "Waktu Pindai")), h("td", null, `Posisi ${r.posisi_nama}`), h("td", null, sumberTeks(r.sumber_tipe)),
          h("td", { class: "angka" }, persen(r.okupansi)), h("td", null, chipSkenario(r.skenario)),
          h("td", { class: "angka" }, `${yakin(r.keyakinan_rata)} (min ${yakin(r.keyakinan_min)})`),
          h("td", { class: "angka" }, `${r.terisi} terisi, ${r.kosong} kosong`));
        let rinci = null;
        const buka = async () => {
          if (rinci) { rinci.remove(); rinci = null; baris.setAttribute("aria-expanded", "false"); return; }
          baris.setAttribute("aria-expanded", "true");
          rinci = h("tr", null, h("td", { colspan: 7 }, h("span", { class: "tipis" }, "Memuat…")));
          baris.after(rinci);
          try {
            const det = (await api("GET", `/api/historis/pindaian/${r.id}`)).detail;
            rinci.firstChild.replaceChildren(h("div", { class: "rantai" }, det.slot.map((s) => h("span", { class: s.status },
              `${kodeSlot(s.no)}: ${s.tertutup ? "ditutup" : NAMA_STATUS[s.status]}${s.conf != null ? " " + yakin(s.conf) : ""}`))));
          } catch (e) { rinci.firstChild.textContent = e.message; }
        };
        baris.addEventListener("click", buka);
        baris.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); buka(); } });
        tbody.append(baris);
      }
      isi.replaceChildren(h("div", { style: { overflowX: "auto" } }, h("table", { class: "tabel" },
        h("thead", null, h("tr", null, ["Waktu", "Posisi", "Sumber", "Okupansi", "Skenario", "Keyakinan", "Slot"].map((t) => h("th", null, t)))), tbody)), halaman(d.total));
    } else {
      isi.replaceChildren(h("div", { style: { overflowX: "auto" } }, h("table", { class: "tabel" },
        h("thead", null, h("tr", null, ["Waktu", "Posisi", "Slot", "Perubahan", "Keyakinan"].map((t) => h("th", null, t)))),
        h("tbody", null, d.baris.map((r) => h("tr", null,
          h("td", null, waktuLengkap(r.waktu)), h("td", null, `Posisi ${r.posisi_nama}`), h("td", { class: "angka" }, kodeSlot(r.slot_no)),
          h("td", null, r.sebelumnya ? `dari ${NAMA_STATUS[r.sebelumnya] || r.sebelumnya} menjadi ${NAMA_STATUS[r.status] || r.status}` : `pertama tercatat ${NAMA_STATUS[r.status] || r.status}`),
          h("td", { class: "angka" }, yakin(r.keyakinan))))))), halaman(d.total));
    }
  }
  api("GET", "/api/posisi").then((l) => { P.S.posisi = l; bangunKendali(); muat(); }).catch(galatKe);
  return () => { berhenti = true; };
};
