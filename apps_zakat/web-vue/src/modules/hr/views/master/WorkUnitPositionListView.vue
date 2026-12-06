<script setup lang="ts">
import { Plus, Search, Trash2 } from 'lucide-vue-next'
import { onMounted, ref, shallowRef, watch } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import type { MenuKey } from '@/shared/constants/menu-keys'

import JobdeskControl from '../../components/JobdeskControl.vue'
import { usePagedList } from '../../composables/usePagedList'

interface AssignmentRow {
  work_unit_id: string
  work_unit_name: string
  position_id: string
  position_name: string
  has_jobdesk: boolean
}
interface Option {
  value: string
  label: string
}

const MENU_KEY: MenuKey = 'hr.master.work-unit-position'
const API_BASE = '/api/hr/master/work-unit-positions'

const toast = useToast()
const { canAdd, canEdit, canDelete } = usePermission(MENU_KEY)

const filterUnit = shallowRef('')
const filterPosition = shallowRef('')
const list = usePagedList<AssignmentRow>(
  API_BASE,
  () => ({ work_unit_id: filterUnit.value || undefined, position_id: filterPosition.value || undefined }),
  'data jabatan bidang kerja',
)
watch([filterUnit, filterPosition], () => list.reset())

// Lookup unit & jabatan aktif — lewat menu master masing-masing; bila user tak berhak, daftar kosong.
const unitOptions = ref<Option[]>([])
const positionOptions = ref<Option[]>([])
async function loadLookups() {
  const [u, p] = await Promise.allSettled([
    api.get<{ work_unit_id: string; description: string }[]>('/api/hr/master/work-units/lookup'),
    api.get<{ position_id: string; description: string }[]>('/api/hr/master/positions/lookup'),
  ])
  if (u.status === 'fulfilled') unitOptions.value = u.value.map((r) => ({ value: r.work_unit_id, label: `${r.work_unit_id} — ${r.description}` }))
  if (p.status === 'fulfilled') positionOptions.value = p.value.map((r) => ({ value: r.position_id, label: `${r.position_id} — ${r.description}` }))
  if (u.status === 'rejected' || p.status === 'rejected') toast.warning('Sebagian daftar bidang kerja/jabatan tidak dapat dimuat (cek hak akses menu master)')
}

// Assign
const formOpen = shallowRef(false)
const formLoading = shallowRef(false)
const formError = shallowRef<string | null>(null)
const form = ref({ work_unit_id: '', position_id: '' })
function openCreate() {
  formError.value = null
  form.value = { work_unit_id: '', position_id: '' }
  formOpen.value = true
}
async function save() {
  if (!form.value.work_unit_id || !form.value.position_id) {
    formError.value = 'Bidang kerja dan jabatan wajib dipilih'
    return
  }
  formLoading.value = true
  formError.value = null
  try {
    await api.post(API_BASE, { ...form.value })
    toast.success('Jabatan bidang kerja berhasil ditambahkan')
    formOpen.value = false
    await list.load()
  } catch (e) {
    formError.value = e instanceof ApiError ? e.message : 'Gagal menyimpan'
    toast.error(formError.value)
  } finally {
    formLoading.value = false
  }
}

// Hapus
const delOpen = shallowRef(false)
const delLoading = shallowRef(false)
const delError = shallowRef<string | null>(null)
const target = ref<AssignmentRow | null>(null)
function openDelete(row: AssignmentRow) {
  target.value = row
  delError.value = null
  delOpen.value = true
}
async function confirmDelete() {
  if (!target.value) return
  delLoading.value = true
  delError.value = null
  try {
    await api.delete(`${API_BASE}/${encodeURIComponent(target.value.work_unit_id)}/${encodeURIComponent(target.value.position_id)}`)
    toast.success('Jabatan bidang kerja berhasil dihapus')
    delOpen.value = false
    await list.load()
  } catch (e) {
    delError.value = e instanceof ApiError ? e.message : 'Gagal menghapus'
    toast.error(delError.value)
  } finally {
    delLoading.value = false
  }
}

onMounted(() => {
  void list.load()
  void loadLookups()
})
</script>

<template>
  <div class="space-y-4">
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-2">
        <div class="relative flex-1 min-w-[180px] max-w-xs">
          <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input v-model="list.search.value" size="sm" class="w-full pl-8" placeholder="Cari bidang kerja atau jabatan..." />
        </div>
        <div class="w-56"><SearchSelect v-model="filterUnit" :options="unitOptions" all-label="Semua bidang kerja" placeholder="Bidang kerja" /></div>
        <div class="w-56"><SearchSelect v-model="filterPosition" :options="positionOptions" all-label="Semua jabatan" placeholder="Jabatan" /></div>
        <Button v-if="canAdd" size="sm" class="ml-auto" @click="openCreate">
          <Plus aria-hidden="true" class="w-3.5 h-3.5" />
          Tambah Pasangan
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
              <th class="px-4 py-2 text-left font-medium">Bidang Kerja</th>
              <th class="px-4 py-2 text-left font-medium">Jabatan</th>
              <th class="px-4 py-2 text-left font-medium w-56">Job Desk Khusus</th>
              <th class="px-4 py-2 text-right font-medium w-20">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="list.loading.value"><td colspan="4" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td></tr>
            <tr v-else-if="!list.rows.value.length"><td colspan="4" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada data yang ditemukan.</td></tr>
            <tr v-for="row in list.rows.value" :key="`${row.work_unit_id}|${row.position_id}`" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs"><span class="font-mono text-secondary">{{ row.work_unit_id }}</span> — {{ row.work_unit_name }}</td>
              <td class="px-4 py-1 text-xs"><span class="font-mono text-secondary">{{ row.position_id }}</span> — {{ row.position_name }}</td>
              <td class="px-4 py-1">
                <JobdeskControl
                  :base-path="`${API_BASE}/${encodeURIComponent(row.work_unit_id)}/${encodeURIComponent(row.position_id)}`"
                  :has-jobdesk="row.has_jobdesk"
                  :can-upload="canEdit"
                  :download-name="`jobdesk-${row.position_id}-${row.work_unit_id}`"
                  @changed="list.load"
                />
              </td>
              <td class="px-4 py-1 text-right">
                <button v-if="canDelete" type="button" aria-label="Hapus pasangan" title="Hapus" class="rounded p-1.5 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 transition-colors" @click="openDelete(row)">
                  <Trash2 aria-hidden="true" class="w-4 h-4" />
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <Modal v-model:open="formOpen" title="Tambah Jabatan Bidang Kerja" size="md">
      <div class="space-y-4">
        <div v-if="formError" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ formError }}</div>
        <div class="flex flex-col gap-1">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Bidang Kerja <span class="text-red-500">*</span></span>
          <SearchSelect v-model="form.work_unit_id" :options="unitOptions" placeholder="Pilih bidang kerja aktif" />
        </div>
        <div class="flex flex-col gap-1">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Jabatan <span class="text-red-500">*</span></span>
          <SearchSelect v-model="form.position_id" :options="positionOptions" placeholder="Pilih jabatan aktif" />
        </div>
        <p class="text-xs text-muted">Job Desk khusus dapat diunggah dari tabel setelah pasangan disimpan.</p>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="formOpen = false">Batal</Button>
          <Button size="sm" :disabled="formLoading" @click="save">{{ formLoading ? 'Menyimpan...' : 'Simpan' }}</Button>
        </div>
      </template>
    </Modal>

    <Modal v-model:open="delOpen" title="Hapus Jabatan Bidang Kerja" size="sm">
      <div class="space-y-3">
        <div v-if="delError" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ delError }}</div>
        <p class="text-sm text-secondary">Hapus pasangan berikut?</p>
        <div class="rounded border border-border bg-surface-muted px-4 py-3 text-sm font-semibold text-foreground">
          {{ target?.work_unit_id }} — {{ target?.position_id }}
        </div>
        <p class="text-xs text-muted">Ditolak jika sudah dipakai data karyawan atau riwayat karier. File Job Desk khusus ikut terhapus.</p>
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
