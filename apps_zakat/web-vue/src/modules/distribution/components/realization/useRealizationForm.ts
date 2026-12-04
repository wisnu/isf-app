import { computed, reactive, ref, shallowRef, watch } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

import type {
  FormMode, FormState, MemoDetailItem, MemoLookupItem, RealizationDetail, RealizationRow,
} from './types'

function emptyForm(): FormState {
  return {
    realization_id: null,
    realization_date: '',
    realization_description: '',
    realization_location: '',
    memo_id: null,
    memo_number: '',
    memo_date: '',
    status_receivables: 'T',
    employee_id: '',
    details: [],
  }
}

/** Form create/edit/view state, memo lookup, and save. `onSaved` runs after a successful save. */
export function useRealizationForm(apiPrefix: string, onSaved: () => void) {
  const toast = useToast()

  const showForm = shallowRef(false)
  const formMode = shallowRef<FormMode>('create')
  const formLoading = shallowRef(false)
  const form = reactive<FormState>(emptyForm())
  let detailKeySeq = 0

  // ── Memo lookup ──
  const memoLookup = ref<MemoLookupItem[]>([])
  const memoSearch = ref('')
  const memoLoading = shallowRef(false)
  const selectedMemo = ref<MemoLookupItem | null>(null)

  async function loadMemos(q: string) {
    memoLoading.value = true
    try {
      const params: Record<string, string> = {}
      if (q.trim()) params.search = q.trim()
      const res = await api.get<{ data: MemoLookupItem[] }>(`${apiPrefix}/lookup/memos`, params)
      memoLookup.value = res.data
    } catch { /* non-critical */ } finally {
      memoLoading.value = false
    }
  }

  let memoSearchTimer = 0
  watch(memoSearch, (q) => {
    clearTimeout(memoSearchTimer)
    memoSearchTimer = window.setTimeout(() => loadMemos(q), 300)
  })

  const totalMemoAmount = computed(() => form.details.reduce((s, d) => s + (d.memo_amount || 0), 0))
  const totalRealizationAmount = computed(() => form.details.reduce((s, d) => s + (d.realization_amount || 0), 0))

  function openCreate() {
    formMode.value = 'create'
    Object.assign(form, emptyForm())
    selectedMemo.value = null
    memoSearch.value = ''
    memoLookup.value = []
    showForm.value = true
  }

  async function openDetail(mode: 'edit' | 'view', row: RealizationRow) {
    formMode.value = mode
    formLoading.value = true
    showForm.value = true
    try {
      const detail = await api.get<RealizationDetail>(`${apiPrefix}/${row.realization_id}`)
      Object.assign(form, {
        realization_id: detail.realization_id,
        realization_date: detail.realization_date ?? '',
        realization_description: detail.realization_description ?? '',
        realization_location: detail.realization_location ?? '',
        memo_id: detail.memo_id,
        memo_number: detail.memo_number ?? '',
        memo_date: detail.realization_date ?? '',  // Use realization date as reference
        status_receivables: detail.status_receivables ?? 'T',
        employee_id: '',  // API doesn't return this yet
        details: detail.details.map(d => ({
          _key: ++detailKeySeq,
          realization_detail_id: d.realization_detail_id,
          mustahiq_product_id: d.mustahiq_product_id,
          product_name: d.product_name ?? '',
          mustahiq_name: d.mustahiq_name ?? '',
          program_detail_name: d.program_detail_name ?? '',
          account_no: d.account_no ?? '',
          account_name: d.account_name ?? '',
          memo_amount: d.memo_amount,
          realization_amount: d.realization_amount,
        })),
      })
      if (mode === 'edit' && detail.memo_id) {
        selectedMemo.value = {
          realization_memo_id: detail.memo_id,
          realization_memo_number: detail.memo_number,
          realization_memo_date: '',
          realization_memo_amount: null,
          realization_memo_subject: null,
        }
      }
      memoSearch.value = ''
      memoLookup.value = []
    } catch {
      toast.error('Gagal memuat detail realisasi')
      showForm.value = false
    } finally {
      formLoading.value = false
    }
  }

  const openEdit = (row: RealizationRow) => openDetail('edit', row)
  const openView = (row: RealizationRow) => openDetail('view', row)

  async function selectMemo(m: MemoLookupItem) {
    selectedMemo.value = m
    form.memo_id = m.realization_memo_id
    form.memo_number = m.realization_memo_number ?? ''
    form.memo_date = m.realization_memo_date ?? ''
    memoSearch.value = ''
    memoLookup.value = []

    // Fetch memo detail and populate grid
    try {
      formLoading.value = true
      const memoDetails = await api.get<{ data: MemoDetailItem[] }>(
        `${apiPrefix}/lookup/memo-detail/${m.realization_memo_id}`,
      )
      form.details = memoDetails.data.map(md => ({
        _key: ++detailKeySeq,
        realization_detail_id: null,
        mustahiq_product_id: md.mustahiq_product_id,
        product_name: md.product_name ?? '',
        mustahiq_name: md.mustahiq_name ?? '',
        program_detail_name: md.program_detail_name ?? '',
        account_no: md.account_no ?? '',
        account_name: md.account_name ?? '',
        memo_amount: md.memo_amount,
        realization_amount: md.memo_amount,  // Default to memo amount
      }))
    } catch {
      toast.error('Gagal memuat detail memo')
    } finally {
      formLoading.value = false
    }
  }

  function removeDetail(key: number) {
    const idx = form.details.findIndex(d => d._key === key)
    if (idx >= 0) form.details.splice(idx, 1)
  }

  async function save() {
    if (!form.realization_date) { toast.error('Tanggal realisasi harus diisi'); return }
    if (!form.memo_id) { toast.error('Memo harus dipilih'); return }
    if (!form.realization_description.trim()) { toast.error('Deskripsi realisasi harus diisi'); return }
    if (!form.realization_location.trim()) { toast.error('Lokasi realisasi harus diisi'); return }
    if (form.status_receivables === 'Y' && !form.employee_id?.trim()) {
      toast.error('Karyawan PJ Piutang harus diisi jika status piutang = Ya')
      return
    }
    if (form.details.length === 0) { toast.error('Pilih memo terlebih dahulu untuk mengisi detail realisasi'); return }

    formLoading.value = true
    try {
      const body = {
        realization_date:    form.realization_date,
        description:         form.realization_description.trim(),
        location:            form.realization_location.trim(),
        memo_id:             form.memo_id,
        status_receivables:  form.status_receivables,
        employee_id:         form.employee_id?.trim() || null,
        details: form.details.map(d => ({
          mustahiq_product_id: d.mustahiq_product_id,
          realization_amount:  d.realization_amount,
          detail_description:  null,
        })),
        budgets:  null,
        partners: null,
      }

      if (formMode.value === 'create') {
        await api.post(apiPrefix, body)
        toast.success('Realisasi berhasil dibuat')
      } else {
        await api.put(`${apiPrefix}/${form.realization_id}`, body)
        toast.success('Realisasi berhasil diperbarui')
      }
      showForm.value = false
      onSaved()
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : 'Gagal menyimpan realisasi')
    } finally {
      formLoading.value = false
    }
  }

  return {
    showForm, formMode, formLoading, form,
    memoLookup, memoSearch, memoLoading, selectedMemo,
    totalMemoAmount, totalRealizationAmount,
    openCreate, openEdit, openView, selectMemo, removeDetail, save,
  }
}
