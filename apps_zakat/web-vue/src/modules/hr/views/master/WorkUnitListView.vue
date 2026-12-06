<script setup lang="ts">
import { Ban, CheckCircle2, Eye, Pencil, Plus, Search } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef, watch } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import type { MenuKey } from '@/shared/constants/menu-keys'
import { dmy } from '@/shared/utils/date'

import { usePagedList } from '../../composables/usePagedList'

interface WorkUnitRow {
  work_unit_id: string
  description: string
  parent_id: string | null
  parent_description: string | null
  status: 'A' | 'N'
  nonactive_date: string | null
}
interface PositionBrief {
  position_id: string
  description: string
  status: string
  has_jobdesk: boolean
}
interface WorkUnitDetail extends WorkUnitRow {
  positions: PositionBrief[]
}

const MENU_KEY: MenuKey = 'hr.master.work-unit'
const API_BASE = '/api/hr/master/work-units'

const toast = useToast()
const { canAdd, canEdit, canDetail } = usePermission(MENU_KEY)

const statusFilter = shallowRef('')
const list = usePagedList<WorkUnitRow>(API_BASE, () => ({ status: statusFilter.value || undefined }), 'data bidang kerja')
watch(statusFilter, () => list.reset())

// ── Lookup induk ──────────────────────────────────────────────────────────────
const parentOptions = ref<{ value: string; label: string }[]>([])
async function loadParents() {
  try {
    const res = await api.get<{ work_unit_id: string; description: string }[]>(`${API_BASE}/lookup`)
    parentOptions.value = res.map((r) => ({ value: r.work_unit_id, label: `${r.work_unit_id} — ${r.description}` }))
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat daftar induk')
  }
}

// ── Form tambah/ubah ──────────────────────────────────────────────────────────
const formOpen = shallowRef(false)
const formMode = shallowRef<'create' | 'edit'>('create')
const formLoading = shallowRef(false)
const formError = shallowRef<string | null>(null)
const form = ref({ work_unit_id: '', description: '', parent_id: '' })

function openCreate() {
  formMode.value = 'create'
  formError.value = null
  form.value = { work_unit_id: '', description: '', parent_id: '' }
  formOpen.value = true
}
function openEdit(row: WorkUnitRow) {
  formMode.value = 'edit'
  formError.value = null
  form.value = { work_unit_id: row.work_unit_id, description: row.description, parent_id: row.parent_id ?? '' }
  formOpen.value = true
}
// Induk tidak boleh diri sendiri (server juga menolak sirkular).
const parentChoices = computed(() => parentOptions.value.filter((o) => o.value !== form.value.work_unit_id))

async function save() {
  const code = form.value.work_unit_id.trim().toUpperCase()
  const desc = form.value.description.trim()
  if (!code || !desc) {
    formError.value = 'Kode dan keterangan bidang kerja wajib diisi'
    return
  }
  formLoading.value = true
  formError.value = null
  try {
    const parent_id = form.value.parent_id || null
    if (formMode.value === 'create') {
      await api.post(API_BASE, { work_unit_id: code, description: desc, parent_id })
      toast.success('Bidang kerja berhasil ditambahkan')
    } else {
      await api.put(`${API_BASE}/${encodeURIComponent(code)}`, { description: desc, parent_id })
      toast.success('Bidang kerja berhasil diperbarui')
    }
    formOpen.value = false
    await Promise.all([list.load(), loadParents()])
  } catch (e) {
    formError.value = e instanceof ApiError ? e.message : 'Gagal menyimpan bidang kerja'
    toast.error(formError.value)
  } finally {
    formLoading.value = false
  }
}

// ── Nonaktifkan / aktifkan ────────────────────────────────────────────────────
const deactOpen = shallowRef(false)
const deactLoading = shallowRef(false)
const deactError = shallowRef<string | null>(null)
const target = ref<WorkUnitRow | null>(null)
const nonactiveDate = shallowRef('')

function openDeactivate(row: WorkUnitRow) {
  target.value = row
  deactError.value = null
  nonactiveDate.value = new Date().toISOString().slice(0, 10)
  deactOpen.value = true
}
async function confirmDeactivate() {
  if (!target.value) return
  if (!nonactiveDate.value) {
    deactError.value = 'Tanggal nonaktif wajib diisi'
    return
  }
  deactLoading.value = true
  deactError.value = null
  try {
    await api.patch(`${API_BASE}/${encodeURIComponent(target.value.work_unit_id)}/deactivate`, {
      nonactive_date: nonactiveDate.value,
    })
    toast.success('Bidang kerja dinonaktifkan')
    deactOpen.value = false
    await Promise.all([list.load(), loadParents()])
  } catch (e) {
    deactError.value = e instanceof ApiError ? e.message : 'Gagal menonaktifkan bidang kerja'
    toast.error(deactError.value)
  } finally {
    deactLoading.value = false
  }
}
const activating = shallowRef<string | null>(null)
async function activate(row: WorkUnitRow) {
  activating.value = row.work_unit_id
  try {
    await api.patch(`${API_BASE}/${encodeURIComponent(row.work_unit_id)}/activate`, {})
    toast.success('Bidang kerja diaktifkan')
    await Promise.all([list.load(), loadParents()])
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengaktifkan bidang kerja')
  } finally {
    activating.value = null
  }
}

// ── Detail ────────────────────────────────────────────────────────────────────
const detailOpen = shallowRef(false)
const detailLoading = shallowRef(false)
const detail = ref<WorkUnitDetail | null>(null)
async function openDetail(row: WorkUnitRow) {
  detail.value = null
  detailOpen.value = true
  detailLoading.value = true
  try {
    detail.value = await api.get<WorkUnitDetail>(`${API_BASE}/${encodeURIComponent(row.work_unit_id)}`)
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat detail bidang kerja')
    detailOpen.value = false
  } finally {
    detailLoading.value = false
  }
}

onMounted(() => {
  void list.load()
  void loadParents()
})
</script>

<template>
  <div class="space-y-4">
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-2">
        <div class="relative flex-1 min-w-[180px] max-w-xs">
          <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input v-model="list.search.value" size="sm" class="w-full pl-8" placeholder="Cari kode, nama, atau induk..." />
        </div>
        <Select v-model="statusFilter" size="sm" aria-label="Status">
          <option value="">Semua Status</option>
          <option value="A">Aktif</option>
          <option value="N">Nonaktif</option>
        </Select>
        <Button v-if="canAdd" size="sm" class="ml-auto" @click="openCreate">
          <Plus aria-hidden="true" class="w-3.5 h-3.5" />
          Tambah Bidang Kerja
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
              <th class="px-4 py-2 text-left font-medium w-36">Kode</th>
              <th class="px-4 py-2 text-left font-medium">Keterangan</th>
              <th class="px-4 py-2 text-left font-medium">Induk</th>
              <th class="px-4 py-2 text-left font-medium w-28">Status</th>
              <th class="px-4 py-2 text-left font-medium w-32">Tgl Nonaktif</th>
              <th class="px-4 py-2 text-right font-medium w-36">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="list.loading.value">
              <td colspan="6" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!list.rows.value.length">
              <td colspan="6" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada data yang ditemukan.</td>
            </tr>
            <tr v-for="row in list.rows.value" :key="row.work_unit_id" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs font-mono text-secondary">{{ row.work_unit_id }}</td>
              <td class="px-4 py-1 text-xs font-medium text-foreground">{{ row.description }}</td>
              <td class="px-4 py-1 text-xs text-secondary">
                <template v-if="row.parent_id">{{ row.parent_id }} — {{ row.parent_description }}</template>
                <template v-else>—</template>
              </td>
              <td class="px-4 py-1">
                <span
                  :class="row.status === 'A'
                    ? 'bg-green-50 dark:bg-green-500/15 text-green-700 dark:text-green-300'
                    : 'bg-red-50 dark:bg-red-500/15 text-red-600 dark:text-red-400'"
                  class="inline-flex items-center rounded-full px-2 py-0.5 text-2xs font-medium"
                >{{ row.status === 'A' ? 'Aktif' : 'Nonaktif' }}</span>
              </td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ dmy(row.nonactive_date) }}</td>
              <td class="px-4 py-1 text-right">
                <div class="flex items-center justify-end gap-1">
                  <button
                    v-if="canDetail"
                    type="button"
                    aria-label="Lihat detail"
                    title="Detail"
                    class="rounded p-1.5 text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-500/15 transition-colors"
                    @click="openDetail(row)"
                  >
                    <Eye aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button
                    v-if="canEdit"
                    type="button"
                    aria-label="Edit bidang kerja"
                    title="Edit"
                    class="rounded p-1.5 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                    @click="openEdit(row)"
                  >
                    <Pencil aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button
                    v-if="canEdit && row.status === 'A'"
                    type="button"
                    aria-label="Nonaktifkan bidang kerja"
                    title="Nonaktifkan"
                    class="rounded p-1.5 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 transition-colors"
                    @click="openDeactivate(row)"
                  >
                    <Ban aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button
                    v-if="canEdit && row.status === 'N'"
                    type="button"
                    aria-label="Aktifkan bidang kerja"
                    title="Aktifkan"
                    :disabled="activating === row.work_unit_id"
                    class="rounded p-1.5 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-500/15 transition-colors disabled:opacity-50"
                    @click="activate(row)"
                  >
                    <CheckCircle2 aria-hidden="true" class="w-4 h-4" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Form tambah/ubah -->
    <Modal v-model:open="formOpen" :title="`${formMode === 'create' ? 'Tambah' : 'Edit'} Bidang Kerja`" size="md">
      <div class="space-y-4">
        <div v-if="formError" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ formError }}</div>
        <div class="flex flex-col gap-1">
          <label for="wu-code" class="text-xs font-semibold text-muted uppercase tracking-wide">Kode <span class="text-red-500">*</span></label>
          <Input id="wu-code" v-model="form.work_unit_id" maxlength="50" placeholder="Contoh: IT" class="uppercase" :disabled="formMode === 'edit'" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="wu-desc" class="text-xs font-semibold text-muted uppercase tracking-wide">Keterangan <span class="text-red-500">*</span></label>
          <Input id="wu-desc" v-model="form.description" maxlength="200" placeholder="Nama bidang kerja" />
        </div>
        <div class="flex flex-col gap-1">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Induk</span>
          <SearchSelect v-model="form.parent_id" :options="parentChoices" all-label="— Tanpa induk —" placeholder="Pilih bidang kerja induk" />
        </div>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="formOpen = false">Batal</Button>
          <Button size="sm" :disabled="formLoading" @click="save">{{ formLoading ? 'Menyimpan...' : 'Simpan' }}</Button>
        </div>
      </template>
    </Modal>

    <!-- Nonaktifkan -->
    <Modal v-model:open="deactOpen" title="Nonaktifkan Bidang Kerja" size="sm">
      <div class="space-y-3">
        <div v-if="deactError" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ deactError }}</div>
        <div class="rounded border border-border bg-surface-muted px-4 py-3 text-sm font-semibold text-foreground">
          {{ target?.work_unit_id }} — {{ target?.description }}
        </div>
        <p class="text-xs text-muted">Ditolak jika masih ada bidang kerja turunan aktif atau karyawan aktif.</p>
        <div class="flex flex-col gap-1">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Tanggal Nonaktif <span class="text-red-500">*</span></span>
          <DateField v-model="nonactiveDate" />
        </div>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="deactOpen = false">Batal</Button>
          <Button variant="destructive" size="sm" :disabled="deactLoading" @click="confirmDeactivate">{{ deactLoading ? 'Memproses...' : 'Nonaktifkan' }}</Button>
        </div>
      </template>
    </Modal>

    <!-- Detail -->
    <Modal v-model:open="detailOpen" title="Detail Bidang Kerja" size="lg">
      <div v-if="detailLoading" class="py-6 text-center text-xs text-muted">Memuat...</div>
      <div v-else-if="detail" class="space-y-4">
        <dl class="grid grid-cols-[8rem_1fr] gap-y-1.5 text-sm">
          <dt class="text-xs text-muted">Kode</dt><dd class="font-mono text-xs">{{ detail.work_unit_id }}</dd>
          <dt class="text-xs text-muted">Keterangan</dt><dd class="text-xs">{{ detail.description }}</dd>
          <dt class="text-xs text-muted">Induk</dt><dd class="text-xs">{{ detail.parent_id ? `${detail.parent_id} — ${detail.parent_description}` : '—' }}</dd>
          <dt class="text-xs text-muted">Status</dt><dd class="text-xs">{{ detail.status === 'A' ? 'Aktif' : 'Nonaktif' }}</dd>
          <dt class="text-xs text-muted">Tgl Nonaktif</dt><dd class="text-xs tabular-nums">{{ dmy(detail.nonactive_date) }}</dd>
        </dl>
        <div>
          <h3 class="text-xs font-semibold text-muted uppercase tracking-wide mb-1.5">Jabatan pada bidang kerja ini</h3>
          <div v-if="!detail.positions.length" class="text-xs text-muted italic">Belum ada jabatan.</div>
          <ul v-else class="divide-y divide-border rounded border border-border">
            <li v-for="p in detail.positions" :key="p.position_id" class="px-3 py-1.5 text-xs flex items-center justify-between gap-2">
              <span><span class="font-mono">{{ p.position_id }}</span> — {{ p.description }}</span>
              <span class="text-2xs text-muted">{{ p.has_jobdesk ? 'Ada Job Desk' : 'Tanpa Job Desk' }}</span>
            </li>
          </ul>
        </div>
      </div>
      <template #footer>
        <div class="flex justify-end"><Button variant="outline" size="sm" @click="detailOpen = false">Tutup</Button></div>
      </template>
    </Modal>
  </div>
</template>
