<script setup lang="ts">
import { Download, Search } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import { api, ApiError } from '@/shared/api/client'
import BranchSelect from '@/shared/components/BranchSelect.vue'
import Button from '@/shared/components/Button.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import DateField from '@/shared/components/DateField.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'

import { asRows, type ItemLookup, type ListData } from './stationery'

type ReportKind = 'receipt' | 'return' | 'usage' | 'disposal'

interface ReportRow {
  transaction_id: number
  transaction_item_id: number
  transaction_no: string
  transaction_date: string
  branch_code: string
  po_number: string | null
  receive_by: string | null
  inv_id: number
  inv_code: string
  inv_name: string
  unit_code: string | null
  qty: number
  item_description: string | null
  tx_description: string | null
  input_user: string | null
}

const props = defineProps<{ kind: ReportKind }>()

const LABEL: Record<ReportKind, string> = {
  receipt: 'penerimaan ATK',
  return: 'retur ATK',
  usage: 'pemakaian ATK',
  disposal: 'ATK hilang/rusak',
}

const TITLE: Record<ReportKind, string> = {
  receipt: 'Lap. Penerimaan ATK',
  return: 'Lap. Retur ATK',
  usage: 'Lap. Pemakaian ATK',
  disposal: 'Lap. ATK Hilang/Rusak',
}

const path = `/api/generalaffair/report/stationery-${props.kind}`
const isReceipt = props.kind === 'receipt'
const colCount = isReceipt ? 11 : 9

const auth = useAuthStore()
const toast = useToast()
const isAllBranch = computed(() => auth.user?.branch_access === 'all')

const dateFrom = shallowRef('')
const dateTo = shallowRef('')
const invId = shallowRef<number | ''>('')
const branch = shallowRef('')
const items = ref<ItemLookup[]>([])
const itemOptions = computed(() =>
  items.value.map(i => ({ value: i.inv_id, label: `${i.inv_code} — ${i.inv_name}` })),
)

const hasData = shallowRef(false)
const loading = shallowRef(false)
const exporting = shallowRef(false)
const rows = ref<ReportRow[]>([])
const page = shallowRef(1)
const pageSize = shallowRef(25)
const total = shallowRef(0)
const totalPages = shallowRef(1)

function filterError(): string | null {
  if (!dateFrom.value || !dateTo.value) return 'Tanggal awal dan akhir wajib diisi'
  if (dateFrom.value > dateTo.value) return 'Tanggal awal tidak boleh melebihi tanggal akhir'
  return null
}

function baseParams() {
  return {
    date_from: dateFrom.value,
    date_to: dateTo.value,
    inv_id: invId.value === '' ? undefined : invId.value,
    branch: isAllBranch.value ? (branch.value || undefined) : undefined,
  }
}

async function show(resetPage = true) {
  const err = filterError()
  if (err) { toast.error(err); return }
  if (resetPage) page.value = 1
  loading.value = true
  try {
    const res = await api.get<ListData<ReportRow>>(path, {
      ...baseParams(),
      page: page.value,
      page_size: pageSize.value,
    })
    rows.value = res.rows ?? []
    total.value = res.pagination?.total ?? 0
    totalPages.value = Math.max(1, res.pagination?.total_pages ?? 1)
    hasData.value = true
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : `Gagal memuat laporan ${LABEL[props.kind]}`)
  } finally {
    loading.value = false
  }
}

async function exportXlsx() {
  const err = filterError()
  if (err) { toast.error(err); return }
  exporting.value = true
  try {
    const qs = new URLSearchParams()
    for (const [k, v] of Object.entries(baseParams())) {
      if (v !== undefined && v !== '') qs.set(k, String(v))
    }
    await api.downloadBlob(`${path}/export.xlsx`, `laporan-atk-${props.kind}.xlsx`, qs)
    toast.success(`File Excel laporan ${LABEL[props.kind]} berhasil diunduh`)
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengekspor Excel')
  } finally {
    exporting.value = false
  }
}

// Hanya lookup filter ATK saat mount; data laporan TIDAK di-load otomatis.
onMounted(async () => {
  try {
    items.value = asRows<ItemLookup>(await api.get<unknown>('/api/generalaffair/stationery/items/lookup'))
  } catch {
    // lookup non-fatal
  }
})
</script>

<template>
  <div class="space-y-4">
    <PageHeader :title="TITLE[kind]" :subtitle="`Laporan ${LABEL[kind]} pada periode tertentu.`" />
    <div class="rounded-xl border border-border bg-surface p-4 space-y-3" data-guide="stationery-report.filters">
      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Tanggal Awal *</label>
          <DateField v-model="dateFrom" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Tanggal Akhir *</label>
          <DateField v-model="dateTo" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium text-muted">ATK</label>
          <SearchSelect v-model="invId" :options="itemOptions" all-label="Semua ATK" placeholder="Semua ATK" />
        </div>
        <div v-if="isAllBranch">
          <label class="mb-1 block text-xs font-medium text-muted">Cabang</label>
          <BranchSelect v-model="branch" endpoint="/api/generalaffair/stationery/branches/lookup" placeholder="Semua Cabang" />
        </div>
      </div>
      <div class="flex flex-wrap items-center gap-2 pt-1">
        <Button size="sm" :disabled="loading" data-guide="stationery-report.show" @click="show()">
          <Search aria-hidden="true" class="w-3.5 h-3.5 mr-1.5" />
          {{ loading ? 'Memuat...' : 'Tampilkan' }}
        </Button>
        <Button variant="outline" size="sm" :disabled="!hasData || exporting" data-guide="stationery-report.export" @click="exportXlsx">
          <Download aria-hidden="true" class="w-3.5 h-3.5 mr-1.5" />
          {{ exporting ? 'Mengekspor...' : 'Export Excel' }}
        </Button>
      </div>
    </div>

    <div v-if="!hasData" class="rounded-xl border border-border bg-surface flex items-center justify-center h-48 text-xs text-muted" data-guide="stationery-report.empty">
      Pilih periode dan klik "Tampilkan" untuk melihat laporan {{ LABEL[kind] }}.
    </div>

    <div v-else class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2 border-b border-border flex flex-wrap items-center justify-between gap-2 gap-y-2">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="total > 0">
            {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, total) }} dari {{ total }} data
          </template>
          <template v-else>Tidak ada data</template>
        </span>
        <TablePagination
          :page="page"
          :total-pages="totalPages"
          :total="total"
          :page-size="pageSize"
          :loading="loading"
          @prev="page > 1 && (page--, show(false))"
          @next="page < totalPages && (page++, show(false))"
          @update:page-size="(s) => { pageSize = s; show() }"
        />
      </div>

      <div class="overflow-x-auto">
        <table class="data-table">
          <thead>
            <tr>
              <th>No. Transaksi</th>
              <th>Tanggal</th>
              <th>Cabang</th>
              <th v-if="isReceipt">No. PO / Invoice</th>
              <th v-if="isReceipt">Penerima</th>
              <th>Kode</th>
              <th>Nama ATK</th>
              <th>Satuan</th>
              <th class="text-right">Qty</th>
              <th>Keterangan</th>
              <th>Diinput</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td :colspan="colCount" class="py-8 text-center text-muted">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td :colspan="colCount" class="py-8 text-center text-muted italic">
                Tidak ada data sesuai filter.
              </td>
            </tr>
            <tr v-for="r in rows" :key="r.transaction_item_id">
              <td class="font-mono text-secondary">{{ r.transaction_no }}</td>
              <td class="whitespace-nowrap">{{ dmy(r.transaction_date) }}</td>
              <td class="font-mono text-secondary">{{ r.branch_code }}</td>
              <td v-if="isReceipt" class="text-secondary">{{ r.po_number || '—' }}</td>
              <td v-if="isReceipt" class="text-secondary">{{ r.receive_by || '—' }}</td>
              <td class="font-mono">{{ r.inv_code }}</td>
              <td class="font-medium text-foreground">{{ r.inv_name }}</td>
              <td class="text-secondary">{{ r.unit_code || '—' }}</td>
              <td class="text-right tabular-nums">{{ r.qty }}</td>
              <td class="text-secondary">{{ r.item_description || r.tx_description || '—' }}</td>
              <td class="text-secondary">{{ r.input_user || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
