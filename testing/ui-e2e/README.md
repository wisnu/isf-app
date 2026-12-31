# QA Browser (Playwright) — isf-app, portal Zakat

Tool QA berbasis browser untuk FE `web-vue`. Skenario dapat **dipilih** (id/tag/menu interaktif) dan **dikonfigurasi** (headless/headed, slowMo, browser, viewport, timeout, retry, screenshot/video/trace, user). Berjalan di **Windows (PowerShell/cmd), Linux, dan macOS** — semua lewat Node, tanpa skrip shell.

Default **read-only**: skenario yang menulis data ber-tag `write` dan hanya jalan dengan `--allow-write`.

## Instalasi

**Prasyarat wajib: Node.js ≥ 18 (disarankan LTS 20+).** Tool ini berbasis Playwright (Node), jadi Node harus terpasang. Cek dengan `node -v`.
Belum punya? Unduh installer LTS dari https://nodejs.org, atau Windows: `winget install OpenJS.NodeJS.LTS`, macOS: `brew install node`, Linux: lewat nvm/paket distro.
Developer FE biasanya sudah punya Node (sama dengan kebutuhan `web-vue`).

```bash
cd testing/ui-e2e
npm install
npx playwright install chromium     # sekali; ke-cache di ~/.cache/ms-playwright (Windows: %USERPROFILE%\AppData\Local\ms-playwright)
```

Linux server tanpa library sistem browser: `sudo npx playwright install-deps chromium` (hanya Linux, sekali).

## Kredensial (jangan di-commit)

Username ada di `qa.config.json` → `users` (profil → username). **Password hanya dari env** `QA_PASS_<PROFIL>` atau file `.env.local` (gitignored):

```bash
cp .env.example .env.local      # PowerShell: Copy-Item .env.example .env.local
# isi QA_PASS_HADI=..., QA_PASS_RAIS=..., QA_PASS_ADM=...
```

Atau per sesi:

```bash
export QA_PASS_HADI=xxxx QA_PASS_RAIS=xxxx QA_PASS_ADM=xxxx           # bash/zsh
```
```powershell
$env:QA_PASS_HADI='xxxx'; $env:QA_PASS_RAIS='xxxx'; $env:QA_PASS_ADM='xxxx'   # PowerShell
```
```bat
set QA_PASS_HADI=xxxx                                                  :: cmd
```

Profil tanpa password → skenarionya **SKIP** dengan pesan jelas (bukan crash). Profil: `hadi` (DIST/SPVDIST, semua cabang), `rais` (ACC/KEU, cabang tunggal 001), `adm` (semua role; dipakai skenario yang butuh menu `dashboard.collection`, yang tidak dimiliki HADI; cabang tunggal), `admall` (ADMALLTEST: salinan ADM dengan akses semua cabang, hanya DB dev; dipakai Dashboard Konsolidasi).

## Perintah

`npm run qa -- <opsi>` sama dengan `node run.mjs <opsi>` (pakai `node run.mjs` bila PowerShell lama menelan `--`).

```bash
node run.mjs --list                              # daftar skenario + tag + deskripsi
node run.mjs --tag smoke                         # per tag (boleh koma: smoke,report)
node run.mjs --scenario login-logout,pagination-top
node run.mjs --all
node run.mjs                                     # tanpa argumen di terminal → menu interaktif
```

Menu interaktif: ketik nomor (`1,3` / `2-4`), `a` = semua, `t:smoke` = per tag.

Opsi konfigurasi (prioritas **CLI > env `QA_*` > `qa.config.json`**):

| Opsi CLI | Env | Keterangan |
|---|---|---|
| `--base-url URL` | `QA_BASE_URL` | default URL dev eksternal; host produksi **diblokir** (`blockedHosts`) |
| `--headed` / `--headless` | `QA_HEADED` | tampilkan browser |
| `--slowmo MS` | `QA_SLOWMO` | jeda tiap aksi |
| `--browser` | `QA_BROWSER` | `chromium` (teruji), `firefox`, `webkit` (perlu `npx playwright install firefox`) |
| `--viewport WxH` | `QA_VIEWPORT` | mis. `1366x768` |
| `--retries N` `--workers N` `--timeout MS` | `QA_RETRIES` `QA_WORKERS` `QA_TIMEOUT_TEST` | timeout lain: `QA_TIMEOUT_ACTION/NAV/EXPECT` |
| `--screenshot` | `QA_SCREENSHOT` | `off` / `on-failure` / `always` |
| `--video` | `QA_VIDEO` | `off` / `on-failure` / `always` |
| `--trace` | `QA_TRACE` | `off` / `on` / `on-failure` / `on-first-retry` |
| `--output-dir DIR` | `QA_OUTPUT_DIR` | default `report` (relatif ke folder ini) |
| `--user PROFIL=USERNAME` | `QA_USER_<PROFIL>` | ganti username profil (password tetap `QA_PASS_<PROFIL>`) |
| `--allow-write` | `QA_ALLOW_WRITE` | izinkan skenario ber-tag `write` |
| `--dry-run` | – | cetak config efektif + launch options, tanpa menjalankan browser |
| `--open-dashboard` | – | buka dashboard setelah run, atau dashboard terakhir bila tanpa seleksi |
| `--show-report` | – | buka laporan HTML terakhir |

### Contoh

bash / zsh:
```bash
node run.mjs --tag smoke --headed --slowmo 300
QA_BASE_URL=http://localhost:5173 node run.mjs -s dashboard-penghimpunan     # env satu perintah (bash)
export QA_BASE_URL=https://dev.contoh.id/ && node run.mjs --all
xvfb-run -a node run.mjs --tag smoke --headed                                # Linux server tanpa layar (opsional)
```

PowerShell:
```powershell
node run.mjs --tag smoke --headed --slowmo 300
$env:QA_BASE_URL='http://localhost:5173'; node run.mjs -s dashboard-penghimpunan
node run.mjs -s login-logout --user hadi=WISNU
Remove-Item Env:QA_BASE_URL            # kembalikan ke default
```

## Tiga cara menjalankan

1. **Headless di server** (default): `node run.mjs --tag smoke`.
2. **Headed di laptop** (Windows/macOS/Linux desktop, jalan langsung): `node run.mjs --tag smoke --headed --slowmo 300` dengan `QA_BASE_URL` ke URL dev eksternal.
3. **Linux server tanpa DISPLAY**: `xvfb-run -a node run.mjs --tag smoke --headed` (opsi khusus Linux; tidak diperlukan di Windows/macOS).

> Catatan `baseUrl`: FE yang dibuka harus memanggil API pada origin yang sama atau yang mengizinkan cookie sesi. Instance `http://localhost:5173` di host dev kami dikonfigurasi `VITE_API_BASE_URL` ke URL eksternal sehingga login via localhost gagal (cookie lintas-origin) — gunakan URL eksternal tersebut.

## Laporan

- Terminal: PASS/FAIL/SKIP per skenario + durasi + ringkasan; **exit code ≠ 0** bila ada FAIL (2 = salah argumen/config).
- Dashboard: `report/dashboard/index.html` (buka langsung lewat file:// di Windows/Linux, tanpa server). Ringkasan PASS/FAIL/SKIP dan persentase PASS dari total, matriks modul/grup, filter dan pencarian skenario. Klik baris untuk langkah, error, alasan skip, screenshot, video dan trace. Skenario lama masuk modul `lainnya`. Artefak disalin ke `report/dashboard/assets/`; salin seluruh folder dashboard bila ingin memindahkannya.
- Buka dashboard setelah run: `node run.mjs --tag smoke --open-dashboard`. Buka dashboard terakhir: `npm run qa:dashboard`. Untuk output khusus gunakan `--output-dir` yang sama. Trace dapat dibuka dengan `npx playwright show-trace report/dashboard/assets/<file>.zip` (sesuaikan lokasi output).
- HTML Playwright: `report/html/index.html` (`node run.mjs --show-report`); artefak (screenshot/video/trace) di `report/artifacts/`.
- Setiap skenario otomatis gagal bila ada **console error**, `pageerror`, atau **response HTTP 5xx** (`lib/console-guard.mjs`). Pola yang diabaikan: `ignoreConsole` di config atau `guard.allow(/regex/)` di skenario.

### Perubahan data DB (satu file Markdown per run)

Setiap run menghasilkan **satu** file `report/db-changes/<YYYYMMDD-HHMMSS>_<skenario>.md` yang berisi semua baris yang di-INSERT/UPDATE di DB selama run, dari semua skenario sekaligus. Gunanya untuk mengecek apakah data yang tersimpan sudah benar. Nama file mengikuti skenario yang dijalankan, misalnya `20261223-223208_finance-cash-advance-approve.md`, `…_a+b+c.md` untuk 2–3 skenario, atau `…_a+12-lainnya.md` untuk banyak skenario. Waktu memakai `timezoneId` dari config.

- **Ringkasan** berisi skenario, status, jam, dan tabel yang berubah beserta jumlah barisnya.
- Ada satu bagian **per skenario** yang berisi satu tabel per tabel DB. Kolom `operasi` berisi `INSERT`/`UPDATE` yang ditebak dari kolom waktu buat (`created_at`, `inputdate`, `datecreate`, …), atau `INSERT/UPDATE` bila tidak bisa ditebak. Tabel dengan ≤5 baris ditampilkan terbalik (satu baris per kolom) agar tetap mudah dibaca. Kolom yang kosong di semua baris disembunyikan, dan kolom rahasia (password/token/hash/sesi) ditampilkan `***`. Nilai yang panjang (mis. `payload` JSON) dipotong di tabel, lalu ditampilkan lengkap di bagian **Nilai lengkap**.
- Login di awal run masuk ke bagian `(di luar skenario: login/setup/proses lain)`.
- **Statistik tabel** berisi jumlah INSERT/UPDATE/DELETE dari PostgreSQL untuk seluruh run.
- Koneksi DB **hanya membaca**. Atur `QA_DB_<LABEL>` di `.env.local` (lihat `.env.example`). Di host dev, bila tidak diset, koneksi otomatis diambil dari `infra/.env`. Tanpa koneksi DB, fitur ini nonaktif dan run tetap berjalan normal.
- **Dari laptop client** (Windows/macOS/Linux): laptop tidak punya `infra/.env`, sehingga perekaman DB otomatis nonaktif. Test UI tetap berjalan, hanya file MD yang tidak dibuat. Supaya MD tetap terbentuk, buat tunnel SSH ke server dev (jangan membuka port DB ke internet), lalu isi `.env.local` di laptop:

  ```bash
  ssh -N -L 15432:localhost:5432 ubuntu@<host-server-dev>     # biarkan terbuka selama test; PowerShell pun bisa (OpenSSH bawaan)
  ```
  ```
  QA_DB_BUSINESS=postgresql://<user>:<password>@localhost:15432/mziss_laz_dev
  QA_DB_AUTH=postgresql://<user>:<password>@localhost:15432/isf_auth_zakat_dev
  ```
  User dan password DB sama dengan yang ada di `infra/.env` server. Saat berhasil, terminal menampilkan `Rekam perubahan DB: aktif → business=mziss_laz_dev, auth=isf_auth_zakat_dev`.
- Keterbatasan: nilai sebelum UPDATE tidak tersedia (yang tampil adalah versi terakhir baris), DELETE hanya berupa jumlah, dan aktivitas user atau proses lain di DB dev pada jam yang sama ikut tercatat. Dispatcher background yang selesai setelah skenario berakhir akan masuk ke skenario berikutnya atau ke "di luar skenario". Akhir run menunggu ±11 detik agar statistik PostgreSQL ter-flush.

## Skenario awal

| id | tag | user | Verifikasi |
|---|---|---|---|
| `login-logout` | smoke, auth | hadi | login salah → error, login benar, logout |
| `sidebar-navigation` | smoke, rbac | hadi, rais | rail domain sesuai menu `view` role (dari `/api/auth/me`); tiap domain + sampel link terbuka tanpa Access Denied/5xx |
| `dashboard-penghimpunan` | dashboard, smoke | adm | KPI, canvas grafik, filter bulan/tahun mengubah data (periode data dev: Okt 2026) |
| `report-no-autoload` | report | adm | tidak ada request data saat mount; data muncul setelah "Tampilkan"; Export nonaktif sebelum data |
| `pagination-top` | crud, ui-rule | adm | paginator & "Showing X–Y of Z records" di atas tabel |
| `distribution-list-period` | distribution, list, smoke | hadi | 8 daftar Program/Penyaluran auto-load periode 2 bulan, pagination bila tersedia, dan validasi input tanggal Pengembalian tanpa request |
| `upload-hc-zis` | upload, needs-fixture | adm | Upload ZIS Rutin: baca `fixtures/zis-hc.xls` → info batch, rekap per dana, tabel + filter/cari; tombol simpan sesuai status duplikat (tidak disubmit); tanpa fixture → SKIP |
| `upload-zis-multi-bank` | upload, needs-fixture | adm | Upload ZIS Multi Bank: baca `fixtures/zis-multi-bank.xls` → info batch, rekap produk, tabel; simpan aktif hanya setelah Keterangan diisi (tidak disubmit); tanpa fixture → SKIP |
| `authorization-hc-zis` | upload, authorization, **write**, needs-fixture | adm | Submit `fixtures/zis-hc-qa.xls` (periode `PERIODE QA E2E OTORISASI`) → buka drawer di Otorisasi → info batch + rekap dana + tabel **sama persis** dengan halaman input → **tolak** (tidak pernah di-approve, tidak ada posting). Bisa diulang |
| `authorization-zis-multi-bank` | upload, authorization, **write**, needs-fixture | adm | Submit `fixtures/zis-multi-bank.xls` → drawer Otorisasi = tampilan input (+ Keterangan Batch) → **tolak**. Bisa diulang |
| `upload-zis-non-routine` | upload, needs-fixture | adm | Upload ZIS Non Rutin: pilih bank + file (env `ZNR_FIXTURE`, `ZNR_BANK_QUERY`) → info batch, grand total, tabel; proses aktif hanya setelah Keterangan diisi (tidak disubmit); tanpa fixture → SKIP |
| `finance-cash-advance-approve` | cash-advance, authorization, **write** | adm + admall | Input Penyerahan Uang Muka Rp 10.000 (karyawan & rekening kas opsi pertama, `CA_EMPLOYEE_QUERY`) → PENDING → ADMALLTEST otorisasi → tunggu AUTHORIZED. **Memposting** transaksi + jurnal di DB dev (tidak dibatalkan). `CA_SUBMISSION_ID=<id>` melanjutkan submission PENDING |

Catatan: logout membatalkan sesi server user tsb, jadi skenario yang logout/login ulang diberi `endsSession: true` di `meta` dan selalu dijalankan **paling akhir**.

Parameter data (periode dashboard, path laporan/daftar, jumlah sampel link) ada di `qa.config.json` → `data`.

## Fixture: pengacak & generator

File uji ada di `fixtures/` dan **sudah diacak** (tidak ada data donatur asli). Detail lengkapnya ada di `fixtures/README.md`.
Dua script di `tools/` membutuhkan xlrd, xlwt, dan openpyxl:

| Script | Fungsi |
|---|---|
| `tools/scramble_fixtures.py <dir-asli> fixtures/` | Mengacak nama, NIP/Pernr, telp, tgl/tempat lahir, keterangan, dan rekening pengirim. Nominal, jumlah baris, dan layout tetap, jadi hasil parse identik. Seed acak dan tidak disimpan (tidak bisa dibalik). **Wajib** dijalankan sebelum meng-commit fixture baru dari data asli. File asli disimpan di luar repo. |
| `tools/generate_fixtures.py <hc\|multi-bank\|mandiri\|bsi\|bsm\|all>` | Membuat variasi dari fixture teracak: `--month YYYY-MM` (geser tanggal; untuk HC juga mengganti periode, jadi tidak terdeteksi duplikat), `--date YYYY-MM-DD` (multi-bank), `--period TEKS` (HC), dan `--amount keep\|random\|scale` dengan `--scale F` dan `--seed N`. Nilai turunan dihitung ulang: Total ZIS/GRAND TOTAL, Nominal = Σ produk, saldo berjalan, dan total header. Hasilnya di `fixtures/generated/` (gitignored). |

```bash
python tools/generate_fixtures.py hc --month 2026-11 --amount random      # → fixtures/generated/zis-hc-2026-11-random.xls
python tools/generate_fixtures.py all --month 2027-01 --amount random --seed 7
```

Host tanpa xlwt bisa menjalankannya lewat container api-python:
`sudo -n docker run --rm -u $(id -u):$(id -g) -e HOME=/tmp -v $PWD:/q -w /q isf-zakat-api-python:dev sh -c "pip install -q --target /tmp/x xlwt && PYTHONPATH=/tmp/x python tools/generate_fixtures.py <jenis> ..."`

Untuk memakai file hasil generator di skenario, arahkan `setInputFiles` ke `fixtures/generated/...`, atau ke env seperti `ZNR_FIXTURE` untuk Non Rutin.

## Menguji semua menu modul

Satu skenario read-only untuk setiap menu Keuangan (62 menu sidebar + 14 halaman tambah). Gunakan CLI yang sama di Linux dan Windows.

bash / zsh:

```bash
node run.mjs --tag finance
node run.mjs --tag finance-report
node run.mjs -s finance-coa,finance-report-trial-balance
node run.mjs -s finance-coa --headed --slowmo 300
node tools/check-menu-coverage.mjs finance
```

PowerShell:

```powershell
node run.mjs --tag finance
node run.mjs --tag finance-report
node run.mjs -s 'finance-coa,finance-report-trial-balance'
node run.mjs -s finance-coa --headed --slowmo 300
node tools/check-menu-coverage.mjs finance
```

Untuk memilih secara interaktif, jalankan `node run.mjs`, lalu ketik `t:finance-report` atau nomor skenario. Tag grup mengikuti ID grup (`finance-dashboard`, `finance-master`, `finance-budget`, `finance-transaction`, `finance-inquiry`, `finance-upload`, `finance-report`, `finance-monitoring`). Tag tipe seperti `list` berlaku lintas modul.

Data menu ada di `scenarios/finance-menus.mjs`. Tambahkan satu baris `{ group, menu, path, key, type }` per menu dan baris untuk route `/create` jika ada. ID diturunkan dari path, misalnya `/finance/reports/trial-balance` → `finance-report-trial-balance`. Override opsional `user` (default `adm`), `heading` (regex), `skip` (alasan), `allow` (regex pengecualian guard), `pagination: false` (daftar pendek tanpa paginator, hanya tipe `list`), dan `extra(page, { expect, test })` untuk cek tambahan atau mengisi filter laporan sebelum Tampilkan. Beri alasan pada pengecualian agar dapat ditinjau.

| Tipe | Pemeriksaan |
|---|---|
| `dashboard` | Kartu KPI atau grafik tampil dan widget bebas error. |
| `list` | Daftar atau kondisi kosong tampil, serta teks Showing dan kontrol paginator berada di atas tabel berisi data. |
| `form` | Heading dan field formulir tampil tanpa submit. |
| `report` | Prompt awal dan Export nonaktif, request data hanya setelah Tampilkan. |
| `upload` | Input file dan kontrol upload tampil, proses/simpan belum dapat dijalankan. |

Untuk modul lain, buat `scenarios/<modul>-menus.mjs` dengan `export const menus = [...]`, pemetaan label grup ke slug, dan `export const scenarios = menuScenarios('<modul>', groups, menus)` (impor dari `../lib/page-checks.mjs`). Helper menambahkan tag dan annotation `module`, `group`, `menu`, `path`, `menu_key` untuk laporan HTML. Cek cakupan dengan `node tools/check-menu-coverage.mjs <modul>` dan pastikan hasil `--list` benar sebelum run.

## Menambah skenario

1. Salin `scenarios/_template.mjs` → `scenarios/<id>.mjs` (berawalan `_` diabaikan).
2. Ekspor `meta {id, title, tags, user, description}` dan `run({ qa, expect, test })`.
3. `const { page, guard } = await qa.open('<profil>')` — sesi ter-login (login sekali per profil di awal run, `storageState` di `.auth/`), skip otomatis bila password tak ada. `qa.anonymous()` untuk sesi tanpa login. Profil baru: tambahkan di `qa.config.json` → `users`.
4. Locator utamakan role/label/teks; tambahkan `data-testid` di FE hanya bila terpaksa. Skenario yang menulis data: tag `write`. Prasyarat tak terpenuhi: `test.skip(true, 'alasan')`.
5. Cek `node run.mjs --list`, lalu `node run.mjs -s <id> --headed --slowmo 300`.

## Debug

```bash
node run.mjs -s <id> --headed --slowmo 300         # lihat browser
node run.mjs -s <id> --trace on --video always     # rekam
npx playwright show-trace report/artifacts/<folder>/trace.zip
```
PowerShell: `$env:PWDEBUG='1'; node run.mjs -s <id> --headed` · bash: `PWDEBUG=1 node run.mjs -s <id> --headed` (Playwright Inspector; step-through).
Error context (snapshot halaman saat gagal): `report/artifacts/<folder>/error-context.md`.

## Struktur

```
run.mjs               CLI (pilih skenario, config, jalankan Playwright)
qa.config.json        config (tanpa secret)       .env.example → .env.local (password, gitignored)
playwright.config.mjs lib/{config,scenarios,auth,console-guard,fixtures,global-setup,helpers,run-context,runner.spec,summary-reporter,dashboard-reporter}.mjs
scenarios/            satu file per skenario      fixtures/  file uji teracak (generated/ = hasil generator, gitignored)
tools/                scramble_fixtures.py (acak data sensitif) · generate_fixtures.py (variasi tanggal & nominal)
```

## Audit responsif HP (#42)

`tools/mobile-audit.mjs` membuka **semua route statis** (dibaca dari router aplikasi) di 375px dan 1440px, lalu mencatat
overflow horizontal halaman, konten yang terpotong container, dan area geser non-tabel. Screenshot + `summary.md` ditulis ke
`report/mobile-audit` (gitignored).

```bash
QA_BASE_URL=http://localhost:4180 node tools/mobile-audit.mjs [--profile adm] [--only /finance] [--no-desktop] [--out report/mobile-audit]
```

Target: 0 route bermasalah (pengecualian yang disengaja: kanban `/distribution` geser horizontal).
