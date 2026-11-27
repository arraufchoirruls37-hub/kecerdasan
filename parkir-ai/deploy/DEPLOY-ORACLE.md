# Deploy Parkir AI ke Oracle Cloud Always Free

Panduan langkah demi-langkah. Waktu yang dibutuhkan: ±30–45 menit (belum termasuk menunggu build).
Biaya: **$0/bulan** (selama tetap di dalam batas Always Free).

Daftar isi:

1. [Siapkan akun Oracle Cloud](#1-siapkan-akun-oracle-cloud)
2. [Buat VM Always Free](#2-buat-vm-always-free)
3. [Buka port 8000](#3-buka-port-8000)
4. [Pasang Docker di VM](#4-pasang-docker-di-vm)
5. [Unggah kode proyek](#5-unggah-kode-proyek)
6. [Build & jalankan](#6-build--jalankan)
7. [Buat akun admin pertama](#7-buat-akun-admin-pertama)
8. [HTTPS dengan domain (opsional)](#8-https-dengan-domain-opsional)
9. [Backup & perawatan](#9-backup--perawatan)
10. [Masalah umum](#10-masalah-umum)

---

## 1. Siapkan akun Oracle Cloud

1. Buka <https://www.oracle.com/cloud/free/> → **Start for Free**.
2. Isi email, negara (pilih Indonesia), dan data diri.
3. **Kartu kredit/debit wajib** untuk verifikasi identitas. Kartu **tidak ditagih** selama kamu
   hanya memakai sumber daya berlabel *Always Free*.
4. Verifikasi email + kadang ada verifikasi telepon.

> Supaya aman dari biaya tak terduga: buka **Billing → Billing Limits / Cost Tracking**, aktifkan
> *Budget Alert* dengan ambang kecil (mis. $1). Jangan pernah memilih resource berlabel
> *Pay As You Go* tanpa sengaja (mis. GPU, persistent disk berbayar, atau shape berbayar).

## 2. Buat VM Always Free

Dari dasbor Oracle Cloud:

1. **Menu (hamburger) → Compute → Instances → Create Instance**
2. **Name**: `parkir-ai`
3. **Image**: **Ubuntu 22.04** atau **24.04 Canonical** (pilih yang tersedia)
4. **Shape**: klik *Change shape* → **Ampere A1** (`VM.Standard.A1.Flex`) → **2 OCPU / 12 GB RAM**
   (kapasitas Always Free saat ini: total 2 OCPU + 12 GB RAM + 200 GB penyimpanan)
5. **Boot volume**: 100 GB (gratis, batas total 200 GB)
6. **Add SSH keys**: pilih *Generate a key pair* lalu **unduh** kunci `private key` (`.pem`), simpan baik-baik
7. **Show advanced options → Networking**: biarkan *Create new VCN* (default)
8. **Create**

**Pilih region terdekat Indonesia** (kapasitas A1 sering penuh, coba beberapa):
`ap-singapore-1` (Singapura, paling dekat), `ap-mumbai-1`, `ap-tokyo-1`, `ap-osaka-1`.

Catatan: kalau muncul error **"Out of host capacity"**, itu berarti region sedang penuh —
buat instance di region lain (tidak ada biaya tambahan untuk region berbeda).

Catatan lain: VCN default dari Oracle sudah membuka port **22, 80, 443**. Port **8000** harus dibuka manual
(lihat langkah 3).

## 3. Buka port 8000

Di konsol Oracle:

1. **Networking → Virtual Cloud Networks →** klik VCN buatanmu
2. **Security Lists →** klik security list bawaan
3. **Add Ingress Rules**
   - Source CIDR: `0.0.0.0/0`
   - Destination Port: `8000`
   - Save

## 4. Pasang Docker di VM

Buka terminal (PowerShell di Windows), masuk ke folder kunci hasil unduhan tadi:

```powershell
cd $env:DOWNLOADS   # folder tempat file .pem disimpan
ssh -i "nama-kunci.pem" ubuntu@<IP_VM>
```

> Kalau muncul peringatan `UNPROTECTED PRIVATE KEY FILE`, perbaiki izinnya dulu di PowerShell:
> `icacls nama-kunci.pem /grant "$env:USERNAME:R"`

Di dalam VM, jalankan skrip persiapan yang sudah disertakan:

```bash
sudo apt-get update && sudo apt-get install -y git
# salin isi folder deploy/ ke VM (langkah 5), lalu:
bash parkir-ai/deploy/setup-server.sh
newgrp docker        # supaya grup docker aktif, atau logout lalu login lagi
docker --version
docker compose version
```

## 5. Unggah kode proyek

**Cara A — dari Windows (tanpa git), pakai tar + scp:**

```powershell
cd C:\Users\rahsy\Documents\kecerdasan
tar -czf parkir-ai.tar.gz parkir-ai
scp -i "C:\path\ke\nama-kunci.pem" parkir-ai.tar.gz ubuntu@<IP_VM>:/home/ubuntu/
ssh -i "C:\path\ke\nama-kunci.pem" ubuntu@<IP_VM>
```

Di VM:

```bash
tar -xzf ~/parkir-ai.tar.gz && cd ~/parkir-ai
```

**Cara B — lewat Git** (disarankan supaya update gampang):

```bash
cd ~ && git clone <url-repo-anda> parkir-ai && cd parkir-ai
```

Pastikan file `weights/slot.pt` dan `weights/vehicle.pt` ikut terunggah (±20 MB masing-masing),
karena tanpa keduanya deteksi tidak jalan.

**Membawa data lokal yang sudah ada** (posisi, slot, historis, unggahan dari laptop).
Tar `parkir-ai.tar.gz` di atas sudah ikut memuat folder `data/` (folder ini sengaja tidak
dimasukkan ke dalam image). Setelah container pertama kali jalan (langkah 6), salin isinya:

```bash
cd ~/parkir-ai
docker compose cp data/. parkir:/app/data/
docker compose restart
```

> Tanpa langkah ini aplikasi memulai dengan database kosong (bikin akun baru lewat langkah 7).

## 6. Build & jalankan

```bash
cd ~/parkir-ai
docker compose up -d --build
```

Pertama kali build mengunduh PyTorch CPU + dependensi (beberapa menit, image ±1,5–2 GB).

Cek status:

```bash
docker compose ps          # STATUS harus "healthy"
docker compose logs -f     # tekan Ctrl+C untuk keluar dari log
```

Aplikasi sekarang bisa dibuka di browser: **`http://<IP_VM>:8000`**

## 7. Buat akun admin pertama

Buka `http://<IP_VM>:8000` — karena belum ada pengguna, halaman login menyediakan form
**buat akun pertama**. Isi nama + kata sandi, selesai.

Alternatif lewat terminal:

```bash
cd ~/parkir-ai
docker compose exec -it parkir python run.py --buat-pengguna admin
```

## 8. HTTPS dengan domain (opsional)

Tanpa domain, aplikasi tetap jalan di `http://IP:8000` (cukup untuk demo/tugas).
Kalau punya domain (mis. dari Domainesia/Niagahoster/Namecheap), arahkan **A record** ke IP VM lalu:

1. Pasang Caddy di VM:
   ```bash
   sudo apt-get install -y debian-keyring debian-archive-keyring apt-transport-https curl
   curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' \
     | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
   curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' \
     | sudo tee /etc/apt/sources.list.d/caddy-stable.list >/dev/null
   sudo apt-get update && sudo apt-get install -y caddy
   ```
2. Salin `deploy/Caddyfile` ke `/etc/caddy/Caddyfile`, ganti `parkir.example.com` dengan domainmu,
   lalu `sudo systemctl restart caddy`.
3. Tutup port 8000 di security list + ufw (traffic sudah lewat Caddy), dan di `docker-compose.yml`
   ubah ports menjadi `"127.0.0.1:8000:8000"` agar aplikasi hanya bisa diakses dari Caddy.

## 9. Backup & perawatan

Semua data penting ada di Docker volume `parkir-data`
(`parkir.db`, unggahan, bingkai, kunci sesi). Backup manual:

```bash
cd ~/parkir-ai
docker run --rm -v parkir-ai_parkir-data:/data -v "$PWD":/out ubuntu \
  tar czf /out/backup-parkir-$(date +%F).tar.gz -C /data .
# unduh ke laptop:
scp -i kunci.pem ubuntu@<IP_VM>:'~/parkir-ai/backup-parkir-*.tar.gz' .
```

> Nama volume bisa dicek dengan `docker volume ls`.

Perawatan rutin:

| Kegiatan | Perintah |
|---|---|
| Lihat log | `docker compose logs -f` |
| Restart | `docker compose restart` |
| Update kode lalu rebuild | `git pull && docker compose up -d --build` |
| Masuk ke container (debug) | `docker compose exec parkir bash` |
| Hentikan | `docker compose down` (data tetap aman di volume) |

**Jaga agar instance tidak dianggap menganggur.** Oracle dapat menarik instance Always Free
yang benar-benar idle total. Pasang timer ringan yang menjalankan inferensi YOLO berkala:

```bash
crontab -e
```

tambahkan baris ini:

```
7 */6 * * * cd /home/ubuntu/parkir-ai && bash deploy/jaga-awake.sh >> /tmp/jaga-awake.log 2>&1
```

Selain itu, biasakan login ke konsol Oracle beberapa kali sebulan dan jangan membiarkan
instance 100% tidak tersentuh selama berminggu-minggu.

## 10. Masalah umum

| Gejala | Penyebab & solusi |
|---|---|
| `Out of host capacity` saat membuat VM | Region penuh → coba region lain (`ap-mumbai-1`, `ap-tokyo-1`, dst.) |
| Halaman tidak bisa dibuka dari browser | Port 8000 belum dibuka di Security List / ufw → ulangi langkah 3; cek `curl -I http://<IP>:8000` dari dalam VM |
| Container restart terus / `healthy` tidak muncul | `docker compose logs parkir` — umumnya OOM atau weights tidak ada |
| Model tidak tersedia (503) | `weights/slot.pt` / `weights/vehicle.pt` tidak ikut terunggah → cek `ls -lh weights/` |
| Upload foto/video gagal | Cek ukuran (batas 4 GB, bisa diubah via `PARKIR_BATAS_UNGGAH_GB`) dan `docker compose exec parkir df -h` |
| Kembali setelah VM di-recreate | Data hilang bersama instance → **selalu backup volume** (langkah 9) |
| Proses video lambat | ARM 2 OCPU sudah memadai untuk demo; kurangi `imgsz` di pengaturan posisi kalau perlu |

---

### Ringkasan arsitektur

```
Browser ──http://IP:8000──► Docker (container parkir-ai)
                              ├── FastAPI + Uvicorn (1 proses)
                              ├── YOLO weights/ (slot.pt, vehicle.pt)
                              └── volume parkir-data → /app/data  (SQLite + unggahan)
```

Kenapa Docker: PyTorch + OpenCV + FFmpeg susah dipasang manual, image membuat hasil build
di laptop dan di server **sama persis**, dan Docker volume menjaga SQLite tetap utuh saat
container di-rebuild.
