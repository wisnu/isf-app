<script setup lang="ts">
import { CircleCheck, Clock, Download, Hourglass, Search } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'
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
  source_transaction_no: string | null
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

// API mengembalikan seluruh mutasi (saldo berjalan dihitung server) → paginasi sisi klien.
const page = shallowRef(1)
const pageSize = shallowRef(25)
const totalRows = computed(() => result.value?.rows.length ?? 0)
const totalPages = computed(() => Math.max(1, Math.ceil(totalRows.value / pageSize.value)))
const pagedRows = computed(() => {
  const rows = result.value?.rows ?? []
  const start = (page.value - 1) * pageSize.value
  return rows.slice(start, start + pageSize.value)
})
const showCount = computed(() => {
  const total = totalRows.value
  if (!total) return '0 transaksi'
  const from = (page.value - 1) * pageSize.value + 1
  const to = Math.min(page.value * pageSize.value, total)
  return `Menampilkan ${from.toLocaleString('id-ID')}–${to.toLocaleString('id-ID')} dari ${total.toLocaleString('id-ID')} transaksi`
})
function goto(pp: number) {
  page.value = Math.min(Math.max(1, pp), totalPages.value)
}

const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0 })
const fmt = (n: number | null | undefined) => idr.format(Math.round(n ?? 0))

// Ringkasan status LPJ untuk transaksi UM (CA) dalam periode tampil.
const lpjSummary = computed(() => {
  const ca = (result.value?.rows ?? []).filter(r => r.transaction_code === 'CA')
  const settled = ca.filter(r => r.settlement_transaction_no).length
  const pending = ca.filter(r => !r.settlement_transaction_no && r.pending_settlement_status).length
  return { total: ca.length, settled, pending, open: ca.length - settled - pending }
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
      <div class="flex flex-col gap-1 min-w-[16rem] flex-1">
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
      <div class="flex flex-col gap-1">
        <label class="text-xs font-medium text-muted">Tanggal Awal</label>
        <DateField v-model="begin" />
      </div>
      <div class="flex flex-col gap-1">
        <label class="text-xs font-medium text-muted">Tanggal Akhir</label>
        <DateField v-model="end" />
      </div>
      <div class="flex gap-2">
        <Button size="sm" class="gap-1.5 h-9" :disabled="loading" @click="load">
          <Search class="w-4 h-4" :class="{ 'animate-pulse': loading }" />
          Tampilkan
        </Button>
        <Button
          size="sm"
          variant="outline"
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
      <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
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
        <span v-if="lpjSummary.total" class="flex flex-wrap items-center gap-2 text-xs">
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
        <!-- Paginator TOP -->
        <div class="flex items-center justify-between rounded-t-xl border border-b-0 border-border bg-surface px-4 py-2 flex-wrap gap-x-3 gap-y-2">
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
        <div class="rounded-b-xl border border-border bg-surface overflow-hidden">
          <AppDataTable :value="pagedRows" data-key="transaction_item_id">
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
            <Column header="Keterangan" class="min-w-[16rem] max-w-[28rem]" :pt="th()">
              <template #body="{ data }">
                <div class="line-clamp-2 break-words" :title="data.description ?? ''">{{ data.description || '—' }}</div>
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
        </div>
      </div>
    </template>
  </div>
</template>
