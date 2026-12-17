# PRD & Task List — Portal ZISWAF (`isf-app`) Fase Go-Live → Paritas → Wakaf

| Atribut | Nilai |
| --- | --- |
| Produk | `isf-app` — Portal ZISWAF (Zakat + Wakaf) |
| Versi Dokumen | 2.0-draft |
| Tanggal | 2026-11-23 |
| Status | Draft untuk review stakeholder |
| Baseline | [`PRD_Portal_ZISWAF_v1.0.md`](./PRD_Portal_ZISWAF_v1.0.md) (v1.4, 2026-11-08) — dokumen ini **tidak menggantikannya**; semua requirement ber-ID (AUTH-, OTO-, RBAC-, BR-, FND-, PRG-, dst.) tetap di sana |
| Cakupan | Sisa scope setelah baseline: cut-over data produksi, hardening, penutupan paritas Zakat, Portal Wakaf |
| Dokumen Terkait | [`architecture.md`](../architecture/architecture.md), [`rbac-permission-model.md`](../architecture/rbac-permission-model.md), [`docs/todos/`](../../todos/README.md), [migrasi DB zakat](../../todos/2026-11-18-001-legacy-db-migration-zakat/README.md), [migrasi DB wakaf](../../todos/2026-11-18-002-legacy-db-migration-wakaf/README.md) |

---

## 1. Ringkasan Eksekutif

Sejak baseline v1.4 (2026-11-08), dua hal berubah:

1. **Domain Penghimpunan Zakat praktis lengkap untuk paritas legacy**: Donatur Korporat/Individu, Konfirmasi Donasi, Cetak BSZ, Export Donasi (HC Batch & Website New) sudah ter-commit.
2. **Migrasi DB produksi legacy selesai diuji** (2026-11-18). Zakat: struktur isf-app = legacy + tambahan aditif, diuji di PG 12.22 dan 18.6, `isf_auth_zakat` dibangun dari 82 user produksi. Wakaf: lebih kecil, tetapi menemukan bahwa **aplikasi Wakaf belum siap go-live** (§3.3).

Artinya produk bergeser dari "membangun fitur" ke **"memindahkan operasional ke isf-app dengan aman"**. Prioritas dokumen ini:

| Prioritas | Fokus | Hasil yang diharapkan |
| --- | --- | --- |
| **P0** | Cut-over Zakat ke data produksi | Portal Zakat dipakai harian di atas DB produksi tanpa posting ganda dan tanpa selisih angka |
| **P1** | Hardening & kontrol (v1.1) | Tidak ada celah RBAC tulis, audit dapat ditelusuri, kebijakan password aktif |
| **P1** | Penutupan paritas Zakat (v1.2) | Closing periode, rekonsiliasi, laporan asnaf/hak amil, dekomisioning legacy per domain |
| **P2** | Portal Wakaf (v2.0) | Wakaf bisa start, login, transaksi + otorisasi; PRD domain wakaf terpisah disetujui |

---

## 2. Tujuan & Ukuran Keberhasilan

KPI platform mengikuti PRD v1.4 §3.2. Tambahan khusus fase ini:

| KPI | Target | Cara ukur |
| --- | --- | --- |
| Selisih nominal laporan portal vs legacy pada data produksi | 0 untuk seluruh laporan standar | Parity test per laporan, 1 periode tutup buku penuh |
| Submission otorisasi macet (`PENDING` + `dispatch_error` permanen) | 0 | Query monitoring `otorisasi.submission` |
| Endpoint tulis tanpa enforcement aksi (`tambah/edit/hapus`) | 0 | Audit route BFF vs `role_menu_permission` |
| Posting ganda akibat data hasil migrasi | 0 | Rekonsiliasi `batchupload` & sequence pasca-migrasi |
| User produksi yang sudah login sukses & ganti password sementara | 100% user aktif (32) dalam 2 minggu setelah go-live | `isf_auth.audit_log` |
| Domain legacy yang sudah didekomisioning | 5 dari 5 modul Zakat (`core` keuangan, `fund`, `program`, `enterprise`, `personalia` dokumen) | Sign-off domain lead |

---

## 3. Kondisi Saat Ini (diverifikasi terhadap repo, 2026-11-23)

### 3.1 Portal Zakat

| Domain | Status | Catatan |
| --- | --- | --- |
| Keuangan | 🟡 | Transaksi, anggaran, laporan, otorisasi, limit tersedia. **COA & Kas: approval macet** — `_register_defaults()` di `finance/monitoring/authorization/service.py` belum mendaftarkan dispatcher `coa` dan `kas` (komentar: *"ditambahkan saat modul master tersedia"*). Rencana perbaikan sudah ada di `docs/todos/2026-11-08-001-fix-dispatcher-coa-kas/` |
| Program / Penyaluran | ✅ | Parameter, Mustahiq, Proposal, Mitra, Program, Memo, Realisasi, Monitoring, Pengembalian, 7 laporan |
| Penghimpunan | 🟡 | Donatur, Konfirmasi Donasi, BSZ, 2 Export tersedia. Belum: campaign/target, capaian, komitmen rutin, statement donatur |
| Administrasi & Umum | ✅ | Jenis Dokumen, Dokumen Masuk/Keluar, 2 laporan |
| Pengaturan Akses | ✅ | User, Role, Role & Menu (matriks), Cabang |

### 3.2 Migrasi DB produksi

| Item | Zakat | Wakaf |
| --- | --- | --- |
| Skrip | `infra/db/legacy-migration/zakat/` ✅ | `infra/db/legacy-migration/wakaf/` ✅ (belum ter-commit) |
| Sifat perubahan | Aditif: schema `otorisasi` + `dwh`, 7 kolom baru di 6 tabel, 9 index | Aditif: schema `dwh` (13 tabel kosong + 4 view) + 3 kolom audit `budgetowner` |
| Jebakan data | `transaction.batchupload.authstatus` default `'P'` → 2.456 batch produksi harus `'A'` (sudah ditangani skrip) | Tidak ada |
| Auth DB | `isf_auth_zakat` dibangun dari `enterprise.userapp` (32 aktif → password sementara) | `isf_auth_wakaf` (23 aktif → password sementara) |
| Volume | 267.816 transaksi s.d. 2026-11-17 | 13.139 transaksi s.d. **2026-02-02** |

> Catatan: tabel `dwh.*` hasil migrasi **kosong**. Dashboard dan laporan yang membaca tabel DWH (bukan hanya view) tidak akan menampilkan data sampai ETL dijalankan — lihat task `P0-05`.

### 3.3 Portal Wakaf — blocker go-live (dari migrasi wakaf §6)

| # | Temuan | Status |
| --- | --- | --- |
| 1 | `bff-api` wakaf tidak menyetel `app.state.audit` → semua login 500 | Diperbaiki di working tree (`apps_wakaf/bff-api/app/main.py`, belum commit) |
| 2 | `api-python` wakaf mengimpor `appadmin.branch/role/user` yang belum di-mirror → **tidak bisa start** | **Belum** |
| 3 | BFF wakaf memanggil `/api/parameter/...` & `/api/coa/...`, api-python wakaf melayani `/finance/master/...` → Pemilik Anggaran & COA 404 | **Belum** |
| 4 | Data produksi wakaf identik dengan dev; transaksi terakhir 2026-02-02 | Perlu klarifikasi bisnis (§11, Q1) |

---

## 4. Ruang Lingkup

### 4.1 In-Scope dokumen ini

- Cut-over Portal Zakat ke DB produksi (runbook, parity, ETL, onboarding user).
- Seluruh requirement ⬜ pada baseline v1.4 yang dijadwalkan v1.1 dan v1.2.
- Perbaikan blocker Portal Wakaf dan port transaksi keuangan + otorisasi.
- Dokumentasi pengguna (MkDocs), kualitas, dan operasional yang dibutuhkan untuk go-live.

### 4.2 Out-of-Scope

- Domain wakaf spesifik (wakif, ikrar, AIW, nazhir, wakaf produktif, laporan BWI): **butuh PRD terpisah** sebelum dikerjakan (mitigasi R8). Dokumen ini hanya mencadangkan epik dan prasyaratnya.
- Modul Personalia/HR penuh, Kong gateway, migrasi endpoint ke Go, integrasi bank/payment gateway (v2.x, evaluasi setelah paritas).
- Portal donatur publik, aplikasi mobile, konsolidasi lintas portal.
- Perubahan non-aditif pada skema DB legacy.

---

## 5. Persyaratan Fungsional Baru / Dipertajam

Requirement berikut **menambah** baseline v1.4. ID baru memakai prefiks `CUT-` (cut-over) dan `OPS-` (operasional). Requirement ber-ID lama dirujuk tanpa diulang.

### 5.1 Cut-over Produksi (`CUT-`)

| ID | Requirement |
| --- | --- |
| CUT-01 | Cut-over per portal dilakukan dengan prosedur tertulis: freeze tulis legacy → backup final → jalankan skrip migrasi → postcheck → buka akses portal. Rollback = restore backup final dan buka kembali legacy. |
| CUT-02 | Skrip migrasi **idempoten** dan lolos postcheck di PG 12.22 (versi produksi). Hasil dibandingkan dengan katalog `mziss_*` (0 objek hilang/berlebih). |
| CUT-03 | Setelah migrasi, **sequence legacy** (`fund.seq_*`, `fund.seq_donor`, sequence transaksi, dll.) diverifikasi lebih besar dari `MAX(id)` tabel terkait agar tidak bentrok bila legacy masih paralel (R1). |
| CUT-04 | `transaction.batchupload.authstatus` pasca-migrasi harus `'A'` untuk semua batch yang `authorizeduser`-nya terisi; tidak ada batch lama yang bisa di-approve ulang dari UI. |
| CUT-05 | Password sementara didistribusikan lewat kanal aman per user; login pertama **memaksa ganti password** (`must_change_password`). CSV password dihapus setelah distribusi. |
| CUT-06 | ETL mengisi tabel `dwh.*` dari data produksi, dengan jadwal refresh dan cara memantau keterlambatan. Dashboard menampilkan "data per <timestamp>". |
| CUT-07 | Parity test otomatis untuk laporan standar (PRD v1.4 §7.1.6 dan laporan Penyaluran): query legacy vs endpoint portal pada filter yang sama, selisih nominal harus 0. |
| CUT-08 | Masa paralel legacy–portal didefinisikan per modul (tanggal mulai, tanggal akhir, pemilik keputusan). Selama paralel, aturan "satu sumber input per jenis transaksi" ditetapkan agar tidak terjadi dobel input. |

### 5.2 Operasional (`OPS-`)

| ID | Requirement |
| --- | --- |
| OPS-01 | Runbook produksi: deploy, rollback, backup/restore, recovery `PROCESSING` macet, restart service. |
| OPS-02 | Monitoring minimum: health endpoint per service, alert dispatcher gagal (`dispatch_error` terisi), alert DB koneksi. |
| OPS-03 | Panduan pengguna MkDocs tersedia untuk setiap menu operasional yang di-cut-over (DoD PRD v1.4 §11). Folder `docs/panduan/` belum ada dan harus di-setup. |
| OPS-04 | Perubahan yang berlaku untuk dua portal di-mirror, atau diberi catatan eksplisit "zakat-only" di plan fitur (R6). |

### 5.3 Requirement baseline yang dijadwalkan di fase ini

| Rilis | Requirement baseline v1.4 |
| --- | --- |
| v1.0.1 (stabilisasi) | OTO-13 |
| v1.1 | RBAC-07, AUTH-07, BR-04, OTO-08, OTO-11, Audit Log Viewer + immutability (§7.0.6), FND-04, kampanye/target/capaian/komitmen/statement donatur (§7.3), PRG-03..06 |
| v1.2 | Tutup buku, rekonsiliasi bank, laporan asnaf & hak amil (§7.1.7), OTO-09, OTO-10, disposisi dokumen (§7.4), dekomisioning legacy |
| v2.0 | §7.6 (port transaksi + otorisasi Wakaf, field `domain` §7.0.1a, PRD domain wakaf terpisah) |

---

## 6. Persyaratan Non-Fungsional Tambahan

| Kategori | Requirement |
| --- | --- |
| Keamanan | Password temp tidak pernah masuk repo atau log; file CSV permission 0600 dan dihapus pasca distribusi. Backup produksi (`db/`) tetap di-`.gitignore` (sudah, commit `8c68e20`) |
| Integritas | Migrasi dan cut-over berjalan dalam transaksi atau dapat diulang tanpa efek samping (CUT-02) |
| Performa | Setelah data produksi masuk (267 ribu transaksi, 543 ribu journal item): dashboard p95 < 3 dtk, laporan besar < 10 dtk atau ekspor asinkron. Perlu benchmark pada DB produksi hasil migrasi, bukan DB dev |
| Ketersediaan | Jendela cut-over di luar jam kerja, notifikasi H-1 |
| Testing | Setiap task punya skrip `testing/api-e2e/e2e-<slug>.sh` atau pytest; parity test (CUT-07) masuk CI manual sebelum sign-off |

---

## 7. Roadmap & Milestone

| Milestone | Isi | Gerbang keluar (exit criteria) |
| --- | --- | --- |
| **M0 — Stabilisasi & Siap Cut-over Zakat** | Epik E0 | OTO-13 selesai; parity test 0 selisih; ETL jalan; runbook & panduan siap; UAT disetujui domain lead |
| **M1 — Go-Live Zakat produksi** | Eksekusi CUT-01..05, 08 | Semua user aktif bisa login; 1 minggu tanpa insiden P1; sign-off |
| **M2 — v1.1 Hardening & Penghimpunan lengkap** | Epik E1, E2, E3 | KPI "endpoint tulis tanpa enforcement" = 0; audit viewer aktif |
| **M3 — v1.2 Paritas Zakat penuh** | Epik E4 | 1 periode tutup buku penuh lolos parity; dekomisioning legacy domain pertama |
| **M4 — v2.0 Wakaf** | Epik E5 | Wakaf start, login, transaksi + otorisasi lolos E2E; PRD domain wakaf disetujui |

Estimasi memakai ukuran relatif: **S** ≤ 0,5 hari · **M** 1–2 hari · **L** 3–5 hari · **XL** > 1 minggu (perlu dipecah saat `/nuwis-doc`). Tanggal absolut menunggu jawaban Q2 (§11).

---

## 8. Task List

Legenda kolom **Layer**: `DB` migrasi/DWH · `API` api-python/report-api · `BFF` · `UI` web-vue · `SEED` menu/role_menu · `TEST` · `DOC` · `OPS`.
Kolom **Cara kerja**: fitur baru/migrasi lewat `/nuwis-build`, `/nuwis-migrate`, `/nuwis-doc` sesuai CLAUDE.md; bug fix langsung.

### E0 — Stabilisasi & Cut-over Zakat (M0 → M1) · P0

| ID | Task | Layer | Ukuran | Bergantung | Kriteria selesai |
| --- | --- | --- | --- | --- | --- |
| P0-01 | **Dispatcher `coa` & `kas`** (OTO-13): tulis `create_from_payload` (INSERT/UPDATE/DELETE) untuk COA dan Kas, daftarkan di `_register_defaults()`. Ikuti rencana `2026-11-08-001-fix-dispatcher-coa-kas/plan.md` | API | M | — | Submit COA/Kas → approve → `AUTHORIZED`, baris ada di tabel target; test pytest + e2e hijau; PRD §7.1.2 diubah ke ✅ |
| P0-02 | Commit pekerjaan yang masih di working tree: skrip `infra/db/legacy-migration/wakaf/`, `tools/run_auth_migration.sh` (hasil rename), perubahan README migrasi, `docs/todos/2026-06-26-export-penghimpunan-website/`, `docs/todos/2026-11-18-002-*`, fix `apps_wakaf/bff-api/app/main.py` | OPS | S | — | `git status` bersih; commit memakai tag `[LEGACY-MIGRATION]` / `[EXPORT-PENGHIMPUNAN]` / `[WAKAF-FIX]` |
| P0-03 | Runbook cut-over Zakat (CUT-01): urutan langkah, PIC, durasi, checklist postcheck, prosedur rollback. Latih sekali di salinan DB produksi | DOC/OPS | M | P0-02 | Dry-run end-to-end tercatat dengan durasi aktual; rollback terbukti berhasil |
| P0-04 | Verifikasi sequence & `authstatus` pasca-migrasi (CUT-03, CUT-04): skrip SQL postcheck tambahan + laporan | DB/TEST | S | — | Skrip masuk `infra/db/legacy-migration/tools/`; 0 sequence di bawah `MAX(id)`; 0 batch `'P'` yang seharusnya `'A'` |
| P0-05 | **ETL / populasi `dwh.*`** di DB produksi hasil migrasi (CUT-06): inventarisasi tabel DWH yang dibaca dashboard/laporan, jalankan ETL awal, jadwalkan refresh, tampilkan "data per" | DB/API | L | P0-04 | Semua dashboard dan laporan menampilkan angka di DB produksi; jadwal refresh terdokumentasi |
| P0-06 | **Parity test laporan** (CUT-07): kerangka skrip membandingkan query legacy vs endpoint portal; jalankan untuk 22 laporan keuangan/akuntansi + 7 laporan penyaluran | TEST | XL | P0-05 | Tabel parity per laporan, semua selisih 0, atau selisih dijelaskan dan disetujui domain lead |
| P0-07 | Benchmark performa pada DB produksi hasil migrasi: dashboard, Buku Besar, Trial Balance, Neraca. Tambah index bila perlu (aditif, lewat file migrasi) | DB/TEST | M | P0-05 | p95 dashboard < 3 dtk; laporan besar < 10 dtk atau ekspor asinkron |
| P0-08 | Onboarding user produksi (CUT-05): flag `must_change_password`, layar ganti password paksa saat login pertama, prosedur distribusi password aman, hapus CSV pasca distribusi | API/BFF/UI/OPS | M | — | User dengan password temp dipaksa ganti; audit log mencatat; CSV dihapus |
| P0-09 | Validasi menu & role_menu_permission untuk 82 user produksi: tiap role legacy ter-map ke menu isf-app, tidak ada user aktif tanpa menu | SEED/TEST | M | — | Laporan user × menu; 0 user aktif tanpa akses ke domain yang semestinya |
| P0-10 | E2E regresi gabungan sebelum go-live (`testing/api-e2e/e2e-regression.sh`): login 4 persona (ADM, KEU, DIST, PHP) → transaksi → otorisasi → laporan | TEST | M | P0-01 | Skrip hijau pada DB produksi hasil migrasi |
| P0-11 | Observabilitas minimum (OPS-02): health check, alert `dispatch_error`, monitor submission `PROCESSING` > N menit | OPS/API | M | — | Alert terbukti terpicu pada simulasi kegagalan dispatcher |
| P0-12 | Panduan pengguna MkDocs (OPS-03): `/nuwis-userguide --setup`, lalu panduan per domain untuk menu yang di-cut-over (prioritas: Keuangan Transaksi, Penyaluran, Penghimpunan) | DOC | XL | — | Situs MkDocs build bersih; tiap menu operasional punya halaman |
| P0-13 | UAT per domain dengan domain lead dan reviewer cadangan (R10): skenario, data uji, form sign-off | DOC/OPS | L | P0-06, P0-10 | Sign-off tertulis Keuangan, Penyaluran, Penghimpunan, Umum |
| P0-14 | **Eksekusi cut-over Zakat** (M1): jalankan runbook P0-03 di produksi, pantau 1 minggu | OPS | L | Semua P0 di atas, keputusan Q2 | Gerbang M1 terpenuhi |

### E1 — Hardening & Kontrol (M2) · P1

| ID | Task | Layer | Ukuran | Bergantung | Kriteria selesai |
| --- | --- | --- | --- | --- | --- |
| P1-01 | **RBAC-07**: enforcement aksi tulis di BFF. Audit seluruh route `POST/PUT/PATCH/DELETE`, ganti `require_menu(key)` menjadi `require_menu(key, action)` | BFF/TEST | XL | — | Daftar route × aksi lengkap; test negatif (user hanya `view` → 403) per domain; KPI endpoint tanpa enforcement = 0 |
| P1-02 | **AUTH-07**: kebijakan password (panjang, kompleksitas), lockout setelah N gagal, idle timeout. Parameter dikonfigurasi | API/BFF/UI | L | P0-08 | Aturan terverifikasi lewat test; event lockout masuk audit log |
| P1-03 | **Audit Log Viewer**: halaman untuk ADM/QAC dengan filter user, periode, aksi, entitas; menu key baru + seed | API/BFF/UI/SEED | L | — | Filter dan ekspor berfungsi; hanya role berizin yang melihat |
| P1-04 | **Audit immutability**: cabut `UPDATE/DELETE` pada tabel audit di level DB, trigger penolak | DB | S | P1-03 | Percobaan UPDATE/DELETE oleh role aplikasi gagal |
| P1-05 | Audit perubahan master non-keuangan (mustahiq, donatur, dokumen) dengan ringkasan before/after | API | L | P1-03 | Perubahan master tercatat dan tampil di viewer |
| P1-06 | **BR-04**: switcher cabang di header + mode Konsolidasi untuk akses semua cabang; perpindahan masuk audit log | UI/BFF | L | P1-03 | User `all` bisa berpindah; user `single` tidak melihat switcher; test isolasi cabang (R4) |
| P1-07 | **OTO-08**: notifikasi in-app (bell) saat ada submission baru untuk approver; email opsional | API/BFF/UI | L | — | Approver melihat badge jumlah menunggu; hilang setelah diproses |
| P1-08 | **OTO-11**: Recall submission `PENDING` → `RECALLED`, edit lalu submit ulang; update state machine dan UI | API/BFF/UI | L | — | Maker dapat menarik; approver tidak lagi melihat; riwayat di `approval_log` |
| P1-09 | Konfigurasi sistem di Pengaturan Akses: periode fiskal, label lembaga, parameter otorisasi | API/BFF/UI/SEED | L | — | Perubahan efektif tanpa deploy; tercatat di audit |

### E2 — Penghimpunan Lengkap (M2) · P1

Semua task E2 melalui `/nuwis-migrate` (jika ada padanan legacy) atau `/nuwis-build`, dan transaksi tulis memakai `save-and-submit`.

| ID | Task | Layer | Ukuran | Kriteria selesai |
| --- | --- | --- | --- | --- |
| P1-10 | **FND-04**: dimensi *channel* baku (transfer bank, gerai, payroll, e-wallet/gateway, website, jemput/UPZ) pada penerimaan; backfill dari data historis bila memungkinkan | DB/API/UI | L | Channel menjadi filter di laporan dan dashboard penghimpunan |
| P1-11 | Program/Campaign penghimpunan & target per channel | DB/API/BFF/UI/SEED | XL | CRUD campaign + target; permission per aksi |
| P1-12 | Laporan capaian vs target per channel/fundraiser (pola 5 langkah laporan; `dwh.v_*`) | DB/API/BFF/UI/SEED | L | Laporan tampil setelah "Tampilkan"; ekspor XLSX; parity dengan hitungan manual |
| P1-13 | Komitmen donasi rutin (donor commitment) + pengingat | DB/API/BFF/UI | XL | Komitmen tersimpan, status jatuh tempo terlihat, pengingat tampil |
| P1-14 | Riwayat kontribusi donatur & statement tahunan (PDF) | API/BFF/UI | L | Statement per donatur per tahun, angka cocok dengan transaksi |

### E3 — Program / Penyaluran (M2) · P1

| ID | Task | Layer | Ukuran | Kriteria selesai |
| --- | --- | --- | --- | --- |
| P1-15 | **PRG-03**: klasifikasi asnaf wajib pada realisasi zakat; validasi di API + field UI; migrasi data lama (nilai default "belum diklasifikasi" yang bisa difilter) | DB/API/UI | L | Realisasi zakat baru tanpa asnaf ditolak; laporan per asnaf akurat |
| P1-16 | **PRG-05**: status program seragam (Rencana/Berjalan/Selesai/Dibatalkan) dipetakan dari status legacy di list dan laporan | API/UI | M | Pemetaan terdokumentasi; satu sumber di seluruh layar |
| P1-17 | **PRG-06**: detail program: % realisasi anggaran, jumlah penerima manfaat, milestone, dokumen pendukung | API/UI | L | Halaman detail menampilkan 4 elemen dengan data nyata |
| P1-18 | **PRG-04**: persetujuan proposal & memo lewat otorisasi terpusat (**menunggu keputusan Q3**) | API/BFF/UI/SEED | XL | Entity type baru + dispatcher; `entity_config` ter-seed; **entity_type tidak diterjemahkan** (aturan FROZEN CLAUDE.md §11) |

### E4 — Penutupan Paritas Zakat (M3) · P1

| ID | Task | Layer | Ukuran | Kriteria selesai |
| --- | --- | --- | --- | --- |
| P1-19 | **Tutup buku / closing periode**: kunci transaksi pada periode tertutup, aksi buka-ulang bertingkat dengan audit | DB/API/BFF/UI/SEED | XL | Posting ke periode tertutup ditolak di semua dispatcher; buka-ulang butuh otorisasi |
| P1-20 | **Rekonsiliasi bank**: impor mutasi, pencocokan dengan jurnal, daftar belum cocok | DB/API/BFF/UI/SEED | XL | Bank bulan uji terekonsiliasi; selisih terlihat |
| P1-21 | Laporan Distribusi per Asnaf (8 asnaf) dan Laporan Hak Amil | DB/API/BFF/UI/SEED | L | Angka cocok dengan perhitungan akuntansi; bergantung P1-15 |
| P1-22 | **OTO-10**: eskalasi berdasarkan nilai (`level_required` > 1, ambang per entity type, **menunggu Q4**) | API/UI/SEED | L | Transaksi di atas ambang butuh approver tier berikutnya; maker ≠ approver tetap dijaga |
| P1-23 | **OTO-09**: SLA approval dan eskalasi otomatis | API | M | Submission melewati SLA ditandai dan dieskalasi |
| P1-24 | Disposisi dokumen antar unit + status tindak lanjut (Administrasi & Umum) | DB/API/BFF/UI | L | Disposisi tercatat dengan penerima dan status |
| P1-25 | **Dekomisioning legacy per domain** (kriteria PRD §10): checklist 4 syarat, parity 1 periode tutup buku, sign-off, matikan tulis legacy | OPS | L per domain | Domain berstatus "legacy read-only" dengan bukti sign-off |

### E5 — Portal Wakaf (M4) · P2

Dikerjakan **setelah** keputusan Q1 dan Q5. Task E5-01..04 adalah perbaikan blocker dan tidak menunggu PRD domain wakaf.

| ID | Task | Layer | Ukuran | Bergantung | Kriteria selesai |
| --- | --- | --- | --- | --- | --- |
| P2-01 | Commit fix `app.state.audit` BFF wakaf (blocker #1) | BFF | S | P0-02 | Login wakaf tidak lagi 500 |
| P2-02 | Mirror modul `appadmin.branch/role/user` ke `apps_wakaf/api-python` atau hapus include yang tak dipakai (blocker #2) | API | M | — | api-python wakaf start normal tanpa salinan di scratchpad |
| P2-03 | Selaraskan path BFF ↔ api-python wakaf untuk Parameter dan COA (blocker #3) | BFF/API | M | — | Pemilik Anggaran dan COA wakaf 200 |
| P2-04 | E2E smoke Portal Wakaf: login (user produksi `YANITA`), dashboard, master, 5 laporan, manajemen user | TEST | M | P2-01..03 | `testing/api-e2e/e2e-wakaf-smoke.sh` hijau |
| P2-05 | Eksekusi migrasi DB wakaf produksi + distribusi password (23 user aktif) | OPS | M | P2-04, Q1 | `isf_auth_wakaf` siap; postcheck lolos |
| P2-06 | Field `domain ∈ {zakat, wakaf}` di konfigurasi portal dan branding (§7.0.1a) | UI/BFF | M | — | Nama lembaga/logo/aksen dari konfigurasi; menu khas domain tersembunyi di portal lain |
| P2-07 | Port transaksi keuangan + otorisasi ke wakaf (paritas dengan Zakat): schema `otorisasi`, dispatcher registry, limit transaksi; **hanya transaksi yang relevan bagi wakaf** | DB/API/BFF/UI/SEED | XL | P2-05 | Penghimpunan/penyaluran/transaksi umum lewat `save-and-submit` hingga `AUTHORIZED` di wakaf |
| P2-08 | **PRD domain wakaf terpisah**: wakif & ikrar, aset wakaf, sertifikat & AIW, nazhir, wakaf produktif, laporan BWI. Wawancara domain lead wakaf | DOC | L | Q1 | PRD disetujui; menjadi syarat mulai implementasi |
| P2-09 | Implementasi modul domain wakaf (kandidat pertama service Go `waqf`, `apps_wakaf/api-go` saat ini skeleton) | API/UI | XL+ | P2-08 | Dipecah per `/nuwis-doc` setelah PRD P2-08 disetujui |

### E6 — Kualitas & Platform (berjalan paralel) · P2

| ID | Task | Layer | Ukuran | Kriteria selesai |
| --- | --- | --- | --- | --- |
| P2-10 | Kurangi drift `apps_zakat` ↔ `apps_wakaf` (R6): ekstrak komponen/utilitas bersama ke `packages/` atau skrip pemeriksa drift di CI | OPS/UI/API | XL | Pemeriksa drift melaporkan perbedaan yang disengaja saja |
| P2-11 | Wrapper test per service (`apps_*/api-python/test.sh`, `apps_*/bff-api/test.sh`) dan cakupan pytest untuk logika dispatcher non-trivial | TEST | L | Satu perintah `make test` per portal |
| P2-12 | Aksesibilitas WCAG 2.1 AA pada layar utama (kontras, keyboard, label form) | UI | L | Audit otomatis + checklist manual lolos pada 10 layar teratas |
| P2-13 | Audit konsistensi penamaan Inggris (CLAUDE.md §11) pada modul yang dibangun setelah refactor 2026-06-20 | API/BFF/UI | M | Daftar pelanggaran = 0 (kecuali nilai FROZEN) |

---

## 9. Urutan Eksekusi & Dependensi

```mermaid
flowchart LR
    P001[P0-01 Dispatcher COA/Kas] --> P010[P0-10 E2E regresi]
    P002[P0-02 Commit working tree] --> P003[P0-03 Runbook cut-over]
    P004[P0-04 Postcheck sequence/authstatus] --> P005[P0-05 ETL DWH]
    P005 --> P006[P0-06 Parity test]
    P005 --> P007[P0-07 Benchmark]
    P006 --> P013[P0-13 UAT]
    P010 --> P013
    P003 --> P014[P0-14 Cut-over Zakat]
    P013 --> P014
    P008[P0-08 Onboarding user] --> P014
    P009[P0-09 Validasi role-menu] --> P014
    P014 --> E1[E1 Hardening]
    P014 --> E2[E2 Penghimpunan]
    P014 --> E3[E3 Penyaluran]
    E1 --> E4[E4 Paritas Zakat]
    E3 -->|PRG-03| P121[P1-21 Laporan asnaf]
    P002 --> P201[P2-01..04 Blocker Wakaf]
    P201 --> P205[P2-05 Migrasi Wakaf]
    P205 --> P207[P2-07 Port transaksi Wakaf]
    P208[P2-08 PRD domain wakaf] --> P209[P2-09 Modul wakaf]
```

**Boleh paralel:** E0 (P0-01, P0-04, P0-08, P0-09, P0-11, P0-12) saling independen. Blocker Wakaf (P2-01..04) tidak bergantung pada cut-over Zakat. E2 dan E3 independen satu sama lain setelah M1.

**Urutan yang disarankan untuk 2 minggu pertama:** P0-02 → P0-01 → P0-04 → P0-05, dengan P0-08/09/11/12 berjalan paralel; P2-01..03 bila ada kapasitas.

---

## 10. Definition of Done per Task

Mengikuti PRD v1.4 §11, dengan tambahan untuk fase ini:

- [ ] Fitur baru/migrasi memakai `/nuwis-*` dan menghasilkan `specs.md` + `plan.md` di `docs/todos/<tanggal>-<slug>/`.
- [ ] Menu baru: key terdaftar di `shared/constants/menu-keys.ts`, `meta.menu_key` di route, seed `menu` + `role_menu_permission` — **tiga sumber sinkron**.
- [ ] Endpoint: `require_menu()` dengan aksi yang tepat (setelah P1-01), data ter-scope cabang, format respons standar.
- [ ] UI: `<script setup lang="ts">`, paginator standalone di atas tabel (25 baris), `DateField`/`dmy()`, `SearchSelect`, toast sukses/gagal + `finally`, nama English dan label Indonesia.
- [ ] Halaman laporan **tidak auto-load**; ekspor nonaktif sampai ada data.
- [ ] Transaksi tulis lewat `save-and-submit` (bukan `submission/` DRAFT).
- [ ] SQL memakai `CAST(x AS type)`, bukan `x::type`; kolom legacy Indonesia di-alias di SELECT.
- [ ] E2E `testing/api-e2e/e2e-<slug>.sh` hijau; laporan: parity 0 selisih.
- [ ] Mirror ke `apps_wakaf` atau catatan "zakat-only".
- [ ] Panduan MkDocs diperbarui.
- [ ] Commit berformat `[TAG] type(scope): subject`.

---

## 11. Risiko & Pertanyaan Terbuka

### 11.1 Risiko tambahan (melengkapi R1–R11 di baseline)

| # | Risiko | Dampak | Kemungkinan | Mitigasi |
| --- | --- | --- | --- | --- |
| R12 | Tabel `dwh.*` kosong setelah migrasi → dashboard/laporan kosong saat go-live | Tinggi | Tinggi (sudah terjadi di hasil uji) | P0-05 sebagai gerbang M0 |
| R13 | Posting ganda dari batch lama bila `authstatus` salah | Tinggi | Rendah (sudah ditangani skrip) | CUT-04 + P0-04 sebagai pemeriksaan independen |
| R14 | Password sementara bocor atau tidak diganti | Sedang | Sedang | CUT-05, P0-08, hapus CSV pasca distribusi |
| R15 | Parity gagal pada laporan kompleks (Arus Kas, Perubahan Dana — config `balancesum*` per portal) | Tinggi | Sedang | Parity per laporan sejak awal (P0-06); jangan menerapkan seeder balancesum lintas portal |
| R16 | Kinerja turun pada volume produksi (267 ribu transaksi) | Sedang | Sedang | P0-07 benchmark di DB produksi hasil migrasi |
| R17 | Wakaf dianggap "siap" padahal data stagnan sejak Februari 2026 dan app tidak bisa start | Sedang | Tinggi | Q1 + P2-01..04 sebelum komitmen jadwal Wakaf |
| R18 | Perubahan skema Zakat (kolom `batchupload.authstatus`, dll.) memengaruhi legacy yang masih paralel | Sedang | Rendah | Perubahan aditif terbukti di uji; legacy tetap bisa jalan (README migrasi) |

### 11.2 Pertanyaan terbuka (butuh keputusan stakeholder)

| # | Pertanyaan | Pemilik keputusan | Menghambat |
| --- | --- | --- | --- |
| Q1 | Mengapa transaksi produksi Wakaf berhenti 2026-02-02? Apakah legacy Wakaf tidak dipakai, atau backup bukan dari server aktif? | Domain lead Wakaf, IT Lead | P2-05, P2-08, prioritas E5 |
| Q2 | Tanggal cut-over Zakat dan lama masa paralel legacy–portal per modul? | Direksi, Product Owner | P0-14, seluruh tanggal roadmap |
| Q3 | Persetujuan proposal/memo penyaluran dipindah ke otorisasi terpusat (PRG-04) atau tetap status legacy? | Domain lead Penyaluran | P1-18 |
| Q4 | Ambang eskalasi nilai per jenis transaksi (usulan awal penyaluran ≥ Rp 500 juta)? | Direksi, Domain lead Keuangan | P1-22 |
| Q5 | Wakaf berjalan paralel dengan penutupan paritas Zakat atau menunggu M3? | Product Owner | Alokasi kapasitas E4 vs E5 |
| Q6 | Siapa PIC distribusi password dan kanal aman yang disetujui? | IT Lead | P0-08 |
| Q7 | Apakah konsolidasi lintas portal untuk manajemen induk dibutuhkan? | Direksi | Di luar scope sampai dijawab |

---

## 12. Rekomendasi Awal

1. **Mulai dari P0-02 dan P0-01** — keduanya kecil, tidak bergantung keputusan bisnis, dan menutup dua utang yang sudah terdokumentasi (working tree belum ter-commit; dispatcher COA/Kas macet).
2. **Jadikan P0-05 (ETL DWH) dan P0-06 (parity) sebagai jalur kritis.** Keduanya paling besar dan paling menentukan kepercayaan pengguna saat go-live.
3. **Tunda komitmen jadwal Wakaf** sampai Q1 terjawab; kerjakan P2-01..04 hanya sebagai pembersihan blocker.
4. **Jangan menambah fitur Penghimpunan baru (E2) sebelum M1** kecuali ada permintaan operasional yang mendesak.

---

## 13. Revision History

| Versi | Tanggal | Catatan |
| --- | --- | --- |
| 2.0-draft | 2026-11-23 | Dokumen baru, pelengkap PRD v1.4. Mengintegrasikan hasil migrasi DB produksi (zakat & wakaf, 2026-11-18), status Penghimpunan terkini, verifikasi bahwa dispatcher `coa`/`kas` masih belum terdaftar, dan blocker Portal Wakaf. Menambah requirement `CUT-`/`OPS-`, 6 epik, 52 task bertingkat prioritas, milestone M0–M4, risiko R12–R18, dan 7 pertanyaan terbuka. |
