import { reactive, ref, shallowRef } from 'vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import type { LookupItem, ProgramDetail, ProgramForm, ProgramMode, ProgramRow } from '../components/program/types'

export function useProgramForm(apiPrefix: string, mode: ProgramMode, title: string, loadData: () => Promise<void>) {
  const toast = useToast()
  const productOptions  = ref<LookupItem[]>([])
  const mustahiqOptions = ref<LookupItem[]>([])

  // ── Lookups load ──────────────────────────────────────────────────────────────

  async function loadProductLookup() {
    try {
      const res = await api.get<{ data: { product_id: number; product_name: string | null }[] }>(
        `${apiPrefix}/lookup/products`
      )
      productOptions.value = res.data.map(p => ({ value: String(p.product_id), label: p.product_name ?? '' }))
    } catch { /* non-critical */ }
  }

  async function loadMustahiqLookup(search?: string) {
    try {
      const q = search?.trim() ? `?search=${encodeURIComponent(search.trim())}` : ''
      const res = await api.get<{ data: { mustahiq_id: number; mustahiq_name: string | null }[] }>(
        `${apiPrefix}/lookup/mustahiq${q}`
      )
      mustahiqOptions.value = res.data.map(m => ({ value: String(m.mustahiq_id), label: m.mustahiq_name ?? '' }))
    } catch { /* non-critical */ }
  }

  type ModalMode = 'create' | 'edit' | 'detail' | 'delete'

  const modalMode    = shallowRef<ModalMode>('create')
  const modalOpen    = shallowRef(false)
  const modalLoading = shallowRef(false)
  const modalError   = shallowRef<string | null>(null)
  const selectedRow  = ref<ProgramRow | null>(null)
  const detailData   = ref<ProgramDetail | null>(null)

  const form = reactive<ProgramForm>({
    mustahiq_id:         '',
    product_id:          '',
    program_detail_name: '',
    distribution_amount: '',
    date_start:          '',
    date_end:            '',
    proposal_id:         '' as string,
  })

  function resetForm() {
    form.mustahiq_id         = ''
    form.product_id          = ''
    form.program_detail_name = ''
    form.distribution_amount = ''
    form.date_start          = ''
    form.date_end            = ''
    form.proposal_id         = ''
  }

  function fillForm(d: ProgramDetail) {
    form.mustahiq_id         = String(d.mustahiq_id)
    form.product_id          = String(d.product_id)
    form.program_detail_name = d.program_detail_name ?? ''
    form.distribution_amount = String(d.distribution_amount ?? '')
    form.date_start          = d.date_start ?? ''
    form.date_end            = d.date_end ?? ''
    form.proposal_id         = d.proposal_id ? String(d.proposal_id) : ''
    // Ensure mustahiq appears in options
    if (d.mustahiq_id && d.mustahiq_name) {
      const key = String(d.mustahiq_id)
      if (!mustahiqOptions.value.find(o => o.value === key)) {
        mustahiqOptions.value = [{ value: key, label: d.mustahiq_name }, ...mustahiqOptions.value]
      }
    }
  }

  function openCreate() {
    resetForm()
    modalMode.value  = 'create'
    modalError.value = null
    modalOpen.value  = true
  }

  async function openEdit(row: ProgramRow) {
    selectedRow.value  = row
    modalMode.value    = 'edit'
    modalError.value   = null
    modalLoading.value = true
    modalOpen.value    = true
    try {
      const d = await api.get<ProgramDetail>(`${apiPrefix}/${row.program_id}`)
      detailData.value = d
      fillForm(d)
    } catch (e) {
      modalError.value = e instanceof ApiError ? e.message : 'Gagal memuat detail'
    } finally {
      modalLoading.value = false
    }
  }

  async function openDetail(row: ProgramRow) {
    selectedRow.value  = row
    modalMode.value    = 'detail'
    modalError.value   = null
    modalLoading.value = true
    modalOpen.value    = true
    try {
      detailData.value = await api.get<ProgramDetail>(`${apiPrefix}/${row.program_id}`)
    } catch (e) {
      modalError.value = e instanceof ApiError ? e.message : 'Gagal memuat detail'
    } finally {
      modalLoading.value = false
    }
  }

  function openDelete(row: ProgramRow) {
    selectedRow.value  = row
    detailData.value   = null
    modalMode.value    = 'delete'
    modalError.value   = null
    modalLoading.value = true
    modalOpen.value    = true
    api.get<ProgramDetail>(`${apiPrefix}/${row.program_id}`)
      .then(d => { detailData.value = d })
      .catch(() => {})
      .finally(() => { modalLoading.value = false })
  }

  function closeModal() { modalOpen.value = false }

  // ── Save / Delete ─────────────────────────────────────────────────────────────

  function validateForm(): string | null {
    if (!form.mustahiq_id)         return 'Mustahiq wajib dipilih.'
    if (!form.product_id)          return 'Program wajib dipilih.'
    if (!form.program_detail_name.trim()) return 'Nama program detail wajib diisi.'
    const amt = Number(form.distribution_amount)
    if (!form.distribution_amount || isNaN(amt) || amt <= 0) return 'Nominal harus diisi dan > 0.'
    if (!form.date_start)          return mode === 'R' ? 'Tanggal mulai wajib diisi.' : 'Tanggal program wajib diisi.'
    if (mode === 'R' && !form.date_end)            return 'Tanggal selesai wajib diisi.'
    if (mode === 'R' && form.date_end < form.date_start)  return 'Tanggal selesai harus setelah tanggal mulai.'
    return null
  }

  async function saveForm() {
    const err = validateForm()
    if (err) { modalError.value = err; return }

    modalLoading.value = true
    modalError.value   = null
    try {
      const payload: Record<string, unknown> = {
        mustahiq_id:         Number(form.mustahiq_id),
        product_id:          Number(form.product_id),
        program_detail_name: form.program_detail_name.trim(),
        distribution_amount: Number(form.distribution_amount),
        date_start:          form.date_start,
        date_end:            mode === 'R' ? form.date_end : form.date_end || null,
        proposal_id:         form.proposal_id ? Number(form.proposal_id) : null,
      }
      if (modalMode.value === 'create') {
        await api.post(apiPrefix, payload)
        toast.success(`${title} berhasil ditambahkan.`)
      } else {
        await api.put(`${apiPrefix}/${selectedRow.value!.program_id}`, payload)
        toast.success(`${title} berhasil diperbarui.`)
      }
      closeModal()
      loadData()
    } catch (e) {
      modalError.value = e instanceof ApiError ? e.message : 'Gagal menyimpan data.'
    } finally {
      modalLoading.value = false
    }
  }

  async function confirmDelete() {
    if (!selectedRow.value) return
    modalLoading.value = true
    modalError.value   = null
    try {
      await api.delete(`${apiPrefix}/${selectedRow.value.program_id}`)
      toast.success(`${title} berhasil dihapus.`)
      closeModal()
      loadData()
    } catch (e) {
      modalError.value = e instanceof ApiError ? e.message : 'Gagal menghapus data.'
    } finally {
      modalLoading.value = false
    }
  }

  return {
    productOptions, mustahiqOptions, loadProductLookup, loadMustahiqLookup,
    modalMode, modalOpen, modalLoading, modalError, selectedRow, detailData, form,
    openCreate, openEdit, openDetail, openDelete, closeModal, saveForm, confirmDelete,
  }
}
