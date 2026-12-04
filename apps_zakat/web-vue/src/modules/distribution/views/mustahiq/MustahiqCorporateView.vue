<script setup lang="ts">
import { CheckCircle2, Pencil, Plus, Search, Trash2, X, XCircle } from 'lucide-vue-next'
import { onMounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'

import Button from '@/shared/components/Button.vue'
import Modal from '@/shared/components/Modal.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

interface MustahiqRow {
  mustahiq_id: number
  no_mustahiq: string | null
  name: string | null
  address: string | null
  city: string | null
  phone_number: string | null
  cp_name: string | null
  cp_mobile_number: string | null
  status: string | null
}

type SearchCriteria = 'all' | 'id' | 'name' | 'address' | 'city' | 'cp_name' | 'cp_phone'
const CRITERIA_OPTIONS: { value: SearchCriteria; label: string }[] = [
  { value: 'all',      label: 'Semua kolom' },
  { value: 'id',       label: 'ID Mustahiq' },
  { value: 'name',     label: 'Nama Mustahiq' },
  { value: 'address',  label: 'Alamat' },
  { value: 'city',     label: 'Kota/Kab' },
  { value: 'cp_name',  label: 'Nama CP' },
  { value: 'cp_phone', label: 'No. HP CP' },
]

interface Pagination { page: number; page_size: number; total: number; total_pages: number }
interface ListResponse { rows: MustahiqRow[]; pagination: Pagination }

const router = useRouter()
const toast  = useToast()

const rows       = ref<MustahiqRow[]>([])
const loading    = shallowRef(false)
const errorMsg   = shallowRef<string | null>(null)
const page       = shallowRef(1)
const totalPages = shallowRef(1)
const totalRec   = shallowRef(0)
const pageSize   = shallowRef(25)
const searchInput = ref('')
const criteria    = shallowRef<SearchCriteria>('all')

let searchTimer: ReturnType<typeof setTimeout> | null = null
watch(searchInput, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => { page.value = 1; loadData() }, 300)
})
watch(criteria, () => {
  if (searchInput.value.trim()) { page.value = 1; loadData() }
})

async function loadData() {
  loading.value = true
  errorMsg.value = null
  try {
    const params = new URLSearchParams({ page: String(page.value), page_size: String(pageSize.value) })
    if (searchInput.value.trim()) {
      params.set('search', searchInput.value.trim())
      params.set('criteria', criteria.value)
    }
    const res = await api.get<ListResponse>(`/api/distribution/mustahiq/corporate?${params}`)
    rows.value       = res.rows
    totalPages.value = res.pagination.total_pages || 1
    totalRec.value   = res.pagination.total
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data'
    rows.value = []
  } finally {
    loading.value = false
  }
}

function prevPage() { if (page.value > 1) { page.value--; loadData() } }
function nextPage() { if (page.value < totalPages.value) { page.value++; loadData() } }
function changePageSize(s: number) { pageSize.value = s; page.value = 1; loadData() }

function goCreate() { router.push({ name: 'distribution-mustahiq-corporate-create' }) }
function goEdit(row: MustahiqRow) {
  router.push({ name: 'distribution-mustahiq-corporate-edit', params: { id: row.mustahiq_id } })
}
function goDetail(row: MustahiqRow) {
  router.push({ name: 'distribution-mustahiq-corporate-detail', params: { id: row.mustahiq_id } })
}

// ── Delete & Status modals ────────────────────────────────────────────────────

type ModalMode = 'delete' | 'status'
const modalMode    = shallowRef<ModalMode>('delete')
const modalOpen    = shallowRef(false)
const modalLoading = shallowRef(false)
const modalError   = shallowRef<string | null>(null)
const selectedRow  = ref<MustahiqRow | null>(null)
const pendingStatus = shallowRef<'A' | 'N'>('A')

function closeModal() { modalOpen.value = false }

function openDelete(row: MustahiqRow) {
  selectedRow.value = row; modalMode.value = 'delete'; modalError.value = null; modalOpen.value = true
}
function openStatus(row: MustahiqRow, s: 'A' | 'N') {
  selectedRow.value = row; pendingStatus.value = s; modalMode.value = 'status'; modalError.value = null; modalOpen.value = true
}

async function confirmDelete() {
  if (!selectedRow.value) return
  modalLoading.value = true; modalError.value = null
  try {
    await api.delete(`/api/distribution/mustahiq/corporate/${selectedRow.value.mustahiq_id}`)
    toast.success('Mustahiq lembaga berhasil dihapus.')
    closeModal(); loadData()
  } catch (e) {
    modalError.value = e instanceof ApiError ? e.message : 'Gagal menghapus data.'
    toast.error(modalError.value)
  } finally { modalLoading.value = false }
}

async function confirmStatus() {
  if (!selectedRow.value) return
  modalLoading.value = true; modalError.value = null
  try {
    await api.put(`/api/distribution/mustahiq/corporate/${selectedRow.value.mustahiq_id}/status`, { status: pendingStatus.value })
    toast.success(`Mustahiq berhasil ${pendingStatus.value === 'A' ? 'diaktifkan' : 'dinonaktifkan'}.`)
    closeModal(); loadData()
  } catch (e) {
    modalError.value = e instanceof ApiError ? e.message : 'Gagal mengubah status.'
    toast.error(modalError.value)
  } finally { modalLoading.value = false }
}

onMounted(loadData)
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Mustahiq Lembaga" subtitle="Data penerima manfaat — organisasi / institusi">
      <template #actions>
        <Button size="sm" class="gap-1.5 h-8 text-xs" @click="goCreate">
          <Plus class="w-3.5 h-3.5" /> Tambah
        </Button>
      </template>
    </PageHeader>

    <div v-if="errorMsg" class="rounded-lg border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-4 py-3 text-sm text-red-700 dark:text-red-300">{{ errorMsg }}</div>

    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border flex items-center gap-3">
        <select
          v-model="criteria"
          aria-label="Kriteria pencarian"
          class="h-8 rounded px-2 text-xs border border-border bg-background focus:outline-none focus:ring-1 focus:ring-ring"
        >
          <option v-for="o in CRITERIA_OPTIONS" :key="o.value" :value="o.value">{{ o.label }}</option>
        </select>
        <div class="relative flex-1 max-w-xs">
          <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted-foreground" />
          <input v-model="searchInput" type="text" :placeholder="criteria === 'id' ? 'Masukkan ID mustahiq...' : 'Kata kunci...'"
            class="w-full h-8 pl-8 pr-8 text-xs border border-border rounded bg-background focus:outline-none focus:ring-1 focus:ring-ring" />
          <button aria-label="Hapus pencarian" v-if="searchInput" class="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground" @click="searchInput = ''">
            <X aria-hidden="true" class="w-3 h-3" />
          </button>
        </div>
      </div>

      <div class="px-4 py-2 border-b border-border flex items-center justify-between">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="totalRec > 0">{{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, totalRec) }} dari {{ totalRec }} mustahiq lembaga</template>
          <template v-else>Tidak ada data</template>
        </span>
        <TablePagination :page="page" :total-pages="totalPages" :total="totalRec" :page-size="pageSize"
          @prev="prevPage" @next="nextPage" @update:page-size="changePageSize" />
      </div>

      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-xs font-semibold text-secondary dark:text-muted bg-surface-muted dark:bg-surface-muted/50 border-b border-border">
            <tr>
              <th class="px-4 py-2 text-left font-medium w-24">ID</th>
              <th class="px-4 py-2 text-left font-medium w-32">No. Mustahiq</th>
              <th class="px-4 py-2 text-left font-medium">Nama Lembaga</th>
              <th class="px-4 py-2 text-left font-medium">Alamat</th>
              <th class="px-4 py-2 text-left font-medium w-36">Kota/Kab</th>
              <th class="px-4 py-2 text-left font-medium w-40">Nama CP</th>
              <th class="px-4 py-2 text-left font-medium w-36">No. HP CP</th>
              <th class="px-4 py-2 text-center font-medium w-24">Status</th>
              <th class="px-4 py-2 text-right font-medium w-40">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading"><td colspan="9" class="px-4 py-8 text-center text-muted-foreground text-xs">Memuat...</td></tr>
            <tr v-else-if="rows.length === 0"><td colspan="9" class="px-4 py-8 text-center text-muted-foreground text-xs italic">Belum ada data mustahiq lembaga.</td></tr>
            <tr v-for="row in rows" :key="row.mustahiq_id" class="hover:bg-background/60">
              <td class="px-4 py-2 font-mono text-xs tabular-nums">{{ row.mustahiq_id }}</td>
              <td class="px-4 py-2 font-mono text-xs text-muted-foreground">{{ row.no_mustahiq || '—' }}</td>
              <td class="px-4 py-2 font-medium">{{ row.name || '—' }}</td>
              <td class="px-4 py-2 text-xs text-muted-foreground truncate max-w-xs">{{ row.address || '—' }}</td>
              <td class="px-4 py-2 text-xs">{{ row.city || '—' }}</td>
              <td class="px-4 py-2 text-xs">{{ row.cp_name || '—' }}</td>
              <td class="px-4 py-2 text-xs">{{ row.cp_mobile_number || '—' }}</td>
              <td class="px-4 py-2 text-center">
                <span class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold"
                  :class="row.status === 'A' ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300' : 'bg-surface-muted text-muted'">
                  {{ row.status === 'A' ? 'Aktif' : 'NonAktif' }}
                </span>
              </td>
              <td class="px-4 py-2">
                <div class="flex items-center justify-end gap-0.5">
                  <button class="px-1.5 py-1 rounded hover:bg-muted text-muted-foreground hover:text-foreground transition-colors text-2xs font-medium" @click="goDetail(row)">Detail</button>
                  <button aria-label="Ubah" class="p-1.5 rounded hover:bg-muted text-muted-foreground hover:text-blue-600 dark:hover:text-blue-400 transition-colors" title="Ubah" @click="goEdit(row)"><Pencil aria-hidden="true" class="w-3.5 h-3.5" /></button>
                  <button aria-label="NonAktifkan" v-if="row.status === 'A'" class="p-1.5 rounded hover:bg-amber-50 dark:hover:bg-amber-500/15 text-muted-foreground hover:text-amber-600 dark:hover:text-amber-400 transition-colors" title="NonAktifkan" @click="openStatus(row, 'N')"><XCircle aria-hidden="true" class="w-3.5 h-3.5" /></button>
                  <button aria-label="Aktifkan" v-else class="p-1.5 rounded hover:bg-emerald-50 dark:hover:bg-emerald-500/15 text-muted-foreground hover:text-emerald-600 dark:hover:text-emerald-400 transition-colors" title="Aktifkan" @click="openStatus(row, 'A')"><CheckCircle2 aria-hidden="true" class="w-3.5 h-3.5" /></button>
                  <button aria-label="Hapus" class="p-1.5 rounded hover:bg-red-50 dark:hover:bg-red-500/15 text-muted-foreground hover:text-red-600 dark:hover:text-red-400 transition-colors" title="Hapus" @click="openDelete(row)"><Trash2 aria-hidden="true" class="w-3.5 h-3.5" /></button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Delete Modal -->
    <Modal v-if="modalOpen && modalMode === 'delete'" max-width="max-w-md" @close="closeModal">
      <template #header><h2 class="text-base font-semibold text-red-600 dark:text-red-400">Hapus Mustahiq Lembaga</h2></template>
      <div class="space-y-3">
        <div v-if="modalError" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ modalError }}</div>
        <p class="text-sm text-muted-foreground">Data berikut akan dihapus permanen, termasuk rekening banknya. Mustahiq yang sudah dipakai di transaksi, proposal, atau program tidak dapat dihapus. Nonaktifkan saja.</p>
        <div class="rounded border border-border bg-muted/30 px-4 py-3 text-sm space-y-1">
          <p class="font-semibold">{{ selectedRow?.name }}</p>
          <p class="text-xs text-muted-foreground">No: {{ selectedRow?.no_mustahiq || '—' }}</p>
          <p class="text-xs text-muted-foreground">Alamat: {{ selectedRow?.address || '—' }}</p>
          <p class="text-xs text-muted-foreground">Kota/Kab: {{ selectedRow?.city || '—' }}</p>
          <p class="text-xs text-muted-foreground">Telepon: {{ selectedRow?.phone_number || '—' }}</p>
        </div>
        <p class="text-xs text-red-600 dark:text-red-400 font-medium">Tindakan ini tidak dapat dibatalkan.</p>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="closeModal">Batal</Button>
          <Button variant="destructive" size="sm" :disabled="modalLoading" @click="confirmDelete">{{ modalLoading ? 'Menghapus...' : 'Hapus' }}</Button>
        </div>
      </template>
    </Modal>

    <!-- Status Modal -->
    <Modal v-if="modalOpen && modalMode === 'status'" max-width="max-w-sm" @close="closeModal">
      <template #header><h2 class="text-base font-semibold">{{ pendingStatus === 'N' ? 'NonAktifkan' : 'Aktifkan' }} Mustahiq</h2></template>
      <div class="space-y-3">
        <div v-if="modalError" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ modalError }}</div>
        <div class="rounded border border-border bg-muted/30 px-4 py-3 text-sm">
          <p class="font-semibold">{{ selectedRow?.name }}</p>
          <p class="text-xs text-muted-foreground">No: {{ selectedRow?.no_mustahiq || '—' }}</p>
        </div>
        <p class="text-sm">Apakah Anda yakin ingin <strong>{{ pendingStatus === 'N' ? 'menonaktifkan' : 'mengaktifkan kembali' }}</strong> mustahiq ini?</p>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="closeModal">Batal</Button>
          <Button size="sm" :disabled="modalLoading" @click="confirmStatus">{{ modalLoading ? 'Memproses...' : (pendingStatus === 'N' ? 'NonAktifkan' : 'Aktifkan') }}</Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
