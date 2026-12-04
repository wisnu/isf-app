<script setup lang="ts">
import { BookOpen, Pencil, Plus, Search, Trash2 } from 'lucide-vue-next'
import { computed, ref, shallowRef, onMounted } from 'vue'
import { useRouter } from 'vue-router'

import Alert from '@/shared/components/Alert.vue'
import AppTable from '@/shared/components/AppTable.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Modal from '@/shared/components/Modal.vue'
import StatusBadge from '@/modules/finance/components/authorization/StatusBadge.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { api } from '@/shared/api/client'
import { dmy, todayIso } from '@/shared/utils/date'
import { useToast } from '@/shared/composables/useToast'

interface TxRow {
  _kind: 'tx'
  transactionid: number
  transaction_no: string
  actual_date: string
  description: string
  reference_no: string | null
  amount: number
  authstatus: string
  inputer: string
  branch_code: string
}

interface SubRow {
  _kind: 'sub'
  id: number
  actual_date: string
  status: 'DRAFT' | 'PENDING' | 'AUTHORIZED' | 'REJECTED' | 'PROCESSING'
  rejection_notes: string | null
  payload: Record<string, unknown>
}

type MergedRow = TxRow | SubRow

const router = useRouter()
const toast = useToast()
const today = todayIso()

const txRows = ref<TxRow[]>([])
const subRows = ref<SubRow[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const totalPages = shallowRef(1)
const totalRec = shallowRef(0)
const hasLoaded = shallowRef(false)
const dateFrom = shallowRef(today)
const dateTo = shallowRef(today)
const search = shallowRef('')
const statusFilter = shallowRef<'all' | 'posted' | 'draft'>('all')

// Detail modal
const showDetail = shallowRef(false)
const detailRow = ref<TxRow & { items?: unknown[] } | null>(null)
const detailLoading = shallowRef(false)

// Delete modal
const showDeleteModal = shallowRef(false)
const deleteRow = ref<MergedRow | null>(null)
const deleteLoading = shallowRef(false)

const mergedRows = computed<MergedRow[]>(() => {
  const subs = subRows.value.map(r => ({ ...r, _kind: 'sub' as const }))
  const txs = txRows.value.map(r => ({ ...r, _kind: 'tx' as const }))
  if (statusFilter.value === 'posted') return txs
  if (statusFilter.value === 'draft') return subs
  return [...subs, ...txs]
})

const showCount = computed(() => {
  if (!totalRec.value && !subRows.value.length) return 'Tidak ada data'
  const from = (page.value - 1) * pageSize.value + 1
  const to = Math.min(page.value * pageSize.value, totalRec.value)
  return `Showing ${from}–${to} of ${totalRec.value} records`
})

const detailItems = computed<Record<string, unknown>[]>(() => {
  const row = detailRow.value as (TxRow & { items?: Record<string, unknown>[] }) | null
  return row?.items ?? []
})

const deleteRowLabel = computed(() => {
  if (!deleteRow.value) return null
  if (deleteRow.value._kind === 'tx') return deleteRow.value.transaction_no
  return `Draft #${deleteRow.value.id}`
})

function goto(target: number) {
  page.value = Math.min(Math.max(1, target), totalPages.value || 1)
  load()
}

function searchAndReset() {
  page.value = 1
  load()
}

async function load() {
  loading.value = true
  errorMsg.value = null
  try {
    const params = new URLSearchParams({
      page: String(page.value),
      limit: String(pageSize.value),
      date_from: dateFrom.value,
      date_to: dateTo.value,
    })
    if (search.value) params.set('search', search.value)

    const [txRes, subRes] = await Promise.all([
      api.get<{ rows: Omit<TxRow, '_kind'>[]; pagination: { total: number; total_pages: number } }>(
        `/api/finance/transaction/general/?${params}`
      ),
      api.get<{ rows: Omit<SubRow, '_kind'>[] }>(
        '/api/finance/monitoring/authorization/my-submissions/?entity_type=transaksi_umum'
      ).catch(() => ({ rows: [] })),
    ])

    txRows.value = (txRes?.rows ?? []).map(r => ({ ...r, _kind: 'tx' as const }))
    subRows.value = (subRes?.rows ?? []).map(r => ({ ...r, _kind: 'sub' as const }))
    totalRec.value = txRes?.pagination?.total ?? 0
    totalPages.value = txRes?.pagination?.total_pages ?? 1
  } catch {
    errorMsg.value = 'Gagal memuat data transaksi'
  } finally {
    hasLoaded.value = true
    loading.value = false
  }
}

async function openDetail(row: TxRow) {
  detailLoading.value = true
  showDetail.value = true
  detailRow.value = { ...row }
  try {
    const res = await api.get<{ id: number; items: unknown[] }>(`/api/finance/transaction/general/${row.transactionid}`)
    detailRow.value = { ...row, items: res?.items ?? [] } as TxRow & { items: unknown[] }
  } catch {
    // keep header
  } finally {
    detailLoading.value = false
  }
}

function openDeleteModal(row: MergedRow) {
  deleteRow.value = row
  showDeleteModal.value = true
}

async function confirmDelete() {
  if (!deleteRow.value) return
  deleteLoading.value = true
  try {
    if (deleteRow.value._kind === 'tx') {
      await api.delete(`/api/finance/transaction/general/${deleteRow.value.transactionid}`)
    } else {
      await api.delete(`/api/finance/monitoring/authorization/submission/${deleteRow.value.id}`)
    }
    toast.success('Transaksi berhasil dihapus')
    showDeleteModal.value = false
    deleteRow.value = null
    load()
  } catch (e: unknown) {
    toast.error((e as { message?: string })?.message ?? 'Gagal menghapus transaksi')
  } finally {
    deleteLoading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="p-3 sm:p-4 space-y-3">
    <div class="flex items-center justify-between">
      <div class="flex items-center gap-2">
        <BookOpen class="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
        <h1 class="text-2xl font-bold tracking-tight">Transaksi Umum</h1>
      </div>
      <Button size="sm" class="gap-1.5" @click="router.push({ name: 'finance-transactions-general-create' })">
        <Plus class="h-3.5 w-3.5" />
        Input Transaksi
      </Button>
    </div>

    <Alert v-if="errorMsg && mergedRows.length === 0" variant="destructive">{{ errorMsg }}</Alert>

    <div class="space-y-0">
      <!-- Toolbar -->
      <div class="flex flex-wrap items-end gap-2 rounded-t border border-border bg-surface px-3 py-2.5">
        <div class="flex items-end gap-2">
          <div>
            <label class="mb-1 block text-2xs font-medium uppercase tracking-wide text-muted">Dari</label>
            <DateField v-model="dateFrom" />
          </div>
          <div>
            <label class="mb-1 block text-2xs font-medium uppercase tracking-wide text-muted">Sampai</label>
            <DateField v-model="dateTo" />
          </div>
        </div>
        <div>
          <label class="mb-1 block text-2xs font-medium uppercase tracking-wide text-muted">Status</label>
          <select
            v-model="statusFilter"
            class="h-9 rounded border border-border px-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 dark:bg-surface-muted"
          >
            <option value="all">Semua</option>
            <option value="posted">Posted</option>
            <option value="draft">Draft / Pending</option>
          </select>
        </div>
        <div>
          <label class="mb-1 block text-2xs font-medium uppercase tracking-wide text-muted">Cari</label>
          <input
            v-model="search"
            placeholder="No. transaksi / deskripsi..."
            class="h-9 rounded border border-border px-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 dark:bg-surface-muted"
            @keyup.enter="searchAndReset"
          />
        </div>
        <Button size="sm" class="gap-1.5" :disabled="loading" @click="searchAndReset">
          <Search class="h-3.5 w-3.5" />
          {{ loading ? 'Memuat...' : 'Tampilkan' }}
        </Button>
      </div>

      <!-- Count + pagination -->
      <div class="flex items-center justify-between border-x border-border bg-surface px-3 py-1.5">
        <span class="text-xs text-muted">
          {{ hasLoaded ? showCount : 'Pilih tanggal dan klik Tampilkan' }}
          <span v-if="subRows.length && statusFilter !== 'posted'" class="ml-2 text-amber-600 dark:text-amber-400">
            (+ {{ subRows.length }} draft/pending)
          </span>
        </span>
        <TablePagination
          v-if="hasLoaded && totalPages > 1"
          :page="page" :total-pages="totalPages" :total="totalRec" :page-size="pageSize"
          @goto="goto"
        />
      </div>

      <!-- Table -->
      <AppTable class="rounded-b border border-border">
        <template #head>
          <tr>
            <th class="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-secondary">No. Transaksi</th>
            <th class="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-secondary">Tanggal</th>
            <th class="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-secondary">Deskripsi</th>
            <th class="px-3 py-2 text-right text-xs font-semibold uppercase tracking-wide text-secondary">Nilai</th>
            <th class="px-3 py-2 text-center text-xs font-semibold uppercase tracking-wide text-secondary">Status</th>
            <th class="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-secondary">Inputer</th>
            <th class="px-3 py-2 text-center w-20 text-xs font-semibold uppercase tracking-wide text-secondary">Aksi</th>
          </tr>
        </template>

        <tr v-if="!hasLoaded">
          <td colspan="7" class="px-3 py-5 text-center text-xs text-subtle">
            Pilih tanggal dan klik Tampilkan untuk melihat data.
          </td>
        </tr>
        <tr v-else-if="mergedRows.length === 0">
          <td colspan="7" class="px-3 py-5 text-center text-xs text-subtle">
            Tidak ada transaksi dalam periode ini.
          </td>
        </tr>

        <template v-if="hasLoaded" v-for="row in mergedRows" :key="row._kind === 'tx' ? `tx-${row.transactionid}` : `sub-${row.id}`">
          <tr v-if="row._kind === 'sub'" class="border-t border-border bg-amber-50/40 dark:bg-amber-900/10">
            <td class="px-3 py-1.5 font-mono text-xs text-subtle">Draft #{{ row.id }}</td>
            <td class="px-3 py-1.5 text-sm">{{ dmy(row.actual_date) }}</td>
            <td class="px-3 py-1.5 text-sm text-muted">{{ (row.payload as Record<string,unknown>).description as string || '—' }}</td>
            <td class="px-3 py-1.5 text-right text-sm text-subtle">—</td>
            <td class="px-3 py-1.5 text-center"><StatusBadge :status="row.status" /></td>
            <td class="px-3 py-1.5">
              <span v-if="row.status === 'REJECTED' && row.rejection_notes" :title="row.rejection_notes" class="cursor-help text-xs text-red-400 underline decoration-dotted">Alasan</span>
              <span v-else-if="row.status === 'PENDING'" class="text-xs text-subtle">Menunggu otorisasi</span>
            </td>
            <td class="px-3 py-1.5 text-center">
              <button aria-label="Hapus draft"
                v-if="row.status === 'DRAFT'"
                class="rounded p-1 text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 hover:text-red-600 dark:hover:text-red-400"
                title="Hapus draft"
                @click.stop="openDeleteModal(row)"
              >
                <Trash2 aria-hidden="true" class="h-3.5 w-3.5" />
              </button>
            </td>
          </tr>

          <tr
            v-else
            class="focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary cursor-pointer border-t border-border hover:bg-indigo-50/40 dark:hover:bg-surface-muted"
            :class="{ 'bg-surface-muted/50': mergedRows.indexOf(row) % 2 === 1 }"
            tabindex="0" @keydown.enter.self="openDetail(row as TxRow)" @click="openDetail(row as TxRow)"
          >
            <td class="px-3 py-1.5 font-mono text-sm">{{ row.transaction_no }}</td>
            <td class="px-3 py-1.5 text-sm">{{ dmy(row.actual_date) }}</td>
            <td class="px-3 py-1.5 text-sm max-w-xs truncate" :title="row.description">{{ row.description }}</td>
            <td class="px-3 py-1.5 text-right font-mono text-sm">{{ row.amount.toLocaleString('id-ID') }}</td>
            <td class="px-3 py-1.5 text-center">
              <span class="rounded-full bg-green-100 dark:bg-green-500/20 px-2 py-0.5 text-2xs font-medium text-green-700 dark:text-green-300">Posted</span>
            </td>
            <td class="px-3 py-1.5 text-sm text-muted">{{ row.inputer }}</td>
            <td class="px-3 py-1.5 text-center" @click.stop>
              <div class="flex items-center justify-center gap-1">
                <button aria-label="Lihat detail"
                  class="rounded p-1 text-subtle hover:bg-surface-muted hover:text-secondary"
                  title="Lihat detail"
                  @click="openDetail(row as TxRow)"
                >
                  <Pencil aria-hidden="true" class="h-3.5 w-3.5" />
                </button>
                <button aria-label="Hapus transaksi"
                  class="rounded p-1 text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 hover:text-red-600 dark:hover:text-red-400"
                  title="Hapus transaksi"
                  @click="openDeleteModal(row as TxRow)"
                >
                  <Trash2 aria-hidden="true" class="h-3.5 w-3.5" />
                </button>
              </div>
            </td>
          </tr>
        </template>
      </AppTable>
    </div>

    <!-- Detail Modal -->
    <Modal v-if="showDetail" max-width="max-w-3xl" @close="showDetail = false">
      <template #header><span class="font-semibold text-foreground">Detail Transaksi Umum</span></template>

      <div v-if="detailRow" class="space-y-3">
        <div class="grid grid-cols-2 gap-3 text-sm">
          <div>
            <div class="text-xs text-muted">No. Transaksi</div>
            <div class="font-mono font-medium text-foreground">{{ detailRow.transaction_no }}</div>
          </div>
          <div>
            <div class="text-xs text-muted">Tanggal</div>
            <div class="text-foreground">{{ dmy(detailRow.actual_date) }}</div>
          </div>
          <div class="col-span-2">
            <div class="text-xs text-muted">Deskripsi</div>
            <div class="text-foreground">{{ detailRow.description }}</div>
          </div>
          <div v-if="detailRow.reference_no">
            <div class="text-xs text-muted">No. Referensi</div>
            <div class="text-foreground">{{ detailRow.reference_no }}</div>
          </div>
          <div>
            <div class="text-xs text-muted">Inputer</div>
            <div class="text-foreground">{{ detailRow.inputer }}</div>
          </div>
        </div>

        <div v-if="detailItems.length">
          <div class="mb-1.5 text-2xs font-semibold uppercase tracking-wide text-muted">Baris Jurnal</div>
          <div class="overflow-x-auto rounded border border-border">
            <table class="w-full text-xs">
              <thead class="border-b border-border bg-surface-muted text-2xs font-semibold uppercase tracking-wide text-secondary dark:bg-surface-muted/50 dark:text-muted">
                <tr>
                  <th class="px-3 py-1.5 text-left">Kode / Referensi</th>
                  <th class="px-3 py-1.5 text-left">Nama</th>
                  <th class="px-3 py-1.5 text-center">D/K</th>
                  <th class="px-3 py-1.5 text-right">Jumlah</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(item, idx) in detailItems" :key="idx" class="border-t border-border">
                  <td class="px-3 py-1.5 font-mono text-muted">{{ String(item.account_code ?? '') || '—' }}</td>
                  <td class="px-3 py-1.5 text-foreground">{{ String(item.account_name ?? '') }}</td>
                  <td
                    class="px-3 py-1.5 text-center font-semibold"
                    :class="item.mutation_type === 'D' ? 'text-emerald-700 dark:text-emerald-300' : 'text-red-600 dark:text-red-400'"
                  >
                    {{ item.mutation_type === 'D' ? 'Debet' : 'Kredit' }}
                  </td>
                  <td class="px-3 py-1.5 text-right font-mono text-foreground">{{ Number(item.amount ?? 0).toLocaleString('id-ID') }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
        <div v-else-if="detailLoading" class="py-3 text-center text-xs text-subtle">Memuat detail...</div>
      </div>

      <template #footer>
        <div class="flex justify-end">
          <Button variant="outline" @click="showDetail = false">Tutup</Button>
        </div>
      </template>
    </Modal>

    <!-- Delete Confirmation Modal -->
    <Modal v-if="showDeleteModal" max-width="max-w-md" @close="showDeleteModal = false">
      <template #header>
        <span class="font-semibold text-red-600 dark:text-red-400">Hapus Transaksi</span>
      </template>

      <div v-if="deleteRow" class="space-y-3">
        <p class="text-sm text-secondary">
          Yakin ingin menghapus transaksi berikut? Tindakan ini tidak dapat dibatalkan.
        </p>

        <div class="rounded border border-border bg-surface-muted p-3 text-sm space-y-2">
          <div class="flex justify-between">
            <span class="text-muted">No. Transaksi</span>
            <span class="font-mono font-medium text-foreground">{{ deleteRowLabel }}</span>
          </div>
          <div class="flex justify-between">
            <span class="text-muted">Tanggal</span>
            <span class="text-foreground">{{ dmy(deleteRow.actual_date) }}</span>
          </div>
          <div class="flex justify-between">
            <span class="text-muted">Deskripsi</span>
            <span class="max-w-[200px] truncate text-right text-foreground">
              {{ deleteRow._kind === 'tx' ? deleteRow.description : ((deleteRow.payload as Record<string,unknown>).description as string || '—') }}
            </span>
          </div>
          <div v-if="deleteRow._kind === 'tx'" class="flex justify-between">
            <span class="text-muted">Nilai</span>
            <span class="font-mono text-foreground">{{ deleteRow.amount.toLocaleString('id-ID') }}</span>
          </div>
          <div class="flex justify-between">
            <span class="text-muted">Status</span>
            <span v-if="deleteRow._kind === 'tx'" class="rounded-full bg-green-100 dark:bg-green-500/20 px-2 py-0.5 text-2xs font-medium text-green-700 dark:text-green-300">Posted</span>
            <StatusBadge v-else :status="deleteRow.status" />
          </div>
        </div>
      </div>

      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" :disabled="deleteLoading" @click="showDeleteModal = false">Batal</Button>
          <Button variant="destructive" :disabled="deleteLoading" @click="confirmDelete">
            {{ deleteLoading ? 'Menghapus...' : 'Hapus Transaksi' }}
          </Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
