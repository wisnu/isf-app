<script setup lang="ts">
import { CalendarDays, Pencil, Plus, Search, Trash2, X } from 'lucide-vue-next'
import { onBeforeUnmount, onMounted, reactive, ref, shallowRef, watch } from 'vue'

import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Modal from '@/shared/components/Modal.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import Input from '@/shared/components/Input.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { useAuthStore } from '@/app/stores/auth.store'
import { defaultPeriod, dmy } from '@/shared/utils/date'
import { formatIdr } from '@/shared/utils/format'

// ── Types ─────────────────────────────────────────────────────────────────────

interface ProgramRow {
  program_id: number
  mustahiq_id: number
  mustahiq_name: string | null
  product_id: number
  product_name: string | null
  program_detail_name: string | null
  distribution_amount: number | null
  date_start: string | null
  date_end: string | null
  proposal_id: number | null
  branch_code: string | null
  ashnaf: string | null
}

interface ProgramDetail extends ProgramRow {
  proposal_no: string | null
}

interface Pagination {
  page: number
  page_size: number
  total: number
  total_pages: number
}

interface LookupItem { value: string; label: string }

// ── State ─────────────────────────────────────────────────────────────────────

const toast = useToast()
const auth  = useAuthStore()

const rows        = ref<ProgramRow[]>([])
const loading     = shallowRef(false)
const errorMsg    = shallowRef<string | null>(null)
const page        = shallowRef(1)
const totalPages  = shallowRef(1)
const totalRec    = shallowRef(0)
const pageSize    = shallowRef(25)

// filter
const initialPeriod = defaultPeriod()
const filterDateFrom  = ref(initialPeriod.date_from)
const filterDateTo    = ref(initialPeriod.date_to)
const filterProductId = ref('')
const filterSearch    = ref('')

// Lookups
const productOptions  = ref<LookupItem[]>([])
const mustahiqOptions = ref<LookupItem[]>([])
let mustahiqTimer: ReturnType<typeof setTimeout> | null = null

// ── Lookups load ──────────────────────────────────────────────────────────────

async function loadProductLookup() {
  try {
    const res = await api.get<{ data: { product_id: number; product_name: string | null }[] }>(
      '/api/distribution/regular-program/lookup/products'
    )
    productOptions.value = res.data.map(p => ({ value: String(p.product_id), label: p.product_name ?? '' }))
  } catch { /* non-critical */ }
}

async function loadMustahiqLookup(search?: string) {
  try {
    const q = search?.trim() ? `?search=${encodeURIComponent(search.trim())}` : ''
    const res = await api.get<{ data: { mustahiq_id: number; mustahiq_name: string | null }[] }>(
      `/api/distribution/regular-program/lookup/mustahiq${q}`
    )
    mustahiqOptions.value = res.data.map(m => ({ value: String(m.mustahiq_id), label: m.mustahiq_name ?? '' }))
  } catch { /* non-critical */ }
}

// ── List ──────────────────────────────────────────────────────────────────────

let requestId = 0
let searchTimer: ReturnType<typeof setTimeout> | null = null

async function loadData() {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = null
  const currentRequest = ++requestId
  loading.value = true
  rows.value = []
  errorMsg.value = null
  try {
    const params = new URLSearchParams({ page: String(page.value), page_size: String(pageSize.value) })
    if (filterDateFrom.value) params.set('date_from', filterDateFrom.value)
    if (filterDateTo.value)   params.set('date_to',   filterDateTo.value)
    if (filterProductId.value) params.set('product_id', filterProductId.value)
    if (filterSearch.value.trim()) params.set('search', filterSearch.value.trim())

    const res = await api.get<{ rows: ProgramRow[]; pagination: Pagination }>(
      `/api/distribution/regular-program?${params}`
    )
    if (currentRequest !== requestId) return
    rows.value       = res.rows
    totalPages.value = res.pagination.total_pages || 1
    totalRec.value   = res.pagination.total
    toast.success('Data berhasil dimuat.')
  } catch (e) {
    if (currentRequest !== requestId) return
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data'
    totalRec.value = 0
    totalPages.value = 1
    page.value = 1
    toast.error(errorMsg.value)
  } finally {
    if (currentRequest === requestId) loading.value = false
  }
}

watch([filterDateFrom, filterDateTo, filterProductId, filterSearch], ([dateFrom, dateTo, productId], [previousFrom, previousTo, previousProductId]) => {
  page.value = 1
  if (searchTimer) clearTimeout(searchTimer)
  if (dateFrom !== previousFrom || dateTo !== previousTo || productId !== previousProductId) {
    loadData()
    return
  }
  // Invalidate the active request immediately, including during the search debounce.
  requestId++
  loading.value = true
  errorMsg.value = null
  rows.value = []
  searchTimer = setTimeout(loadData, 300)
})

onBeforeUnmount(() => {
  requestId++
  if (searchTimer) clearTimeout(searchTimer)
})

function prevPage() { if (page.value > 1) { page.value--; loadData() } }
function nextPage() { if (page.value < totalPages.value) { page.value++; loadData() } }
function changePageSize(s: number) { pageSize.value = s; page.value = 1; loadData() }

function clearFilters() {
  const period = defaultPeriod()
  if (filterDateFrom.value === period.date_from && filterDateTo.value === period.date_to
    && !filterProductId.value && !filterSearch.value) {
    page.value = 1
    loadData()
    return
  }
  filterDateFrom.value  = period.date_from
  filterDateTo.value    = period.date_to
  filterProductId.value = ''
  filterSearch.value    = ''
}

// ── Modal state ───────────────────────────────────────────────────────────────

type ModalMode = 'create' | 'edit' | 'detail' | 'delete'

const modalMode    = shallowRef<ModalMode>('create')
const modalOpen    = shallowRef(false)
const modalLoading = shallowRef(false)
const modalError   = shallowRef<string | null>(null)
const selectedRow  = ref<ProgramRow | null>(null)
const detailData   = ref<ProgramDetail | null>(null)

const form = reactive({
  mustahiq_id:         '',
  product_id:          '',
  program_detail_name: '',
  distribution_amount: '',
  date_start:          '',
  date_end:            '',
  proposal_id:         '' as string,
})

function resetForm() {
  form.mustahiq_id         = ''
  form.product_id          = ''
  form.program_detail_name = ''
  form.distribution_amount = ''
  form.date_start          = ''
  form.date_end            = ''
  form.proposal_id         = ''
}

function fillForm(d: ProgramDetail) {
  form.mustahiq_id         = String(d.mustahiq_id)
  form.product_id          = String(d.product_id)
  form.program_detail_name = d.program_detail_name ?? ''
  form.distribution_amount = String(d.distribution_amount ?? '')
  form.date_start          = d.date_start ?? ''
  form.date_end            = d.date_end ?? ''
  form.proposal_id         = d.proposal_id ? String(d.proposal_id) : ''
  // Ensure mustahiq appears in options
  if (d.mustahiq_id && d.mustahiq_name) {
    const key = String(d.mustahiq_id)
    if (!mustahiqOptions.value.find(o => o.value === key)) {
      mustahiqOptions.value = [{ value: key, label: d.mustahiq_name }, ...mustahiqOptions.value]
    }
  }
}

function openCreate() {
  resetForm()
  modalMode.value  = 'create'
  modalError.value = null
  modalOpen.value  = true
}

async function openEdit(row: ProgramRow) {
  selectedRow.value  = row
  modalMode.value    = 'edit'
  modalError.value   = null
  modalLoading.value = true
  modalOpen.value    = true
  try {
    const d = await api.get<ProgramDetail>(`/api/distribution/regular-program/${row.program_id}`)
    detailData.value = d
    fillForm(d)
  } catch (e) {
    modalError.value = e instanceof ApiError ? e.message : 'Gagal memuat detail'
  } finally {
    modalLoading.value = false
  }
}

async function openDetail(row: ProgramRow) {
  selectedRow.value  = row
  modalMode.value    = 'detail'
  modalError.value   = null
  modalLoading.value = true
  modalOpen.value    = true
  try {
    detailData.value = await api.get<ProgramDetail>(`/api/distribution/regular-program/${row.program_id}`)
  } catch (e) {
    modalError.value = e instanceof ApiError ? e.message : 'Gagal memuat detail'
  } finally {
    modalLoading.value = false
  }
}

function openDelete(row: ProgramRow) {
  selectedRow.value  = row
  detailData.value   = null
  modalMode.value    = 'delete'
  modalError.value   = null
  modalLoading.value = true
  modalOpen.value    = true
  api.get<ProgramDetail>(`/api/distribution/regular-program/${row.program_id}`)
    .then(d => { detailData.value = d })
    .catch(() => {})
    .finally(() => { modalLoading.value = false })
}

function closeModal() { modalOpen.value = false }

// ── Save / Delete ─────────────────────────────────────────────────────────────

function validateForm(): string | null {
  if (!form.mustahiq_id)         return 'Mustahiq wajib dipilih.'
  if (!form.product_id)          return 'Program wajib dipilih.'
  if (!form.program_detail_name.trim()) return 'Nama program detail wajib diisi.'
  const amt = Number(form.distribution_amount)
  if (!form.distribution_amount || isNaN(amt) || amt <= 0) return 'Nominal harus diisi dan > 0.'
  if (!form.date_start)          return 'Tanggal mulai wajib diisi.'
  if (!form.date_end)            return 'Tanggal selesai wajib diisi.'
  if (form.date_end < form.date_start)  return 'Tanggal selesai harus setelah tanggal mulai.'
  return null
}

async function saveForm() {
  const err = validateForm()
  if (err) { modalError.value = err; return }

  modalLoading.value = true
  modalError.value   = null
  try {
    const payload: Record<string, unknown> = {
      mustahiq_id:         Number(form.mustahiq_id),
      product_id:          Number(form.product_id),
      program_detail_name: form.program_detail_name.trim(),
      distribution_amount: Number(form.distribution_amount),
      date_start:          form.date_start,
      date_end:            form.date_end,
      proposal_id:         form.proposal_id ? Number(form.proposal_id) : null,
    }
    if (modalMode.value === 'create') {
      await api.post('/api/distribution/regular-program', payload)
      toast.success('Program Rutin berhasil ditambahkan.')
    } else {
      await api.put(`/api/distribution/regular-program/${selectedRow.value!.program_id}`, payload)
      toast.success('Program Rutin berhasil diperbarui.')
    }
    closeModal()
    loadData()
  } catch (e) {
    modalError.value = e instanceof ApiError ? e.message : 'Gagal menyimpan data.'
  } finally {
    modalLoading.value = false
  }
}

async function confirmDelete() {
  if (!selectedRow.value) return
  modalLoading.value = true
  modalError.value   = null
  try {
    await api.delete(`/api/distribution/regular-program/${selectedRow.value.program_id}`)
    toast.success('Program Rutin berhasil dihapus.')
    closeModal()
    loadData()
  } catch (e) {
    modalError.value = e instanceof ApiError ? e.message : 'Gagal menghapus data.'
  } finally {
    modalLoading.value = false
  }
}

onMounted(() => {
  void Promise.all([loadData(), loadProductLookup(), loadMustahiqLookup()])
})
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Program Rutin" subtitle="Data program penyaluran rutin per mustahiq">
      <template #actions>
        <Button
          v-if="auth.hasMenu('distribution.program.regular')"
          size="sm"
          class="gap-1.5 h-8 text-xs"
          @click="openCreate"
        >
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
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-2">
        <!-- Search -->
        <div class="relative flex-1 min-w-48 max-w-xs">
          <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted-foreground" />
          <Input size="sm" class="w-full pl-8"
            v-model="filterSearch"
            type="text"
            placeholder="Cari mustahiq / nama program..."
          />
          <button aria-label="Hapus pencarian" v-if="filterSearch" class="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground" @click="filterSearch = ''">
            <X aria-hidden="true" class="w-3 h-3" />
          </button>
        </div>

        <!-- Filter Program -->
        <div class="w-56">
          <SearchSelect
            v-model="filterProductId"
            :options="productOptions"
            all-label="Semua Program"
            placeholder="Filter program..."
          />
        </div>

        <!-- Filter tanggal mulai -->
        <div class="flex items-center gap-1.5">
          <CalendarDays class="w-3.5 h-3.5 text-muted-foreground flex-shrink-0" />
          <DateField v-model="filterDateFrom" class="w-32" />
          <span class="text-xs text-muted-foreground">s/d</span>
          <DateField v-model="filterDateTo" class="w-32" />
        </div>

        <!-- Clear -->
        <button
          class="h-8 px-2 text-xs text-muted-foreground hover:text-foreground border border-border rounded bg-background"
          @click="clearFilters"
        >
          Reset
        </button>
      </div>

      <!-- Pagination (atas) -->
      <div class="px-4 py-2 border-b border-border flex items-center justify-between">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="totalRec > 0">
            {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, totalRec) }} dari {{ totalRec }} program
          </template>
          <template v-else>Tidak ada data</template>
        </span>
        <TablePagination
          :page="page" :total-pages="totalPages" :loading="loading" :page-size="pageSize"
          @prev="prevPage" @next="nextPage" @update:page-size="changePageSize"
        />
      </div>

      <!-- Table -->
      <div class="overflow-x-auto">
        <table class="data-table">
          <thead>
            <tr>
              <th class="w-24">Tgl Mulai</th>
              <th class="w-24">Tgl Selesai</th>
              <th>Nama Program</th>
              <th class="max-w-xs">Detail Program</th>
              <th>Mustahiq</th>
              <th class="text-right w-36">Nominal</th>
              <th class="text-right w-28 col-actions">Aksi</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td colspan="7" class="py-8 text-center text-muted-foreground">Memuat...</td>
            </tr>
            <tr v-else-if="rows.length === 0">
              <td colspan="7" class="py-8 text-center text-muted-foreground italic">Tidak ada program pada periode ini — ubah filter tanggal</td>
            </tr>
            <tr v-for="row in rows" :key="row.program_id">
              <td class="tabular-nums">{{ row.date_start ? dmy(row.date_start) : '—' }}</td>
              <td class="tabular-nums">{{ row.date_end ? dmy(row.date_end) : '—' }}</td>
              <td>{{ row.product_name || '—' }}</td>
              <td class="max-w-xs truncate" :title="row.program_detail_name ?? ''">{{ row.program_detail_name || '—' }}</td>
              <td class="font-medium">{{ row.mustahiq_name || '—' }}</td>
              <td class="text-right tabular-nums font-medium">
                {{ row.distribution_amount != null ? formatIdr(row.distribution_amount) : '—' }}
              </td>
              <td>
                <div class="flex items-center justify-end gap-0.5">
                  <button
                    class="p-1.5 rounded hover:bg-muted text-muted-foreground hover:text-foreground transition-colors text-2xs"
                    title="Detail"
                    @click="openDetail(row)"
                  >Detail</button>
                  <button aria-label="Ubah"
                    class="p-1.5 rounded hover:bg-muted text-muted-foreground hover:text-blue-600 dark:hover:text-blue-400 transition-colors"
                    title="Ubah"
                    @click="openEdit(row)"
                  ><Pencil aria-hidden="true" class="w-3.5 h-3.5" /></button>
                  <button aria-label="Hapus"
                    class="p-1.5 rounded hover:bg-red-50 dark:hover:bg-red-500/15 text-muted-foreground hover:text-red-600 dark:hover:text-red-400 transition-colors"
                    title="Hapus"
                    @click="openDelete(row)"
                  ><Trash2 aria-hidden="true" class="w-3.5 h-3.5" /></button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- ── Create / Edit Modal ──────────────────────────────────────────────── -->
    <Modal v-if="modalOpen && (modalMode === 'create' || modalMode === 'edit')" max-width="max-w-2xl" @close="closeModal">
      <template #header>
        <h2 class="text-base font-semibold">{{ modalMode === 'create' ? 'Tambah Program Rutin' : 'Ubah Program Rutin' }}</h2>
      </template>

      <div v-if="modalLoading" class="py-8 text-center text-muted-foreground text-sm">Memuat data...</div>
      <div v-else class="space-y-4">
        <div v-if="modalError" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ modalError }}</div>

        <div class="grid grid-cols-2 gap-4">
          <!-- Mustahiq -->
          <div class="col-span-2">
            <label class="block text-xs font-medium mb-1 text-muted">Mustahiq <span class="text-red-500">*</span></label>
            <SearchSelect
              v-model="form.mustahiq_id"
              :options="mustahiqOptions"
              placeholder="Pilih mustahiq..."
            />
          </div>

          <!-- Program -->
          <div class="col-span-2">
            <label class="block text-xs font-medium mb-1 text-muted">Nama Program <span class="text-red-500">*</span></label>
            <SearchSelect
              v-model="form.product_id"
              :options="productOptions"
              placeholder="Pilih jenis program..."
            />
          </div>

          <!-- Nama Detail -->
          <div class="col-span-2">
            <label class="block text-xs font-medium mb-1 text-muted">Nama Program Detail / Keterangan <span class="text-red-500">*</span></label>
            <Input size="sm" class="w-full"
              v-model="form.program_detail_name"
              type="text"
              placeholder="Contoh: Beasiswa SD Kelas 3"
            />
          </div>

          <!-- Nominal -->
          <div>
            <label class="block text-xs font-medium mb-1 text-muted">Nominal (Rp) <span class="text-red-500">*</span></label>
            <Input size="sm" class="w-full"
              v-model="form.distribution_amount"
              type="number"
              min="0"
              step="1000"
              placeholder="0"
            />
          </div>

          <!-- Proposal ID (optional) -->
          <div>
            <label class="block text-xs font-medium mb-1 text-muted">ID Proposal (opsional)</label>
            <Input size="sm" class="w-full"
              v-model="form.proposal_id"
              type="number"
              min="1"
              placeholder="Nomor proposal"
            />
          </div>

          <!-- Tanggal Mulai -->
          <div>
            <label class="block text-xs font-medium mb-1 text-muted">Tanggal Mulai <span class="text-red-500">*</span></label>
            <DateField v-model="form.date_start" class="w-full" />
          </div>

          <!-- Tanggal Selesai -->
          <div>
            <label class="block text-xs font-medium mb-1 text-muted">Tanggal Selesai <span class="text-red-500">*</span></label>
            <DateField v-model="form.date_end" class="w-full" :min="form.date_start || undefined" />
          </div>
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

    <!-- Detail Modal -->
    <Modal v-if="modalOpen && modalMode === 'detail'" max-width="max-w-xl" @close="closeModal">
      <template #header>
        <h2 class="text-base font-semibold">Detail Program Rutin</h2>
      </template>
      <div v-if="modalLoading" class="py-8 text-center text-muted-foreground text-sm">Memuat...</div>
      <div v-else-if="modalError" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ modalError }}</div>
      <div v-else-if="detailData" class="space-y-3 text-sm">
        <div class="grid grid-cols-2 gap-x-6 gap-y-2">
          <div class="col-span-2">
            <span class="text-xs text-muted-foreground">Mustahiq</span>
            <p class="font-medium">{{ detailData.mustahiq_name || '—' }}</p>
          </div>
          <div class="col-span-2">
            <span class="text-xs text-muted-foreground">Nama Program</span>
            <p>{{ detailData.product_name || '—' }}</p>
          </div>
          <div class="col-span-2">
            <span class="text-xs text-muted-foreground">Detail / Keterangan</span>
            <p>{{ detailData.program_detail_name || '—' }}</p>
          </div>
          <div>
            <span class="text-xs text-muted-foreground">Nominal</span>
            <p class="font-semibold tabular-nums">
              {{ detailData.distribution_amount != null ? formatIdr(detailData.distribution_amount) : '—' }}
            </p>
          </div>
          <div>
            <span class="text-xs text-muted-foreground">Ashnaf</span>
            <p>{{ detailData.ashnaf || '—' }}</p>
          </div>
          <div>
            <span class="text-xs text-muted-foreground">Tanggal Mulai</span>
            <p>{{ detailData.date_start ? dmy(detailData.date_start) : '—' }}</p>
          </div>
          <div>
            <span class="text-xs text-muted-foreground">Tanggal Selesai</span>
            <p>{{ detailData.date_end ? dmy(detailData.date_end) : '—' }}</p>
          </div>
          <div>
            <span class="text-xs text-muted-foreground">Cabang</span>
            <p>{{ detailData.branch_code || '—' }}</p>
          </div>
          <div>
            <span class="text-xs text-muted-foreground">ID Proposal</span>
            <p>{{ detailData.proposal_no || (detailData.proposal_id ? String(detailData.proposal_id) : '—') }}</p>
          </div>
        </div>
      </div>
      <template #footer>
        <div class="flex justify-end"><Button variant="outline" size="sm" @click="closeModal">Tutup</Button></div>
      </template>
    </Modal>

    <!-- Delete Modal -->
    <Modal v-if="modalOpen && modalMode === 'delete'" max-width="max-w-md" @close="closeModal">
      <template #header>
        <h2 class="text-base font-semibold text-red-600 dark:text-red-400">Hapus Program Rutin</h2>
      </template>
      <div class="space-y-3">
        <div v-if="modalError" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ modalError }}</div>
        <p class="text-sm text-muted-foreground">Data program rutin berikut akan dihapus permanen:</p>
        <div v-if="modalLoading" class="py-4 text-center text-muted-foreground text-xs">Memuat...</div>
        <div v-else class="rounded border border-border bg-muted/30 px-4 py-3 text-sm space-y-1">
          <div class="font-semibold">{{ detailData?.mustahiq_name || selectedRow?.mustahiq_name || '—' }}</div>
          <div class="text-xs text-muted-foreground">Program: {{ detailData?.product_name || selectedRow?.product_name || '—' }}</div>
          <div class="text-xs text-muted-foreground">Detail: {{ detailData?.program_detail_name || selectedRow?.program_detail_name || '—' }}</div>
          <div v-if="detailData?.distribution_amount != null" class="text-xs font-medium tabular-nums">
            Nominal: {{ formatIdr(detailData.distribution_amount) }}
          </div>
          <div class="text-xs text-muted-foreground">
            Periode: {{ detailData?.date_start ? dmy(detailData.date_start) : '—' }} s/d {{ detailData?.date_end ? dmy(detailData.date_end) : '—' }}
          </div>
        </div>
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
