export interface MemoRow {
  memo_id: number
  memo_number: string | null
  memo_subject: string | null
  memo_from: string | null
  memo_to: string | null
  memo_amount: number | null
  memo_date: string | null
  branch_code: string | null
  user_input: string | null
}

export interface DetailRow {
  memo_detail_id: number
  mustahiq_product_id: number
  product_name: string | null
  mustahiq_name: string | null
  program_detail_name: string | null
  amount: number
}

export interface MemoDetail extends MemoRow {
  details: DetailRow[]
}

export interface ProgramLookupItem {
  mustahiq_product_id: number
  mustahiq_product_name: string | null
  product_name: string | null
  mustahiq_name: string | null
  distribution_amount: number | null
}

export interface PaginationState {
  page: number
  page_size: number
  total: number
  total_pages: number
}

export type FormMode = 'create' | 'edit'

export interface FormDetail {
  _key: number
  mustahiq_product_id: number
  product_name: string
  mustahiq_name: string
  program_detail_name: string
  amount: number
}

export interface FormState {
  memo_id: number | null
  memo_number: string
  memo_subject: string
  memo_from: string
  memo_to: string
  memo_date: string
  details: FormDetail[]
}
