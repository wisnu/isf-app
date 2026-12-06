<script setup lang="ts">
import { Ban, CheckCircle2, Pencil, Plus, Search, Trash2 } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef, watch } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import type { MenuKey } from '@/shared/constants/menu-keys'

import ConfirmDeleteModal from '../../components/ConfirmDeleteModal.vue'
import FormulaGuide from '../../components/FormulaGuide.vue'
import { usePagedList } from '../../composables/usePagedList'
import { usePayrollSubmit } from '../../composables/usePayrollSubmit'
import {
  directionLabel, itemTypeLabel, parseAmount, periodLabel, rupiah,
  type Direction, type ItemType, type ParamGroupRow, type ParamItemRow, type PeriodType, type YesNo,
} from '../../types/payroll'

const MENU_KEY: MenuKey = 'hr.payroll.parameters'
const API_BASE = '/api/hr/payroll/parameters'

const toast = useToast()
const { canAdd, canEdit, canDelete } = usePermission(MENU_KEY)

const groupFilter = shallowRef('')
const activeFilter = shallowRef('')
const periodFilter = shallowRef('')
const list = usePagedList<ParamItemRow>(
  API_BASE,
  () => ({ group_id: groupFilter.value || undefined, is_active: activeFilter.value || undefined, period: periodFilter.value || undefined }),
  'komponen gaji',
)
watch([groupFilter, activeFilter, periodFilter], () => list.reset())

const groupOptions = ref<{ value: string; label: string }[]>([])
async function loadGroups() {
  try {
    const res = await api.get<{ rows: ParamGroupRow[] }>('/api/hr/payroll/parameter-groups', { page: 1, page_size: 100 })
    groupOptions.value = res.rows.map((g) => ({ value: g.parameter_group_id, label: `${g.parameter_group_id} — ${g.description}` }))
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat grup parameter')
  }
}

// ── Form ──────────────────────────────────────────────────────────────────────
const submit = usePayrollSubmit()
const formOpen = shallowRef(false)
const formMode = shallowRef<'create' | 'edit'>('create')
const formError = shallowRef<string | null>(null)
const editId = shallowRef<number | null>(null)
interface FormState {
  parameter_group_id: string
  parameter_name: string
  description: Direction
  item_type: ItemType
  default_value: string
  period: PeriodType
  default_formula: string
  is_active: YesNo
}
const blank = (): FormState => ({
  parameter_group_id: '', parameter_name: '', description: 'M', item_type: 'F',
  default_value: '0', period: 'B', default_formula: '', is_active: 'T',
})
const form = ref<FormState>(blank())
const isFormula = computed(() => form.value.item_type === 'R')

function openCreate() {
  formMode.value = 'create'
  editId.value = null
  formError.value = null
  form.value = blank()
  formOpen.value = true
}
function openEdit(row: ParamItemRow) {
  formMode.value = 'edit'
  editId.value = row.parameter_id
  formError.value = null
  form.value = {
    parameter_group_id: row.parameter_group_id,
    parameter_name: row.parameter_name,
    description: row.description,
    item_type: row.item_type,
    default_value: String(row.default_value ?? 0),
    period: row.period,
    default_formula: row.default_formula ?? '',
    is_active: row.is_active,
  }
  formOpen.value = true
}

function validate(): string | null {
  const f = form.value
  if (!f.parameter_group_id) return 'Grup wajib dipilih'
  if (!f.parameter_name.trim()) return 'Nama komponen wajib diisi'
  if (parseAmount(f.default_value) === null) return 'Nilai default harus angka tidak negatif'
  if (isFormula.value && !f.default_formula.trim()) return 'Rumus wajib diisi untuk tipe Rumus'
  if (f.default_formula.length > 200) return 'Rumus maksimal 200 karakter'
  return null
}

async function save() {
  formError.value = validate()
  if (formError.value) {
    toast.error(formError.value)
    return
  }
  const f = form.value
  const body = {
    parameter_group_id: f.parameter_group_id,
    parameter_name: f.parameter_name.trim(),
    description: f.description,
    item_type: f.item_type,
    default_value: parseAmount(f.default_value),
    period: f.period,
    default_formula: isFormula.value ? f.default_formula.trim() : null,
    is_active: f.is_active,
  }
  const ok = await submit.run(
    () => (formMode.value === 'create' ? api.post(API_BASE, body) : api.put(`${API_BASE}/${editId.value}`, body)),
    'Gagal mengajukan komponen gaji',
  )
  if (ok) formOpen.value = false
  else formError.value = submit.error.value
}

// ── Status & hapus ────────────────────────────────────────────────────────────
const statusBusy = shallowRef<number | null>(null)
async function toggleStatus(row: ParamItemRow) {
  statusBusy.value = row.parameter_id
  await submit.run(
    () => api.patch(`${API_BASE}/${row.parameter_id}/status`, { is_active: row.is_active === 'T' ? 'F' : 'T' }),
    'Gagal mengajukan perubahan status',
  )
  statusBusy.value = null
}

const deleteTarget = ref<ParamItemRow | null>(null)
const deleteOpen = shallowRef(false)
function openDelete(row: ParamItemRow) {
  deleteTarget.value = row
  deleteOpen.value = true
}

onMounted(() => {
  void list.load()
  void loadGroups()
})
</script>

<template>
  <div class="space-y-4">
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-2">
        <div class="relative flex-1 min-w-[180px] max-w-xs">
          <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input v-model="list.search.value" size="sm" class="w-full pl-8" placeholder="Cari nama komponen..." aria-label="Cari komponen gaji" />
        </div>
        <div class="w-52">
          <SearchSelect v-model="groupFilter" :options="groupOptions" all-label="Semua Grup" placeholder="Grup" />
        </div>
        <Select v-model="periodFilter" size="sm" aria-label="Periode">
          <option value="">Semua Periode</option>
          <option value="H">Harian</option>
          <option value="B">Bulanan</option>
          <option value="I">Insidentil</option>
        </Select>
        <Select v-model="activeFilter" size="sm" aria-label="Keaktifan">
          <option value="">Aktif &amp; Nonaktif</option>
          <option value="T">Aktif</option>
          <option value="F">Nonaktif</option>
        </Select>
        <Button v-if="canAdd" size="sm" class="ml-auto" @click="openCreate">
          <Plus aria-hidden="true" class="w-3.5 h-3.5" />
          Tambah Komponen
        </Button>
      </div>

      <div class="px-4 py-2 border-b border-border flex items-center justify-between gap-2">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="list.loading.value">Memuat...</template>
          <template v-else-if="list.total.value > 0">
            {{ (list.page.value - 1) * list.pageSize.value + 1 }}–{{ Math.min(list.page.value * list.pageSize.value, list.total.value) }} dari {{ list.total.value }} data
          </template>
          <template v-else>Tidak ada data</template>
        </span>
        <TablePagination
          :page="list.page.value"
          :total-pages="list.totalPages.value"
          :total="list.total.value"
          :page-size="list.pageSize.value"
          :loading="list.loading.value"
          @prev="list.prev"
          @next="list.next"
          @update:page-size="list.changePageSize"
        />
      </div>

      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border">
            <tr>
              <th class="px-4 py-2 text-left font-medium">Komponen</th>
              <th class="px-4 py-2 text-left font-medium w-36">Grup</th>
              <th class="px-4 py-2 text-left font-medium w-36">Jenis</th>
              <th class="px-4 py-2 text-left font-medium w-24">Tipe</th>
              <th class="px-4 py-2 text-right font-medium w-32">Nilai Default</th>
              <th class="px-4 py-2 text-left font-medium w-24">Periode</th>
              <th class="px-4 py-2 text-left font-medium w-24">Status</th>
              <th class="px-4 py-2 text-right font-medium w-32">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="list.loading.value">
              <td colspan="8" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!list.rows.value.length">
              <td colspan="8" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada data yang ditemukan.</td>
            </tr>
            <tr v-for="row in list.rows.value" :key="row.parameter_id" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs font-medium text-foreground">
                {{ row.parameter_name }}
                <span v-if="row.default_formula" class="block font-mono text-2xs text-muted break-all">{{ row.default_formula }}</span>
              </td>
              <td class="px-4 py-1 text-xs font-mono text-secondary">{{ row.parameter_group_id }}</td>
              <td class="px-4 py-1 text-xs">{{ directionLabel(row.description) }}</td>
              <td class="px-4 py-1 text-xs">{{ itemTypeLabel(row.item_type) }}</td>
              <td class="px-4 py-1 text-xs text-right tabular-nums">{{ row.item_type === 'R' ? '—' : rupiah(row.default_value) }}</td>
              <td class="px-4 py-1 text-xs">{{ periodLabel(row.period) }}</td>
              <td class="px-4 py-1">
                <span
                  :class="row.is_active === 'T'
                    ? 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'
                    : 'bg-surface-muted text-muted'"
                  class="inline-flex items-center rounded-full px-1.5 py-px text-2xs font-semibold"
                >{{ row.is_active === 'T' ? 'Aktif' : 'Nonaktif' }}</span>
              </td>
              <td class="px-4 py-1 text-right">
                <div class="flex items-center justify-end gap-1">
                  <button
                    v-if="canEdit"
                    type="button"
                    aria-label="Edit komponen gaji"
                    title="Edit"
                    class="rounded p-1.5 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                    @click="openEdit(row)"
                  >
                    <Pencil aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button
                    v-if="canEdit"
                    type="button"
                    :aria-label="row.is_active === 'T' ? 'Ajukan nonaktifkan komponen' : 'Ajukan aktifkan komponen'"
                    :title="row.is_active === 'T' ? 'Nonaktifkan' : 'Aktifkan'"
                    :disabled="statusBusy === row.parameter_id"
                    class="rounded p-1.5 hover:bg-surface-muted transition-colors disabled:opacity-50"
                    :class="row.is_active === 'T' ? 'text-amber-600 dark:text-amber-400' : 'text-emerald-600 dark:text-emerald-400'"
                    @click="toggleStatus(row)"
                  >
                    <Ban v-if="row.is_active === 'T'" aria-hidden="true" class="w-4 h-4" />
                    <CheckCircle2 v-else aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button
                    v-if="canDelete"
                    type="button"
                    aria-label="Hapus komponen gaji"
                    title="Hapus"
                    class="rounded p-1.5 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 transition-colors"
                    @click="openDelete(row)"
                  >
                    <Trash2 aria-hidden="true" class="w-4 h-4" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <Modal v-model:open="formOpen" :title="`${formMode === 'create' ? 'Tambah' : 'Edit'} Komponen Gaji & Tunjangan`" size="lg">
      <div class="space-y-4">
        <div v-if="formError" role="alert" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ formError }}</div>
        <p class="text-xs text-muted">Perubahan diajukan ke SPVGA dan baru berlaku setelah diotorisasi.</p>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div class="flex flex-col gap-1">
            <span class="text-xs font-semibold text-muted uppercase tracking-wide">Grup <span class="text-red-500">*</span></span>
            <SearchSelect v-model="form.parameter_group_id" :options="groupOptions" placeholder="Pilih grup" />
          </div>
          <div class="flex flex-col gap-1">
            <label for="pi-name" class="text-xs font-semibold text-muted uppercase tracking-wide">Nama Komponen <span class="text-red-500">*</span></label>
            <Input id="pi-name" v-model="form.parameter_name" maxlength="100" />
          </div>
          <div class="flex flex-col gap-1">
            <label for="pi-dir" class="text-xs font-semibold text-muted uppercase tracking-wide">Jenis</label>
            <Select id="pi-dir" v-model="form.description">
              <option value="M">Pendapatan</option>
              <option value="P">Potongan</option>
              <option value="M;P">Pendapatan &amp; Potongan</option>
            </Select>
          </div>
          <div class="flex flex-col gap-1">
            <label for="pi-type" class="text-xs font-semibold text-muted uppercase tracking-wide">Tipe Nilai</label>
            <Select id="pi-type" v-model="form.item_type">
              <option value="F">Tetap</option>
              <option value="P">Persen</option>
              <option value="R">Rumus</option>
            </Select>
          </div>
          <div class="flex flex-col gap-1">
            <label for="pi-val" class="text-xs font-semibold text-muted uppercase tracking-wide">Nilai Default</label>
            <Input id="pi-val" v-model="form.default_value" inputmode="decimal" :disabled="isFormula" />
          </div>
          <div class="flex flex-col gap-1">
            <label for="pi-period" class="text-xs font-semibold text-muted uppercase tracking-wide">Periode</label>
            <Select id="pi-period" v-model="form.period">
              <option value="H">Harian</option>
              <option value="B">Bulanan</option>
              <option value="I">Insidentil</option>
            </Select>
          </div>
          <div class="flex flex-col gap-1">
            <label for="pi-active" class="text-xs font-semibold text-muted uppercase tracking-wide">Status</label>
            <Select id="pi-active" v-model="form.is_active">
              <option value="T">Aktif</option>
              <option value="F">Nonaktif</option>
            </Select>
          </div>
        </div>
        <template v-if="isFormula">
          <div class="flex flex-col gap-1">
            <label for="pi-formula" class="text-xs font-semibold text-muted uppercase tracking-wide">Rumus <span class="text-red-500">*</span></label>
            <Input id="pi-formula" v-model="form.default_formula" maxlength="200" class="font-mono" placeholder="Contoh: GP*10/100" />
          </div>
          <FormulaGuide />
        </template>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" :disabled="submit.saving.value" @click="formOpen = false">Batal</Button>
          <Button size="sm" :disabled="submit.saving.value" @click="save">{{ submit.saving.value ? 'Mengajukan...' : 'Ajukan' }}</Button>
        </div>
      </template>
    </Modal>

    <ConfirmDeleteModal
      v-if="deleteOpen && deleteTarget"
      title="Ajukan Penghapusan Komponen"
      :description="`Ajukan penghapusan komponen &quot;${deleteTarget.parameter_name}&quot;? Berlaku setelah diotorisasi SPVGA; ditolak bila masih dipakai rencana gaji.`"
      :path="`${API_BASE}/${deleteTarget.parameter_id}`"
      success-message="Diajukan, menunggu otorisasi SPVGA"
      @close="deleteOpen = false"
      @deleted="deleteOpen = false"
    />
  </div>
</template>
