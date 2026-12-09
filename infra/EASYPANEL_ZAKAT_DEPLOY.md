# Panduan Deploy `isf-app` (Portal Zakat) ke EasyPanel UI

Panduan ini memindahkan stack `isf-zakat` yang berjalan via `docker compose` standalone agar terdaftar dan dikelola langsung di **EasyPanel UI** (`https://ops.nuwislab.my.id`).

---

## Prasyarat (Sudah Terkonfigurasi di Server)

1. Database `mziss_laz` sudah di-restore, dimigrasi (`infra/db/legacy-migration`), dan di-`ANALYZE`.
2. Database `isf_auth_zakat` sudah disinkronkan (`sync-users`).
3. PostgreSQL host sudah listen di `*` (`5432`) dengan `pg_hba.conf` + `ufw` mengizinkan subnet Docker (`172.16.0.0/12`, `10.0.0.0/8`).
4. `apps_zakat/web-vue/vite.config.ts` sudah mengizinkan `allowedHosts: true`.
5. `apps_zakat/bff-api/app/services/proxy.py` sudah menggunakan `timeout=30.0` untuk `get_report_api`.

---

## Langkah 1 — Hentikan Stack Standalone & Hapus Config Traefik Manual

Jalankan di terminal server agar port dan domain tidak bentrok saat EasyPanel melakukan deploy:

```bash
cd /home/ubuntu/workshop/isf-app/infra
sudo docker compose -f docker-compose.zakat.yml -f docker-compose.zakat.easypanel.yml down
sudo rm -f /etc/easypanel/traefik/config/isf-zakat.yaml
```

> Catatan: Database `mziss_laz` dan `isf_auth_zakat` di PostgreSQL host tidak ikut terhapus.

---

## Langkah 2 — Buat Project & Service Docker Compose di EasyPanel UI

1. Buka EasyPanel UI di `https://ops.nuwislab.my.id`.
2. Klik **Projects → Create Project**, beri nama `isf-app`.
3. Di dalam project `isf-app`, klik **+ Service → Docker Compose**, beri nama `zakat`.
4. Pada tab **Compose**, tempel konfigurasi berikut (menggunakan path absolut `/home/ubuntu/workshop/isf-app/...` karena direktori kerja Compose EasyPanel berada di `/etc/easypanel/projects/isf-app/zakat/code/`):

```yaml
services:
  api-python:
    image: isf-zakat-api-python:dev
    build:
      context: /home/ubuntu/workshop/isf-app/apps_zakat/api-python
      dockerfile: Dockerfile.dev
    restart: unless-stopped
    extra_hosts:
      - "host.containers.internal:host-gateway"
    environment:
      APP_ENV: development
      DOMAIN: zakat
      DATABASE_URL: postgresql://transaction:<PASSWORD_DB>@host.containers.internal:5432/mziss_laz
      ISF_AUTH_DATABASE_URL: postgresql://postgres:<PASSWORD_DB>@host.containers.internal:5432/isf_auth_zakat
      # [TUTUP-BUKU] JANGAN set ACCOUNTING_CLOSE_ENABLED=true di produksi sebelum cutover (lihat catatan di bawah).
    volumes:
      - /home/ubuntu/workshop/isf-app/apps_zakat/api-python:/app
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request, sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health', timeout=2).status == 200 else 1)"]
      interval: 10s
      timeout: 3s
      retries: 5
      start_period: 10s

  report-api:
    image: isf-zakat-report-api:dev
    build:
      context: /home/ubuntu/workshop/isf-app/apps_zakat/report-api
      dockerfile: Dockerfile.dev
    restart: unless-stopped
    extra_hosts:
      - "host.containers.internal:host-gateway"
    environment:
      APP_ENV: development
      DOMAIN: zakat
      DATABASE_URL: postgresql://transaction:<PASSWORD_DB>@host.containers.internal:5432/mziss_laz
      DWH_DATABASE_URL: postgresql://transaction:<PASSWORD_DB>@host.containers.internal:5432/mziss_laz
    volumes:
      - /home/ubuntu/workshop/isf-app/apps_zakat/report-api:/app
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request, sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health', timeout=2).status == 200 else 1)"]
      interval: 10s
      timeout: 3s
      retries: 5
      start_period: 10s

  bff-api:
    image: isf-zakat-bff-api:dev
    build:
      context: /home/ubuntu/workshop/isf-app/apps_zakat/bff-api
      dockerfile: Dockerfile.dev
    restart: unless-stopped
    extra_hosts:
      - "host.containers.internal:host-gateway"
    environment:
      APP_ENV: development
      DOMAIN: zakat
      API_PYTHON_BASE_URL: http://api-python:8000
      REPORT_API_BASE_URL: http://report-api:8000
      SESSION_SECRET: dev-secret-zakat-change-me
      CORS_ORIGIN: https://isf-zakat.ekyqmp.easypanel.host,http://localhost:5173
      AUTH_PROVIDERS: password,google
      ISF_AUTH_DATABASE_URL: postgresql://transaction:<PASSWORD_DB>@host.containers.internal:5432/isf_auth_zakat
      GOOGLE_OAUTH_REDIRECT_URL: https://isf-zakat.ekyqmp.easypanel.host/api/auth/google/callback
      GOOGLE_ALLOWED_DOMAINS: ihsansolusi.co.id
      FRONTEND_BASE_URL: https://isf-zakat.ekyqmp.easypanel.host
    volumes:
      - /home/ubuntu/workshop/isf-app/apps_zakat/bff-api:/app
      - bff-data:/data
    depends_on:
      api-python:
        condition: service_healthy
      report-api:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request, sys; sys.exit(0 if urllib.request.urlopen('http://localhost:7000/health', timeout=2).status == 200 else 1)"]
      interval: 10s
      timeout: 3s
      retries: 5
      start_period: 15s

  web-vue:
    image: isf-zakat-web-vue:dev
    build:
      context: /home/ubuntu/workshop/isf-app/apps_zakat/web-vue
      dockerfile: Dockerfile.dev
    restart: unless-stopped
    environment:
      VITE_BFF_PORT: "7000"
      VITE_API_BASE_URL: https://isf-zakat.ekyqmp.easypanel.host
      VITE_PORTAL_DOMAIN: zakat
      CHOKIDAR_USEPOLLING: "true"
    volumes:
      - /home/ubuntu/workshop/isf-app/apps_zakat/web-vue:/app
      - /app/node_modules
    depends_on:
      bff-api:
        condition: service_healthy
    healthcheck:
      test: ["CMD-SHELL", "wget -q --spider http://127.0.0.1:5173/ || exit 1"]
      interval: 15s
      timeout: 5s
      retries: 5
      start_period: 30s

volumes:
  bff-data:
```

> Jika ingin memakai domain custom (misal `zakat.nuwislab.my.id`), ganti `isf-zakat.ekyqmp.easypanel.host` di `CORS_ORIGIN`, `GOOGLE_OAUTH_REDIRECT_URL`, `FRONTEND_BASE_URL`, dan `VITE_API_BASE_URL` ke domain tersebut, lalu arahkan DNS A record ke `101.32.167.40`.

---

## Langkah 3 — Daftarkan Domain di Tab **Domains**

Di service `zakat` pada EasyPanel UI, buka tab **Domains → Add Domain** dan tambahkan 2 rule:

1. **Frontend (`web-vue`):**
   - **Host:** `isf-zakat.ekyqmp.easypanel.host`
   - **Path:** `/`
   - **Target Service:** `web-vue`
   - **Port:** `5173`
   - **HTTPS:** Aktif

2. **BFF API (`bff-api`):**
   - **Host:** `isf-zakat.ekyqmp.easypanel.host`
   - **Path:** `/api`
   - **Target Service:** `bff-api`
   - **Port:** `7000`
   - **HTTPS:** Aktif

---

## Langkah 4 — Deploy & Verifikasi

1. Klik **Save** lalu **Deploy** di EasyPanel UI.
2. Setelah semua service berstatus hijau/healthy di dashboard EasyPanel, buka `https://isf-zakat.ekyqmp.easypanel.host` dan uji login serta dashboard.

---

## Catatan — Saklar Tutup Buku/BackDate (`ACCOUNTING_CLOSE_ENABLED`)

- api-python membaca env `ACCOUNTING_CLOSE_ENABLED` (default **`false`**). Di produksi **jangan di-set**
  (atau set `false`) selama Tutup Buku masih dijalankan aplikasi lama (menu legacy Transaksi → Tutup Buku `TR0037`).
  Bila `false`: halaman Tutup Buku read-only, pengajuan Tutup Buku/BackDate ditolak (409), dispatcher menolak.
- Saklar **tidak** diturunkan dari `APP_ENV` (dev eksternal juga berjalan `APP_ENV=production`).
- Cutover (eksekusi terpisah, instruksi eksplisit user — lihat `docs/todos/2026-12-09-001-tutup-buku-backdate/plan.md`
  §Runbook Cutover): rilis prasyarat posting (P1) + report-api (P3) → backfill dry-run → matikan menu legacy TR0037/BackDate
  → apply `infra/db/migrations/transaction/015_accounting_close_run.sql` (+ `016` opsional, `CONCURRENTLY`) → set
  `ACCOUNTING_CLOSE_ENABLED=true` pada service `api-python` → restart api-python → apply seed menu & `otorisasi.entity_config`.
