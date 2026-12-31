import { computed, ref, type Ref } from 'vue'

// Komputasi form LPJ uang muka. Fungsi murni diekspor terpisah agar mudah diuji.

export type SettlementItemType = 'D' | 'G'

export interface SettlementItem {
  /** Kunci lokal (hanya UI) — tidak dikirim ke server. */
  key: number
  item_type: SettlementItemType
  amount: number
  description: string
  /** Hanya item D */
  product_account_no?: string
  product_account_name?: string
  ashnaf?: string
  fund_entity?: number
  /** Hanya item G */
  gl_code?: string
  gl_name?: string
}

export interface SettlementItemPayload {
  item_type: SettlementItemType
  amount: number
  description: string
  product_account_no?: string
  ashnaf?: string
  fund_entity?: number
  gl_code?: string
}

export const MAX_ITEMS = 100

/** Ashnaf legacy untuk item D (L otomatis bila Jenis Dana ≠ Zakat). */
export const SETTLEMENT_ASHNAF: readonly { value: string; label: string }[] = [
  { value: 'F', label: 'Fakir' },
  { value: 'M', label: 'Miskin' },
  { value: 'G', label: 'Gharimin' },
  { value: 'H', label: 'Hamba Sahaya' },
  { value: 'I', label: 'Ibnu Sabil' },
  { value: 'U', label: 'Mualaf' },
  { value: 'S', label: 'Fisabilillah' },
]

export const SETTLEMENT_FUND_ENTITY: readonly { value: number; label: string }[] = [
  { value: 1, label: 'Zakat' },
  { value: 2, label: 'Infaq' },
  { value: 3, label: 'Wakaf' },
  { value: 4, label: 'Amil' },
  { value: 5, label: 'Non Halal' },
]

const round2 = (n: number): number => Math.round((n + Number.EPSILON) * 100) / 100

export function sumItems(items: readonly { amount: number }[]): number {
  return round2(items.reduce((acc, it) => acc + (Number(it.amount) || 0), 0))
}

/** Nilai dikembalikan ke kas = nilai UM − Σ items (tidak pernah negatif di tampilan). */
export function cashReturnAmount(refAmount: number, items: readonly { amount: number }[]): number {
  return round2(refAmount - sumItems(items))
}

export function hasItemType(items: readonly { item_type: SettlementItemType }[], t: SettlementItemType): boolean {
  return items.some((it) => it.item_type === t)
}

export interface GateInput {
  refSelected: boolean
  isAmilCash: boolean
  itemCount: number
}

/** Tombol tambah aktif hanya setelah UM dipilih & belum mencapai batas. */
export function canAddItem(g: GateInput, type: SettlementItemType): boolean {
  if (!g.refSelected || g.itemCount >= MAX_ITEMS) return false
  if (type === 'D' && g.isAmilCash) return false
  return true
}

export function toPayloadItem(it: SettlementItem): SettlementItemPayload {
  if (it.item_type === 'G') {
    return { item_type: 'G', amount: it.amount, description: it.description, gl_code: it.gl_code }
  }
  const fundEntity = it.fund_entity ?? 1
  return {
    item_type: 'D',
    amount: it.amount,
    description: it.description,
    product_account_no: it.product_account_no,
    fund_entity: fundEntity,
    ashnaf: fundEntity === 1 ? it.ashnaf : 'L',
  }
}

export function useSettlementItems(refAmount: Ref<number>, isAmilCash: Ref<boolean>, refSelected: Ref<boolean>) {
  const items = ref<SettlementItem[]>([])
  let seq = 0

  const totalItems = computed(() => sumItems(items.value))
  const cashAmount = computed(() => cashReturnAmount(refAmount.value, items.value))
  const exceedsRef = computed(() => refSelected.value && cashAmount.value < 0)
  const hasDistribution = computed(() => hasItemType(items.value, 'D'))
  const amilConflict = computed(() => isAmilCash.value && hasDistribution.value)
  const canAddD = computed(() => canAddItem({ refSelected: refSelected.value, isAmilCash: isAmilCash.value, itemCount: items.value.length }, 'D'))
  const canAddG = computed(() => canAddItem({ refSelected: refSelected.value, isAmilCash: isAmilCash.value, itemCount: items.value.length }, 'G'))

  function add(it: Omit<SettlementItem, 'key'>) {
    items.value.push({ ...it, key: ++seq })
  }
  function update(key: number, it: Omit<SettlementItem, 'key'>) {
    const idx = items.value.findIndex((x) => x.key === key)
    if (idx >= 0) items.value[idx] = { ...it, key }
  }
  function remove(key: number) {
    items.value = items.value.filter((x) => x.key !== key)
  }
  function clear() {
    items.value = []
  }

  return { items, totalItems, cashAmount, exceedsRef, hasDistribution, amilConflict, canAddD, canAddG, add, update, remove, clear }
}
