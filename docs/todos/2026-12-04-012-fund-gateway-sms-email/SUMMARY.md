# SUMMARY — fund-gateway-sms-email (studi kelayakan)

**Tanggal:** 2026-12-04 · Dokumen: [MIGRATION_ANALYSIS.md](MIGRATION_ANALYSIS.md), [specs.md](specs.md), [plan.md](plan.md)

## Temuan inti
- **SMS** dikirim langsung via **HTTP API Zenziva (masking)** dari server DAF (`ClassHelper.py::SMSHelper.SendSMS`), sinkron, dalam transaksi DB, **tanpa cek hasil/retry/idempotensi**. Jalur Gammu lama (`outbox/sentitems`) kosong = sudah ditinggalkan.
- **Email** via **SMTP STARTTLS** (`DonaturModule.py::SenderEmail`), password **plaintext** di `fund.senderemail`, **tanpa log**. Tombol Kirim di kedua generator email **rusak di legacy** (variabel dipakai sebelum di-assign) → email massal praktis tak pernah jalan; join korporat pada generator notifikasi juga salah.
- **Birthday SMS** = job terjadwal di luar app (`server_scripts/sms_milad_generator.py`, user `root`), tanpa idempotensi.
- **Pemakaian (DB dev, SELECT)**: SMS notifikasi donasi terakhir **2022-01**; HC SMS terakhir **2021-11**; SMS ulang tahun terakhir **2025-01-02**; SMS tunggal 1 baris **2026-11-19** (user ADM, kemungkinan uji); template SMS terakhir diubah **2026-02-23** (masih dirawat); template email terakhir **2014**; email tidak punya log (tak bisa dibuktikan, 1.375 donor punya email vs 14.180 punya HP). Kredit Zenziva pernah habis 4.524×.
- Kredensial Zenziva, Gmail, dan root **hard-coded di repo legacy** → harus dirotasi; tidak disalin ke dokumen.

## Kompleksitas & workflow
- **TINGGI** bila seluruh gateway dibangun (13 menu, ±16 dialog, 2 provider eksternal, worker + scheduler + outbox baru); **SEDANG** untuk Opsi A (template + log read-only).
- Workflow: **Custom** (CRUD template + Laporan SMS Log + generate→preview→enqueue→worker). Bukan Approval.
- Rekomendasi: **Opsi A dulu** (aman, tanpa kirim), lalu **B** (outbox + adaptor SMS, default `NullSmsProvider`) bila SMS masih dipakai; **C (email) jangan dibangun** tanpa bukti pemakaian. Disarankan model **opus** untuk build Fase 2 (integrasi eksternal + idempotensi).

## Keputusan yang dibutuhkan dari user
| # | Pertanyaan |
|---|---|
| **D1** | Apakah **SMS gateway masih dipakai** (notifikasi donasi, ulang tahun, kirim manual)? Bila tidak → cukup Opsi A (riwayat log read-only). |
| **D2** | Apakah **Email gateway masih dipakai**? (bukti: tidak). Bila tidak → lewati Email (hanya template read/ubah atau tunda total). |
| **D3** | Birthday: dihidupkan lagi (scheduler baru)? Email birthday (tidak ada generator di legacy) dibangun atau tidak? Perlu menu "Email Log" baru? |
| **D4** | **Scope cabang**: legacy tanpa filter cabang. Haruskah user cabang tunggal hanya bisa generate/lihat log donor cabangnya? |
| **D5** | **Provider SMS**: tetap Zenziva (siapa pemilik akun/kredit?), pindah ke provider lain, atau **WhatsApp**? **SMTP**: Gmail/relay mana? Kredensial lama wajib dirotasi (siapa yang melakukan?). |
| **D6** | Lebar kolom legacy sempit (`emailbody.subject` 30, `senderemail.password` 20): boleh migrasi **ALTER** (bertentangan aturan "jangan ALTER" legacy) atau tetap & validasi ketat? |
| **D7** | HC: tetap menulis balik `humancapitalbatchitem.smslog_id` (shadow row `smslog`) atau cukup status di outbox baru? |
| **D8** | Pesan SMS: tetap 1 segmen 160 karakter atau izinkan multi-segmen / karakter Unicode? |
| **D9** | Hapus log SMS: pertahankan perilaku legacy (pindah ke `smslogdeleted`) atau soft-delete saja & hanya ADMIN? |
| **D-role** | Mapping role legacy **AMBIGU**: `PHP`, `SPVPHP` (dan `SPVADM` di parent) → role isf-app apa? `ADM` → ADMIN. (lapor ke nuwis-architect) |

## Ketergantungan ke grup lain
- **Grup 3b (010 donor-extras)** / modul donor: sumber penerima (HP, email, tgl lahir, status) — reuse `fundraising/donors`; tidak ada blokir keras, tetapi bila status donor / cabang donor berubah di grup lain, query penerima ikut menyesuaikan.
- **Grup 4 (011 otorisasi)**: gateway tidak memakai maker-checker di legacy; bila user ingin approval kirim massal, ikut pola `otorisasi` (di luar usulan ini).
- **HC ZIS upload** (`finance/upload/hc_zis/`): menyediakan `humancapitalbatch(item)` untuk "Generate SMS Donasi Rutin (HC)".
- **Grup 1/2**: tidak ada ketergantungan.
- Infrastruktur: worker/scheduler di `api-python` (`lifespan`), env baru di `infra/.env` (oleh user), seed menu `isf_auth_zakat`.

## Yang BELUM diverifikasi
- Mekanisme arsip `smslog` → `smslogdeleted` saat `oSMSLog.Delete()` (trigger DB/OnDelete tidak ditemukan di `ClassHelper.py`; cek DDL/trigger sebelum build hapus log).
- Apakah job `sms_milad_generator.py` masih terjadwal di server produksi legacy (data berhenti 2025-01-02).
- Nilai domain `donor.status` selain `'S'` (opsi filter) — perlu dibaca di modul donor.
- Apakah `fund.smslog` memiliki index `log_date` (hanya SELECT; tidak diperiksa index).
