# Panduan Deploy `isf-app` (Portal Zakat) ke EasyPanel via GitHub

Panduan ini men-deploy `isf-app` ke **EasyPanel** langsung dari repository GitHub (`git@github.com:wisnu/isf-app.git`), sehingga folder `/home/ubuntu/workshop/isf-app` tetap bersih dan khusus dipakai untuk **development lokal**.

---

## Arsitektur & File Produksi

- `apps_zakat/api-python/Dockerfile` — FastAPI (`uvicorn` port `8000`, tanpa `--reload`)
- `apps_zakat/report-api/Dockerfile` — FastAPI (`uvicorn` port `8000`, tanpa `--reload`)
- `apps_zakat/bff-api/Dockerfile` — FastAPI BFF (`uvicorn` port `7000`, tanpa `--reload`)
- `apps_zakat/web-vue/Dockerfile` + `nginx.conf` — Multi-stage `npm run build` → `nginx:alpine` port `80` (SPA fallback)
- `infra/docker-compose.zakat.prod.yml` — Compose stack untuk EasyPanel (**tanpa** bind-mount folder lokal & **tanpa** publish port host, sehingga tidak bentrok dengan dev stack).

---

## Prasyarat di Server & GitHub

1. **Push perubahan terbaru ke GitHub (`main`):**
   Pastikan file-file di atas serta perbaikan di `apps_zakat/web-vue/vite.config.ts` dan `apps_zakat/bff-api/app/services/proxy.py` sudah di-commit dan di-push ke `origin/main`.
2. **Koneksi GitHub di EasyPanel:**
   Di EasyPanel UI (`https://ops.nuwislab.my.id`), buka **Settings → GitHub**, hubungkan akun GitHub / Deploy Key agar EasyPanel bisa clone repo `wisnu/isf-app`.
3. **Database PostgreSQL Host:**
   - Pastikan `listen_addresses = '*'`, `pg_hba.conf`, dan `ufw` sudah mengizinkan subnet Docker (`172.16.0.0/12`, `10.0.0.0/8`) ke port `5432`.
   - Jika ingin memisahkan database **EasyPanel (staging/prod)** dari **Development (`/home/ubuntu/workshop/isf-app`)**, buat database terpisah (misal `mziss_laz_prod` dan `isf_auth_zakat_prod`) lalu set di tab **Environment** EasyPanel.

---

## Langkah 1 — Hentikan Stack Standalone Sementara (Jika Domain Sama)

Jika EasyPanel akan memakai domain yang sama (`isf-zakat.ekyqmp.easypanel.host`), hentikan dulu stack standalone dan hapus config Traefik manual:

```bash
cd /home/ubuntu/workshop/isf-app/infra
sudo docker compose -f docker-compose.zakat.yml -f docker-compose.zakat.easypanel.yml down
sudo rm -f /etc/easypanel/traefik/config/isf-zakat.yaml
```

*(Jika EasyPanel memakai domain berbeda, misal `zakat.nuwislab.my.id`, stack dev di `/home/ubuntu/workshop/isf-app` tetap bisa berjalan berdampingan di port `5173`/`7000`/`8000`/`8010` karena `docker-compose.zakat.prod.yml` tidak mengikat port host.)*

---

## Langkah 2 — Buat Service Compose dari GitHub di EasyPanel UI

1. Buka EasyPanel UI (`https://ops.nuwislab.my.id`).
2. Buat atau buka Project `isf-app`.
3. Klik **+ Service → Compose** (`Compose BETA`), beri nama misalnya `zakat`.
4. Pada panel **Source**, pilih tab **Git** lalu isi:
   - **Repository URL:** `git@github.com:wisnu/isf-app.git` *(pakai format SSH untuk repo private)*
   - **Branch:** `main`
   - **Build Path:** `/` *(wajib `/` agar `build.context: ../apps_zakat/...` di dalam compose bisa membaca folder `apps_zakat/` dari root repo)*
   - **Docker Compose File:** `infra/docker-compose.zakat.prod.yml`
5. Klik **Save**.
6. Jika repo bersifat **private**, klik **Generate SSH Key** di bawah tombol Save, salin public key yang muncul, lalu tambahkan ke GitHub (**Repo `wisnu/isf-app` → Settings → Deploy keys → Add deploy key**, biarkan *Read-only* tanpa centang *Allow write access*).
7. Pada panel **Environment**, sesuaikan variabel bila perlu (terutama jika memakai domain custom atau DB terpisah):

```env
DATABASE_URL_ZAKAT=postgresql://transaction:<PASSWORD_DB>@host.containers.internal:5432/mziss_laz
DWH_DATABASE_URL_ZAKAT=postgresql://transaction:<PASSWORD_DB>@host.containers.internal:5432/mziss_laz
ISF_AUTH_DATABASE_URL_ZAKAT=postgresql://transaction:<PASSWORD_DB>@host.containers.internal:5432/isf_auth_zakat
SESSION_SECRET_ZAKAT=ganti-dengan-secret-random-panjang
CORS_ORIGIN=https://zakat.nuwislab.my.id
FRONTEND_BASE_URL=https://zakat.nuwislab.my.id
VITE_API_BASE_URL=https://zakat.nuwislab.my.id
GOOGLE_OAUTH_REDIRECT_URL=https://zakat.nuwislab.my.id/api/auth/google/callback
```

*(Ganti `zakat.nuwislab.my.id` dengan `isf-zakat.ekyqmp.easypanel.host` jika belum memakai domain custom.)*

---

## Langkah 3 — Daftarkan Domain di Tab **Domains**

Di service `zakat` pada EasyPanel UI, buka tab **Domains → Add Domain** dan tambahkan 2 rule:

1. **Frontend (`web-vue`):**
   - **Host:** `zakat.nuwislab.my.id` (atau `isf-zakat.ekyqmp.easypanel.host`)
   - **Path:** `/`
   - **Target Service:** `web-vue`
   - **Port:** `80`
   - **HTTPS:** Aktif

2. **BFF API (`bff-api`):**
   - **Host:** `zakat.nuwislab.my.id` (sama dengan di atas)
   - **Path:** `/api`
   - **Target Service:** `bff-api`
   - **Port:** `7000`
   - **HTTPS:** Aktif

---

## Langkah 4 — Deploy & Auto-Deploy

1. Klik **Save** lalu **Deploy** di EasyPanel UI.
2. *(Opsional)* Aktifkan **Auto Deploy** di tab Source / Webhook EasyPanel agar setiap `git push` ke branch `main` otomatis membangun ulang dan merilis ke EasyPanel.
3. Sementara itu, di folder `/home/ubuntu/workshop/isf-app`, Anda tetap bebas menjalankan stack development kapan saja dengan:
   ```bash
   cd /home/ubuntu/workshop/isf-app/infra
   sudo docker compose -f docker-compose.zakat.yml up -d --build
   ```
