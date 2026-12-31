<script setup lang="ts">
import { Plus, Printer, Search } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'
import { useRouter } from 'vue-router'

import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import DateField from '@/shared/components/DateField.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import { findSelected, toSelectOptions } from '@/shared/utils/select-options'
import StatusBadge from '@/modules/finance/components/authorization/StatusBadge.vue'
import AppTable from '@/shared/components/AppTable.vue'
import { api } from '@/shared/api/client'
import { dmy, todayIso } from '@/shared/utils/date'
import { useToast } from '@/shared/composables/useToast'
import { useAuthStore } from '@/app/stores/auth.store'
import type { MenuKey } from '@/shared/constants/menu-keys'

interface PengembalianRow {
  transaction_id: number
  transaction_no: string | null
  actual_date: string
  employee_name: string
  employee_id: string
  amount: number
  auth_status: string
  branch_code: string
  inputer: string
  description: string | null
  reference_no: string | null
}

interface EmployeeLookup {
  employee_id: string
  employee_name: string
  employee_number: string
}

interface ListResponse {
  rows: PengembalianRow[]
  pagination: { page: number; limit: number; total: number; total_pages: number }
}

const auth = useAuthStore()
const router = useRouter()
const toast = useToast()
const today = todayIso()

const rows = ref<PengembalianRow[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const totalPages = shallowRef(1)
const totalRec = shallowRef(0)
const hasLoaded = shallowRef(false)

const dateFrom = shallowRef(today)
const dateTo = shallowRef(today)
const selectedEmployee = ref<EmployeeLookup | null>(null)
const employeeOptions = ref<EmployeeLookup[]>([])

const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0 })
const fmt = (n: number) => idr.format(n)

const showCount = computed(() => {
  const from = (page.value - 1) * pageSize.value + 1
  const to = Math.min(page.value * pageSize.value, totalRec.value)
  if (!hasLoaded.value) return 'Pilih periode dan klik Tampilkan'
  return totalRec.value > 0 ? `Showing ${from}–${to} of ${totalRec.value} records` : 'Tidak ada data'
})

function goto(target: number) {
  page.value = Math.min(Math.max(1, target), totalPages.value || 1)
  load()
}

async function searchEmployees(query: string) {
  if (!query.trim()) { employeeOptions.value = []; return }
  try {
    const res = await api.get<{ rows: EmployeeLookup[] }>(
      `/api/finance/transaction/cash-advance/lookup/employee?search=${encodeURIComponent(query.trim())}&active_only=false`
    )
    employeeOptions.value = res.rows ?? []
  } catch { employeeOptions.value = [] }
}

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
    if (selectedEmployee.value) params.set('employee_id', String(selectedEmployee.value.employee_id))
    const res = await api.get<ListResponse>(`/api/finance/transaction/cash-advance-settlement/?${params}`)
    rows.value = res.rows ?? []
    totalRec.value = res.pagination.total
    totalPages.value = res.pagination.total_pages
    hasLoaded.value = true
  } catch (e: unknown) {
    errorMsg.value = e instanceof Error ? e.message : 'Gagal memuat data'
    toast.error('Gagal memuat data pengembalian uang muka')
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="space-y-0">
    <PageHeader
      title="Pengembalian Uang Muka"
      subtitle="Daftar transaksi pengembalian (LPJ) uang muka karyawan"
    >
      <template #actions>
        <Button
          data-guide="cash-advance-lpj-list.create"
          v-if="auth.hasMenu('finance.transactions.cash_advance_lpj' as MenuKey)"
          size="sm"
          class="gap-1.5 h-8 text-xs"
          @click="router.push({ name: 'finance-transactions-cash-advance-lpj-create' })"
        >
          <Plus class="w-3.5 h-3.5" />
          Input Baru
        </Button>
      </template>
    </PageHeader>

    <Alert v-if="errorMsg" variant="destructive" class="mb-3">{{ errorMsg }}</Alert>

    <!-- Toolbar -->
    <div data-guide="cash-advance-lpj-list.filters" class="flex flex-wrap items-end gap-3 rounded-t border bg-surface px-4 py-3">
      <div>
        <label class="mb-1 block text-xs font-medium text-muted">Dari</label>
        <DateField v-model="dateFrom" />
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium text-muted">Sampai</label>
        <DateField v-model="dateTo" />
      </div>
      <div class="flex-1 min-w-[200px]">
        <label class="mb-1 block text-xs font-medium text-muted">Karyawan</label>
        <SearchSelect
          :model-value="selectedEmployee?.employee_id ?? null"
          :options="toSelectOptions(employeeOptions, selectedEmployee, (e) => e.employee_id, (e) => e.employee_name)"
          :loading="false"
          placeholder="Ketik nama atau nomor karyawan..."
          @update:model-value="(v) => (selectedEmployee = findSelected(employeeOptions, selectedEmployee, v, (e) => e.employee_id))"
          remote
          @search="searchEmployees"
        />
      </div>
      <Button size="sm" class="gap-1.5 h-8 text-xs" :disabled="loading" @click="() => { page = 1; load() }">
        <Search class="w-3.5 h-3.5" />
        {{ loading ? 'Memuat...' : 'Tampilkan' }}
      </Button>
    </div>

    <!-- Paginator TOP -->
    <div data-guide="cash-advance-lpj-list.pagination" class="flex items-center justify-between border-x bg-surface px-4 py-2 flex-wrap gap-x-3 gap-y-2">
      <span class="text-xs text-muted">
        {{ hasLoaded ? showCount : 'Pilih tanggal dan klik Tampilkan' }}
      </span>
      <TablePagination
        v-if="hasLoaded && totalPages > 1"
        :page="page"
        :total-pages="totalPages"
        :total="totalRec"
        :page-size="pageSize"
        @goto="goto"
      />
    </div>

    <!-- DataTable -->
    <AppTable data-guide="cash-advance-lpj-list.table" class="rounded-b border">
      <template #head>
        <tr>
          <th>No. Transaksi</th>
          <th>Tanggal</th>
          <th>Karyawan</th>
          <th class="text-right">Nominal</th>
          <th class="text-center">Status</th>
          <th>Input Oleh</th>
          <th class="text-right w-16">Aksi</th>
        </tr>
      </template>
      <tr v-if="!hasLoaded">
        <td colspan="7" class="py-8 text-center text-subtle">
          Pilih tanggal dan klik Tampilkan untuk melihat data.
        </td>
      </tr>
      <tr v-else-if="loading">
        <td colspan="7" class="py-8 text-center text-subtle">Memuat...</td>
      </tr>
      <tr v-else-if="!rows.length">
        <td colspan="7" class="py-8 text-center text-subtle">
          Tidak ada transaksi pengembalian dalam periode ini.
        </td>
      </tr>
      <tr
        v-for="row in rows"
        :key="row.transaction_id"
      >
        <td class="font-mono">{{ row.transaction_no ?? '-' }}</td>
        <td>{{ dmy(row.actual_date) }}</td>
        <td>{{ row.employee_name }}</td>
        <td class="text-right">{{ fmt(row.amount) }}</td>
        <td class="text-center">
          <StatusBadge :status="row.auth_status === 'T' ? 'AUTHORIZED' : 'PENDING'" />
        </td>
        <td>{{ row.inputer }}</td>
        <td class="text-right">
          <button
            v-if="row.auth_status === 'T'"
            type="button"
            :data-guide="rows[0] === row ? 'cash-advance-lpj-list.receipt' : undefined"
            aria-label="Cetak Kwitansi"
            title="Cetak Kwitansi"
            class="p-1.5 rounded text-indigo-500 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
            @click="router.push({ name: 'finance-transactions-cash-advance-lpj-receipt', params: { id: row.transaction_id } })"
          >
            <Printer class="w-3.5 h-3.5" aria-hidden="true" />
          </button>
        </td>
      </tr>
    </AppTable>

  </div>
</template>
