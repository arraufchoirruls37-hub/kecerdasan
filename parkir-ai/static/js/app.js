"use strict";

const MENU = [["dasbor", "Dasbor"], ["historis", "Historis"], ["kantong", "Kantong"], ["posisi", "Posisi"], ["studio", "Studio"]];
const akarApp = document.getElementById("app");
let bersihkan = null;

P.jamEl = function () {
  const hari = h("div", { class: "hari" }), det = h("div", { class: "detik stensil angka" });
  const perbarui = () => {
    const w = waktuPecah(Date.now() / 1000);
    hari.textContent = `${w.hari}, ${w.tanggal}`; det.textContent = `${w.jam} ${w.zona}`;
  };
  perbarui(); P.tick.push({ el: hari, f: perbarui });
  return h("div", { class: "jam", role: "timer", "aria-label": "Waktu sekarang" }, hari, det);
};
setInterval(() => {
  P.tick = P.tick.filter((t) => t.el.isConnected);
  P.tick.forEach((t) => t.f());
}, 1000);

function tampilMasuk(sesi) {
  if (bersihkan) { bersihkan(); bersihkan = null; }
  const pertama = !sesi.ada_pengguna;
  const nama = h("input", { type: "text", id: "nama", autocomplete: "username", required: true, maxlength: 32, autofocus: true });
  const sandi = h("input", { type: "password", id: "sandi", autocomplete: pertama ? "new-password" : "current-password", required: true, maxlength: 128 });
  const galat = h("div", { class: "pesan galat", role: "alert", hidden: true });
  const tombol = h("button", { class: "tombol utama", type: "submit" }, pertama ? "Buat akun dan masuk" : "Masuk");
  const form = h("form", { onsubmit: async (e) => {
    e.preventDefault(); galat.hidden = true; tombol.disabled = true;
    try {
      await api("POST", pertama ? "/api/akun-pertama" : "/api/masuk", { nama: nama.value.trim(), sandi: sandi.value });
      mulai();
    } catch (er) { galat.textContent = er.message; galat.hidden = false; tombol.disabled = false; }
  } },
    h("h2", null, pertama ? "Buat akun pertama" : "Masuk"),
    pertama ? h("p", { class: "tipis" }, "Belum ada akun. Akun ini menjadi pemilik dasbor. Nama 3–32 karakter, kata sandi minimal 8 karakter.") : null,
    h("div", { class: "kolom" }, h("label", { for: "nama" }, "Nama pengguna"), nama),
    h("div", { class: "kolom" }, h("label", { for: "sandi" }, "Kata sandi"), sandi),
    galat, tombol);
  kosongkan(akarApp).append(h("div", { class: "masuk" },
    h("div", { class: "kiri" },
      h("div", { class: "merek" }, h("span", { class: "p" }, "P"), h("b", null, "Parkir AI")),
      h("h1", null, "Lihat slot parkir mana yang kosong, sekarang.")),
    h("div", { class: "kanan" }, form)));
}

function tampilApp() {
  const rel = h("nav", { class: "rel", "aria-label": "Navigasi utama" },
    h("div", { class: "merek" }, h("span", { class: "p" }, "P"), h("b", null, "Parkir AI")),
    h("div", { class: "menu" }, MENU.map(([k, t]) => h("a", { href: "#/" + k, "data-k": k }, ikon(k), t))),
    h("div", { class: "bawah" }, h("span", null, `Masuk sebagai ${P.S.pengguna}`),
      h("button", { class: "tombol kecil", style: { color: "#fff", borderColor: "#aab2b9" }, onclick: async () => { try { await api("POST", "/api/keluar"); } catch (_) { P.S.pengguna = null; } keluarKeMasuk(); } }, "Keluar")));
  P.isi = h("main", { class: "isi", id: "isi" });
  kosongkan(akarApp).append(h("div", { class: "kerangka" }, rel, P.isi));
  P.rel = rel;
  rute();
}

function rute() {
  if (!P.isi) return;
  if (bersihkan) { bersihkan(); bersihkan = null; }
  let k = (location.hash.replace(/^#\//, "").split("?")[0]) || "dasbor";
  if (!P.halaman[k]) k = "dasbor";
  P.rel.querySelectorAll("a").forEach((a) => (a.dataset.k === k ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
  const baru = h("div");
  kosongkan(P.isi).append(baru);
  try { const r = P.halaman[k](baru); if (typeof r === "function") bersihkan = r; }
  catch (e) { console.error(e); baru.append(h("div", { class: "pesan galat" }, "Halaman gagal dimuat: " + e.message)); }
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", rute);

async function keluarKeMasuk() {
  P.isi = null; P.S.pengguna = null;
  let s; try { s = await api("GET", "/api/sesi"); } catch (_) { s = { ada_pengguna: true }; }
  tampilMasuk(s);
}
P.onKeluar = () => { if (P.S.pengguna) { toast("Sesi berakhir. Silakan masuk lagi.", true); keluarKeMasuk(); } };

async function mulai() {
  let s;
  try { s = await api("GET", "/api/sesi"); }
  catch (e) { kosongkan(akarApp).append(h("div", { class: "kosongan" }, h("h2", null, "Server tidak dapat dihubungi"), h("p", null, e.message))); return; }
  if (!s.masuk) { tampilMasuk(s); return; }
  P.S.pengguna = s.pengguna;
  tampilApp();
}
mulai();
