-- DWH View: Daftar Aset Tetap & Aset Kelolaan (`generalaffair`)
-- Portal: zakat (mziss_laz / mziss_laz_dev) — JANGAN apply ke mziss_wakaf.
-- Dipakai oleh: report-api /api/generalaffair/report/assets

CREATE OR REPLACE VIEW dwh.v_ga_fixed_asset AS
SELECT
  d.deprassetid                                      AS deprasset_id,
  d.deprassetregnumber                               AS register_number,
  d.deprassetname                                    AS asset_name,
  f.fatypeid                                         AS asset_type_id,
  ft.fatypename                                      AS asset_type_name,
  pt.fatypecode                                      AS parent_type_code,
  pt.fatypename                                      AS parent_type_name,
  f.fixedassetcategory                               AS category,
  f.fundentity                                       AS fund_entity,
  f.model                                            AS model,
  CAST(d.registerdate AS DATE)                       AS register_date,
  CAST(COALESCE(f.initvalue, 0) AS NUMERIC(20, 4))   AS init_value,
  CAST(COALESCE(d.depreciationaccumvalue, 0) AS NUMERIC(20, 4)) AS depreciation_accum_value,
  CAST(COALESCE(f.bookvalue, 0) AS NUMERIC(20, 4))   AS book_value,
  CAST(COALESCE(f.depreciationvalue, 0) AS NUMERIC(20, 4)) AS depreciation_value,
  COALESCE(d.depreciationsequence, 0)                AS depreciation_sequence,
  d.deprassetstate                                   AS depreciation_state,
  f.fixedassetstatus                                 AS status,
  CAST(f.retiredate AS DATE)                         AS retire_date,
  f.retirereason                                     AS retire_reason,
  f.retiredescription                                AS retire_description,
  f.isinsured                                        AS is_insured,
  CAST(f.insuranceduedate AS DATE)                   AS insurance_due_date,
  CAST(f.stnkduedate AS DATE)                        AS stnk_due_date,
  f.description                                      AS description,
  d.branchcode                                       AS branch_code,
  b.branchname                                       AS branch_name
FROM personalia.depreciableasset d
INNER JOIN personalia.fixedasset f
  ON f.deprassetid = d.deprassetid
LEFT JOIN personalia.fixedassettype ft
  ON ft.fatypeid = f.fatypeid
LEFT JOIN personalia.fixedassettype pt
  ON pt.fatypeid = ft.parenttypeid
LEFT JOIN transaction.branchlocation b
  ON b.branch_code = d.branchcode
WHERE d.deprassettype = 'F';

COMMENT ON VIEW dwh.v_ga_fixed_asset IS 'Laporan Daftar Aset Tetap & Aset Kelolaan (generalaffair, portal zakat)';
