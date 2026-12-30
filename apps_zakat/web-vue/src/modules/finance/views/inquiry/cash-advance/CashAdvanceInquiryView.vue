<script setup lang="ts">
import { CircleCheck, Clock, Download, Hourglass, Search } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute } from 'vue-router'
import Column from 'primevue/column'

import Alert from '@/shared/components/Alert.vue'
import AppDataTable from '@/shared/components/AppDataTable.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { api, ApiError } from '@/shared/api/client'
import { dmy, todayIso } from '@/shared/utils/date'
import { useAuthStore } from '@/app/stores/auth.store'

interface AccountOption {
  account_no: string
  account_name: string
  branch_code: string
}

interface HistoryRow {
  transaction_item_id: number
  actual_date: string
  transaction_code: string | null
  mutation_type: string
  amount: number
  debet: number
  kredit: number
  running_balance: number
  reference_no: string | null
  description: string | null
  transaction_no: string | null
  inputer: string | null
  auth_status: string
  settlement_transaction_no: string | null
  settlement_date: string | null
  settlement_amount: number | null
  source_transaction_no: string | null
  source_date: string | null
  pending_settlement_status: 'PENDING' | 'PROCESSING' | null
  pending_settlement_submitted_at: string | null
  pending_settlement_submitted_by: string | null
}

interface HistoryResult {
  account_no: string
  account_name: string
  branch_code: string
  beginning_balance: number
  total_debet: number
  total_kredit: number
  ending_balance: number
  rows: HistoryRow[]
}

const auth = useAuthStore()
const route = useRoute()
const today = todayIso()
const p = (n: number) => String(n).padStart(2, '0')
const thisYearStart = `${new Date().getFullYear()}-01-01`

const accounts = ref<AccountOption[]>([])
const selectedAccount = shallowRef('')
const begin = shallowRef(thisYearStart)
const end = shallowRef(today)

const result = ref<HistoryResult | null>(null)
const loading = shallowRef(false)
const exporting = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const hasLoaded = shallowRef(false)

// ── Tampilan: mutasi (flat, saldo berjalan) atau pasangan UM ↔ LPJ ──────────
type ViewMode = 'mutation' | 'pair'
const viewMode = shallowRef<ViewMode>('pair')

type PairStatus = 'settled' | 'pending' | 'open' | 'other'
type PairFilter = 'all' | 'open' | 'pending' | 'settled'
interface PairRow {
  key: string
  status: PairStatus
  // Sisi UM (CA). outOfPeriod = UM di luar rentang tanggal (hanya LPJ-nya yang tampil di periode).
  ca: { date: string | null; no: string | null; amount: number | null; description: string | null; reference_no: string | null; outOfPeriod: boolean } | null
  lpj: { date: string | null; no: string | null; amount: number | null; description: string | null } | null
  pending: { status: string; submitted_at: string | null; submitted_by: string | null } | null
  other: HistoryRow | null  // mutasi selain CA/CAR (mis. saldo migrasi)
  ageDays: number | null    // umur UM yang belum LPJ (hari)
}

const daysSince = (iso: string | null) =>
  iso ? Math.max(0, Math.floor((Date.parse(today) - Date.parse(iso)) / 86_400_000)) : null

const pairs = computed<PairRow[]>(() => {
  const rows = result.value?.rows ?? []
  const caNos = new Set(rows.filter(r => r.transaction_code === 'CA').map(r => r.transaction_no))
  const carByNo = new Map(rows.filter(r => r.transaction_code === 'CAR').map(r => [r.transaction_no, r]))
  const out: PairRow[] = []
  for (const r of rows) {
    if (r.transaction_code === 'CA') {
      const car = r.settlement_transaction_no ? carByNo.get(r.settlement_transaction_no) : undefined
      const status: PairStatus = r.settlement_transaction_no ? 'settled' : r.pending_settlement_status ? 'pending' : 'open'
      out.push({
        key: `ca-${r.transaction_item_id}`,
        status,
        ca: { date: r.actual_date, no: r.transaction_no, amount: r.amount, description: r.description, reference_no: r.reference_no, outOfPeriod: false },
        lpj: r.settlement_transaction_no
          ? { date: r.settlement_date, no: r.settlement_transaction_no, amount: r.settlement_amount, description: car?.description ?? null }
          : null,
        pending: status === 'pending'
          ? { status: r.pending_settlement_status!, submitted_at: r.pending_settlement_submitted_at, submitted_by: r.pending_settlement_submitted_by }
          : null,
        other: null,
        ageDays: status === 'settled' ? null : daysSince(r.actual_date),
      })
    } else if (r.transaction_code === 'CAR') {
      // LPJ yang UM-nya ada di periode sudah tampil di baris UM tsb.
      if (r.source_transaction_no && caNos.has(r.source_transaction_no)) continue
      out.push({
        key: `car-${r.transaction_item_id}`,
        status: 'settled',
        ca: r.source_transaction_no
          ? { date: r.source_date, no: r.source_transaction_no, amount: null, description: null, reference_no: null, outOfPeriod: true }
          : null,
        lpj: { date: r.actual_date, no: r.transaction_no, amount: r.amount, description: r.description },
        pending: null,
        other: null,
        ageDays: null,
      })
    } else {
      out.push({ key: `x-${r.transaction_item_id}`, status: 'other', ca: null, lpj: null, pending: null, other: r, ageDays: null })
    }
  }
  return out
})

const pairFilter = shallowRef<PairFilter>('all')
const pairFilters: { value: PairFilter; label: string }[] = [
  { value: 'all', label: 'Semua' },
  { value: 'open', label: 'Belum LPJ' },
  { value: 'pending', label: 'Menunggu otorisasi' },
  { value: 'settled', label: 'Sudah LPJ' },
]
const filteredPairs = computed(() =>
  pairFilter.value === 'all' ? pairs.value : pairs.value.filter(p => p.status === pairFilter.value),
)

// API mengembalikan seluruh mutasi (saldo berjalan dihitung server) → paginasi sisi klien.
const page = shallowRef(1)
const pageSize = shallowRef(25)
const activeList = computed<unknown[]>(() =>
  viewMode.value === 'pair' ? filteredPairs.value : (result.value?.rows ?? []),
)
const totalRows = computed(() => activeList.value.length)
const totalPages = computed(() => Math.max(1, Math.ceil(totalRows.value / pageSize.value)))
const pageSlice = <T,>(list: T[]) => list.slice((page.value - 1) * pageSize.value, page.value * pageSize.value)
const pagedRows = computed(() => pageSlice(result.value?.rows ?? []))
const pagedPairs = computed(() => pageSlice(filteredPairs.value))
const showCount = computed(() => {
  const total = totalRows.value
  const unit = viewMode.value === 'pair' ? 'uang muka' : 'transaksi'
  if (!total) return `0 ${unit}`
  const from = (page.value - 1) * pageSize.value + 1
  const to = Math.min(page.value * pageSize.value, total)
  return `Menampilkan ${from.toLocaleString('id-ID')}–${to.toLocaleString('id-ID')} dari ${total.toLocaleString('id-ID')} ${unit}`
})
watch([viewMode, pairFilter], () => { page.value = 1 })
function goto(pp: number) {
  page.value = Math.min(Math.max(1, pp), totalPages.value)
}

const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0 })
const fmt = (n: number | null | undefined) => idr.format(Math.round(n ?? 0))

// Ringkasan status LPJ per uang muka (termasuk UM di luar periode yang LPJ-nya ada di periode).
const lpjSummary = computed(() => {
  const um = pairs.value.filter(p => p.status !== 'other')
  const count = (st: PairStatus) => um.filter(p => p.status === st).length
  return { total: um.length, settled: count('settled'), pending: count('pending'), open: count('open') }
})

const th = (extra = '') => ({ headerCell: { class: `whitespace-nowrap ${extra}` } })

const canExport = computed(() => hasLoaded.value && result.value !== null)

async function loadAccounts() {
  try {
    const data = await api.get<{ rows: AccountOption[] }>('/api/finance/inquiry/cash-advance/accounts')
    accounts.value = data.rows
  } catch {
    accounts.value = []
  }
}

async function load() {
  if (!selectedAccount.value) {
    errorMsg.value = 'Pilih rekening terlebih dahulu.'
    return
  }
  loading.value = true
  errorMsg.value = null
  result.value = null
  page.value = 1
  try {
    result.value = await api.get<HistoryResult>(
      `/api/finance/inquiry/cash-advance/history?account_no=${encodeURIComponent(selectedAccount.value)}&begin=${begin.value}&end=${end.value}`,
    )
    hasLoaded.value = true
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data.'
  } finally {
    loading.value = false
  }
}

async function exportXlsx() {
  if (!selectedAccount.value) return
  exporting.value = true
  errorMsg.value = null
  try {
    const n = new Date()
    const ts = `${n.getFullYear()}${p(n.getMonth() + 1)}${p(n.getDate())}-${p(n.getHours())}${p(n.getMinutes())}`
    await api.downloadBlob(
      `/api/finance/inquiry/cash-advance/history/export.xlsx?account_no=${encodeURIComponent(selectedAccount.value)}&begin=${begin.value}&end=${end.value}`,
      `uangmuka-${selectedAccount.value}-${ts}.xlsx`,
    )
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? `Export gagal: ${e.message}` : 'Export gagal.'
  } finally {
    exporting.value = false
  }
}

// Deep-link dari Monitoring Uang Muka: ?account_no= hanya prefill; harus ada di daftar rekening
// (sudah ter-scope cabang oleh BFF), param tak dikenal diabaikan.
onMounted(async () => {
  await loadAccounts()
  const q = route.query.account_no
  const accountNo = typeof q === 'string' ? q : ''
  if (accountNo && accounts.value.some(a => a.account_no === accountNo)) {
    selectedAccount.value = accountNo
    await load()
  }
})
</script>

<template>
  <div class="space-y-4">
    <div>
      <h1 class="text-xl font-bold tracking-tight">Uang Muka Kegiatan</h1>
      <p class="text-sm text-muted">Histori mutasi rekening uang muka karyawan.</p>
    </div>

    <!-- Filter -->
    <div class="rounded-xl border border-border bg-surface p-4 flex flex-wrap items-end gap-4">
      <div data-guide="cash-advance-inquiry.account" class="flex flex-col gap-1 min-w-[16rem] flex-1">
        <label class="text-xs font-medium text-muted">Rekening Uang Muka</label>
        <Select
          size="sm"
          v-model="selectedAccount"
        >
          <option value="">— Pilih rekening —</option>
          <option v-for="a in accounts" :key="a.account_no" :value="a.account_no">
            {{ a.account_no }} — {{ a.account_name }}
          </option>
        </Select>
      </div>
      <div data-guide="cash-advance-inquiry.period" class="flex flex-col gap-1">
        <label class="text-xs font-medium text-muted">Tanggal Awal</label>
        <DateField v-model="begin" />
      </div>
      <div class="flex flex-col gap-1">
        <label class="text-xs font-medium text-muted">Tanggal Akhir</label>
        <DateField v-model="end" />
      </div>
      <div class="flex gap-2">
        <Button size="sm" data-guide="cash-advance-inquiry.show" class="gap-1.5 h-9" :disabled="loading" @click="load">
          <Search class="w-4 h-4" :class="{ 'animate-pulse': loading }" />
          Tampilkan
        </Button>
        <Button
          size="sm"
          variant="outline"
          data-guide="cash-advance-inquiry.export"
          class="gap-1.5 h-9"
          :disabled="!canExport || exporting"
          @click="exportXlsx"
        >
          <Download class="w-4 h-4" />
          Export
        </Button>
      </div>
    </div>

    <Alert v-if="errorMsg" variant="destructive" :message="errorMsg" />

    <!-- Empty / prompt state -->
    <div
      v-if="!hasLoaded && !loading"
      class="rounded-xl border border-border bg-surface p-12 text-center text-muted"
    >
      Pilih rekening dan rentang tanggal lalu klik <strong>Tampilkan</strong>.
    </div>

    <!-- Summary + Table -->
    <template v-if="result">
      <!-- Balance summary cards -->
      <div data-guide="cash-advance-inquiry.summary" class="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div class="rounded-xl border border-border bg-surface p-4">
          <div class="text-xs text-muted mb-1">Saldo Awal</div>
          <div class="text-lg font-semibold tabular-nums">{{ fmt(result.beginning_balance) }}</div>
        </div>
        <div class="rounded-xl border border-border bg-surface p-4">
          <div class="text-xs text-muted mb-1">Total Debet</div>
          <div class="text-lg font-semibold tabular-nums text-blue-600 dark:text-blue-400">{{ fmt(result.total_debet) }}</div>
        </div>
        <div class="rounded-xl border border-border bg-surface p-4">
          <div class="text-xs text-muted mb-1">Total Kredit</div>
          <div class="text-lg font-semibold tabular-nums text-orange-600 dark:text-orange-400">{{ fmt(result.total_kredit) }}</div>
        </div>
        <div class="rounded-xl border border-border bg-surface p-4">
          <div class="text-xs text-muted mb-1">Saldo Akhir</div>
          <div class="text-lg font-bold tabular-nums">{{ fmt(result.ending_balance) }}</div>
        </div>
      </div>

      <!-- Account info + ringkasan LPJ -->
      <div class="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-muted">
        <span>
          Rekening: <strong class="text-foreground">{{ result.account_no }}</strong> — {{ result.account_name }}
          <span class="ml-1 text-xs">({{ result.rows.length }} transaksi)</span>
        </span>
        <span v-if="lpjSummary.total" data-guide="cash-advance-inquiry.lpj-summary" class="flex flex-wrap items-center gap-2 text-xs">
          <span class="inline-flex items-center gap-1 rounded-full border border-positive/30 bg-positive/10 px-2 py-0.5 font-medium text-positive">
            <CircleCheck class="w-3.5 h-3.5" /> {{ lpjSummary.settled }} sudah LPJ
          </span>
          <span class="inline-flex items-center gap-1 rounded-full border border-warning/30 bg-warning/10 px-2 py-0.5 font-medium text-warning">
            <Clock class="w-3.5 h-3.5" /> {{ lpjSummary.open }} belum LPJ
          </span>
          <span
            v-if="lpjSummary.pending"
            class="inline-flex items-center gap-1 rounded-full border border-blue-600/30 bg-blue-600/10 px-2 py-0.5 font-medium text-blue-600 dark:text-blue-400"
          >
            <Hourglass class="w-3.5 h-3.5" /> {{ lpjSummary.pending }} LPJ menunggu otorisasi
          </span>
        </span>
      </div>

      <div>
        <!-- Toolbar: bentuk tampilan + filter status (mode pasangan) -->
        <div class="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-t-xl border border-b-0 border-border bg-surface px-4 py-2">
          <div data-guide="cash-advance-inquiry.view-mode" class="inline-flex rounded-lg border border-border p-0.5 text-xs" role="group" aria-label="Bentuk tampilan">
            <button
              v-for="m in ([['pair', 'UM ↔ LPJ'], ['mutation', 'Mutasi']] as const)"
              :key="m[0]"
              type="button"
              class="rounded-md px-3 py-1 font-medium transition-colors cursor-pointer"
              :class="viewMode === m[0] ? 'bg-primary text-primary-foreground' : 'text-muted hover:text-foreground'"
              :aria-pressed="viewMode === m[0]"
              @click="viewMode = m[0]"
            >
              {{ m[1] }}
            </button>
          </div>
          <div v-if="viewMode === 'pair'" data-guide="cash-advance-inquiry.status-filter" class="flex flex-wrap items-center gap-1.5 text-xs" role="group" aria-label="Filter status LPJ">
            <button
              v-for="f in pairFilters"
              :key="f.value"
              type="button"
              class="rounded-full border px-2.5 py-0.5 transition-colors cursor-pointer"
              :class="pairFilter === f.value ? 'border-primary bg-primary/10 font-medium text-primary' : 'border-border text-muted hover:text-foreground'"
              :aria-pressed="pairFilter === f.value"
              @click="pairFilter = f.value"
            >
              {{ f.label }}
            </button>
          </div>
        </div>

        <!-- Paginator TOP -->
        <div class="flex items-center justify-between border border-b-0 border-border bg-surface px-4 py-2 flex-wrap gap-x-3 gap-y-2">
          <span class="text-xs text-muted">{{ showCount }}</span>
          <TablePagination
            :page="page"
            :total-pages="totalPages"
            :page-size="pageSize"
            @prev="goto(page - 1)"
            @next="goto(page + 1)"
            @update:page-size="pageSize = $event; goto(1)"
          />
        </div>

        <!-- Transaction table -->
        <div data-guide="cash-advance-inquiry.table" class="rounded-b-xl border border-border bg-surface overflow-hidden">
          <AppDataTable v-if="viewMode === 'mutation'" :value="pagedRows" data-key="transaction_item_id">
            <Column field="actual_date" header="Tanggal" :pt="th()">
              <template #body="{ data }">
                <span class="whitespace-nowrap tabular-nums">{{ dmy(data.actual_date) }}</span>
              </template>
            </Column>
            <Column header="No. Transaksi" :pt="th()">
              <template #body="{ data }">
                <div class="whitespace-nowrap font-mono text-xs">{{ data.transaction_no || '—' }}</div>
                <div class="mt-0.5 flex items-center gap-1.5 text-2xs text-muted">
                  <span class="rounded bg-surface-muted px-1.5 py-px font-semibold">{{ data.transaction_code || '—' }}</span>
                  <span v-if="data.reference_no">Ref {{ data.reference_no }}</span>
                </div>
              </template>
            </Column>
            <Column header="Keterangan" class="min-w-[14rem] max-w-[22rem]" :pt="th()">
              <template #body="{ data }">
                <div class="line-clamp-2 whitespace-normal break-words" :title="data.description ?? ''">{{ data.description || '—' }}</div>
              </template>
            </Column>
            <Column header="Debet" class="text-right" :pt="th('text-right')">
              <template #body="{ data }">
                <span v-if="data.debet" class="whitespace-nowrap tabular-nums text-blue-600 dark:text-blue-400">{{ fmt(data.debet) }}</span>
              </template>
            </Column>
            <Column header="Kredit" class="text-right" :pt="th('text-right')">
              <template #body="{ data }">
                <span v-if="data.kredit" class="whitespace-nowrap tabular-nums text-orange-600 dark:text-orange-400">{{ fmt(data.kredit) }}</span>
              </template>
            </Column>
            <Column header="Saldo" class="text-right" :pt="th('text-right')">
              <template #body="{ data }">
                <span class="whitespace-nowrap font-medium tabular-nums">{{ fmt(data.running_balance) }}</span>
              </template>
            </Column>
            <Column header="LPJ" class="min-w-[12rem]" :pt="th()">
              <template #body="{ data }">
                <template v-if="data.transaction_code === 'CA'">
                  <template v-if="data.settlement_transaction_no">
                    <span class="inline-flex items-center gap-1 rounded-full border border-positive/30 bg-positive/10 px-2 py-0.5 text-2xs font-medium text-positive">
                      <CircleCheck class="w-3 h-3" /> Sudah LPJ
                    </span>
                    <div class="mt-0.5 whitespace-nowrap text-2xs text-muted">
                      <span class="font-mono">{{ data.settlement_transaction_no }}</span>
                      <span v-if="data.settlement_date"> · {{ dmy(data.settlement_date) }}</span>
                    </div>
                  </template>
                  <template v-else-if="data.pending_settlement_status">
                    <span class="inline-flex items-center gap-1 rounded-full border border-blue-600/30 bg-blue-600/10 px-2 py-0.5 text-2xs font-medium text-blue-600 dark:text-blue-400">
                      <Hourglass class="w-3 h-3" />
                      {{ data.pending_settlement_status === 'PROCESSING' ? 'LPJ diproses' : 'LPJ menunggu otorisasi' }}
                    </span>
                    <div v-if="data.pending_settlement_submitted_at" class="mt-0.5 whitespace-nowrap text-2xs text-muted">
                      Diajukan {{ dmy(data.pending_settlement_submitted_at) }}
                      <span v-if="data.pending_settlement_submitted_by"> · {{ data.pending_settlement_submitted_by }}</span>
                    </div>
                  </template>
                  <span
                    v-else
                    class="inline-flex items-center gap-1 rounded-full border border-warning/30 bg-warning/10 px-2 py-0.5 text-2xs font-medium text-warning"
                  >
                    <Clock class="w-3 h-3" /> Belum LPJ
                  </span>
                </template>
                <div v-else-if="data.source_transaction_no" class="whitespace-nowrap text-2xs text-muted">
                  LPJ atas <span class="font-mono">{{ data.source_transaction_no }}</span>
                </div>
              </template>
            </Column>
            <Column header="Inputer / Status" :pt="th()">
              <template #body="{ data }">
                <div class="whitespace-nowrap">{{ data.inputer || '—' }}</div>
                <div
                  class="whitespace-nowrap text-2xs"
                  :class="data.auth_status === 'Sudah Otorisasi' ? 'text-muted' : 'text-warning font-medium'"
                >
                  {{ data.auth_status }}
                </div>
              </template>
            </Column>
            <template #empty>Tidak ada transaksi dalam periode ini.</template>
          </AppDataTable>

          <!-- Pasangan UM ↔ LPJ: satu baris per uang muka -->
          <AppDataTable v-else :value="pagedPairs" data-key="key">
            <Column header="Uang Muka" :pt="th()">
              <template #body="{ data }">
                <template v-if="data.ca">
                  <div class="whitespace-nowrap font-mono text-xs">{{ data.ca.no || '—' }}</div>
                  <div class="mt-0.5 whitespace-nowrap text-2xs text-muted">
                    {{ dmy(data.ca.date) }}
                    <span v-if="data.ca.reference_no"> · Ref {{ data.ca.reference_no }}</span>
                    <span v-if="data.ca.outOfPeriod" class="italic"> · di luar periode</span>
                  </div>
                </template>
                <template v-else-if="data.other">
                  <div class="whitespace-nowrap font-mono text-xs">{{ data.other.transaction_no || '—' }}</div>
                  <div class="mt-0.5 whitespace-nowrap text-2xs text-muted">
                    {{ dmy(data.other.actual_date) }} · {{ data.other.transaction_code || '—' }}
                  </div>
                </template>
              </template>
            </Column>
            <Column header="Keterangan" class="min-w-[14rem] max-w-[24rem]" :pt="th()">
              <template #body="{ data }">
                <div
                  class="line-clamp-2 whitespace-normal break-words"
                  :title="data.ca?.description ?? data.lpj?.description ?? data.other?.description ?? ''"
                >
                  {{ data.ca?.description || data.lpj?.description || data.other?.description || '—' }}
                </div>
              </template>
            </Column>
            <Column header="Nominal UM" class="text-right" :pt="th('text-right')">
              <template #body="{ data }">
                <span v-if="data.ca?.amount != null" class="whitespace-nowrap tabular-nums text-blue-600 dark:text-blue-400">{{ fmt(data.ca.amount) }}</span>
                <span v-else-if="data.other" class="whitespace-nowrap tabular-nums">
                  {{ data.other.debet ? fmt(data.other.debet) : `(${fmt(data.other.kredit)})` }}
                </span>
                <span v-else class="text-muted">—</span>
              </template>
            </Column>
            <Column header="LPJ" class="border-l border-border" :pt="th('border-l border-border')">
              <template #body="{ data }">
                <template v-if="data.lpj">
                  <div class="whitespace-nowrap font-mono text-xs">{{ data.lpj.no }}</div>
                  <div class="mt-0.5 whitespace-nowrap text-2xs text-muted">{{ dmy(data.lpj.date) }}</div>
                </template>
                <div v-else-if="data.pending" class="whitespace-nowrap text-2xs text-muted">
                  Diajukan {{ dmy(data.pending.submitted_at) }}
                  <span v-if="data.pending.submitted_by"> · {{ data.pending.submitted_by }}</span>
                </div>
                <span v-else-if="data.status !== 'other'" class="text-muted">—</span>
              </template>
            </Column>
            <Column header="Nominal LPJ" class="text-right" :pt="th('text-right')">
              <template #body="{ data }">
                <span v-if="data.lpj?.amount != null" class="whitespace-nowrap tabular-nums text-orange-600 dark:text-orange-400">{{ fmt(data.lpj.amount) }}</span>
              </template>
            </Column>
            <Column header="Status" :pt="th()">
              <template #body="{ data }">
                <span
                  v-if="data.status === 'settled'"
                  class="inline-flex items-center gap-1 whitespace-nowrap rounded-full border border-positive/30 bg-positive/10 px-2 py-0.5 text-2xs font-medium text-positive"
                >
                  <CircleCheck class="w-3 h-3" /> Sudah LPJ
                </span>
                <span
                  v-else-if="data.status === 'pending'"
                  class="inline-flex items-center gap-1 whitespace-nowrap rounded-full border border-blue-600/30 bg-blue-600/10 px-2 py-0.5 text-2xs font-medium text-blue-600 dark:text-blue-400"
                >
                  <Hourglass class="w-3 h-3" />
                  {{ data.pending?.status === 'PROCESSING' ? 'LPJ diproses' : 'Menunggu otorisasi' }}
                </span>
                <span
                  v-else-if="data.status === 'open'"
                  class="inline-flex items-center gap-1 whitespace-nowrap rounded-full border border-warning/30 bg-warning/10 px-2 py-0.5 text-2xs font-medium text-warning"
                >
                  <Clock class="w-3 h-3" /> Belum LPJ
                </span>
                <span v-else class="text-2xs text-muted">Mutasi lain</span>
                <div v-if="data.ageDays != null" class="mt-0.5 whitespace-nowrap text-2xs text-muted tabular-nums">
                  {{ data.ageDays.toLocaleString('id-ID') }} hari
                </div>
              </template>
            </Column>
            <template #empty>
              {{ pairFilter === 'all' ? 'Tidak ada uang muka dalam periode ini.' : 'Tidak ada uang muka dengan status ini.' }}
            </template>
          </AppDataTable>
        </div>
      </div>
    </template>
  </div>
</template>
