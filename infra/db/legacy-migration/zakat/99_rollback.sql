-- 99_rollback.sql — Membatalkan migrasi legacy → isf-app (portal ZAKAT)
--
-- ⚠️ Menghapus schema otorisasi & dwh BESERTA ISINYA (submission otorisasi yang
--    sudah dibuat di isf-app ikut hilang). Hanya untuk membatalkan migrasi
--    sebelum go-live / setelah uji coba. Backup dulu.
--
-- Kolom tambahan di tabel legacy TIDAK di-drop secara default: kolom aditif
-- tidak mengganggu aplikasi legacy, dan drop kolom pada tabel besar mahal.
-- Bila memang perlu, buka komentar blok "OPSIONAL" di bawah.

BEGIN;

DROP SCHEMA IF EXISTS dwh CASCADE;
DROP SCHEMA IF EXISTS otorisasi CASCADE;

-- Index tambahan humancapital (murah, aman di-drop)
DROP INDEX IF EXISTS transaction.idx_humancapitalbatch_batchperioddesc;
DROP INDEX IF EXISTS transaction.idx_humancapitalbatch_transactiondate;
DROP INDEX IF EXISTS transaction.idx_humancapitalbatch_uploaduserid;
DROP INDEX IF EXISTS transaction.idx_humancapitalbatchitem_batchid;
DROP INDEX IF EXISTS transaction.idx_humancapitalbatchitem_donorid;
DROP INDEX IF EXISTS transaction.idx_humancapitalbatchitem_employeenumber;
DROP INDEX IF EXISTS transaction.idx_humancapitalbatchitem_transactionid;
DROP INDEX IF EXISTS transaction.idx_humancapitalpassedreport_batchid;
DROP INDEX IF EXISTS transaction.idx_humancapitalpassedreport_donorid;

-- OPSIONAL — kembalikan tabel legacy ke struktur asli:
-- ALTER TABLE fund.individualdonor        DROP COLUMN IF EXISTS donorgroup;
-- ALTER TABLE transaction.batchupload     DROP COLUMN IF EXISTS authstatus;
-- ALTER TABLE transaction.batchuploaditem ALTER COLUMN amountzakatperusahaan DROP DEFAULT;
-- ALTER TABLE transaction.budgetowner     DROP COLUMN IF EXISTS tglubah,
--                                         DROP COLUMN IF EXISTS userpengubah,
--                                         DROP COLUMN IF EXISTS terminalubah;
-- ALTER TABLE transaction.humancapitalbatch DROP COLUMN IF EXISTS namafile;
-- ALTER TABLE transaction.transactiontype DROP COLUMN IF EXISTS jenis_limit;

DROP INDEX IF EXISTS transaction.idx_accounttransactionitem_accountno;  -- index tambahan (murah, aman di-drop)
DROP INDEX IF EXISTS transaction.uq_transaction_transactionid;

-- ── Batalkan 06 ─────────────────────────────────────────────────────────────
-- Index & constraint dilepas: beberapa UNIQUE/NOT NULL/CHECK bisa menolak tulisan aplikasi legacy.
DROP INDEX IF EXISTS fund.idx_donorcommitment_donorid_accountno;
DROP INDEX IF EXISTS transaction.idx_accountingday_datevalue;
DROP INDEX IF EXISTS transaction.idx_accountingday_periode_status;
DROP INDEX IF EXISTS transaction.idx_accounttransactionitem_donorid_d;
DROP INDEX IF EXISTS transaction.idx_batchupload_type_date;
DROP INDEX IF EXISTS transaction.idx_dailybalance_datevalue;
DROP INDEX IF EXISTS transaction.idx_dailybalance_instance_date;
DROP INDEX IF EXISTS transaction.idx_journalitem_accountinstance_id;
DROP INDEX IF EXISTS transaction.idx_journal_journal_date;
DROP INDEX IF EXISTS transaction.idx_transaction_actualdate;
DROP INDEX IF EXISTS transaction.idx_transactionitem_transactionid;
DROP INDEX IF EXISTS personalia.idx_attendance_symbol;
DROP INDEX IF EXISTS personalia.idx_offwork_employee;
DROP INDEX IF EXISTS personalia.idx_offwork_status_pair;
DROP INDEX IF EXISTS personalia.idx_pa_yearperiod;
DROP INDEX IF EXISTS personalia.idx_perf_param_parent;
DROP INDEX IF EXISTS personalia.idx_perf_wup_wu;
DROP INDEX IF EXISTS personalia.idx_pi_pa_id;
DROP INDEX IF EXISTS personalia.idx_salaryhistory_employeeid;
DROP INDEX IF EXISTS personalia.idx_salaryhistory_period;
DROP INDEX IF EXISTS personalia.idx_salaryitemhistory_salaryhistoryid;
DROP INDEX IF EXISTS personalia.idx_salaryitemscheme_salaryschemeid;
DROP INDEX IF EXISTS personalia.idx_transactionitem_transactionid;
DROP INDEX IF EXISTS personalia.idx_transaction_type_branch_date;
DROP INDEX IF EXISTS personalia.idx_workunit_parent_status;
DROP INDEX IF EXISTS personalia.idx_wup_position;
DROP INDEX IF EXISTS personalia.uq_asset_tx_item_depr_period;
DROP INDEX IF EXISTS personalia.uq_attendance_employee_date;
DROP INDEX IF EXISTS personalia.uq_logincorporate_employeeid;
DROP INDEX IF EXISTS personalia.uq_personalia_salaryhistory_emp_period;
DROP INDEX IF EXISTS personalia.uq_salaryhistory_submission_id;
DROP INDEX IF EXISTS program.idx_mustahiqproduct_productid;
DROP INDEX IF EXISTS program.idx_realizationbudget_realizationid;
DROP INDEX IF EXISTS program.idx_realizationdetail_mustahiqproductid;
DROP INDEX IF EXISTS program.idx_realizationdetail_realizationid;
ALTER TABLE fund.colltarget DROP CONSTRAINT IF EXISTS colltarget_periodid_productid_key;
ALTER TABLE personalia.employeedevelopmentprogram DROP CONSTRAINT IF EXISTS uq_edp_employee_period;
ALTER TABLE personalia.inventorystock DROP CONSTRAINT IF EXISTS uq_inventorystock_invid_branchcode;
ALTER TABLE personalia.offworkplafond DROP CONSTRAINT IF EXISTS chk_offworkplafond_current_nonneg;
ALTER TABLE personalia.performanceappraisal DROP CONSTRAINT IF EXISTS uq_performanceappraisal_employee_year;
ALTER TABLE personalia.salaryitemhistory DROP CONSTRAINT IF EXISTS ck_salaryitemhistory_value_nonneg;
ALTER TABLE personalia.salaryitemscheme DROP CONSTRAINT IF EXISTS ck_salaryitemscheme_value_nonneg;
ALTER TABLE personalia.targetachievement DROP CONSTRAINT IF EXISTS uq_targetachievement_employee_period;
ALTER TABLE personalia.inventorystock ALTER COLUMN branchcode DROP NOT NULL;
ALTER TABLE personalia.inventoryunit ALTER COLUMN status DROP DEFAULT;
ALTER TABLE fund.colltarget ALTER COLUMN targetid DROP DEFAULT;
DROP SEQUENCE IF EXISTS fund.colltarget_targetid_seq;
ALTER TABLE transaction.humancapitalbatch ALTER COLUMN batchid DROP DEFAULT;
ALTER TABLE transaction.humancapitalbatchitem ALTER COLUMN batchitemid DROP DEFAULT;

-- Tabel milik isf-app (riwayat Tutup Buku, log ganti tahun cuti, preview impor absensi) — isinya ikut hilang.
DROP TABLE IF EXISTS transaction.accounting_close_run, personalia.offwork_rollover_log, personalia.attendance_import_preview;

-- Kembalikan baris yang dihapus personalia/002 & 007 dari cadangan (aman diulang; tabel cadangan TIDAK dihapus).
DO $$
DECLARE r record; v_cols text; n int;
BEGIN
  FOR r IN SELECT * FROM (VALUES
      ('zz_bak_legacymig_inventorystock', 'inventorystock', 'b.invstockid = t.invstockid'),
      ('zz_bak_20261206_performanceitem', 'performanceitem', 'b.performanceitemid = t.performanceitemid'),
      ('zz_bak_20261206_performanceworkunitparameter', 'performanceworkunitparameter',
       'b.workunitid = t.workunitid AND b.parameterid = t.parameterid'),
      ('zz_bak_20261206_targetachievement', 'targetachievement', 'b.targetachievementid = t.targetachievementid')
    ) x(bak, tbl, pk)
  LOOP
    CONTINUE WHEN to_regclass('personalia.' || r.bak) IS NULL;
    SELECT string_agg(quote_ident(attname), ', ' ORDER BY attnum) INTO v_cols FROM pg_attribute
     WHERE attrelid = to_regclass('personalia.' || r.bak) AND attnum > 0 AND NOT attisdropped;
    EXECUTE format('INSERT INTO personalia.%I (%s) SELECT %s FROM personalia.%I b WHERE NOT EXISTS (SELECT 1 FROM personalia.%I t WHERE %s)',
      r.tbl, v_cols, v_cols, r.bak, r.tbl, r.pk);
    GET DIAGNOSTICS n = ROW_COUNT;
    RAISE NOTICE 'ROLLBACK: % baris dikembalikan ke personalia.%', n, r.tbl;
  END LOOP;
  IF to_regclass('personalia.zz_bak_legacymig_employee_target') IS NOT NULL THEN
    UPDATE personalia.employee e SET targetachievementid = b.targetachievementid
      FROM personalia.zz_bak_legacymig_employee_target b WHERE b.employeeid = e.employeeid;
  END IF;
END $$;

-- BATASAN — TIDAK dikembalikan (tidak mengganggu aplikasi legacy):
--   * nilai sequence yang dinaikkan (01, 018, V002, personalia/005–007): nomor hanya melompat, tidak mundur;
--   * kolom tambahan & pelebaran varchar (lihat OPSIONAL), kolom updated_at/updated_by dst. di personalia;
--   * inventoryunit.status NULL → 'A' (bermakna sama di aplikasi);
--   * batchupload.authstatus; peran MGR/GM/DIR/STAFF dan parameterglobal BEGINTIME/ENDTIME (bisa sudah dipakai);
--   * transaksi/jurnal yang dibuat isf-app di tabel legacy, dan auth DB (punya 99_rollback.sql sendiri).
-- Cadangan sebenarnya untuk kembali persis ke keadaan awal tetap file backup.

COMMIT;
