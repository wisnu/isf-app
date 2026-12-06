<script setup lang="ts">
import { Pencil, Plus, Search, Trash2 } from 'lucide-vue-next'
import { onMounted, ref, shallowRef, watch } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import type { MenuKey } from '@/shared/constants/menu-keys'

import { usePagedList } from '../../composables/usePagedList'

interface CodeRow {
  symbol: string
  description: string
  attendance_status: string
}

const MENU_KEY: MenuKey = 'hr.parameter.attendance-codes'
const API_BASE = '/api/hr/parameter/attendance-codes'
const STATUS_LABEL: Record<string, string> = {
  H: 'Hadir',
  I: 'Izin',
  A: 'Alpa',
  C: 'Cuti',
  T: 'Terlambat',
  S: 'Sakit',
}

const toast = useToast()
const { canAdd, canEdit, canDelete } = usePermission(MENU_KEY)

const statusFilter = shallowRef('')
const list = usePagedList<CodeRow>(API_BASE, () => ({ attendance_status: statusFilter.value || undefined }), 'data kode absensi')
watch(statusFilter, () => list.reset())

const formOpen = shallowRef(false)
const formMode = shallowRef<'create' | 'edit'>('create')
const formLoading = shallowRef(false)
const formError = shallowRef<string | null>(null)
const form = ref({ symbol: '', description: '', attendance_status: 'H' })

function openCreate() {
  formMode.value = 'create'
  formError.value = null
  form.value = { symbol: '', description: '', attendance_status: 'H' }
  formOpen.value = true
}
function openEdit(row: CodeRow) {
  formMode.value = 'edit'
  formError.value = null
  form.value = { ...row }
  formOpen.value = true
}
async function save() {
  const symbol = form.value.symbol.trim().toUpperCase()
  const description = form.value.description.trim()
  if (!symbol || !description) {
    formError.value = 'Kode dan keterangan wajib diisi'
    return
  }
  formLoading.value = true
  formError.value = null
  try {
    if (formMode.value === 'create') {
      await api.post(API_BASE, { symbol, description, attendance_status: form.value.attendance_status })
      toast.success('Kode absensi berhasil ditambahkan')
    } else {
      await api.put(`${API_BASE}/detail?symbol=${encodeURIComponent(symbol)}`, { description, attendance_status: form.value.attendance_status })
      toast.success('Kode absensi berhasil diperbarui')
    }
    formOpen.value = false
    await list.load()
  } catch (e) {
    formError.value = e instanceof ApiError ? e.message : 'Gagal menyimpan kode absensi'
    toast.error(formError.value)
  } finally {
    formLoading.value = false
  }
}

const delOpen = shallowRef(false)
const delLoading = shallowRef(false)
const delError = shallowRef<string | null>(null)
const target = ref<CodeRow | null>(null)
function openDelete(row: CodeRow) {
  target.value = row
  delError.value = null
  delOpen.value = true
}
async function confirmDelete() {
  if (!target.value) return
  delLoading.value = true
  delError.value = null
  try {
    await api.delete(`${API_BASE}/detail?symbol=${encodeURIComponent(target.value.symbol)}`)
    toast.success('Kode absensi berhasil dihapus')
    delOpen.value = false
    await list.load()
  } catch (e) {
    delError.value = e instanceof ApiError ? e.message : 'Gagal menghapus kode absensi'
    toast.error(delError.value)
  } finally {
    delLoading.value = false
  }
}

onMounted(() => void list.load())
</script>

<template>
  <div class="space-y-4">
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-2">
        <div class="relative flex-1 min-w-[180px] max-w-xs">
          <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input v-model="list.search.value" size="sm" class="w-full pl-8" placeholder="Cari kode atau keterangan..." />
        </div>
        <Select v-model="statusFilter" size="sm" aria-label="Status absensi">
          <option value="">Semua Status</option>
          <option v-for="(label, code) in STATUS_LABEL" :key="code" :value="code">{{ code }} — {{ label }}</option>
        </Select>
        <Button v-if="canAdd" size="sm" class="ml-auto" @click="openCreate">
          <Plus aria-hidden="true" class="w-3.5 h-3.5" />
          Tambah Kode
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
              <th class="px-4 py-2 text-left font-medium w-32">Kode</th>
              <th class="px-4 py-2 text-left font-medium">Keterangan</th>
              <th class="px-4 py-2 text-left font-medium w-40">Status Absensi</th>
              <th class="px-4 py-2 text-right font-medium w-28">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="list.loading.value"><td colspan="4" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td></tr>
            <tr v-else-if="!list.rows.value.length"><td colspan="4" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada data yang ditemukan.</td></tr>
            <tr v-for="row in list.rows.value" :key="row.symbol" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs font-mono text-secondary">{{ row.symbol }}</td>
              <td class="px-4 py-1 text-xs font-medium text-foreground">{{ row.description }}</td>
              <td class="px-4 py-1 text-xs">{{ row.attendance_status }} — {{ STATUS_LABEL[row.attendance_status] ?? '—' }}</td>
              <td class="px-4 py-1 text-right">
                <div class="flex items-center justify-end gap-1">
                  <button v-if="canEdit" type="button" aria-label="Edit kode absensi" title="Edit" class="rounded p-1.5 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors" @click="openEdit(row)">
                    <Pencil aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button v-if="canDelete" type="button" aria-label="Hapus kode absensi" title="Hapus" class="rounded p-1.5 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 transition-colors" @click="openDelete(row)">
                    <Trash2 aria-hidden="true" class="w-4 h-4" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <Modal v-model:open="formOpen" :title="`${formMode === 'create' ? 'Tambah' : 'Edit'} Kode Absensi`" size="md">
      <div class="space-y-4">
        <div v-if="formError" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ formError }}</div>
        <div class="flex flex-col gap-1">
          <label for="ac-symbol" class="text-xs font-semibold text-muted uppercase tracking-wide">Kode <span class="text-red-500">*</span></label>
          <Input id="ac-symbol" v-model="form.symbol" maxlength="10" placeholder="Maks. 10 karakter" class="uppercase" :disabled="formMode === 'edit'" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="ac-desc" class="text-xs font-semibold text-muted uppercase tracking-wide">Keterangan <span class="text-red-500">*</span></label>
          <Input id="ac-desc" v-model="form.description" maxlength="100" placeholder="Keterangan kode absensi" />
        </div>
        <div class="flex flex-col gap-1">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Status Absensi <span class="text-red-500">*</span></span>
          <Select v-model="form.attendance_status" aria-label="Status absensi">
            <option v-for="(label, code) in STATUS_LABEL" :key="code" :value="code">{{ code }} — {{ label }}</option>
          </Select>
        </div>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="formOpen = false">Batal</Button>
          <Button size="sm" :disabled="formLoading" @click="save">{{ formLoading ? 'Menyimpan...' : 'Simpan' }}</Button>
        </div>
      </template>
    </Modal>

    <Modal v-model:open="delOpen" title="Hapus Kode Absensi" size="sm">
      <div class="space-y-3">
        <div v-if="delError" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ delError }}</div>
        <p class="text-sm text-secondary">Hapus kode absensi berikut?</p>
        <div class="rounded border border-border bg-surface-muted px-4 py-3 text-sm font-semibold text-foreground">{{ target?.symbol }} — {{ target?.description }}</div>
        <p class="text-xs text-muted">Kode yang sudah pernah dipakai pada data kehadiran tidak dapat dihapus.</p>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="delOpen = false">Batal</Button>
          <Button variant="destructive" size="sm" :disabled="delLoading" @click="confirmDelete">{{ delLoading ? 'Menghapus...' : 'Hapus' }}</Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
