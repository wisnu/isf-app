import { computed, reactive } from 'vue'

import { api } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { todayIso } from '@/shared/utils/date'

import { API_PREFIX } from './helpers'
import type {
  RealizationDetailLookup,
  RealizationLookup,
  RealizationReturnDetail,
  ReturnFormState,
} from './types'

/** State form pengembalian + total, validasi, payload, dan pemuatan detail realisasi. */
export function useRealizationReturnForm() {
  const toast = useToast()

  const form = reactive<ReturnFormState>({
    return_date: '',
    return_description: '',
    realization_id: null,
    realization_date: '',
    realization_description: '',
    memo_number: '',
    total_realization: 0,
    details: [],
    costs: [],
  })

  let costKey = 0

  // ── Computed totals ─────────────────────────────────────────────────────────

  const totalReturn = computed(() =>
    form.details.reduce((s, d) => s + (d.return_amount ?? 0), 0),
  )

  const totalCost = computed(() =>
    form.costs.reduce((s, c) => s + (c.cost_amount ?? 0), 0),
  )

  const totalBalance = computed(() => totalReturn.value + totalCost.value)

  const balanceOk = computed(() =>
    form.details.length === 0 || Math.abs(totalBalance.value - form.total_realization) < 0.01,
  )

  // ── Form actions ────────────────────────────────────────────────────────────

  function resetForm() {
    form.return_date = todayIso()
    form.return_description = ''
    form.realization_id = null
    form.realization_date = ''
    form.realization_description = ''
    form.memo_number = ''
    form.total_realization = 0
    form.details = []
    form.costs = []
  }

  function populateFormFromDetail(detail: RealizationReturnDetail) {
    form.return_date = detail.return_date ?? todayIso()
    form.return_description = detail.return_description ?? ''
    form.realization_id = detail.realization_id
    form.realization_date = detail.realization_date ?? ''
    form.realization_description = detail.realization_description ?? ''
    form.memo_number = detail.memo_number ?? ''
    form.total_realization = detail.realization_amount ?? 0
    form.details = detail.details.map((d) => ({
      realization_detail_id: d.realization_detail_id,
      mustahiq_product_id: d.mustahiq_product_id,
      mustahiq_product_name: d.mustahiq_product_name,
      account_no: d.account_no,
      account_name: d.account_name,
      realization_amount: d.realization_amount ?? 0,
      return_amount: d.return_amount,
      detail_description: d.detail_description ?? '',
    }))
    form.costs = detail.costs.map((c) => ({
      _key: costKey++,
      cost_item_id: c.cost_item_id,
      cost_item_description: c.cost_item_description,
      cost_amount: c.cost_amount,
    }))
  }

  function addCostRow() {
    form.costs.push({ _key: costKey++, cost_item_id: null, cost_item_description: null, cost_amount: null })
  }

  function removeCostRow(key: number) {
    const idx = form.costs.findIndex((c) => c._key === key)
    if (idx >= 0) form.costs.splice(idx, 1)
  }

  // ── Realization selection ───────────────────────────────────────────────────

  async function loadRealizationDetails(realizationId: number) {
    try {
      const res = await api.get<{ rows: RealizationDetailLookup[] }>(
        `${API_PREFIX}/realization/${realizationId}/details`,
      )
      form.details = res.rows.map((r) => ({
        realization_detail_id: r.realization_detail_id,
        mustahiq_product_id: r.mustahiq_product_id,
        mustahiq_product_name: r.mustahiq_product_name,
        account_no: r.account_no,
        account_name: r.account_name,
        realization_amount: r.realization_amount ?? 0,
        return_amount: null,
        detail_description: '',
      }))
      form.total_realization = res.rows.reduce((s, r) => s + (r.realization_amount ?? 0), 0)
    } catch {
      toast.add({ severity: 'error', summary: 'Gagal', detail: 'Gagal memuat detail realisasi', life: 3000 })
    }
  }

  /** Terapkan realisasi terpilih ke form lalu muat detailnya. */
  async function applyRealization(r: RealizationLookup) {
    form.realization_id = r.realization_id
    form.realization_date = r.realization_date ?? ''
    form.realization_description = r.realization_description ?? ''
    form.memo_number = r.memo_number ?? ''
    form.details = []
    form.total_realization = r.realization_amount ?? 0
    await loadRealizationDetails(r.realization_id)
  }

  // ── Validate & payload ──────────────────────────────────────────────────────

  function validateForm(): string[] {
    const errors: string[] = []
    if (!form.return_date) errors.push('Tanggal pengembalian harus diisi')
    if (!form.return_description.trim()) errors.push('Keterangan pengembalian harus diisi')
    if (!form.realization_id) errors.push('Realisasi harus dipilih')
    if (form.realization_date && form.return_date < form.realization_date)
      errors.push('Tanggal pengembalian tidak boleh lebih kecil dari tanggal realisasi')
    if (form.details.length === 0) errors.push('Detail realisasi belum dimuat')
    const totalRet = totalReturn.value
    if (totalRet <= 0) errors.push('Total pengembalian harus lebih dari 0')
    for (const d of form.details) {
      if ((d.return_amount ?? 0) < 0)
        errors.push(`Nominal pengembalian tidak boleh negatif (${d.mustahiq_product_name})`)
      if ((d.return_amount ?? 0) > d.realization_amount)
        errors.push(`Nominal pengembalian melebihi nominal realisasi (${d.mustahiq_product_name})`)
    }
    for (const c of form.costs) {
      if (!c.cost_item_id) errors.push('Semua baris rincian biaya harus memilih jenis biaya')
      if ((c.cost_amount ?? 0) < 0) errors.push('Nominal biaya tidak boleh negatif')
    }
    if (form.details.length > 0 && !balanceOk.value)
      errors.push('Total pengembalian + total biaya harus sama dengan total pencairan realisasi')
    return errors
  }

  function buildPayload() {
    return {
      return_date: form.return_date,
      return_description: form.return_description,
      realization_id: form.realization_id,
      details: form.details.map((d) => ({
        realization_detail_id: d.realization_detail_id,
        return_amount: d.return_amount ?? 0,
        detail_description: d.detail_description,
        mustahiq_product_id: d.mustahiq_product_id,
        account_no: d.account_no,
      })),
      costs: form.costs.map((c) => ({
        cost_item_id: c.cost_item_id,
        cost_amount: c.cost_amount ?? 0,
      })),
    }
  }

  return {
    form,
    totalReturn,
    totalCost,
    totalBalance,
    balanceOk,
    resetForm,
    populateFormFromDetail,
    addCostRow,
    removeCostRow,
    applyRealization,
    validateForm,
    buildPayload,
  }
}
