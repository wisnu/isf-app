-- 07_postcheck_incremental.sql — memeriksa semua hasil 06 (portal ZAKAT). READ-ONLY; dijalankan dalam
-- transaksi yang sama, jadi satu objek saja hilang → seluruh migrasi di-ROLLBACK.
-- Migration baru di 06 → tambahkan objeknya di daftar yang sesuai. Semua yang kurang dilaporkan sekaligus.
DO $$
DECLARE
  miss text[] := '{}';
  v text;
BEGIN
  -- Kolom (tabel.kolom tipe [notnull]); mencakup semua tabel baru
  miss := miss || ARRAY(SELECT 'kolom ' || x FROM unnest(ARRAY[
      'dwh.agg_collection_daily.actual_date date notnull', 'dwh.agg_collection_daily.amount numeric(20,2) notnull',
      'dwh.agg_collection_daily.branch_code character varying(5) notnull',
      'dwh.agg_collection_daily.fund_entity integer notnull',
      'dwh.agg_collection_daily_meta.cutoff_date date notnull', 'dwh.agg_collection_daily_meta.duration_ms integer',
      'dwh.agg_collection_daily_meta.id smallint notnull',
      'dwh.agg_collection_daily_meta.refreshed_at timestamp with time zone notnull',
      'dwh.agg_collection_daily_meta.row_count integer', 'otorisasi.batch_processing.batchid integer notnull',
      'otorisasi.batch_processing.error character varying(500)',
      'otorisasi.batch_processing.heartbeat_at timestamp with time zone notnull',
      'otorisasi.batch_processing.started_at timestamp with time zone notnull',
      'otorisasi.submission.dispatch_started_at timestamp with time zone',
      'otorisasi.submission.dispatched_at timestamp with time zone',
      'personalia.attendance_import_preview.branch_scope character varying(20) notnull',
      'personalia.attendance_import_preview.consumed_at timestamp with time zone',
      'personalia.attendance_import_preview.created_at timestamp with time zone notnull',
      'personalia.attendance_import_preview.employee_id character varying(20) notnull',
      'personalia.attendance_import_preview.expires_at timestamp with time zone notnull',
      'personalia.attendance_import_preview.payload jsonb notnull',
      'personalia.attendance_import_preview.preview_token uuid notnull',
      'personalia.attendance_import_preview.user_id character varying(50) notnull',
      'personalia.employeedevelopmentprogram.updated_at timestamp without time zone',
      'personalia.employeedevelopmentprogram.updated_by character varying(50)',
      'personalia.inventorystock.branchcode character varying(5) notnull',
      'personalia.offwork.rejection_reason character varying(300)',
      'personalia.offwork.updated_at timestamp with time zone notnull',
      'personalia.offwork_rollover_log.executed_at timestamp with time zone notnull',
      'personalia.offwork_rollover_log.executed_by character varying(50) notnull',
      'personalia.offwork_rollover_log.id integer notnull',
      'personalia.offwork_rollover_log.rollover_year integer notnull',
      'personalia.offwork_rollover_log.scope_branch character varying(20) notnull',
      'personalia.offworkregular.allowance_taken_date date',
      'personalia.performanceappraisal.legal_uploaded_at timestamp without time zone',
      'personalia.performanceappraisal.legal_uploaded_by character varying(50)',
      'personalia.performanceappraisal.opinion_at timestamp without time zone',
      'personalia.performanceappraisal.opinion_by character varying(50)',
      'personalia.salaryhistory.approved_by character varying(50)',
      'personalia.salaryhistory.created_by character varying(50)', 'personalia.salaryhistory.submission_id bigint',
      'personalia.salaryitemparameter.formuladefault character varying(200)',
      'personalia.salaryitemscheme.formula character varying(200)',
      'personalia.targetachievement.updated_at timestamp without time zone',
      'personalia.targetachievement.updated_by character varying(50)',
      'transaction.accounting_close_run.action character varying(10) notnull',
      'transaction.accounting_close_run.approver_id character varying(30)',
      'transaction.accounting_close_run.chunks_done integer notnull',
      'transaction.accounting_close_run.chunks_total integer',
      'transaction.accounting_close_run.error character varying(500)',
      'transaction.accounting_close_run.finished_at timestamp without time zone',
      'transaction.accounting_close_run.from_date date notnull',
      'transaction.accounting_close_run.heartbeat_at timestamp without time zone',
      'transaction.accounting_close_run.id bigint notnull',
      'transaction.accounting_close_run.inputer_id character varying(30) notnull',
      'transaction.accounting_close_run.last_done_date date',
      'transaction.accounting_close_run.notes character varying(200)',
      'transaction.accounting_close_run.process_date date notnull',
      'transaction.accounting_close_run.run_token uuid notnull',
      'transaction.accounting_close_run.started_at timestamp without time zone notnull',
      'transaction.accounting_close_run.status character varying(10) notnull',
      'transaction.accounting_close_run.submission_id integer',
      'transaction.humancapitalbatch.branchcode character varying(20)',
      'transaction.humancapitalbatch.grandtotal numeric(20,4)', 'transaction.humancapitalbatch.totalrecord integer',
      'transaction.humancapitalbatchitem.datano integer',
      'transaction.humancapitalbatchitem.isprocessed character varying(1)',
      'transaction.humancapitalbatchitem.totalamount numeric(20,4)'
    ]) x WHERE NOT EXISTS (
      SELECT 1 FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid JOIN pg_namespace s ON s.oid = c.relnamespace
       WHERE a.attnum > 0 AND NOT a.attisdropped AND s.nspname = split_part(x, '.', 1) AND c.relname = split_part(x, '.', 2)
         AND c.relkind IN ('r', 'p')
         AND a.attname || ' ' || format_type(a.atttypid, a.atttypmod) || CASE WHEN a.attnotnull THEN ' notnull' ELSE '' END
             = substr(x, length(split_part(x, '.', 1)) + length(split_part(x, '.', 2)) + 3)));

  -- DEFAULT yang diandalkan INSERT aplikasi
  miss := miss || ARRAY(SELECT 'default ' || x FROM unnest(ARRAY[
      'fund.colltarget.targetid', 'personalia.inventoryunit.status', 'transaction.humancapitalbatch.batchid',
      'transaction.humancapitalbatchitem.batchitemid'
    ]) x WHERE NOT EXISTS (
      SELECT 1 FROM information_schema.columns
       WHERE table_schema || '.' || table_name || '.' || column_name = x AND column_default IS NOT NULL));

  -- Index (harus valid)
  miss := miss || ARRAY(SELECT 'index ' || x FROM unnest(ARRAY[
      'fund.idx_donorcommitment_donorid_accountno', 'transaction.idx_accounting_close_run_started',
      'transaction.idx_accounting_close_run_submission', 'transaction.idx_accountingday_datevalue',
      'transaction.idx_accountingday_periode_status', 'transaction.idx_accounttransactionitem_donorid_d',
      'transaction.idx_batchupload_type_date', 'transaction.idx_dailybalance_datevalue',
      'transaction.idx_dailybalance_instance_date', 'transaction.idx_journalitem_accountinstance_id',
      'transaction.idx_journal_journal_date', 'transaction.idx_transaction_actualdate',
      'transaction.idx_transactionitem_transactionid', 'otorisasi.idx_otorisasi_submission_budget_hold',
      'otorisasi.idx_otorisasi_submission_budget_owner_code', 'otorisasi.idx_otorisasi_submission_budget_owner_id',
      'personalia.idx_attendance_import_preview_expires', 'personalia.idx_attendance_symbol',
      'personalia.idx_offwork_employee', 'personalia.idx_offwork_status_pair', 'personalia.idx_pa_yearperiod',
      'personalia.idx_perf_param_parent', 'personalia.idx_perf_wup_wu', 'personalia.idx_pi_pa_id',
      'personalia.idx_salaryhistory_employeeid', 'personalia.idx_salaryhistory_period',
      'personalia.idx_salaryitemhistory_salaryhistoryid', 'personalia.idx_salaryitemscheme_salaryschemeid',
      'personalia.idx_transactionitem_transactionid', 'personalia.idx_transaction_type_branch_date',
      'personalia.idx_workunit_parent_status', 'personalia.idx_wup_position',
      'personalia.uq_asset_tx_item_depr_period', 'personalia.uq_attendance_employee_date',
      'personalia.uq_logincorporate_employeeid', 'personalia.uq_personalia_salaryhistory_emp_period',
      'personalia.uq_salaryhistory_submission_id', 'program.idx_mustahiqproduct_productid',
      'program.idx_realizationbudget_realizationid', 'program.idx_realizationdetail_mustahiqproductid',
      'program.idx_realizationdetail_realizationid'
    ]) x WHERE NOT EXISTS (SELECT 1 FROM pg_index i WHERE i.indexrelid = to_regclass(x) AND i.indisvalid AND i.indisready));

  -- Constraint (tabel nama; harus tervalidasi)
  miss := miss || ARRAY(SELECT 'constraint ' || x FROM unnest(ARRAY[
      'transaction.accounting_close_run accounting_close_run_pkey',
      'transaction.accounting_close_run ck_accounting_close_run_action',
      'transaction.accounting_close_run ck_accounting_close_run_status',
      'transaction.accounting_close_run uq_accounting_close_run_token',
      'dwh.agg_collection_daily agg_collection_daily_pkey',
      'dwh.agg_collection_daily_meta agg_collection_daily_meta_id_check',
      'dwh.agg_collection_daily_meta agg_collection_daily_meta_pkey',
      'fund.colltarget colltarget_periodid_productid_key', 'otorisasi.batch_processing batch_processing_pkey',
      'personalia.attendance_import_preview attendance_import_preview_pkey',
      'personalia.attendance_import_preview chk_attendance_import_preview_expiry',
      'personalia.employeedevelopmentprogram uq_edp_employee_period',
      'personalia.inventorystock uq_inventorystock_invid_branchcode',
      'personalia.offworkplafond chk_offworkplafond_current_nonneg',
      'personalia.offwork_rollover_log offwork_rollover_log_pkey',
      'personalia.offwork_rollover_log uq_offwork_rollover_year_scope',
      'personalia.performanceappraisal uq_performanceappraisal_employee_year',
      'personalia.salaryitemhistory ck_salaryitemhistory_value_nonneg',
      'personalia.salaryitemscheme ck_salaryitemscheme_value_nonneg',
      'personalia.targetachievement uq_targetachievement_employee_period'
    ]) x WHERE NOT EXISTS (SELECT 1 FROM pg_constraint k
       WHERE k.conrelid = to_regclass(split_part(x, ' ', 1)) AND k.conname = split_part(x, ' ', 2) AND k.convalidated));

  -- View dwh (nama:jumlah kolom minimal; view lama yang belum diperbarui kekurangan kolom)
  miss := miss || ARRAY(SELECT 'view dwh.' || x FROM unnest(ARRAY[
      'v_amil_cashin:12', 'v_amil_cashout:14', 'v_ar_account:5', 'v_aruskas_item_account:4', 'v_budget_summary:22',
      'v_budget_transaction:28', 'v_cash_mutation:11', 'v_cash_summary_src:8', 'v_cashadvance_trx:18',
      'v_collection:20', 'v_daily_balance:13', 'v_dashboard_ashnaf_monthly:6', 'v_dashboard_budget_yearly:6',
      'v_dashboard_dist_monthly:4', 'v_dashboard_fund_monthly:4', 'v_distribution:22',
      'v_export_penghimpunan_hc_batch:9', 'v_export_penghimpunan_website:31', 'v_fund_collection_by_product:11',
      'v_fund_collection_target:7', 'v_fund_donor:42', 'v_fund_donor_transaction:22', 'v_fund_marketer:8',
      'v_fund_marketer_target:8', 'v_ga_atk_disposal:13', 'v_ga_atk_mutation:11', 'v_ga_atk_receipt:15',
      'v_ga_atk_return:13', 'v_ga_atk_usage:13', 'v_ga_fixed_asset:27', 'v_general_ledger:15',
      'v_general_transaction:14', 'v_hc_batch_item:16', 'v_hc_passed_report:13', 'v_hr_attendance_recap:18',
      'v_hr_employee_list:18', 'v_hr_payroll_recap:30', 'v_hr_performance_appraisal:11', 'v_journal_daily:14',
      'v_piutang_karyawan:14', 'v_piutang_non_karyawan:14', 'v_program_realization:12', 'v_proposal_masuk:25',
      'v_realization_memo:9', 'v_realization_return:17', 'v_report_mustahiq_list:32',
      'v_report_realization_by_mustahiq:18', 'v_report_realization_non_regular:18', 'v_report_realization_regular:15',
      'v_report_realization_return:11', 'v_upz_trx:16'
    ]) x WHERE (SELECT count(*) FROM information_schema.columns
       WHERE table_schema = 'dwh' AND table_name = split_part(x, ':', 1)) < CAST(split_part(x, ':', 2) AS int));

  -- Entity otorisasi yang dikenal api-python, dan peran untuk izin menu HR
  miss := miss || ARRAY(SELECT 'entity_config ' || x FROM unnest(ARRAY[
      'accounting_backdate', 'accounting_close_day', 'accounting_day_update', 'accounting_year_create',
      'amil_expense', 'amil_income', 'bank', 'budget', 'budget_delete', 'budget_import', 'budget_owner',
      'budget_update', 'cash_branch', 'coa', 'collection_target', 'donor_corporate', 'donor_individual',
      'ga_asset_depreciation', 'ga_asset_mutation', 'hc_zis_delete', 'hc_zis_update_date', 'hc_zis_upload',
      'hr_employee', 'hr_payroll_param', 'hr_salary_slip', 'penghimpunan', 'penyaluran', 'petty_cash', 'piutang',
      'transaksi_umum', 'transfer_antar_rekening', 'uang_muka', 'uang_muka_pengembalian', 'upload_penghimpunan',
      'zis_multi_bank_delete', 'zis_multi_bank_upload', 'zis_non_routine_delete', 'zis_non_routine_upload',
      'zisam_external', 'zisam_internal'
    ]) x WHERE NOT EXISTS (SELECT 1 FROM otorisasi.entity_config e WHERE e.entity_type = x));
  miss := miss || ARRAY(SELECT 'peran ' || x FROM unnest(ARRAY['MGR', 'GM', 'DIR', 'STAFF']) x
    WHERE NOT EXISTS (SELECT 1 FROM enterprise.peran p WHERE p.id_peran = x));

  IF to_regprocedure('dwh.refresh_agg_collection_daily()') IS NULL THEN
    miss := miss || CAST('fungsi dwh.refresh_agg_collection_daily()' AS text);
  END IF;
  -- Cadangan data yang dihapus personalia/002 dan 007
  miss := miss || ARRAY(SELECT 'cadangan personalia.' || x FROM unnest(ARRAY[
      'zz_bak_legacymig_inventorystock', 'zz_bak_legacymig_employee_target', 'zz_bak_20261206_performanceitem',
      'zz_bak_20261206_performanceworkunitparameter', 'zz_bak_20261206_targetachievement'
    ]) x WHERE to_regclass('personalia.' || x) IS NULL);

  IF array_length(miss, 1) > 0 THEN
    RAISE EXCEPTION 'POSTCHECK(06): % objek kurang: %', array_length(miss, 1), array_to_string(miss, '; ');
  END IF;

  IF EXISTS (SELECT 1 FROM transaction.transaction) AND NOT EXISTS (SELECT 1 FROM dwh.agg_collection_daily_meta) THEN
    RAISE EXCEPTION 'POSTCHECK(06): dwh.agg_collection_daily belum pernah diisi';
  END IF;

  -- Semua view dwh harus bisa dieksekusi
  FOR v IN SELECT table_name FROM information_schema.views WHERE table_schema = 'dwh' ORDER BY 1 LOOP
    EXECUTE format('SELECT 1 FROM dwh.%I LIMIT 0', v);
  END LOOP;

  RAISE NOTICE 'POSTCHECK(06) OK';
END $$;
