<script setup lang="ts">
import { Ban, CheckCircle2, Eye, Pencil, Plus, Search } from 'lucide-vue-next'
import { onMounted, ref, shallowRef, watch } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import type { MenuKey } from '@/shared/constants/menu-keys'
import { dmy } from '@/shared/utils/date'

import JobdeskControl from '../../components/JobdeskControl.vue'
import { usePagedList } from '../../composables/usePagedList'

interface PositionRow {
  position_id: string
  description: string
  status: 'A' | 'N'
  nonactive_date: string | null
  has_jobdesk: boolean
}
interface WorkUnitBrief {
  work_unit_id: string
  description: string
  status: string
  has_jobdesk: boolean
}
interface PositionDetail extends PositionRow {
  work_units: WorkUnitBrief[]
}

const MENU_KEY: MenuKey = 'hr.master.position'
const API_BASE = '/api/hr/master/positions'

const toast = useToast()
const { canAdd, canEdit, canDetail } = usePermission(MENU_KEY)

const statusFilter = shallowRef('')
const list = usePagedList<PositionRow>(API_BASE, () => ({ status: statusFilter.value || undefined }), 'data jabatan')
watch(statusFilter, () => list.reset())

const formOpen = shallowRef(false)
const formMode = shallowRef<'create' | 'edit'>('create')
const formLoading = shallowRef(false)
const formError = shallowRef<string | null>(null)
const form = ref({ position_id: '', description: '' })

function openCreate() {
  formMode.value = 'create'
  formError.value = null
  form.value = { position_id: '', description: '' }
  formOpen.value = true
}
function openEdit(row: PositionRow) {
  formMode.value = 'edit'
  formError.value = null
  form.value = { position_id: row.position_id, description: row.description }
  formOpen.value = true
}
async function save() {
  const code = form.value.position_id.trim().toUpperCase()
  const desc = form.value.description.trim()
  if (!code || !desc) {
    formError.value = 'Kode dan keterangan jabatan wajib diisi'
    return
  }
  formLoading.value = true
  formError.value = null
  try {
    if (formMode.value === 'create') {
      await api.post(API_BASE, { position_id: code, description: desc })
      toast.success('Jabatan berhasil ditambahkan')
    } else {
      await api.put(`${API_BASE}/${encodeURIComponent(code)}`, { description: desc })
      toast.success('Jabatan berhasil diperbarui')
    }
    formOpen.value = false
    await list.load()
  } catch (e) {
    formError.value = e instanceof ApiError ? e.message : 'Gagal menyimpan jabatan'
    toast.error(formError.value)
  } finally {
    formLoading.value = false
  }
}

const deactOpen = shallowRef(false)
const deactLoading = shallowRef(false)
const deactError = shallowRef<string | null>(null)
const target = ref<PositionRow | null>(null)
const nonactiveDate = shallowRef('')
function openDeactivate(row: PositionRow) {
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
    await api.patch(`${API_BASE}/${encodeURIComponent(target.value.position_id)}/deactivate`, {
      nonactive_date: nonactiveDate.value,
    })
    toast.success('Jabatan dinonaktifkan')
    deactOpen.value = false
    await list.load()
  } catch (e) {
    deactError.value = e instanceof ApiError ? e.message : 'Gagal menonaktifkan jabatan'
    toast.error(deactError.value)
  } finally {
    deactLoading.value = false
  }
}
const activating = shallowRef<string | null>(null)
async function activate(row: PositionRow) {
  activating.value = row.position_id
  try {
    await api.patch(`${API_BASE}/${encodeURIComponent(row.position_id)}/activate`, {})
    toast.success('Jabatan diaktifkan')
    await list.load()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengaktifkan jabatan')
  } finally {
    activating.value = null
  }
}

// Detail + Job Desk
const detailOpen = shallowRef(false)
const detailLoading = shallowRef(false)
const detail = ref<PositionDetail | null>(null)
async function loadDetail(id: string) {
  detailLoading.value = true
  try {
    detail.value = await api.get<PositionDetail>(`${API_BASE}/${encodeURIComponent(id)}`)
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat detail jabatan')
    detailOpen.value = false
  } finally {
    detailLoading.value = false
  }
}
function openDetail(row: PositionRow) {
  detail.value = null
  detailOpen.value = true
  void loadDetail(row.position_id)
}
async function onJobdeskChanged() {
  if (detail.value) await loadDetail(detail.value.position_id)
  await list.load()
}

onMounted(() => void list.load())
</script>

<template>
  <div class="space-y-4">
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-2">
        <div class="relative flex-1 min-w-[180px] max-w-xs">
          <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input v-model="list.search.value" size="sm" class="w-full pl-8" placeholder="Cari kode atau nama jabatan..." />
        </div>
        <Select v-model="statusFilter" size="sm" aria-label="Status">
          <option value="">Semua Status</option>
          <option value="A">Aktif</option>
          <option value="N">Nonaktif</option>
        </Select>
        <Button v-if="canAdd" size="sm" class="ml-auto" @click="openCreate">
          <Plus aria-hidden="true" class="w-3.5 h-3.5" />
          Tambah Jabatan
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
              <th class="px-4 py-2 text-left font-medium w-28">Job Desk</th>
              <th class="px-4 py-2 text-left font-medium w-28">Status</th>
              <th class="px-4 py-2 text-left font-medium w-32">Tgl Nonaktif</th>
              <th class="px-4 py-2 text-right font-medium w-36">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="list.loading.value"><td colspan="6" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td></tr>
            <tr v-else-if="!list.rows.value.length"><td colspan="6" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada data yang ditemukan.</td></tr>
            <tr v-for="row in list.rows.value" :key="row.position_id" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs font-mono text-secondary">{{ row.position_id }}</td>
              <td class="px-4 py-1 text-xs font-medium text-foreground">{{ row.description }}</td>
              <td class="px-4 py-1 text-xs">{{ row.has_jobdesk ? 'Ada' : '—' }}</td>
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
                  <button v-if="canDetail" type="button" aria-label="Lihat detail" title="Detail" class="rounded p-1.5 text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-500/15 transition-colors" @click="openDetail(row)">
                    <Eye aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button v-if="canEdit" type="button" aria-label="Edit jabatan" title="Edit" class="rounded p-1.5 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors" @click="openEdit(row)">
                    <Pencil aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button v-if="canEdit && row.status === 'A'" type="button" aria-label="Nonaktifkan jabatan" title="Nonaktifkan" class="rounded p-1.5 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 transition-colors" @click="openDeactivate(row)">
                    <Ban aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button v-if="canEdit && row.status === 'N'" type="button" aria-label="Aktifkan jabatan" title="Aktifkan" :disabled="activating === row.position_id" class="rounded p-1.5 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-500/15 transition-colors disabled:opacity-50" @click="activate(row)">
                    <CheckCircle2 aria-hidden="true" class="w-4 h-4" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <Modal v-model:open="formOpen" :title="`${formMode === 'create' ? 'Tambah' : 'Edit'} Jabatan`" size="md">
      <div class="space-y-4">
        <div v-if="formError" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ formError }}</div>
        <div class="flex flex-col gap-1">
          <label for="pos-code" class="text-xs font-semibold text-muted uppercase tracking-wide">Kode <span class="text-red-500">*</span></label>
          <Input id="pos-code" v-model="form.position_id" maxlength="50" placeholder="Contoh: STAFF" class="uppercase" :disabled="formMode === 'edit'" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="pos-desc" class="text-xs font-semibold text-muted uppercase tracking-wide">Keterangan <span class="text-red-500">*</span></label>
          <Input id="pos-desc" v-model="form.description" maxlength="200" placeholder="Nama level jabatan" />
        </div>
        <p v-if="formMode === 'create'" class="text-xs text-muted">File Job Desk dapat diunggah dari menu Detail setelah jabatan disimpan.</p>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="formOpen = false">Batal</Button>
          <Button size="sm" :disabled="formLoading" @click="save">{{ formLoading ? 'Menyimpan...' : 'Simpan' }}</Button>
        </div>
      </template>
    </Modal>

    <Modal v-model:open="deactOpen" title="Nonaktifkan Jabatan" size="sm">
      <div class="space-y-3">
        <div v-if="deactError" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ deactError }}</div>
        <div class="rounded border border-border bg-surface-muted px-4 py-3 text-sm font-semibold text-foreground">{{ target?.position_id }} — {{ target?.description }}</div>
        <p class="text-xs text-muted">Ditolak jika jabatan masih dipegang karyawan aktif.</p>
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

    <Modal v-model:open="detailOpen" title="Detail Jabatan" size="lg">
      <div v-if="detailLoading && !detail" class="py-6 text-center text-xs text-muted">Memuat...</div>
      <div v-else-if="detail" class="space-y-4">
        <dl class="grid grid-cols-[8rem_1fr] gap-y-1.5 text-sm">
          <dt class="text-xs text-muted">Kode</dt><dd class="font-mono text-xs">{{ detail.position_id }}</dd>
          <dt class="text-xs text-muted">Keterangan</dt><dd class="text-xs">{{ detail.description }}</dd>
          <dt class="text-xs text-muted">Status</dt><dd class="text-xs">{{ detail.status === 'A' ? 'Aktif' : 'Nonaktif' }}</dd>
          <dt class="text-xs text-muted">Tgl Nonaktif</dt><dd class="text-xs tabular-nums">{{ dmy(detail.nonactive_date) }}</dd>
          <dt class="text-xs text-muted">Job Desk</dt>
          <dd>
            <JobdeskControl
              :base-path="`${API_BASE}/${encodeURIComponent(detail.position_id)}`"
              :has-jobdesk="detail.has_jobdesk"
              :can-upload="canEdit"
              :download-name="`jobdesk-${detail.position_id}`"
              @changed="onJobdeskChanged"
            />
          </dd>
        </dl>
        <div>
          <h3 class="text-xs font-semibold text-muted uppercase tracking-wide mb-1.5">Bidang kerja yang memakai jabatan ini</h3>
          <div v-if="!detail.work_units.length" class="text-xs text-muted italic">Belum ada bidang kerja.</div>
          <ul v-else class="divide-y divide-border rounded border border-border">
            <li v-for="w in detail.work_units" :key="w.work_unit_id" class="px-3 py-1.5 text-xs flex items-center justify-between gap-2">
              <span><span class="font-mono">{{ w.work_unit_id }}</span> — {{ w.description }}</span>
              <span class="text-2xs text-muted">{{ w.has_jobdesk ? 'Ada Job Desk khusus' : '' }}</span>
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
