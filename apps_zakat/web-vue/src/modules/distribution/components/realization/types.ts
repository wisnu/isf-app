export interface RealizationDetailRow {
  realization_detail_id: number
  mustahiq_product_id: number
  product_name: string | null
  mustahiq_name: string | null
  program_detail_name: string | null
  account_no: string | null
  account_name: string | null
  memo_amount: number
  realization_amount: number
  ashnaf: string | null
  fund_product_id: number | null
}

export interface RealizationRow {
  realization_id: number
  realization_date: string | null
  realization_description: string | null
  realization_location: string | null
  memo_number: string | null
  memo_id: number | null
  status_receivables: string | null
  status_reclpj: string | null
  branch_code: string | null
  realization_amount: number | null
}

export interface RealizationDetail extends RealizationRow {
  details: RealizationDetailRow[]
  budgets: number[]
  partners: number[]
}

export interface PaginationState {
  page: number
  page_size: number
  total: number
  total_pages: number
}

export interface MemoLookupItem {
  realization_memo_id: number
  realization_memo_number: string | null
  realization_memo_date: string | null
  realization_memo_amount: number | null
  realization_memo_subject: string | null
}

export interface MemoDetailItem {
  mustahiq_product_id: number
  product_name: string | null
  mustahiq_name: string | null
  program_detail_name: string | null
  account_no: string | null
  account_name: string | null
  memo_amount: number
  ashnaf: string | null
  fund_product_id: number | null
  proposal_date: string | null
  proposal_nominal: number | null
  proposal_reference_by: string | null
}

export type FormMode = 'create' | 'edit' | 'view'

export interface FormDetail {
  _key: number
  realization_detail_id: number | null
  mustahiq_product_id: number
  product_name: string
  mustahiq_name: string
  program_detail_name: string
  account_no: string
  account_name: string
  memo_amount: number
  realization_amount: number
}

export interface FormState {
  realization_id: number | null
  realization_date: string
  realization_description: string
  realization_location: string
  memo_id: number | null
  memo_number: string
  memo_date: string
  status_receivables: string
  employee_id: string
  details: FormDetail[]
}
