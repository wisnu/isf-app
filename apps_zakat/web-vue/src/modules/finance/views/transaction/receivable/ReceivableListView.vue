<script setup lang="ts">
import { Pencil, Plus, Search } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'
import { useRouter } from 'vue-router'

import { useAuthStore } from '@/app/stores/auth.store'
import StatusBadge from '@/modules/finance/components/authorization/StatusBadge.vue'
import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { useToast } from '@/shared/composables/useToast'
import { dmy, todayIso } from '@/shared/utils/date'

// ── Types ─────────────────────────────────────────────────────────────────────
interface ReceivableRow {
  _rowKind: 'transaction'
  id: number
  transaction_no: string | null
  transaction_code: string
  transaction_type?: string
  actual_date: string
  debtor_name: string
  debtor_type: string
  amount: number
  status: string
  description: string | null
  inputer: string
}

interface SubmissionRow {
  _rowKind: 'submission'
  id: number
  actual_date: string
  transaction_type: string
  debtor_name: string
  debtor_type: string
  amount: number
  status: 'DRAFT' | 'PENDING' | 'AUTHORIZED' | 'REJECTED'
  rejection_notes: string | null
  payload: Record<string, any>
}

interface ListResponse {
  rows: Omit<ReceivableRow, '_rowKind'>[]
  pagination: { page: number; limit: number; total: number; total_pages: number }
}

// ── State ─────────────────────────────────────────────────────────────────────
const router = useRouter()
const auth = useAuthStore()
const toast = useToast()
const today = todayIso()

const txRows = ref<ReceivableRow[]>([])
const subRows = ref<SubmissionRow[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const totalPages = shallowRef(1)
const totalRec = shallowRef(0)
const hasLoaded = shallowRef(false)
const actionLoading = shallowRef<number | null>(null)

const dateFrom = shallowRef(today)
const dateTo = shallowRef(today)
const transactionType = shallowRef<'' | 'P' | 'B'>('')
const debtorType = shallowRef<'' | 'E' | 'X'>('')

const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0 })
const fmt = (n: number) => idr.format(n)

const showCount = computed(() => {
  if (!hasLoaded.value) return 'Pilih filter dan klik Tampilkan'
  if (totalRec.value === 0) return 'Tidak ada data'
  const from = (page.value - 1) * pageSize.value + 1
  const to = Math.min(page.value * pageSize.value, totalRec.value)
  return `${from}–${to} dari ${totalRec.value} data`
})

function goto(target: number) {
  page.value = Math.min(Math.max(1, target), totalPages.value || 1)
  void load()
}

function searchAndReset() {
  page.value = 1
  void load()
}

// ── Load ──────────────────────────────────────────────────────────────────────
async function load() {
  loading.value = true
  errorMsg.value = null
  try {
    const params = new URLSearchParams({
      date_from: dateFrom.value,
      date_to: dateTo.value,
      page: String(page.value),
      limit: String(pageSize.value),
    })
    if (transactionType.value) params.set('transaction_type', transactionType.value)
    if (debtorType.value) params.set('debtor_type', debtorType.value)

    const [txRes, subRes] = await Promise.all([
      api.get<ListResponse>(`/api/finance/transaction/receivable?${params}`),
      api.get<{ rows: any[] }>('/api/finance/monitoring/authorization/my-submissions/?entity_type=piutang').catch(
        () => ({ rows: [] }),
      ),
    ])

    txRows.value = (txRes.rows ?? []).map((r) => ({ ...r, _rowKind: 'transaction' as const }))
    totalRec.value = txRes.pagination?.total ?? 0
    totalPages.value = Math.max(1, txRes.pagination?.total_pages || 1)
    hasLoaded.value = true

    subRows.value = (subRes.rows ?? []).map((r: any) => ({
      _rowKind: 'submission' as const,
      id: r.id,
      actual_date: r.payload?.actual_date ?? r.submitted_at ?? today,
      transaction_type: r.payload?.transaction_type ?? '',
      debtor_name: r.payload?.debtor_name ?? '-',
      debtor_type: r.payload?.debtor_type ?? '',
      amount: r.payload?.amount ?? 0,
      status: r.status,
      rejection_notes: r.rejection_notes ?? null,
      payload: r.payload ?? {},
    }))
  } catch (e: unknown) {
    const msg = e instanceof ApiError || e instanceof Error ? e.message : 'Gagal memuat data piutang'
    errorMsg.value = msg
    toast.error(msg)
  } finally {
    loading.value = false
  }
}

// ── Submission actions ────────────────────────────────────────────────────────
async function submitDraft(id: number) {
  actionLoading.value = id
  try {
    await api.post(`/api/finance/monitoring/authorization/submission/${id}/submit`, {})
    toast.success('Submission berhasil dikirim untuk otorisasi')
    await load()
  } catch (e: unknown) {
    toast.error(e instanceof Error ? e.message : 'Gagal mengirim submission')
  } finally {
    actionLoading.value = null
  }
}

async function deleteDraft(id: number) {
  actionLoading.value = id
  try {
    await api.delete(`/api/finance/monitoring/authorization/submission/${id}`)
    toast.success('Draft dihapus')
    subRows.value = subRows.value.filter((r) => r.id !== id)
  } catch (e: unknown) {
    toast.error(e instanceof Error ? e.message : 'Gagal menghapus draft')
  } finally {
    actionLoading.value = null
  }
}

// ── Helpers ───────────────────────────────────────────────────────────────────
function typeLabel(code: string) {
  if (code === 'EAR' || code === 'P') return 'Pinjam'
  if (code === 'PEAR' || code === 'B') return 'Bayar'
  return code || '-'
}

function debtorTypeLabel(type: string) {
  if (type === 'E') return 'Karyawan'
  if (type === 'X') return 'Non-Karyawan'
  return type || '-'
}

function txStatusMeta(status: string): { label: string; cls: string } {
  switch (status) {
    case 'AUTHORIZED':
      return {
        label: 'Terotorisasi',
        cls: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300',
      }
    case 'CANCELLED':
      return {
        label: 'Dibatalkan',
        cls: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-300',
      }
    case 'PENDING':
      return {
        label: 'Pending',
        cls: 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-300',
      }
    default:
      return {
        label: status || '-',
        cls: 'bg-surface-muted text-muted',
      }
  }
}

onMounted(load)
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Piutang (Pinjam/Bayar)" subtitle="Kelola transaksi pinjam dan bayar piutang kepada karyawan dan pihak eksternal">
      <template #actions>
        <Button
          v-if="auth.hasMenu('finance.transactions.receivable')"
          size="sm"
          class="gap-1.5 h-8 text-xs"
          @click="router.push({ name: 'finance-transactions-receivable-create' })"
        >
          <Plus class="w-3.5 h-3.5" />
          Input Piutang
        </Button>
      </template>
    </PageHeader>

    <Alert v-if="errorMsg" variant="destructive">{{ errorMsg }}</Alert>

    <!-- Card: Toolbar + Pagination + Table -->
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <!-- Toolbar -->
      <div class="px-4 py-3 border-b border-border flex flex-wrap items-end gap-3">
        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Dari</label>
          <DateField v-model="dateFrom" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Sampai</label>
          <DateField v-model="dateTo" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Jenis Transaksi</label>
          <select
            v-model="transactionType"
            class="h-9 rounded-lg border border-border bg-surface px-2.5 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
          >
            <option value="">Semua</option>
            <option value="P">Pinjam (EAR)</option>
            <option value="B">Bayar (PEAR)</option>
          </select>
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Tipe Debitur</label>
          <select
            v-model="debtorType"
            class="h-9 rounded-lg border border-border bg-surface px-2.5 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
          >
            <option value="">Semua</option>
            <option value="E">Karyawan</option>
            <option value="X">Non-Karyawan</option>
          </select>
        </div>
        <Button size="sm" class="gap-1.5 h-9 text-xs" :disabled="loading" @click="searchAndReset">
          <Search class="w-3.5 h-3.5" />
          {{ loading ? 'Memuat...' : 'Tampilkan' }}
        </Button>
      </div>

      <!-- Paginator TOP -->
      <div class="px-4 py-2 border-b border-border flex items-center justify-between gap-3">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
          <template v-else>{{ showCount }}</template>
          <span v-if="subRows.length" class="ml-2 text-yellow-600 dark:text-yellow-400">(+ {{ subRows.length }} draft/pending)</span>
        </span>
        <TablePagination
          v-if="hasLoaded"
          :page="page"
          :total-pages="totalPages"
          :total="totalRec"
          :page-size="pageSize"
          :page-size-options="[25, 50, 100]"
          :loading="loading"
          @prev="goto(page - 1)"
          @next="goto(page + 1)"
          @update:page-size="(s) => { pageSize = s; goto(1) }"
        />
      </div>

      <!-- DataTable -->
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border">
            <tr>
              <th class="px-4 py-2 font-medium text-left">No. Transaksi / Draft</th>
              <th class="px-4 py-2 font-medium text-left">Tanggal</th>
              <th class="px-4 py-2 font-medium text-left">Jenis</th>
              <th class="px-4 py-2 font-medium text-left">Debitur</th>
              <th class="px-4 py-2 font-medium text-left">Tipe Debitur</th>
              <th class="px-4 py-2 font-medium text-right">Nominal</th>
              <th class="px-4 py-2 font-medium text-center">Status</th>
              <th class="px-4 py-2 font-medium text-right">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading && !hasLoaded">
              <td colspan="8" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!hasLoaded">
              <td colspan="8" class="px-4 py-8 text-center text-muted text-xs italic">
                Pilih tanggal dan klik Tampilkan untuk melihat data.
              </td>
            </tr>
            <tr v-else-if="txRows.length === 0 && subRows.length === 0">
              <td colspan="8" class="px-4 py-8 text-center text-muted text-xs italic">
                Tidak ada transaksi piutang dalam periode ini.
              </td>
            </tr>

            <!-- Submission rows (DRAFT/PENDING/REJECTED) -->
            <tr
              v-for="row in subRows"
              :key="`sub-${row.id}`"
              class="bg-amber-50/40 dark:bg-amber-900/10 hover:bg-amber-50/70 transition-colors"
            >
              <td class="px-4 py-1 font-mono text-xs text-subtle">Draft #{{ row.id }}</td>
              <td class="px-4 py-1 text-xs">{{ dmy(row.actual_date) }}</td>
              <td class="px-4 py-1 text-xs">{{ typeLabel(row.transaction_type) }}</td>
              <td class="px-4 py-1 text-xs">{{ row.debtor_name }}</td>
              <td class="px-4 py-1 text-xs">{{ debtorTypeLabel(row.debtor_type) }}</td>
              <td class="px-4 py-1 text-xs text-right font-medium tabular-nums">{{ fmt(row.amount) }}</td>
              <td class="px-4 py-1 text-center">
                <StatusBadge :status="row.status" />
              </td>
              <td class="px-4 py-1 text-right">
                <div class="flex items-center justify-end gap-1.5 flex-wrap">
                  <template v-if="row.status === 'DRAFT'">
                    <button
                      type="button"
                      class="rounded border border-primary px-2 py-0.5 text-xs font-medium text-primary hover:bg-primary hover:text-white transition disabled:opacity-50"
                      :disabled="actionLoading === row.id"
                      @click="submitDraft(row.id)"
                    >Submit</button>
                  </template>
                  <template v-else-if="row.status === 'PENDING'">
                    <span class="text-xs text-muted">Menunggu otorisasi</span>
                  </template>
                  <template v-else-if="row.status === 'REJECTED'">
                    <button
                      type="button"
                      class="rounded border border-amber-500 px-2 py-0.5 text-xs font-medium text-amber-600 dark:text-amber-400 hover:bg-amber-50 dark:hover:bg-amber-500/15 transition disabled:opacity-50"
                      :disabled="actionLoading === row.id"
                      @click="router.push({ name: 'finance-transactions-receivable-create' })"
                    >Revisi</button>
                    <button
                      type="button"
                      class="rounded border border-red-400 px-2 py-0.5 text-xs font-medium text-red-500 hover:bg-red-50 dark:hover:bg-red-500/15 transition disabled:opacity-50"
                      :disabled="actionLoading === row.id"
                      @click="deleteDraft(row.id)"
                    >Hapus</button>
                    <span
                      v-if="row.rejection_notes"
                      :title="row.rejection_notes"
                      class="cursor-help text-xs text-red-400 underline decoration-dotted"
                    >Alasan</span>
                  </template>
                </div>
              </td>
            </tr>

            <!-- Transaction rows -->
            <tr
              v-for="row in txRows"
              :key="`tx-${row.id}`"
              class="hover:bg-muted/30 transition-colors"
            >
              <td class="px-4 py-1 font-mono text-xs">{{ row.transaction_no ?? '-' }}</td>
              <td class="px-4 py-1 text-xs">{{ dmy(row.actual_date) }}</td>
              <td class="px-4 py-1 text-xs">{{ typeLabel(row.transaction_type || row.transaction_code) }}</td>
              <td class="px-4 py-1 text-xs">{{ row.debtor_name }}</td>
              <td class="px-4 py-1 text-xs">{{ debtorTypeLabel(row.debtor_type) }}</td>
              <td class="px-4 py-1 text-xs text-right font-medium tabular-nums">{{ fmt(row.amount) }}</td>
              <td class="px-4 py-1 text-center">
                <span
                  class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold"
                  :class="txStatusMeta(row.status).cls"
                >
                  {{ txStatusMeta(row.status).label }}
                </span>
              </td>
              <td class="px-4 py-1 text-right">
                <div class="flex items-center justify-end gap-1.5">
                  <button
                    v-if="row.status !== 'CANCELLED' && auth.hasMenu('finance.transactions.receivable')"
                    type="button"
                    class="inline-flex items-center gap-1 rounded px-2 py-1 text-xs font-medium text-indigo-600 hover:bg-indigo-50 dark:text-indigo-400 dark:hover:bg-indigo-900/30 transition-colors"
                    title="Edit transaksi piutang"
                    @click="router.push({ name: 'finance-transactions-receivable-edit', params: { id: row.id } })"
                  >
                    <Pencil class="w-3.5 h-3.5" />
                    Edit
                  </button>
                  <span v-else class="text-xs text-muted">{{ row.inputer || '-' }}</span>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
