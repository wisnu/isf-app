// Tipe item Transaksi Umum. Nama field = payload API (jangan diubah).
export type ItemType = 'G' | 'B' | 'C' | 'D'

export interface ItemBase {
  valuta: string
  kurs: number
  nominal: number      // original currency amount (= amount when IDR)
  amount: number | null // IDR equivalent (nominal × kurs)
  mutation_type: 'D' | 'C'
  description: string
}

export interface GlItem extends ItemBase {
  item_type: 'G'
  account_code: string
  account_name: string
  kode_anggaran: string
  ket_anggaran: string
}

export interface CashBankItem extends ItemBase {
  item_type: 'B'
  account_no: string
  account_name: string
}

export interface CollectionItem extends ItemBase {
  item_type: 'C'
  product_account_no: string
  product_name: string
  donor_id: number
  donor_name: string
  donor_no: string
  fund_entity: number
  is_reversal: boolean
}

export interface DistributionItem extends ItemBase {
  item_type: 'D'
  dist_account_no: string
  dist_account_name: string
  fund_account_no: string
  fund_account_name: string
  ashnaf: string
  fund_entity: number
  is_correction: boolean
}

export type AnyItem = GlItem | CashBankItem | CollectionItem | DistributionItem

export interface CoaOption { code: string; name: string }
export interface LookupRow { account_no: string; account_name: string }
export interface DonorRow { donor_id: number; donor_name: string; donor_no?: string }

// Kontrak panel per tipe: dipanggil ItemDrawer saat "Simpan Detail".
// Mengembalikan null (dan menampilkan toast) bila validasi gagal.
export interface ItemPanelApi {
  build(base: ItemBase): AnyItem | null
}
