<script setup lang="ts">
import { Pencil, Plus, Search, Trash2, X } from 'lucide-vue-next'
import { onMounted, ref, shallowRef, watch } from 'vue'

import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { usePermission } from '@/shared/composables/usePermission'
import { MENU_KEYS } from '@/shared/constants/menu-keys'

// Master Kantor Wilayah (fund.workarea). Tulis hanya ADM (aksi dari auth.menus; BFF tetap memblok).
const MENU_KEY = 'fundraising.parameter.work-area' satisfies (typeof MENU_KEYS)[number]
const BASE = '/api/fundraising/parameter/work-areas'

interface WorkAreaRow {
  work_area_id: number
  code: string | null
  name: string | null
}

interface ListResponse {
  rows: WorkAreaRow[]
  pagination: { page: number; page_size: number; total: number; total_pages: number }
}

const toast = useToast()
const { canAdd, canEdit, canDelete } = usePermission(MENU_KEY)

const rows = ref<WorkAreaRow[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const totalPages = shallowRef(1)
const totalRec = shallowRef(0)
const pageSize = shallowRef(25)
const searchInput = shallowRef('')

let searchTimer: ReturnType<typeof setTimeout> | null = null
watch(searchInput, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => { page.value = 1; void loadData() }, 300)
})

async function loadData() {
  loading.value = true
  errorMsg.value = null
  try {
    const res = await api.get<ListResponse>(BASE, {
      page: page.value,
      page_size: pageSize.value,
      search: searchInput.value.trim() || undefined,
    })
    rows.value = res.rows
    totalPages.value = res.pagination.total_pages || 1
    totalRec.value = res.pagination.total
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data'
    rows.value = []
    toast.error(errorMsg.value)
  } finally {
    loading.value = false
  }
}

function prevPage() { if (page.value > 1) { page.value--; void loadData() } }
function nextPage() { if (page.value < totalPages.value) { page.value++; void loadData() } }
function changePageSize(s: number) { pageSize.value = s; page.value = 1; void loadData() }

type ModalMode = 'create' | 'edit' | 'delete'
const modalMode = shallowRef<ModalMode>('create')
const modalOpen = shallowRef(false)
const modalLoading = shallowRef(false)
const modalError = shallowRef<string | null>(null)
const selectedRow = ref<WorkAreaRow | null>(null)
const nameInput = shallowRef('')

function openCreate() {
  nameInput.value = ''
  selectedRow.value = null
  modalMode.value = 'create'
  modalError.value = null
  modalOpen.value = true
}

function openEdit(row: WorkAreaRow) {
  selectedRow.value = row
  nameInput.value = row.name ?? ''
  modalMode.value = 'edit'
  modalError.value = null
  modalOpen.value = true
}

function openDelete(row: WorkAreaRow) {
  selectedRow.value = row
  modalMode.value = 'delete'
  modalError.value = null
  modalOpen.value = true
}

function closeModal() { modalOpen.value = false }

async function saveForm() {
  const name = nameInput.value.trim()
  if (!name) { modalError.value = 'Nama Kantor Wilayah harus diisi'; return }
  modalLoading.value = true
  modalError.value = null
  try {
    if (modalMode.value === 'create') {
      await api.post(BASE, { name })
      toast.success('Kantor wilayah berhasil ditambahkan.')
    } else if (selectedRow.value) {
      await api.put(`${BASE}/${selectedRow.value.work_area_id}`, { name })
      toast.success('Kantor wilayah berhasil diperbarui.')
    }
    closeModal()
    await loadData()
  } catch (e) {
    modalError.value = e instanceof ApiError ? e.message : 'Gagal menyimpan data.'
    toast.error(modalError.value)
  } finally {
    modalLoading.value = false
  }
}

async function confirmDelete() {
  if (!selectedRow.value) return
  modalLoading.value = true
  modalError.value = null
  try {
    await api.delete(`${BASE}/${selectedRow.value.work_area_id}`)
    toast.success('Kantor wilayah berhasil dihapus.')
    closeModal()
    await loadData()
  } catch (e) {
    // 409 IN_USE: pesan dari server ("... telah digunakan oleh data donatur individu")
    modalError.value = e instanceof ApiError ? e.message : 'Gagal menghapus data.'
    toast.error(modalError.value)
  } finally {
    modalLoading.value = false
  }
}

onMounted(() => { void loadData() })
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Kantor Wilayah Bank Mandiri" subtitle="Parameter wilayah kerja donatur individu">
      <template #actions>
        <Button v-if="canAdd" size="sm" class="gap-1.5 h-8 text-xs" @click="openCreate">
          <Plus class="w-3.5 h-3.5" />
          Tambah
        </Button>
      </template>
    </PageHeader>

    <div v-if="errorMsg" class="rounded-lg border border-red-200 bg-red-50 dark:bg-red-900/10 dark:border-red-800 px-4 py-3 text-sm text-red-700 dark:text-red-400">
      {{ errorMsg }}
    </div>

    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <!-- Toolbar -->
      <div class="px-4 py-2.5 border-b border-border flex items-center gap-3">
        <div class="relative flex-1 max-w-xs">
          <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted-foreground" />
          <Input v-model="searchInput" size="sm" class="w-full pl-8" type="text" placeholder="Cari nama..." />
          <button v-if="searchInput" aria-label="Hapus pencarian" class="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground" @click="searchInput = ''">
            <X aria-hidden="true" class="w-3 h-3" />
          </button>
        </div>
      </div>

      <!-- Pagination (di atas tabel) -->
      <div class="px-4 py-2 border-b border-border flex items-center justify-between">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="totalRec > 0">
            Showing {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, totalRec) }} of {{ totalRec }} records
          </template>
          <template v-else>Tidak ada data</template>
        </span>
        <TablePagination
          :page="page" :total-pages="totalPages" :page-size="pageSize"
          @prev="prevPage" @next="nextPage" @update:page-size="changePageSize"
        />
      </div>

      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-xs font-semibold text-secondary dark:text-muted bg-surface-muted dark:bg-surface-muted/50 border-b border-border">
            <tr>
              <th class="px-4 py-2 text-left font-medium w-32">Kode</th>
              <th class="px-4 py-2 text-left font-medium">Nama Kantor Wilayah</th>
              <th v-if="canEdit || canDelete" class="px-4 py-2 text-right font-medium w-24">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading">
              <td colspan="3" class="px-4 py-8 text-center text-muted-foreground text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="rows.length === 0">
              <td colspan="3" class="px-4 py-8 text-center text-muted-foreground text-xs italic">Belum ada data kantor wilayah.</td>
            </tr>
            <tr v-for="row in rows" :key="row.work_area_id" class="hover:bg-background/60">
              <td class="px-4 py-1.5 font-mono text-xs">{{ row.code || '—' }}</td>
              <td class="px-4 py-1.5 font-medium">{{ row.name || '—' }}</td>
              <td v-if="canEdit || canDelete" class="px-4 py-1.5">
                <div class="flex items-center justify-end gap-0.5">
                  <button v-if="canEdit" aria-label="Ubah" title="Ubah" class="p-1.5 rounded hover:bg-muted text-muted-foreground hover:text-blue-600 dark:hover:text-blue-400 transition-colors" @click="openEdit(row)">
                    <Pencil aria-hidden="true" class="w-3.5 h-3.5" />
                  </button>
                  <button v-if="canDelete" aria-label="Hapus" title="Hapus" class="p-1.5 rounded hover:bg-red-50 dark:hover:bg-red-500/15 text-muted-foreground hover:text-red-600 dark:hover:text-red-400 transition-colors" @click="openDelete(row)">
                    <Trash2 aria-hidden="true" class="w-3.5 h-3.5" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Tambah / Ubah -->
    <Modal v-if="modalOpen && (modalMode === 'create' || modalMode === 'edit')" max-width="max-w-sm" @close="closeModal">
      <template #header>
        <h2 class="text-base font-semibold">{{ modalMode === 'create' ? 'Tambah Kantor Wilayah' : 'Ubah Kantor Wilayah' }}</h2>
      </template>
      <div class="space-y-3">
        <div v-if="modalError" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ modalError }}</div>
        <div>
          <label for="work-area-name" class="block text-xs font-medium mb-1">Nama Kantor Wilayah <span class="text-red-500">*</span></label>
          <Input id="work-area-name" v-model="nameInput" size="sm" class="w-full" type="text" maxlength="100" @keyup.enter="saveForm" />
        </div>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="closeModal">Batal</Button>
          <Button size="sm" :disabled="modalLoading" @click="saveForm">
            {{ modalLoading ? 'Menyimpan...' : 'Simpan' }}
          </Button>
        </div>
      </template>
    </Modal>

    <!-- Hapus -->
    <Modal v-if="modalOpen && modalMode === 'delete'" max-width="max-w-sm" @close="closeModal">
      <template #header>
        <h2 class="text-base font-semibold text-red-600 dark:text-red-400">Hapus Kantor Wilayah</h2>
      </template>
      <div class="space-y-3">
        <div v-if="modalError" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ modalError }}</div>
        <p class="text-sm text-muted-foreground">Data berikut akan dihapus permanen:</p>
        <div class="rounded border border-border bg-muted/30 px-4 py-3 text-sm font-semibold">{{ selectedRow?.name }}</div>
        <p class="text-xs text-red-600 dark:text-red-400 font-medium">Tindakan ini tidak dapat dibatalkan.</p>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="closeModal">Batal</Button>
          <Button variant="destructive" size="sm" :disabled="modalLoading" @click="confirmDelete">
            {{ modalLoading ? 'Menghapus...' : 'Hapus' }}
          </Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
