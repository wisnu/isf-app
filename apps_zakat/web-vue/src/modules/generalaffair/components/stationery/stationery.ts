import type { MenuKey } from '@/shared/constants/menu-keys'

export type StationeryTxType = 'receipts' | 'returns' | 'usages' | 'disposals' | 'stock-opnames'

export interface Pagination {
  page: number
  page_size: number
  total: number
  total_pages: number
}

export interface ListData<T> {
  rows: T[]
  pagination: Pagination
}

export interface TxRow {
  transaction_id: number
  transaction_no: string
  transaction_date: string
  branch_code: string
  po_number: string | null
  receive_by: string | null
  description: string | null
  item_count: number
  total_qty: number
  input_user: string | null
}

export interface TxItem {
  inv_id: number
  inv_code: string
  inv_name: string
  unit_code: string | null
  qty: number
  qty_before: number | null
  description: string | null
}

export interface TxDetail extends TxRow {
  items: TxItem[]
  editable: boolean
  not_editable_reason?: string | null
}

export interface ItemLookup {
  inv_id: number
  inv_code: string
  inv_name: string
  unit_code: string | null
  stock_qty: number
}

export interface TxConfig {
  menuKey: MenuKey
  title: string
  /** Label qty pada grid item. */
  qtyLabel: string
  isOpname: boolean
  isReceipt: boolean
  /** true bila stok berkurang (validasi stok cukup di UI sebagai petunjuk; server tetap otoritatif). */
  outgoing: boolean
}

export const TX_CONFIG: Record<StationeryTxType, TxConfig> = {
  receipts: {
    menuKey: 'generalaffair.stationery.receipt',
    title: 'Penerimaan ATK',
    qtyLabel: 'Qty Diterima',
    isOpname: false,
    isReceipt: true,
    outgoing: false,
  },
  returns: {
    menuKey: 'generalaffair.stationery.return',
    title: 'Retur ATK',
    qtyLabel: 'Qty Retur',
    isOpname: false,
    isReceipt: false,
    outgoing: true,
  },
  usages: {
    menuKey: 'generalaffair.stationery.usage',
    title: 'Pemakaian ATK',
    qtyLabel: 'Qty Dipakai',
    isOpname: false,
    isReceipt: false,
    outgoing: true,
  },
  disposals: {
    menuKey: 'generalaffair.stationery.disposal',
    title: 'ATK Hilang/Rusak',
    qtyLabel: 'Qty Hilang/Rusak',
    isOpname: false,
    isReceipt: false,
    outgoing: true,
  },
  'stock-opnames': {
    menuKey: 'generalaffair.stationery.stock-opname',
    title: 'Stock Opname ATK',
    qtyLabel: 'Qty Fisik',
    isOpname: true,
    isReceipt: false,
    outgoing: false,
  },
}

/** Lookup bisa berupa array langsung atau `{ rows: [...] }`. */
export function asRows<T>(res: unknown): T[] {
  if (Array.isArray(res)) return res as T[]
  const rows = (res as { rows?: unknown } | null)?.rows
  return Array.isArray(rows) ? (rows as T[]) : []
}

/** Parse qty input: hanya angka berhingga; null bila tidak valid. */
export function parseQty(v: string | number): number | null {
  const n = typeof v === 'number' ? v : Number(String(v).trim().replace(',', '.'))
  return Number.isFinite(n) && String(v).trim() !== '' ? n : null
}

export interface ValidateInput {
  inv_id: number | ''
  qty: string
}

/**
 * Validasi item form (petunjuk UI; server tetap otoritatif).
 * Mengembalikan pesan error atau null bila valid.
 */
export function validateTxItems(items: ValidateInput[], isOpname: boolean): string | null {
  if (!items.length) return 'Minimal satu item harus diisi'
  const seen = new Set<number>()
  for (const [i, it] of items.entries()) {
    const no = i + 1
    if (it.inv_id === '') return `Baris ${no}: pilih ATK terlebih dahulu`
    if (seen.has(it.inv_id)) return `Baris ${no}: ATK duplikat dalam satu transaksi`
    seen.add(it.inv_id)
    const q = parseQty(it.qty)
    if (q === null) return `Baris ${no}: qty tidak valid`
    if (isOpname ? q < 0 : q <= 0) {
      return `Baris ${no}: qty harus ${isOpname ? '≥ 0' : '> 0'}`
    }
  }
  return null
}
