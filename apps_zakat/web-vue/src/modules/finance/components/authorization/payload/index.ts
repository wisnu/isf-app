import type { Component } from 'vue'

import AccountManagerPayload from '@/modules/finance/components/authorization/payload/AccountManagerPayload.vue'
import CollectionTargetPayload from '@/modules/finance/components/authorization/payload/CollectionTargetPayload.vue'
import DonorPayload from '@/modules/finance/components/authorization/payload/DonorPayload.vue'
import GaAssetPayload from '@/modules/finance/components/authorization/payload/GaAssetPayload.vue'
import HrEmployeePayload from '@/modules/finance/components/authorization/payload/HrEmployeePayload.vue'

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
}
