import { computed, reactive, ref, shallowRef, watch } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

import type { FormMode, FormState, MemoDetail, MemoRow, ProgramLookupItem } from './types'

function emptyForm(): FormState {
  return { memo_id: null, memo_number: '', memo_subject: '', memo_from: '', memo_to: '', memo_date: '', details: [] }
}

/** Form create/edit state, program lookup/picker, and save. `onSaved` runs after a successful save. */
export function useMemoForm(apiPrefix: string, onSaved: () => void) {
  const toast = useToast()

  const showForm = shallowRef(false)
  const formMode = shallowRef<FormMode>('create')
  const formLoading = shallowRef(false)
  const form = reactive<FormState>(emptyForm())
  let detailKeySeq = 0

  // ── Program lookup ──
  const programLookup = ref<ProgramLookupItem[]>([])
  const programSearch = ref('')
  const programLoading = shallowRef(false)

  async function loadPrograms(q: string) {
    programLoading.value = true
    try {
      const params: Record<string, string> = {}
      if (q.trim()) params.search = q.trim()
      const res = await api.get<{ data: ProgramLookupItem[] }>(`${apiPrefix}/lookup/programs`, params)
      programLookup.value = res.data
    } catch { /* non-critical */ } finally {
      programLoading.value = false
    }
  }

  let programSearchTimer = 0
  watch(programSearch, (q) => {
    clearTimeout(programSearchTimer)
    programSearchTimer = window.setTimeout(() => loadPrograms(q), 300)
  })

  const totalAmount = computed(() => form.details.reduce((s, d) => s + (d.amount || 0), 0))

  // selected program to add
  const selectedProgram = ref<ProgramLookupItem | null>(null)
  const addAmount = ref<number>(0)

  // exclude already added
  const filteredLookup = computed(() => {
    const added = new Set(form.details.map(d => d.mustahiq_product_id))
    return programLookup.value.filter(p => !added.has(p.mustahiq_product_id))
  })

  function openCreate() {
    formMode.value = 'create'
    Object.assign(form, emptyForm())
    selectedProgram.value = null
    addAmount.value = 0
    programSearch.value = ''
    programLookup.value = []
    loadPrograms('')
    showForm.value = true
  }

  async function openEdit(row: MemoRow) {
    formMode.value = 'edit'
    formLoading.value = true
    showForm.value = true
    try {
      const detail = await api.get<MemoDetail>(`${apiPrefix}/${row.memo_id}`)
      Object.assign(form, {
        memo_id:      detail.memo_id,
        memo_number:  detail.memo_number ?? '',
        memo_subject: detail.memo_subject ?? '',
        memo_from:    detail.memo_from ?? '',
        memo_to:      detail.memo_to ?? '',
        memo_date:    detail.memo_date ?? '',
        details: detail.details.map(d => ({
          _key: ++detailKeySeq,
          mustahiq_product_id: d.mustahiq_product_id,
          product_name:        d.product_name ?? '',
          mustahiq_name:       d.mustahiq_name ?? '',
          program_detail_name: d.program_detail_name ?? '',
          amount:              d.amount,
        })),
      })
      selectedProgram.value = null
      addAmount.value = 0
      programSearch.value = ''
      loadPrograms('')
    } catch {
      toast.error('Gagal memuat detail memo')
      showForm.value = false
    } finally {
      formLoading.value = false
    }
  }

  function selectProgram(p: ProgramLookupItem) {
    selectedProgram.value = p
    addAmount.value = p.distribution_amount ?? 0
  }

  function addProgramToDetail() {
    const p = selectedProgram.value
    if (!p) { toast.error('Pilih program terlebih dahulu'); return }
    if (addAmount.value <= 0) { toast.error('Nominal harus lebih dari 0'); return }

    const alreadyExists = form.details.find(d => d.mustahiq_product_id === p.mustahiq_product_id)
    if (alreadyExists) { toast.error('Program sudah ada dalam daftar'); return }

    form.details.push({
      _key:                ++detailKeySeq,
      mustahiq_product_id: p.mustahiq_product_id,
      product_name:        p.product_name ?? '',
      mustahiq_name:       p.mustahiq_name ?? '',
      program_detail_name: p.mustahiq_product_name ?? '',
      amount:              addAmount.value,
    })

    selectedProgram.value = null
    addAmount.value = 0
  }

  function removeDetail(key: number) {
    const idx = form.details.findIndex(d => d._key === key)
    if (idx >= 0) form.details.splice(idx, 1)
  }

  async function save() {
    if (!form.memo_number.trim()) { toast.error('Nomor memo harus diisi'); return }
    if (!form.memo_subject.trim()) { toast.error('Perihal harus diisi'); return }
    if (!form.memo_from.trim()) { toast.error('Dari harus diisi'); return }
    if (!form.memo_to.trim()) { toast.error('Kepada harus diisi'); return }
    if (!form.memo_date) { toast.error('Tanggal memo harus diisi'); return }
    if (form.details.length === 0) { toast.error('Tambahkan minimal satu program penyaluran'); return }

    formLoading.value = true
    try {
      const body = {
        memo_number:  form.memo_number.trim(),
        memo_subject: form.memo_subject.trim(),
        memo_from:    form.memo_from.trim(),
        memo_to:      form.memo_to.trim(),
        memo_date:    form.memo_date,
        details: form.details.map(d => ({
          mustahiq_product_id: d.mustahiq_product_id,
          amount:              d.amount,
        })),
      }

      if (formMode.value === 'create') {
        await api.post(apiPrefix, body)
        toast.success('Memo berhasil dibuat')
      } else {
        await api.put(`${apiPrefix}/${form.memo_id}`, body)
        toast.success('Memo berhasil diperbarui')
      }
      showForm.value = false
      onSaved()
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : 'Gagal menyimpan memo')
    } finally {
      formLoading.value = false
    }
  }

  return {
    showForm, formMode, formLoading, form,
    programLookup, programSearch, programLoading, selectedProgram, addAmount,
    filteredLookup, totalAmount,
    openCreate, openEdit, selectProgram, addProgramToDetail, removeDetail, save,
  }
}
