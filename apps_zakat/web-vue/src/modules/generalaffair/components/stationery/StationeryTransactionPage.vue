<script setup lang="ts">
import { Eye, Pencil, Plus, Search, Trash2 } from 'lucide-vue-next'
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import { api, ApiError } from '@/shared/api/client'
import BranchSelect from '@/shared/components/BranchSelect.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import { dmy, toIsoDate } from '@/shared/utils/date'

import {
  asRows,
  TX_CONFIG,
  validateTxItems,
  type ItemLookup,
  type ListData,
  type StationeryTxType,
  type TxDetail,
  type TxRow,
} from './stationery'

const props = defineProps<{ txType: StationeryTxType }>()

const cfg = computed(() => TX_CONFIG[props.txType])
const base = computed(() => `/api/generalaffair/stationery/${props.txType}`)

const auth = useAuthStore()
const toast = useToast()
const { canAdd, canEdit } = usePermission(TX_CONFIG[props.txType].menuKey)
const isAllBranch = computed(() => auth.user?.branch_access === 'all')

// ── List ─────────────────────────────────────────────────────────────────────
const rows = ref<TxRow[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const totalRec = shallowRef(0)
const totalPages = shallowRef(1)
const searchInput = shallowRef('')
const dateFrom = shallowRef('')
const dateTo = shallowRef('')
const branchFilter = shallowRef('')

let searchTimer: ReturnType<typeof setTimeout> | null = null
watch(searchInput, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => { page.value = 1; void loadData() }, 300)
})
watch([dateFrom, dateTo, branchFilter], () => { page.value = 1; void loadData() })
onBeforeUnmount(() => { if (searchTimer) clearTimeout(searchTimer) })

async function loadData() {
  loading.value = true
  errorMsg.value = null
  try {
    const res = await api.get<ListData<TxRow>>(base.value, {
      page: page.value,
      page_size: pageSize.value,
      search: searchInput.value.trim() || undefined,
      date_from: dateFrom.value || undefined,
      date_to: dateTo.value || undefined,
      branch: isAllBranch.value ? (branchFilter.value || undefined) : undefined,
    })
    rows.value = res.rows ?? []
    totalRec.value = res.pagination?.total ?? 0
    totalPages.value = Math.max(1, res.pagination?.total_pages ?? 1)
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

// ── Detail ───────────────────────────────────────────────────────────────────
const detailOpen = shallowRef(false)
const detailLoading = shallowRef(false)
const detail = ref<TxDetail | null>(null)

async function fetchDetail(id: number): Promise<TxDetail | null> {
  try {
    return await api.get<TxDetail>(`${base.value}/${id}`)
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat detail transaksi')
    return null
  }
}

async function openDetail(row: TxRow) {
  detail.value = null
  detailOpen.value = true
  detailLoading.value = true
  try {
    detail.value = await fetchDetail(row.transaction_id)
    if (!detail.value) detailOpen.value = false
  } finally {
    detailLoading.value = false
  }
}

// ── Form ─────────────────────────────────────────────────────────────────────
interface FormItem { inv_id: number | ''; qty: string; description: string }

const formOpen = shallowRef(false)
const formMode = shallowRef<'create' | 'edit'>('create')
const formLoading = shallowRef(false)
const formError = shallowRef<string | null>(null)
const editId = shallowRef<number | null>(null)
const transactionNo = shallowRef('')
const form = ref({
  transaction_date: '',
  po_number: '',
  receive_by: '',
  description: '',
  items: [] as FormItem[],
})
const lookup = ref<ItemLookup[]>([])
const lookupLoading = shallowRef(false)

const itemOptions = computed(() =>
  lookup.value.map(i => ({
    value: i.inv_id,
    label: `${i.inv_code} — ${i.inv_name} (stok: ${i.stock_qty}${i.unit_code ? ' ' + i.unit_code : ''})`,
  })),
)
const lookupMap = computed(() => new Map(lookup.value.map(i => [i.inv_id, i])))

async function loadLookup() {
  lookupLoading.value = true
  try {
    lookup.value = asRows<ItemLookup>(await api.get<unknown>('/api/generalaffair/stationery/items/lookup'))
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat daftar ATK')
  } finally {
    lookupLoading.value = false
  }
}

function emptyItem(): FormItem { return { inv_id: '', qty: '', description: '' } }

async function openCreate() {
  formMode.value = 'create'
  editId.value = null
  transactionNo.value = ''
  formError.value = null
  form.value = { transaction_date: toIsoDate(new Date()), po_number: '', receive_by: '', description: '', items: [emptyItem()] }
  formOpen.value = true
  await loadLookup()
}

async function openEdit(src: TxDetail) {
  formMode.value = 'edit'
  editId.value = src.transaction_id
  transactionNo.value = src.transaction_no
  formError.value = null
  form.value = {
    transaction_date: src.transaction_date,
    po_number: src.po_number ?? '',
    receive_by: src.receive_by ?? '',
    description: src.description ?? '',
    items: src.items.map(i => ({ inv_id: i.inv_id, qty: String(i.qty), description: i.description ?? '' })),
  }
  detailOpen.value = false
  formOpen.value = true
  await loadLookup()
}

function addItem() { form.value.items.push(emptyItem()) }
function removeItem(idx: number) { form.value.items.splice(idx, 1) }

async function submitForm() {
  const f = form.value
  if (!f.transaction_date) { formError.value = 'Tanggal transaksi wajib diisi'; return }
  if (cfg.value.isReceipt && !f.receive_by.trim()) { formError.value = 'Penerima wajib diisi'; return }
  const itemErr = validateTxItems(f.items, cfg.value.isOpname)
  if (itemErr) { formError.value = itemErr; return }

  const payload: Record<string, unknown> = {
    transaction_date: f.transaction_date,
    description: f.description.trim() || null,
    items: f.items.map(i => ({
      inv_id: i.inv_id,
      qty: Number(String(i.qty).trim().replace(',', '.')),
      description: i.description.trim() || null,
    })),
  }
  if (cfg.value.isReceipt) {
    payload.po_number = f.po_number.trim() || null
    payload.receive_by = f.receive_by.trim()
  }

  formLoading.value = true
  formError.value = null
  try {
    if (formMode.value === 'create') {
      await api.post(base.value, payload)
      toast.success(`${cfg.value.title} berhasil disimpan`)
    } else if (editId.value !== null) {
      await api.put(`${base.value}/${editId.value}`, payload)
      toast.success(`${cfg.value.title} berhasil diperbarui`)
    }
    formOpen.value = false
    await loadData()
  } catch (e) {
    formError.value = e instanceof ApiError ? e.message : 'Gagal menyimpan transaksi'
    toast.error(formError.value)
  } finally {
    formLoading.value = false
  }
}

onMounted(() => { void loadData() })
</script>

<template>
  <div class="space-y-4">
    <div
      v-if="errorMsg"
      class="rounded-lg border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-4 py-3 text-sm text-red-700 dark:text-red-300"
    >
      {{ errorMsg }}
    </div>

    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <!-- Toolbar -->
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-end justify-between gap-3">
        <div class="flex flex-wrap items-end gap-3">
          <div class="relative w-56">
            <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
            <Input v-model="searchInput" class="w-full pl-8" placeholder="Cari no. transaksi / keterangan..." aria-label="Cari transaksi" />
          </div>
          <div class="w-40"><DateField v-model="dateFrom" /></div>
          <div class="w-40"><DateField v-model="dateTo" /></div>
          <div v-if="isAllBranch" class="w-52">
            <BranchSelect v-model="branchFilter" endpoint="/api/generalaffair/stationery/branches/lookup" placeholder="Semua Cabang" />
          </div>
        </div>
        <Button v-if="canAdd" size="sm" @click="openCreate">
          <Plus aria-hidden="true" class="w-3.5 h-3.5 mr-1" /> Tambah
        </Button>
      </div>

      <!-- Pagination (di atas tabel) -->
      <div class="px-4 py-2 border-b border-border flex items-center justify-between gap-2">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="totalRec > 0">
            {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, totalRec) }} dari {{ totalRec }} data
          </template>
          <template v-else>Tidak ada data</template>
        </span>
        <TablePagination
          :page="page"
          :total-pages="totalPages"
          :total="totalRec"
          :page-size="pageSize"
          :loading="loading"
          @prev="prevPage"
          @next="nextPage"
          @update:page-size="changePageSize"
        />
      </div>

      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border">
            <tr>
              <th class="px-4 py-2 text-left font-medium">No. Transaksi</th>
              <th class="px-4 py-2 text-left font-medium">Tanggal</th>
              <th v-if="cfg.isReceipt" class="px-4 py-2 text-left font-medium">No. PO / Invoice</th>
              <th v-if="cfg.isReceipt" class="px-4 py-2 text-left font-medium">Penerima</th>
              <th class="px-4 py-2 text-left font-medium">Keterangan</th>
              <th class="px-4 py-2 text-right font-medium">Item</th>
              <th class="px-4 py-2 text-right font-medium">Total Qty</th>
              <th class="px-4 py-2 text-left font-medium">Cabang</th>
              <th class="px-4 py-2 text-right font-medium w-24">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading">
              <td :colspan="cfg.isReceipt ? 9 : 7" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td :colspan="cfg.isReceipt ? 9 : 7" class="px-4 py-8 text-center text-muted text-xs italic">
                Tidak ada data yang ditemukan.
              </td>
            </tr>
            <tr v-for="row in rows" :key="row.transaction_id" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs font-mono text-secondary">{{ row.transaction_no }}</td>
              <td class="px-4 py-1 text-xs whitespace-nowrap">{{ dmy(row.transaction_date) }}</td>
              <td v-if="cfg.isReceipt" class="px-4 py-1 text-xs text-secondary">{{ row.po_number || '—' }}</td>
              <td v-if="cfg.isReceipt" class="px-4 py-1 text-xs text-secondary">{{ row.receive_by || '—' }}</td>
              <td class="px-4 py-1 text-xs text-secondary">{{ row.description || '—' }}</td>
              <td class="px-4 py-1 text-xs text-right tabular-nums">{{ row.item_count }}</td>
              <td class="px-4 py-1 text-xs text-right tabular-nums">{{ row.total_qty }}</td>
              <td class="px-4 py-1 text-xs font-mono text-secondary">{{ row.branch_code }}</td>
              <td class="px-4 py-1 text-right">
                <button
                  type="button"
                  aria-label="Lihat detail"
                  title="Lihat detail"
                  class="p-1.5 rounded text-indigo-500 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                  @click="openDetail(row)"
                >
                  <Eye aria-hidden="true" class="w-3.5 h-3.5" />
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Detail Modal -->
    <Modal v-if="detailOpen" :title="`Detail ${cfg.title}`" size="xl" @close="detailOpen = false">
      <p v-if="detailLoading" class="py-6 text-center text-xs text-muted">Memuat...</p>
      <div v-else-if="detail" class="space-y-4">
        <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2 text-xs">
          <div><dt class="text-2xs uppercase text-muted">No. Transaksi</dt><dd class="font-mono">{{ detail.transaction_no }}</dd></div>
          <div><dt class="text-2xs uppercase text-muted">Tanggal</dt><dd>{{ dmy(detail.transaction_date) }}</dd></div>
          <div><dt class="text-2xs uppercase text-muted">Cabang</dt><dd class="font-mono">{{ detail.branch_code }}</dd></div>
          <div><dt class="text-2xs uppercase text-muted">Diinput oleh</dt><dd>{{ detail.input_user || '—' }}</dd></div>
          <template v-if="cfg.isReceipt">
            <div><dt class="text-2xs uppercase text-muted">No. PO / Invoice</dt><dd>{{ detail.po_number || '—' }}</dd></div>
            <div><dt class="text-2xs uppercase text-muted">Penerima</dt><dd>{{ detail.receive_by || '—' }}</dd></div>
          </template>
          <div class="sm:col-span-2"><dt class="text-2xs uppercase text-muted">Keterangan</dt><dd>{{ detail.description || '—' }}</dd></div>
        </dl>

        <div class="overflow-x-auto rounded-lg border border-border">
          <table class="w-full text-sm">
            <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border">
              <tr>
                <th class="px-3 py-2 text-left font-medium">Kode</th>
                <th class="px-3 py-2 text-left font-medium">Nama ATK</th>
                <th class="px-3 py-2 text-left font-medium">Satuan</th>
                <th v-if="cfg.isOpname" class="px-3 py-2 text-right font-medium">Qty Sistem</th>
                <th class="px-3 py-2 text-right font-medium">{{ cfg.qtyLabel }}</th>
                <th class="px-3 py-2 text-left font-medium">Keterangan</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-border">
              <tr v-for="it in detail.items" :key="it.inv_id">
                <td class="px-3 py-1 text-xs font-mono">{{ it.inv_code }}</td>
                <td class="px-3 py-1 text-xs">{{ it.inv_name }}</td>
                <td class="px-3 py-1 text-xs">{{ it.unit_code || '—' }}</td>
                <td v-if="cfg.isOpname" class="px-3 py-1 text-xs text-right tabular-nums">{{ it.qty_before ?? '—' }}</td>
                <td class="px-3 py-1 text-xs text-right tabular-nums">{{ it.qty }}</td>
                <td class="px-3 py-1 text-xs text-secondary">{{ it.description || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <p v-if="cfg.isOpname" class="text-xs text-muted">
          Stock Opname tidak dapat diubah. Untuk koreksi, buat Stock Opname baru.
        </p>
        <p v-else-if="!detail.editable" class="text-xs text-muted">
          Transaksi tidak dapat diubah<template v-if="detail.not_editable_reason">: {{ detail.not_editable_reason }}</template>.
        </p>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button
            v-if="detail && detail.editable && !cfg.isOpname && canEdit"
            size="sm"
            @click="openEdit(detail)"
          >
            <Pencil aria-hidden="true" class="w-3.5 h-3.5 mr-1" /> Edit
          </Button>
          <Button variant="outline" size="sm" @click="detailOpen = false">Tutup</Button>
        </div>
      </template>
    </Modal>

    <!-- Form Modal -->
    <Modal
      v-if="formOpen"
      :title="`${formMode === 'create' ? 'Tambah' : 'Ubah'} ${cfg.title}`"
      size="2xl"
      @close="formOpen = false"
    >
      <form class="space-y-4" @submit.prevent="submitForm">
        <div
          v-if="formError"
          class="rounded-lg border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300"
        >
          {{ formError }}
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">No. Transaksi</label>
            <Input
              :model-value="transactionNo"
              disabled
              placeholder="Dibuat otomatis oleh sistem"
              aria-label="No. Transaksi"
            />
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tanggal *</label>
            <DateField v-model="form.transaction_date" />
          </div>
          <template v-if="cfg.isReceipt">
            <div>
              <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">No. PO / Invoice</label>
              <Input v-model="form.po_number" />
            </div>
            <div>
              <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Penerima *</label>
              <Input v-model="form.receive_by" />
            </div>
          </template>
          <div class="sm:col-span-2">
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Keterangan</label>
            <Input v-model="form.description" />
          </div>
        </div>

        <div class="space-y-2">
          <div class="flex items-center justify-between">
            <h3 class="text-xs font-semibold text-muted uppercase tracking-wide">Daftar ATK</h3>
            <Button type="button" variant="outline" size="sm" @click="addItem">
              <Plus aria-hidden="true" class="w-3.5 h-3.5 mr-1" /> Tambah Baris
            </Button>
          </div>
          <div class="overflow-x-auto rounded-lg border border-border">
            <table class="w-full text-sm">
              <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border">
                <tr>
                  <th class="px-3 py-2 text-left font-medium">ATK</th>
                  <th v-if="cfg.isOpname" class="px-3 py-2 text-right font-medium w-28">Qty Sistem</th>
                  <th class="px-3 py-2 text-right font-medium w-32">{{ cfg.qtyLabel }}</th>
                  <th class="px-3 py-2 text-left font-medium">Keterangan</th>
                  <th class="px-3 py-2 w-12"><span class="sr-only">Hapus</span></th>
                </tr>
              </thead>
              <tbody class="divide-y divide-border">
                <tr v-for="(it, idx) in form.items" :key="idx">
                  <td class="px-3 py-1.5 min-w-64">
                    <SearchSelect
                      v-model="it.inv_id"
                      :options="itemOptions"
                      :loading="lookupLoading"
                      placeholder="Pilih ATK..."
                    />
                  </td>
                  <td v-if="cfg.isOpname" class="px-3 py-1.5 text-xs text-right tabular-nums">
                    {{ it.inv_id !== '' ? (lookupMap.get(it.inv_id)?.stock_qty ?? '—') : '—' }}
                  </td>
                  <td class="px-3 py-1.5">
                    <Input
                      v-model="it.qty"
                      type="number"
                      class="text-right"
                      :aria-label="`${cfg.qtyLabel} baris ${idx + 1}`"
                    />
                  </td>
                  <td class="px-3 py-1.5"><Input v-model="it.description" :aria-label="`Keterangan baris ${idx + 1}`" /></td>
                  <td class="px-3 py-1.5 text-center">
                    <button
                      v-if="form.items.length > 1"
                      type="button"
                      aria-label="Hapus baris"
                      title="Hapus baris"
                      class="p-1.5 rounded text-red-500 hover:bg-red-50 dark:hover:bg-red-500/15 transition-colors"
                      @click="removeItem(idx)"
                    >
                      <Trash2 aria-hidden="true" class="w-3.5 h-3.5" />
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </form>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" :disabled="formLoading" @click="formOpen = false">Batal</Button>
          <Button size="sm" :disabled="formLoading" @click="submitForm">
            {{ formLoading ? 'Menyimpan...' : 'Simpan' }}
          </Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
