<script setup lang="ts">
import { Download, Printer } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'
import { useRoute } from 'vue-router'

import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { dmy, toIsoDate } from '@/shared/utils/date'

interface DonorOption { donor_id: number; donor_no: string; donor_name: string }
interface HistoryRow {
  transaction_item_id: number
  transaction_id: number
  transaction_no: string
  actual_date: string
  transaction_code: string | null
  branch_code: string | null
  mutation_type: string | null
  amount: number
  fund_entity: number | null
  reference_no: string | null
  description: string | null
  inputer: string | null
}
interface DonorHeader {
  donor_id: number
  donor_no: string
  donor_name: string
  npwz: string | null
  npwp: string | null
  address: string | null
}
interface HistoryResponse {
  donor: DonorHeader
  rows: HistoryRow[]
  pagination: { page: number; limit: number; total: number; total_pages: number }
  summary: { period_total: number; grand_total: number }
}

// Label fund_entity (FROZEN 1–5): 4/5 ditampilkan "Lainnya".
const ENTITY_LABEL: Record<number, string> = { 1: 'Zakat', 2: 'Infaq', 3: 'Wakaf' }

const route = useRoute()
const toast = useToast()

const now = new Date()
const filters = ref({
  donor_id: null as number | null,
  begin: toIsoDate(new Date(now.getFullYear(), 0, 1)),
  end: toIsoDate(now),
})
const donorOptions = ref<DonorOption[]>([])
const donorSearching = shallowRef(false)

const result = ref<HistoryResponse | null>(null)
const loading = shallowRef(false)
const exporting = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const pageSize = shallowRef(25)

const hasData = computed(() => (result.value?.rows.length ?? 0) > 0)
const total = computed(() => result.value?.pagination.total ?? 0)
const from = computed(() => (total.value === 0 ? 0 : (page.value - 1) * pageSize.value + 1))
const to = computed(() => Math.min(page.value * pageSize.value, total.value))
const idr = new Intl.NumberFormat('id-ID')

async function searchDonors(q: string) {
  if (q.trim().length < 2) return
  donorSearching.value = true
  try {
    const res = await api.get<{ rows: DonorOption[] }>('/api/fundraising/donors/lookup/search', { q: q.trim() })
    donorOptions.value = res.rows
  } catch {
    donorOptions.value = []
  } finally {
    donorSearching.value = false
  }
}

function onDonorChange(v: number | string) {
  filters.value.donor_id = typeof v === 'number' ? v : null
  result.value = null
}

async function load() {
  if (!filters.value.donor_id) {
    toast.warning('Pilih donatur terlebih dahulu.')
    return
  }
  loading.value = true
  errorMsg.value = null
  try {
    result.value = await api.get<HistoryResponse>(
      `/api/fundraising/donors/${filters.value.donor_id}/transactions`,
      { begin: filters.value.begin, end: filters.value.end, page: page.value, page_size: pageSize.value },
    )
    // Pastikan label donor terpilih tetap tampil walau hasil pencarian diganti.
    const d = result.value.donor
    if (!donorOptions.value.some((o) => o.donor_id === d.donor_id)) {
      donorOptions.value = [{ donor_id: d.donor_id, donor_no: d.donor_no, donor_name: d.donor_name }, ...donorOptions.value]
    }
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat histori transaksi'
    toast.error(errorMsg.value)
    result.value = null
  } finally {
    loading.value = false
  }
}

function show() {
  page.value = 1
  load()
}
function prevPage() { if (page.value > 1) { page.value--; load() } }
function nextPage() { if (page.value < (result.value?.pagination.total_pages ?? 1)) { page.value++; load() } }
function changePageSize(s: number) { pageSize.value = s; page.value = 1; load() }

async function exportXlsx() {
  if (!filters.value.donor_id) return
  exporting.value = true
  try {
    await api.downloadBlob(
      `/api/fundraising/donors/${filters.value.donor_id}/transactions/export.xlsx`,
      'histori-donatur.xlsx',
      new URLSearchParams({ begin: filters.value.begin, end: filters.value.end }),
    )
    toast.success('Berkas Excel diunduh.')
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengekspor Excel.')
  } finally {
    exporting.value = false
  }
}

function printPage() {
  window.print()
}

// Deeplink dari daftar donatur: ?donor_id=… mengisi donor; data baru dimuat saat "Tampilkan".
onMounted(async () => {
  const id = Number(route.query.donor_id)
  if (!Number.isInteger(id) || id <= 0) return
  filters.value.donor_id = id
  try {
    const head = await api.get<HistoryResponse>(`/api/fundraising/donors/${id}/transactions`, {
      begin: filters.value.begin, end: filters.value.begin, page: 1, page_size: 1,
    })
    donorOptions.value = [{ donor_id: head.donor.donor_id, donor_no: head.donor.donor_no, donor_name: head.donor.donor_name }]
  } catch (e) {
    filters.value.donor_id = null
    toast.error(e instanceof ApiError ? e.message : 'Donatur tidak ditemukan.')
  }
})
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Histori Transaksi Donatur" subtitle="Riwayat donasi per donatur pada suatu periode" />

    <div class="rounded-xl border border-border bg-surface p-4 print:hidden">
      <div class="grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
        <div class="flex flex-col gap-1 sm:col-span-2">
          <label class="text-xs font-medium">Donatur</label>
          <SearchSelect
            :model-value="filters.donor_id"
            :options="donorOptions.map((d) => ({ value: d.donor_id, label: `${d.donor_no} — ${d.donor_name}` }))"
            :loading="donorSearching"
            placeholder="Ketik minimal 2 huruf nama / nomor donatur..."
            remote
            @search="searchDonors"
            @update:model-value="onDonorChange"
          />
        </div>
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium">Tanggal Awal</label>
          <DateField v-model="filters.begin" />
        </div>
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium">Tanggal Akhir</label>
          <DateField v-model="filters.end" />
        </div>
      </div>
      <div class="mt-3 flex flex-wrap items-center gap-2">
        <Button :disabled="loading || !filters.donor_id" @click="show">{{ loading ? 'Memuat...' : 'Tampilkan' }}</Button>
        <Button variant="outline" :disabled="!hasData || exporting" @click="exportXlsx">
          <Download class="w-4 h-4" /> Ekspor Excel
        </Button>
        <Button variant="outline" :disabled="!hasData" @click="printPage">
          <Printer class="w-4 h-4" /> Cetak
        </Button>
      </div>
    </div>

    <div v-if="errorMsg" class="rounded-lg border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-4 py-3 text-sm text-red-700 dark:text-red-300">{{ errorMsg }}</div>

    <div v-if="!result && !errorMsg" class="rounded-xl border border-border bg-surface px-4 py-12 text-center">
      <p class="text-muted-foreground text-sm">Pilih donatur dan periode, lalu klik "Tampilkan".</p>
    </div>

    <template v-if="result">
      <div class="rounded-xl border border-border bg-surface p-4 text-sm grid grid-cols-1 sm:grid-cols-3 gap-2">
        <div><p class="text-2xs text-muted-foreground">Donatur</p><p class="font-semibold">{{ result.donor.donor_name }}</p><p class="text-2xs font-mono text-muted-foreground">{{ result.donor.donor_no }}</p></div>
        <div><p class="text-2xs text-muted-foreground">NPWZ / NPWP</p><p>{{ result.donor.npwz || '—' }} / {{ result.donor.npwp || '—' }}</p></div>
        <div><p class="text-2xs text-muted-foreground">Periode</p><p>{{ dmy(filters.begin) }} s/d {{ dmy(filters.end) }}</p></div>
        <div class="sm:col-span-3"><p class="text-2xs text-muted-foreground">Alamat</p><p>{{ result.donor.address || '—' }}</p></div>
      </div>

      <div class="rounded-xl border border-border bg-surface overflow-hidden">
        <div class="px-4 py-2 border-b border-border flex items-center justify-between print:hidden">
          <span class="text-xs text-muted tabular-nums">
            <template v-if="total > 0">Showing {{ from }}–{{ to }} of {{ total }} records</template>
            <template v-else>Tidak ada data</template>
          </span>
          <TablePagination
            :page="page"
            :total-pages="result.pagination.total_pages || 1"
            :total="total"
            :page-size="pageSize"
            @prev="prevPage"
            @next="nextPage"
            @update:page-size="changePageSize"
          />
        </div>
        <div class="overflow-x-auto">
          <table class="w-full text-sm">
            <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border bg-muted/30">
              <tr>
                <th class="px-4 py-2 text-left font-medium">Tanggal</th>
                <th class="px-4 py-2 text-left font-medium">No Transaksi</th>
                <th class="px-4 py-2 text-left font-medium">Dana</th>
                <th class="px-4 py-2 text-center font-medium">Mutasi</th>
                <th class="px-4 py-2 text-right font-medium">Jumlah</th>
                <th class="px-4 py-2 text-left font-medium">Keterangan</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-border">
              <tr v-if="result.rows.length === 0">
                <td colspan="6" class="px-4 py-8 text-center text-muted-foreground text-xs italic">Tidak ada transaksi pada periode ini.</td>
              </tr>
              <tr v-for="r in result.rows" :key="r.transaction_item_id" class="hover:bg-muted/30">
                <td class="px-4 py-1 text-xs">{{ dmy(r.actual_date) }}</td>
                <td class="px-4 py-1 text-xs font-mono text-muted-foreground">{{ r.transaction_no }}</td>
                <td class="px-4 py-1 text-xs">{{ r.fund_entity ? (ENTITY_LABEL[r.fund_entity] ?? 'Lainnya') : '—' }}</td>
                <td class="px-4 py-1 text-xs text-center">{{ r.mutation_type || '—' }}</td>
                <td class="px-4 py-1 text-xs text-right font-mono">{{ idr.format(r.amount) }}</td>
                <td class="px-4 py-1 text-xs">{{ r.description || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="px-4 py-3 border-t border-border text-xs flex flex-wrap justify-end gap-x-8 gap-y-1">
          <span>Total periode (donasi): <strong class="font-mono">Rp {{ idr.format(result.summary.period_total) }}</strong></span>
          <span>Total seluruh donasi donatur: <strong class="font-mono">Rp {{ idr.format(result.summary.grand_total) }}</strong></span>
        </div>
      </div>
    </template>
  </div>
</template>
