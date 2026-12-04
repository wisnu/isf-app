// Tipe bersama untuk halaman Pengembalian Realisasi (distribusi).

export type FormMode = 'create' | 'edit' | 'view'

export interface RealizationReturnRow {
  return_id: number
  return_date: string | null
  return_description: string | null
  return_amount: number | null
  realization_amount: number | null
  memo_number: string | null
  branch_code: string | null
}

export interface DetailRow {
  return_detail_id: number
  realization_detail_id: number
  mustahiq_product_id: number | null
  mustahiq_product_name: string | null
  account_no: string | null
  account_name: string | null
  realization_amount: number | null
  return_amount: number | null
  detail_description: string | null
}

export interface CostRow {
  cost_id: number
  cost_item_id: number | null
  cost_item_code: string | null
  cost_item_description: string | null
  cost_amount: number | null
}

export interface RealizationReturnDetail {
  return_id: number
  return_date: string | null
  return_description: string | null
  return_amount: number | null
  cost_amount: number | null
  realization_id: number | null
  realization_date: string | null
  realization_description: string | null
  realization_amount: number | null
  memo_number: string | null
  branch_code: string | null
  details: DetailRow[]
  costs: CostRow[]
}

export interface CostItem {
  cost_item_id: number
  cost_item_code: string
  cost_item_description: string
}

export interface RealizationLookup {
  realization_id: number
  realization_date: string | null
  realization_description: string | null
  realization_amount: number | null
  realization_type: string | null
  memo_number: string | null
}

export interface RealizationDetailLookup {
  realization_detail_id: number
  realization_amount: number | null
  account_no: string | null
  account_name: string | null
  mustahiq_product_id: number | null
  mustahiq_product_name: string | null
}

export interface FormDetailRow {
  realization_detail_id: number
  mustahiq_product_id: number | null
  mustahiq_product_name: string | null
  account_no: string | null
  account_name: string | null
  realization_amount: number
  return_amount: number | null
  detail_description: string
}

export interface FormCostRow {
  _key: number
  cost_item_id: number | null
  cost_item_description: string | null
  cost_amount: number | null
}

export interface ReturnFormState {
  return_date: string
  return_description: string
  realization_id: number | null
  // read-only auto-fills
  realization_date: string
  realization_description: string
  memo_number: string
  total_realization: number
  // detail grid (filled from realization)
  details: FormDetailRow[]
  // cost grid (user-managed)
  costs: FormCostRow[]
}
