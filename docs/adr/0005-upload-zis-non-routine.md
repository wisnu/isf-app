# ADR-0005: Upload ZIS Non Rutin — parser per bank, duplikat per rekening, hapus batch legacy dengan guard periode
**Status**: Accepted
**Tanggal**: 2026-12-18
**Portal**: zakat (`mziss_laz`, `isf_auth_zakat`)
**Terkait**: `docs/todos/2026-12-18-001-upload-zis-non-routine/` (`MIGRATION_ANALYSIS.md`, `specs.md`, `plan.md`) · Upload ZIS Multi Bank (`docs/todos/2026-12-03-001-upload-zis-multi-bank/`)
> Nomor 0005 mengikuti urutan `docs/adr/` saat ini; verifikasi tidak bentrok dengan ADR dari branch lain saat merge.

## Konteks

Legacy `fFundCollectionUploadBank` membaca mutasi rekening koran mentah (Mandiri `.xls`, BSI `.xls`/`.csv`), tanpa validasi server, dengan cek duplikat global `(tanggal, keterangan, nominal)`, list tanpa filter cabang, dan hapus batch tanpa guard periode. Bank selain 001/002 diabaikan diam-diam. Migrasi ke isf-app harus menjaga parity format file sambil menutup celah keamanan, dan ±1990 batch lama (`batchuploadtype='B'`) tetap harus bisa dilihat.

## Keputusan

1. **Parser per bank, bank dideteksi server** dari `bankcode` rekening di DB (bukan dari client); registry `{bank_code: {ext: parser}}`. Bank lain ditolak dengan pesan jelas. Parser defensif per baris.
2. **Batch lama** (`'B'`) semua tampil di Daftar/Detail; **hapus** hanya bila periode akuntansi seluruh tanggal transaksi batch terbuka — dicek saat submit hapus **dan** di dispatcher.
3. **Duplikat per rekening** `(accountno batch, transactiondate, description, amount)`; bukan global. Baris kembar dalam satu file tidak dianggap duplikat; dispatcher re-cek terhadap DB.
4. **Otorisasi sesuai limit**: `save_and_submit('zis_non_routine_upload')`, kode limit `SDULBA`, amount = Σ dihitung ulang server (fail-closed). Hapus selalu PENDING.
5. **Reuse tanpa memindahkan file**: modul `zis_non_routine/` meng-import helper donor/posting dari `zis_multi_bank` apa adanya; refactor ke `upload/_shared/` ditunda.
6. Produk default **tanpa fallback** cabang `'001'` (parity legacy); posting branch = `primary_branch` session.

## Alasan

- Parity format mutasi bank asli menghindari operator harus menyusun ulang file; deteksi server-side mencegah client memilih parser yang salah/memalsukan bank.
- Duplikat global legacy salah-menandai transfer sah pada rekening berbeda; per rekening lebih tepat tanpa melonggarkan perlindungan double input.
- Guard periode saat submit memberi umpan balik cepat; guard di dispatcher menutup race penutupan periode antara submit dan approve.
- Tidak memindahkan file menghindari konflik merge dengan sesi lain yang sedang mengubah `zis_multi_bank/parse.py` dan `hc_zis/*`.
- Tanpa fallback produk mencegah posting ke rekening produk cabang lain secara diam-diam.

## Konsekuensi

**Positif**:
- Posting dan rollback tetap atomik, ber-maker-checker, dan tercakup scope cabang (menutup celah legacy).
- Format bank baru cukup menambah entri registry + test.

**Negatif / Trade-off**:
- Parser bergantung struktur file bank (kolom/baris tetap) dan **belum divalidasi file sampel asli** — blocker rilis sampai ada sampel.
- Import helper `_`-prefixed lintas modul menciptakan coupling sementara ke `zis_multi_bank` sampai refactor `_shared/` dilakukan.
- Rollback batch legacy belum teruji terhadap data produksi lama; perlu uji pada salinan dev.
- Cek duplikat per rekening dapat lambat pada tabel besar tanpa index (profiling dulu).
