export interface ProgramRow {
  program_id: number
  mustahiq_id: number
  mustahiq_name: string | null
  product_id: number
  product_name: string | null
  program_detail_name: string | null
  distribution_amount: number | null
  date_start: string | null
  date_end: string | null
  proposal_id: number | null
  branch_code: string | null
  ashnaf: string | null
}

export interface ProgramDetail extends ProgramRow {
  proposal_no: string | null
}

export interface Pagination {
  page: number
  page_size: number
  total: number
  total_pages: number
}

export interface LookupItem { value: string; label: string }


export type ProgramMode = 'R' | 'N'

export interface ProgramForm {
  mustahiq_id: string
  product_id: string
  program_detail_name: string
  distribution_amount: string
  date_start: string
  date_end: string
  proposal_id: string
}
