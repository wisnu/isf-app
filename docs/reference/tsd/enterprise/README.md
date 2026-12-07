# TSD Enterprise / Pengaturan Akses — Index

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul **Enterprise / Pengaturan Akses** · untuk review DB & alur proses |
| Nama modul di kode | `appadmin` — FE `web-vue/src/modules/appadmin/`, BFF `bff-api/app/modules/appadmin/`, api-python `api-python/app/modules/appadmin/` |
| Portal | **Zakat** (`apps_zakat/*`, DB `mziss_laz` / dev `mziss_laz_dev` + auth `isf_auth_zakat` / dev `isf_auth_zakat_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Format acuan | [`docs/reference/TSD_sample.md`](../../TSD_sample.md) · konvensi cell = [TSD Finance §4](../finance/README.md#cara-membaca) (`A` = Front End, `B` = Back End) |
| Maker-checker | Tidak ada — semua tulis langsung. Menulis ke 2 DB: bisnis (`enterprise.*`, `personalia.logincorporate`) dan auth (`isf_auth.*`) |

> Dokumen **tidak untuk dieksekusi**. Sumber: kode branch `dev` + skema read-only `mziss_laz_dev`; belum diuji E2E, skema produksi belum dicek.
> Temuan rinci & bukti `file:baris` ada di bagian **Catatan review** tiap dokumen. ✅ = diverifikasi ulang langsung saat penyusunan index.

## 1. Daftar dokumen

| No | Dokumen | Fungsi | Otorisasi | Tabel utama yang ditulis |
|---|---|---|---|---|
| 01 | [01-user.md](01-user.md) | Manajemen User (+ identity, mapping karyawan, limit transaksi) | – | `enterprise.userapp`, `listperanuser`, `listcabangdiizinkan`, `limittransaksi`, `isf_auth.users`, `user_credentials` |
| 02 | [02-role-menu.md](02-role-menu.md) | Role & matriks Role–Menu | – | `enterprise.peran`, `isf_auth.role_menu_permission`, `menu_cache_version` |
| 03 | [03-branch.md](03-branch.md) | Cabang | – | `enterprise.cabang` |

## 2. Tabel yang ditulis (I = INSERT, U = UPDATE, D = DELETE, ○ = lewat otorisasi)

| Tabel | 01 | 02 | 03 |
|---|---|---|---|
| `enterprise.userapp` | IU |  |  |
| `enterprise.listperanuser` / `listcabangdiizinkan` | ID |  |  |
| `enterprise.limittransaksi` | IU |  |  |
| `personalia.logincorporate` | IUD |  |  |
| `isf_auth.users` / `user_credentials` | IU |  |  |
| `isf_auth.tenant_memberships` | I |  |  |
| `enterprise.peran` |  | IU |  |
| `isf_auth.role_menu_permission` |  | DI |  |
| `isf_auth.menu_cache_version` |  | IU |  |
| `enterprise.cabang` |  |  | IU |
| `isf_auth.audit_log` | I | I | – |

## 3. Ringkasan temuan review

| # | Dok | Temuan | Status |
|---|---|---|---|
| 1 | 01 | Create/update user lintas DB tidak atomik (`userapp` commit dulu, auth kemudian) → data yatim / retry 409; panjang kolom tidak divalidasi → 500 | ⚠ |
| 2 | 01 | Limit transaksi (penentu auto-authorize di otorisasi) diubah tanpa audit, tanpa validasi nilai (boleh negatif), tanpa UNIQUE(id_user, jenis_limit) | ⚠ |
| 3 | 02 | CRUD role tanpa guard ADM & tanpa audit; PUT matriks hanya menjaga role sendiri/ADM — SPVADM dapat memberi izin apa pun ke role lain | ⚠ |
| 4 | 03 | Perubahan cabang tidak diaudit, tanpa kolom jejak ubah; filter "Semua" hanya menampilkan cabang aktif | ⚠ |
| 5 | 01 | FE Manajemen User hanya menawarkan cabang induk; validasi role/cabang ke master tidak ada di server (tanpa FK); kode mati merujuk `isf_auth.role_menu` yang sudah tidak ada | ⚠ |
