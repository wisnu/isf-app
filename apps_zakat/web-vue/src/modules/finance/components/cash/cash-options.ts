import { FUND_CATEGORY } from '@/modules/finance/components/authorization/payload/display'

// [COA-KAS] Jenis Dana default Kas Kecil (`cashaccount.fundcategory`) — kode & label sesuai legacy.
export const FUND_CATEGORY_LABEL = FUND_CATEGORY

export const FUND_CATEGORY_OPTIONS: { value: string; label: string }[] = Object.entries(FUND_CATEGORY_LABEL)
  .map(([value, label]) => ({ value, label: `${value} — ${label}` }))

/** Kas Besar: edit/hapus di list. Dipakai bersama oleh list Kas Besar & Kas Kecil. */
export interface CashAccountRow {
  account_no: string
  account_name: string | null
  cash_code: string | null
  branch_code: string | null
  currency_code: string | null
  balance: number | null
  status: string | null
  holder_username?: string | null
  fund_category?: string | null
}
