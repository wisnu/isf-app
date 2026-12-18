import type { Component } from 'vue'

import AccountManagerPayload from '@/modules/finance/components/authorization/payload/AccountManagerPayload.vue'
import CollectionTargetPayload from '@/modules/finance/components/authorization/payload/CollectionTargetPayload.vue'
import AccountingPeriodPayload from '@/modules/finance/components/authorization/payload/AccountingPeriodPayload.vue'
import ClosingPayload from '@/modules/finance/components/authorization/payload/ClosingPayload.vue'
import DonorPayload from '@/modules/finance/components/authorization/payload/DonorPayload.vue'
import GaAssetPayload from '@/modules/finance/components/authorization/payload/GaAssetPayload.vue'
import HrEmployeePayload from '@/modules/finance/components/authorization/payload/HrEmployeePayload.vue'
import HrPayrollParamPayload from '@/modules/finance/components/authorization/payload/HrPayrollParamPayload.vue'
import HrSalarySlipPayload from '@/modules/finance/components/authorization/payload/HrSalarySlipPayload.vue'
import FundCollectionPayload from '@/modules/finance/components/authorization/payload/FundCollectionPayload.vue'
import FundDistributionPayload from '@/modules/finance/components/authorization/payload/FundDistributionPayload.vue'
import GeneralTransactionPayload from '@/modules/finance/components/authorization/payload/GeneralTransactionPayload.vue'
import HcZisPayload from '@/modules/finance/components/authorization/payload/HcZisPayload.vue'
import InterAccountTransferPayload from '@/modules/finance/components/authorization/payload/InterAccountTransferPayload.vue'
import CashAdvancePayload from '@/modules/finance/components/authorization/payload/CashAdvancePayload.vue'
import ReceivablePayload from '@/modules/finance/components/authorization/payload/ReceivablePayload.vue'
import AmilTransactionPayload from '@/modules/finance/components/authorization/payload/AmilTransactionPayload.vue'
import CashAccountPayload from '@/modules/finance/components/authorization/payload/CashAccountPayload.vue'
import BankPayload from '@/modules/finance/components/authorization/payload/BankPayload.vue'
import CoaPayload from '@/modules/finance/components/authorization/payload/CoaPayload.vue'
import BudgetImportPayload from '@/modules/finance/components/authorization/payload/BudgetImportPayload.vue'
import BudgetOwnerPayload from '@/modules/finance/components/authorization/payload/BudgetOwnerPayload.vue'
import BudgetPayload from '@/modules/finance/components/authorization/payload/BudgetPayload.vue'
import HcZisBatchActionPayload from '@/modules/finance/components/authorization/payload/HcZisBatchActionPayload.vue'
import ZisMultiBankDeletePayload from '@/modules/finance/components/authorization/payload/ZisMultiBankDeletePayload.vue'
import ZisMultiBankPayload from '@/modules/finance/components/authorization/payload/ZisMultiBankPayload.vue'
import ZisNonRoutinePayload from '@/modules/finance/components/authorization/payload/ZisNonRoutinePayload.vue'

/**
 * Renderer payload khusus per `entity_type` di SubmissionDetailDrawer.
 * Entity yang tidak terdaftar memakai tampilan bawaan drawer (section generik).
 *
 * Entity fund baru (marketer, target): buat komponen `<Nama>Payload.vue` dengan props
 * `{ submission: SubmissionRow; payload: Record<string, unknown> }` lalu daftarkan satu baris di sini.
 */
export const PAYLOAD_RENDERERS: Readonly<Record<string, Component>> = {
  // [FUND-OTORISASI] Donatur Individu & Korporat
  donor_individual: DonorPayload,
  donor_corporate: DonorPayload,
  // [FUND-ZISAM] ZIS Account Manager Internal & Independen
  zisam_internal: AccountManagerPayload,
  zisam_external: AccountManagerPayload,
  // [FUND-MIGRATION 009] Target Penghimpunan
  collection_target: CollectionTargetPayload,
  // [GA-ASSET] Aset Tetap & Depresiasi
  ga_asset_depreciation: GaAssetPayload,
  ga_asset_mutation: GaAssetPayload,
  // [HR-EMPLOYEE-CAREER] Karyawan (create/edit)
  hr_employee: HrEmployeePayload,
  // [HR-PAYROLL] Parameter Penggajian & Slip Gaji
  hr_payroll_param: HrPayrollParamPayload,
  hr_salary_slip: HrSalarySlipPayload,
  // [PERIODE-AKUNTANSI] Buat Tahun & Ubah Hari
  accounting_year_create: AccountingPeriodPayload,
  accounting_day_update: AccountingPeriodPayload,
  // [TUTUP-BUKU] Tutup Buku & BackDate
  accounting_close_day: ClosingPayload,
  accounting_backdate: ClosingPayload,
  // [UPLOAD-ZIS] Upload ZIS Rutin (HC) & Multi Bank — preview sama dengan layar input
  hc_zis_upload: HcZisPayload,
  zis_multi_bank_upload: ZisMultiBankPayload,
  // [UPLOAD-ZIS-NON-ROUTINE] Upload mutasi bank & hapus batch
  zis_non_routine_upload: ZisNonRoutinePayload,
  zis_non_routine_delete: ZisNonRoutinePayload,
  // [AUTHZ-DISPLAY] transaksi inti
  penghimpunan: FundCollectionPayload,
  penyaluran: FundDistributionPayload,
  transaksi_umum: GeneralTransactionPayload,
  // [AUTHZ-DISPLAY] transaksi operasional
  transfer_antar_rekening: InterAccountTransferPayload,
  uang_muka: CashAdvancePayload,
  uang_muka_pengembalian: CashAdvancePayload,
  piutang: ReceivablePayload,
  amil_income: AmilTransactionPayload,
  amil_expense: AmilTransactionPayload,
  // [AUTHZ-DISPLAY] P2 anggaran
  budget: BudgetPayload,
  budget_update: BudgetPayload,
  budget_delete: BudgetPayload,
  budget_import: BudgetImportPayload,
  budget_owner: BudgetOwnerPayload,
  // [AUTHZ-DISPLAY] P3
  hc_zis_delete: HcZisBatchActionPayload,
  hc_zis_update_date: HcZisBatchActionPayload,
  zis_multi_bank_delete: ZisMultiBankDeletePayload,
  bank: BankPayload,
  // [COA-KAS] coa
  coa: CoaPayload,
  // [COA-KAS] cash_branch / petty_cash
  cash_branch: CashAccountPayload,
  petty_cash: CashAccountPayload,
}

/** Entity dengan renderer berisi tabel lebar → drawer dibuka lebar. */
export const WIDE_PAYLOAD_ENTITIES: ReadonlySet<string> = new Set([
  'hc_zis_upload',
  'zis_multi_bank_upload',
  'zis_non_routine_upload',
  // [AUTHZ-DISPLAY] transaksi inti + amil (tabel lebar)
  'penghimpunan', 'penyaluran', 'transaksi_umum', 'amil_income', 'amil_expense',
  // [AUTHZ-DISPLAY] P2: import anggaran (tabel baris)
  'budget_import',
  // [AUTHZ-DISPLAY] P3: tabel sebelum → sesudah rekening bank
  'bank',
  // [COA-KAS] tabel sebelum → sesudah rekening kas
  'cash_branch', 'petty_cash',
])
