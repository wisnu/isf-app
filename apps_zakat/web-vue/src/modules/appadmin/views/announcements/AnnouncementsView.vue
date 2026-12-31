<script setup lang="ts">
import { Eye, EyeOff, Pencil, Plus, Search, Trash2 } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef, watch } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import AnnouncementFormModal from '@/modules/appadmin/views/announcements/components/AnnouncementFormModal.vue'
import type {
  AnnouncementDetail,
  AnnouncementLevel,
  AnnouncementListItem,
  AnnouncementListResponse,
  AnnouncementPayload,
  AnnouncementState,
  RoleOption,
} from '@/modules/appadmin/types/announcement'
import { LEVEL_LABEL, STATE_LABEL } from '@/modules/appadmin/types/announcement'
import { ApiError, api } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'

const MENU_KEY = 'appadmin.announcement'
const BASE = '/api/appadmin/announcements'

const toast = useToast()
const auth = useAuthStore()

const can = (action: string) => (auth.menuActions[MENU_KEY] ?? []).includes(action)
const canCreate = computed(() => can('tambah'))
const canEdit = computed(() => can('edit'))
const canDelete = computed(() => can('hapus'))

const rows = ref<AnnouncementListItem[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const totalPages = shallowRef(1)
const totalRec = shallowRef(0)
const keyword = shallowRef('')
const stateFilter = shallowRef<AnnouncementState | ''>('')
const levelFilter = shallowRef<AnnouncementLevel | ''>('')

const roles = ref<RoleOption[]>([])
const showForm = shallowRef(false)
const editing = ref<AnnouncementDetail | null>(null)
const saving = shallowRef(false)
const loadingDetail = shallowRef(false)

const deleteTarget = ref<AnnouncementListItem | null>(null)
const deleting = shallowRef(false)
const togglingId = shallowRef<number | null>(null)

const LEVEL_CLASS: Record<AnnouncementLevel, string> = {
  info: 'bg-blue-50 dark:bg-blue-500/15 text-blue-700 dark:text-blue-300',
  warning: 'bg-amber-50 dark:bg-amber-500/15 text-amber-700 dark:text-amber-300',
  critical: 'bg-red-50 dark:bg-red-500/15 text-red-700 dark:text-red-300',
}
const STATE_CLASS: Record<AnnouncementState, string> = {
  live: 'bg-green-50 dark:bg-green-500/15 text-green-700 dark:text-green-300',
  scheduled: 'bg-blue-50 dark:bg-blue-500/15 text-blue-700 dark:text-blue-300',
  expired: 'bg-surface-100 text-muted',
  inactive: 'bg-red-50 dark:bg-red-500/15 text-red-600 dark:text-red-400',
}

async function loadData() {
  loading.value = true
  errorMsg.value = null
  try {
    const res = await api.get<AnnouncementListResponse>(BASE, {
      page: page.value,
      limit: pageSize.value,
      keyword: keyword.value.trim(),
      state: stateFilter.value,
      level: levelFilter.value,
    })
    rows.value = res.rows
    totalRec.value = res.pagination.total
    totalPages.value = res.pagination.total_pages
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat pengumuman'
  } finally {
    loading.value = false
  }
}

let searchTimer: ReturnType<typeof setTimeout> | null = null
watch(keyword, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => { page.value = 1; void loadData() }, 300)
})
watch([stateFilter, levelFilter], () => { page.value = 1; void loadData() })

async function ensureRoles() {
  if (roles.value.length) return
  try {
    roles.value = await api.get<RoleOption[]>(`${BASE}/lookup/roles`)
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat daftar role')
  }
}

async function openCreate() {
  editing.value = null
  await ensureRoles()
  showForm.value = true
}

async function openEdit(row: AnnouncementListItem) {
  loadingDetail.value = true
  try {
    const [detail] = await Promise.all([api.get<AnnouncementDetail>(`${BASE}/${row.id}`), ensureRoles()])
    editing.value = detail
    showForm.value = true
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat detail pengumuman')
  } finally {
    loadingDetail.value = false
  }
}

async function save(payload: AnnouncementPayload) {
  saving.value = true
  try {
    if (editing.value) {
      await api.put(`${BASE}/${editing.value.id}`, payload)
      toast.success('Pengumuman berhasil diperbarui')
    } else {
      await api.post(BASE, payload)
      toast.success('Pengumuman berhasil dibuat')
    }
    showForm.value = false
    await loadData()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal menyimpan pengumuman')
  } finally {
    saving.value = false
  }
}

async function toggleActive(row: AnnouncementListItem) {
  togglingId.value = row.id
  try {
    await api.patch(`${BASE}/${row.id}/status`, { is_active: !row.is_active })
    toast.success(row.is_active ? 'Pengumuman dinonaktifkan' : 'Pengumuman diaktifkan')
    await loadData()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengubah status pengumuman')
  } finally {
    togglingId.value = null
  }
}

async function confirmDelete() {
  if (!deleteTarget.value) return
  deleting.value = true
  try {
    await api.delete(`${BASE}/${deleteTarget.value.id}`)
    toast.success('Pengumuman dihapus')
    deleteTarget.value = null
    if (rows.value.length === 1 && page.value > 1) page.value--
    await loadData()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal menghapus pengumuman')
  } finally {
    deleting.value = false
  }
}

function period(row: AnnouncementListItem): string {
  return `${dmy(row.start_date)} s/d ${row.end_date ? dmy(row.end_date) : 'tanpa batas'}`
}

onMounted(loadData)
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Pengumuman" subtitle="Pesan yang tampil sekali kepada user setelah login">
      <template #actions>
        <Button v-if="canCreate" size="sm" data-guide="announcements.add" @click="openCreate">
          <Plus aria-hidden="true" class="h-3.5 w-3.5" />
          Tambah Pengumuman
        </Button>
      </template>
    </PageHeader>

    <div
      v-if="errorMsg"
      class="rounded border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-500/30 dark:bg-red-500/15 dark:text-red-300"
    >
      {{ errorMsg }}
    </div>

    <div class="overflow-hidden rounded border border-border bg-surface">
      <!-- Toolbar -->
      <div class="flex flex-wrap items-center gap-2 rounded-t border-b border-border bg-surface px-4 py-3" data-guide="announcements.filters">
        <div class="relative min-w-[180px] flex-1">
          <Search aria-hidden="true" class="absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted" />
          <Input v-model="keyword" size="sm" class="w-full pl-8" placeholder="Cari judul / isi..." />
        </div>
        <Select v-model="stateFilter" size="sm">
          <option value="">Semua Status</option>
          <option value="live">{{ STATE_LABEL.live }}</option>
          <option value="scheduled">{{ STATE_LABEL.scheduled }}</option>
          <option value="expired">{{ STATE_LABEL.expired }}</option>
          <option value="inactive">{{ STATE_LABEL.inactive }}</option>
        </Select>
        <Select v-model="levelFilter" size="sm">
          <option value="">Semua Level</option>
          <option value="info">{{ LEVEL_LABEL.info }}</option>
          <option value="warning">{{ LEVEL_LABEL.warning }}</option>
          <option value="critical">{{ LEVEL_LABEL.critical }}</option>
        </Select>
      </div>

      <!-- Pagination (di atas tabel) -->
      <div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-2 border-b border-border bg-surface px-4 py-2">
        <span class="text-xs tabular-nums text-muted">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="totalRec > 0">
            Showing {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, totalRec) }} of {{ totalRec }} records
          </template>
          <template v-else>Tidak ada data</template>
        </span>
        <TablePagination
          :page="page"
          :total-pages="totalPages"
          :total="totalRec"
          :page-size="pageSize"
          :page-size-options="[25, 50, 100]"
          @prev="() => { if (page > 1) { page--; loadData() } }"
          @next="() => { if (page < totalPages) { page++; loadData() } }"
          @update:page-size="(s) => { pageSize = s; page = 1; loadData() }"
        />
      </div>

      <div class="overflow-x-auto" data-guide="announcements.table">
        <table v-stack-mobile class="data-table">
          <thead>
            <tr>
              <th>Judul</th>
              <th>Level</th>
              <th>Target</th>
              <th>Periode</th>
              <th>Status</th>
              <th class="text-center">Dibaca</th>
              <th class="col-actions">Aksi</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td colspan="7" class="py-8 text-center text-muted">Memuat data...</td>
            </tr>
            <tr v-else-if="rows.length === 0">
              <td colspan="7" class="py-8 text-center text-muted">Belum ada pengumuman</td>
            </tr>
            <tr v-for="(row, idx) in rows" :key="row.id">
              <td class="cell-text font-medium">{{ row.title }}</td>
              <td>
                <span :class="LEVEL_CLASS[row.level]" class="inline-flex items-center rounded-full px-2 py-0.5 text-2xs font-medium">
                  {{ LEVEL_LABEL[row.level] }}
                </span>
              </td>
              <td>
                <span v-if="row.target_type === 'all'" class="text-xs">Semua user</span>
                <div v-else class="flex flex-wrap gap-1">
                  <span
                    v-for="rid in row.role_ids"
                    :key="rid"
                    class="inline-flex rounded bg-surface-100 px-1.5 py-0.5 font-mono text-2xs"
                  >{{ rid }}</span>
                </div>
              </td>
              <td class="whitespace-nowrap text-xs">{{ period(row) }}</td>
              <td>
                <span :class="STATE_CLASS[row.state]" class="inline-flex items-center rounded-full px-2 py-0.5 text-2xs font-medium">
                  {{ STATE_LABEL[row.state] }}
                </span>
              </td>
              <td class="text-center tabular-nums">{{ row.read_count }}</td>
              <td>
                <div class="flex items-center gap-1" :data-guide="idx === 0 ? 'announcements.row-actions' : undefined">
                  <button
                    v-if="canEdit"
                    aria-label="Ubah"
                    title="Ubah"
                    :disabled="loadingDetail"
                    class="rounded border border-border p-1 text-muted transition hover:border-primary hover:text-primary disabled:opacity-50"
                    @click="openEdit(row)"
                  >
                    <Pencil aria-hidden="true" class="h-3.5 w-3.5" />
                  </button>
                  <button
                    v-if="canEdit"
                    :aria-label="row.is_active ? 'Nonaktifkan' : 'Aktifkan'"
                    :title="row.is_active ? 'Nonaktifkan' : 'Aktifkan'"
                    :disabled="togglingId === row.id"
                    class="rounded border border-border p-1 text-muted transition hover:border-primary hover:text-primary disabled:opacity-50"
                    @click="toggleActive(row)"
                  >
                    <EyeOff v-if="row.is_active" aria-hidden="true" class="h-3.5 w-3.5" />
                    <Eye v-else aria-hidden="true" class="h-3.5 w-3.5" />
                  </button>
                  <button
                    v-if="canDelete"
                    aria-label="Hapus"
                    title="Hapus"
                    class="rounded border border-border p-1 text-muted transition hover:border-red-400 hover:text-red-500"
                    @click="deleteTarget = row"
                  >
                    <Trash2 aria-hidden="true" class="h-3.5 w-3.5" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <AnnouncementFormModal
      v-if="showForm"
      :initial="editing"
      :roles="roles"
      :saving="saving"
      @close="showForm = false"
      @save="save"
    />

    <Modal v-if="deleteTarget" size="sm" @close="deleteTarget = null">
      <template #header>
        <h2 class="text-base font-semibold">Hapus Pengumuman</h2>
      </template>
      <p class="text-sm">
        Hapus permanen pengumuman <strong class="break-words">{{ deleteTarget.title }}</strong>?
        Catatan "sudah dibaca" ikut terhapus. Untuk menyembunyikan tanpa menghapus, gunakan Nonaktifkan.
      </p>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" :disabled="deleting" @click="deleteTarget = null">Batal</Button>
          <Button variant="destructive" :disabled="deleting" @click="confirmDelete">
            {{ deleting ? 'Menghapus...' : 'Hapus' }}
          </Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
