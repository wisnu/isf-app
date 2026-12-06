<script setup lang="ts">
import { ArrowLeft, Plus, Trash2 } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import Select from '@/shared/components/Select.vue'
import { useToast } from '@/shared/composables/useToast'

import FormulaGuide from '../../components/FormulaGuide.vue'
import { usePayrollSubmit } from '../../composables/usePayrollSubmit'
import { parseAmount, type Direction, type ItemType, type Pagination, type SchemeDetail, type YesNo } from '../../types/payroll'

const MAX_ITEMS = 60
const API_BASE = '/api/hr/payroll/schemes'

const route = useRoute()
const router = useRouter()
const toast = useToast()
const submit = usePayrollSubmit()

const schemeId = computed(() => (route.params.id ? String(route.params.id) : ''))
const isEdit = computed(() => schemeId.value !== '')

interface ItemForm {
  key: number
  item_id: number | null
  item_name: string
  description: Direction
  item_type: ItemType
  item_value: string
  formula: string
  is_active: YesNo
}

let keySeq = 0
function blankItem(): ItemForm {
  return { key: ++keySeq, item_id: null, item_name: '', description: 'M', item_type: 'F', item_value: '0', formula: '', is_active: 'T' }
}

const schemeName = shallowRef('')
const positionId = shallowRef('')
const isActive = shallowRef<YesNo>('T')
const items = ref<ItemForm[]>([])

const loading = shallowRef(false)
const loadError = shallowRef<string | null>(null)
const formError = shallowRef<string | null>(null)

const positionOptions = ref<{ value: string; label: string }[]>([])
async function loadPositions() {
  try {
    const opts: { value: string; label: string }[] = []
    let page = 1
    let totalPages = 1
    do {
      const res = await api.get<{ rows: { position_id: string; description: string }[]; pagination: Pagination }>(
        '/api/hr/master/positions',
        { page, page_size: 100 },
      )
      for (const r of res.rows) opts.push({ value: r.position_id, label: `${r.position_id} — ${r.description}` })
      totalPages = res.pagination.total_pages
      page++
    } while (page <= totalPages && page <= 10)
    positionOptions.value = opts
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat daftar level jabatan')
  }
}

async function loadScheme() {
  if (!isEdit.value) return
  loading.value = true
  loadError.value = null
  try {
    const d = await api.get<SchemeDetail>(`${API_BASE}/${encodeURIComponent(schemeId.value)}`)
    schemeName.value = d.scheme_name
    positionId.value = d.position_id ?? ''
    isActive.value = d.is_active
    items.value = d.items.map((it) => ({
      key: ++keySeq,
      item_id: it.item_id,
      item_name: it.item_name,
      description: it.description,
      item_type: it.item_type,
      item_value: String(it.item_value ?? 0),
      formula: it.formula ?? '',
      is_active: it.is_active,
    }))
  } catch (e) {
    loadError.value = e instanceof ApiError ? e.message : 'Gagal memuat rencana gaji'
    toast.error(loadError.value)
  } finally {
    loading.value = false
  }
}

function addItem() {
  if (items.value.length >= MAX_ITEMS) {
    toast.error(`Maksimal ${MAX_ITEMS} komponen per rencana`)
    return
  }
  items.value.push(blankItem())
}
function removeItem(idx: number) {
  items.value.splice(idx, 1)
}

function validate(): string | null {
  if (!schemeName.value.trim()) return 'Nama rencana wajib diisi'
  if (!positionId.value) return 'Level jabatan wajib dipilih'
  if (!items.value.length) return 'Minimal satu komponen'
  for (const [i, it] of items.value.entries()) {
    const n = i + 1
    if (!it.item_name.trim()) return `Komponen #${n}: nama wajib diisi`
    if (it.item_type === 'R') {
      if (!it.formula.trim()) return `Komponen #${n}: rumus wajib diisi`
      if (it.formula.length > 200) return `Komponen #${n}: rumus maksimal 200 karakter`
    } else if (parseAmount(it.item_value) === null) {
      return `Komponen #${n}: nilai harus angka tidak negatif`
    }
  }
  return null
}

async function save() {
  formError.value = validate()
  if (formError.value) {
    toast.error(formError.value)
    return
  }
  const body = {
    scheme_name: schemeName.value.trim(),
    position_id: positionId.value,
    is_active: isActive.value,
    items: items.value.map((it) => ({
      item_id: it.item_id,
      item_name: it.item_name.trim(),
      description: it.description,
      item_type: it.item_type,
      item_value: it.item_type === 'R' ? 0 : parseAmount(it.item_value),
      formula: it.item_type === 'R' ? it.formula.trim() : null,
      is_active: it.is_active,
    })),
  }
  const ok = await submit.run(
    () => (isEdit.value ? api.put(`${API_BASE}/${encodeURIComponent(schemeId.value)}`, body) : api.post(API_BASE, body)),
    'Gagal mengajukan rencana gaji',
  )
  if (ok) await router.push({ name: 'hr-payroll-schemes' })
  else formError.value = submit.error.value
}

onMounted(() => {
  void loadPositions()
  void loadScheme()
})
</script>

<template>
  <div class="space-y-4">
    <div class="flex items-center gap-2">
      <Button variant="outline" size="sm" @click="router.push({ name: 'hr-payroll-schemes' })">
        <ArrowLeft aria-hidden="true" class="w-3.5 h-3.5" /> Kembali
      </Button>
      <h2 class="text-sm font-semibold text-foreground">{{ isEdit ? 'Edit Rencana Gaji & Tunjangan' : 'Tambah Rencana Gaji & Tunjangan' }}</h2>
    </div>

    <div v-if="loading" class="py-10 text-center text-xs text-muted">Memuat...</div>
    <div v-else-if="loadError" role="alert" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ loadError }}</div>

    <template v-else>
      <div v-if="formError" role="alert" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ formError }}</div>
      <p class="text-xs text-muted">Perubahan diajukan ke SPVGA dan baru berlaku setelah diotorisasi.</p>

      <div class="rounded-xl border border-border bg-surface p-4 grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div class="flex flex-col gap-1">
          <label for="sc-name" class="text-xs font-semibold text-muted uppercase tracking-wide">Nama Rencana <span class="text-red-500">*</span></label>
          <Input id="sc-name" v-model="schemeName" maxlength="50" />
        </div>
        <div class="flex flex-col gap-1">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Level Jabatan <span class="text-red-500">*</span></span>
          <SearchSelect v-model="positionId" :options="positionOptions" placeholder="Pilih level jabatan" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="sc-active" class="text-xs font-semibold text-muted uppercase tracking-wide">Status</label>
          <Select id="sc-active" v-model="isActive">
            <option value="T">Aktif</option>
            <option value="F">Nonaktif</option>
          </Select>
        </div>
      </div>

      <div class="rounded-xl border border-border bg-surface overflow-hidden">
        <div class="px-4 py-2.5 border-b border-border flex items-center justify-between">
          <h3 class="text-xs font-semibold text-muted uppercase tracking-wide">Komponen ({{ items.length }}/{{ MAX_ITEMS }})</h3>
          <Button size="sm" variant="outline" @click="addItem"><Plus aria-hidden="true" class="w-3.5 h-3.5" /> Tambah Komponen</Button>
        </div>
        <div class="overflow-x-auto">
          <table class="w-full text-sm">
            <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border">
              <tr>
                <th class="px-3 py-2 text-left font-medium">Nama</th>
                <th class="px-3 py-2 text-left font-medium w-44">Jenis</th>
                <th class="px-3 py-2 text-left font-medium w-28">Tipe</th>
                <th class="px-3 py-2 text-left font-medium w-40">Nilai / Rumus</th>
                <th class="px-3 py-2 text-left font-medium w-28">Status</th>
                <th class="px-3 py-2 text-right font-medium w-14">Aksi</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-border">
              <tr v-if="!items.length">
                <td colspan="6" class="px-4 py-8 text-center text-muted text-xs italic">Belum ada komponen. Klik "Tambah Komponen".</td>
              </tr>
              <tr v-for="(it, idx) in items" :key="it.key">
                <td class="px-3 py-1"><Input v-model="it.item_name" maxlength="50" :aria-label="`Nama komponen ${idx + 1}`" /></td>
                <td class="px-3 py-1">
                  <Select v-model="it.description" :aria-label="`Jenis komponen ${idx + 1}`">
                    <option value="M">Pendapatan</option>
                    <option value="P">Potongan</option>
                    <option value="M;P">Pendapatan &amp; Potongan</option>
                  </Select>
                </td>
                <td class="px-3 py-1">
                  <Select v-model="it.item_type" :aria-label="`Tipe komponen ${idx + 1}`">
                    <option value="F">Tetap</option>
                    <option value="P">Persen</option>
                    <option value="R">Rumus</option>
                  </Select>
                </td>
                <td class="px-3 py-1">
                  <Input v-if="it.item_type === 'R'" v-model="it.formula" maxlength="200" class="font-mono" placeholder="Rumus" :aria-label="`Rumus komponen ${idx + 1}`" />
                  <Input v-else v-model="it.item_value" inputmode="decimal" :aria-label="`Nilai komponen ${idx + 1}`" />
                </td>
                <td class="px-3 py-1">
                  <Select v-model="it.is_active" :aria-label="`Status komponen ${idx + 1}`">
                    <option value="T">Aktif</option>
                    <option value="F">Nonaktif</option>
                  </Select>
                </td>
                <td class="px-3 py-1 text-right">
                  <button
                    type="button"
                    :aria-label="`Hapus komponen ${idx + 1}`"
                    title="Hapus baris"
                    class="rounded p-1.5 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 transition-colors"
                    @click="removeItem(idx)"
                  >
                    <Trash2 aria-hidden="true" class="w-4 h-4" />
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <FormulaGuide />

      <div class="flex justify-end gap-2">
        <Button variant="outline" size="sm" :disabled="submit.saving.value" @click="router.push({ name: 'hr-payroll-schemes' })">Batal</Button>
        <Button size="sm" :disabled="submit.saving.value" @click="save">{{ submit.saving.value ? 'Mengajukan...' : 'Ajukan' }}</Button>
      </div>
    </template>
  </div>
</template>
