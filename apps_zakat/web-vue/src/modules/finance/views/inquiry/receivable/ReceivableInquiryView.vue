<script setup lang="ts">
import { Download, Search } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'

import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { api, ApiError } from '@/shared/api/client'
import { dmy, todayIso } from '@/shared/utils/date'

interface AccountOption {
  account_no: string
  account_name: string
  branch_code: string
  ar_type: string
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
}

interface HistoryResult {
  account_no: string
  account_name: string
  branch_code: string
  ar_type: string
  beginning_balance: number
  total_debet: number
  total_kredit: number
  ending_balance: number
  rows: HistoryRow[]
}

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

const canExport = computed(() => hasLoaded.value && result.value !== null)

const arTypeLabel = (type: string) => type === 'E' ? 'Karyawan' : type === 'D' ? 'Non Karyawan' : type

const employeeAccounts = computed(() => accounts.value.filter(a => a.ar_type === 'E'))
const externalAccounts = computed(() => accounts.value.filter(a => a.ar_type === 'D'))

async function loadAccounts() {
  try {
    const data = await api.get<{ rows: AccountOption[] }>('/api/finance/inquiry/receivable/accounts')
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
      `/api/finance/inquiry/receivable/history?account_no=${encodeURIComponent(selectedAccount.value)}&begin=${begin.value}&end=${end.value}`,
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
      `/api/finance/inquiry/receivable/history/export.xlsx?account_no=${encodeURIComponent(selectedAccount.value)}&begin=${begin.value}&end=${end.value}`,
      `piutang-${selectedAccount.value}-${ts}.xlsx`,
    )
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? `Export gagal: ${e.message}` : 'Export gagal.'
  } finally {
    exporting.value = false
  }
}

onMounted(() => loadAccounts())
</script>

<template>
  <div class="space-y-4">
    <div>
      <h1 class="text-xl font-bold tracking-tight">Piutang Karyawan / Non Karyawan</h1>
      <p class="text-sm text-muted">Histori mutasi rekening piutang per debitur.</p>
    </div>

    <!-- Filter -->
    <div class="rounded-xl border border-border bg-surface p-4 flex flex-wrap items-end gap-4">
      <div data-guide="receivable-inquiry.account" class="flex flex-col gap-1 min-w-[20rem] flex-1">
        <label class="text-xs font-medium text-muted">Rekening Piutang</label>
        <Select
          size="sm"
          v-model="selectedAccount"
        >
          <option value="">— Pilih rekening —</option>
          <optgroup v-if="employeeAccounts.length" label="Karyawan">
            <option v-for="a in employeeAccounts" :key="a.account_no" :value="a.account_no">
              {{ a.account_no }} — {{ a.account_name }}
            </option>
          </optgroup>
          <optgroup v-if="externalAccounts.length" label="Non Karyawan">
            <option v-for="a in externalAccounts" :key="a.account_no" :value="a.account_no">
              {{ a.account_no }} — {{ a.account_name }}
            </option>
          </optgroup>
        </Select>
      </div>
      <div data-guide="receivable-inquiry.period" class="flex flex-col gap-1">
        <label class="text-xs font-medium text-muted">Tanggal Awal</label>
        <DateField v-model="begin" />
      </div>
      <div class="flex flex-col gap-1">
        <label class="text-xs font-medium text-muted">Tanggal Akhir</label>
        <DateField v-model="end" />
      </div>
      <div class="flex gap-2">
        <Button size="sm" data-guide="receivable-inquiry.show" class="gap-1.5 h-9" :disabled="loading" @click="load">
          <Search class="w-4 h-4" :class="{ 'animate-pulse': loading }" />
          Tampilkan
        </Button>
        <Button
          size="sm"
          variant="outline"
          data-guide="receivable-inquiry.export"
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
      <!-- Account info badge -->
      <div class="flex items-center gap-2 text-sm">
        <span class="text-muted">Rekening:</span>
        <strong>{{ result.account_no }}</strong>
        <span class="text-muted">—</span>
        <span>{{ result.account_name }}</span>
        <span
          class="rounded-full px-2 py-0.5 text-xs font-medium"
          :class="result.ar_type === 'E'
            ? 'bg-blue-100 text-blue-700 dark:bg-blue-900 dark:text-blue-300'
            : 'bg-amber-100 text-amber-700 dark:bg-amber-900 dark:text-amber-300'"
        >
          {{ arTypeLabel(result.ar_type) }}
        </span>
        <span class="ml-1 text-xs text-muted">({{ result.rows.length }} transaksi)</span>
      </div>

      <!-- Balance summary cards -->
      <div data-guide="receivable-inquiry.summary" class="grid grid-cols-2 sm:grid-cols-4 gap-3">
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
      <div data-guide="receivable-inquiry.table" class="rounded-b-xl border border-border overflow-hidden">
        <DataTable
          :value="pagedRows"
          size="small"
          striped-rows
          class="w-full"
        >
          <Column class="min-w-[9rem]" field="actual_date" header="Tanggal">
            <template #body="{ data }">{{ dmy(data.actual_date) }}</template>
          </Column>
          <Column class="min-w-[7rem]" field="transaction_code" header="Kode" />
          <Column class="min-w-[11rem]" field="transaction_no" header="No. Transaksi" />
          <Column class="min-w-[10rem] text-right" field="debet" header="Debet">
            <template #body="{ data }">
              <span v-if="data.debet" class="text-blue-600 dark:text-blue-400 tabular-nums">{{ fmt(data.debet) }}</span>
            </template>
          </Column>
          <Column class="min-w-[10rem] text-right" field="kredit" header="Kredit">
            <template #body="{ data }">
              <span v-if="data.kredit" class="text-orange-600 dark:text-orange-400 tabular-nums">{{ fmt(data.kredit) }}</span>
            </template>
          </Column>
          <Column class="min-w-[10rem] text-right" field="running_balance" header="Saldo">
            <template #body="{ data }">
              <span class="font-medium tabular-nums">{{ fmt(data.running_balance) }}</span>
            </template>
          </Column>
          <Column class="min-w-[14rem]" field="description" header="Keterangan" />
          <Column class="min-w-[9rem]" field="reference_no" header="Ref" />
          <Column class="min-w-[8rem]" field="inputer" header="Inputer" />
          <Column class="min-w-[10rem]" field="auth_status" header="Status" />
        </DataTable>

        <div v-if="result.rows.length === 0" class="p-8 text-center text-muted">
          Tidak ada transaksi dalam periode ini.
        </div>
      </div>
    </template>
  </div>
</template>
