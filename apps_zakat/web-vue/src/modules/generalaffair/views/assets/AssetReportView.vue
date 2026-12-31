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
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'

interface AssetTypeOption {
  asset_type_id: number
  name: string
}

interface ReportRow {
  deprasset_id: number
  asset_type_name: string | null
  register_number: string
  asset_name: string
  category: 'T' | 'K'
  model: string | null
  register_date: string | null
  init_value: number
  depreciation_accum_value: number
  book_value: number
  status: '1' | '2'
  description: string | null
  branch_code: string
  branch_name: string | null
}

const auth = useAuthStore()
const toast = useToast()

const isAllBranch = computed(() => auth.user?.branch_access === 'all')

const assetTypes = ref<AssetTypeOption[]>([])
const filterTypeId = shallowRef<string | number>('')
const filterCategory = shallowRef<'A' | 'T' | 'K'>('A')
const filterStatus = shallowRef('')
const filterDateFrom = shallowRef('')
const filterDateTo = shallowRef('')
const filterBranch = shallowRef('')

const hasData = shallowRef(false)
const loading = shallowRef(false)
const exporting = shallowRef(false)
const rows = ref<ReportRow[]>([])
const summary = ref({
  total_assets: 0,
  total_init_value: 0,
  total_accum_value: 0,
  total_book_value: 0,
})
const page = shallowRef(1)
const pageSize = shallowRef(25)
const total = shallowRef(0)
const totalPages = shallowRef(0)

const typeOptions = computed(() =>
  assetTypes.value.map(t => ({ value: t.asset_type_id, label: t.name })),
)

const fmtIdr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0, maximumFractionDigits: 2 })
const rp = (n: number) => 'Rp ' + fmtIdr.format(n || 0)

function buildQueryParams() {
  return {
    asset_type_id: filterTypeId.value ? Number(filterTypeId.value) : undefined,
    category: filterCategory.value || 'A',
    status: filterStatus.value || undefined,
    register_date_from: filterDateFrom.value || undefined,
    register_date_to: filterDateTo.value || undefined,
    branch: isAllBranch.value ? (filterBranch.value || undefined) : undefined,
  }
}

async function loadAssetTypes() {
  try {
    const res = await api.get<{ rows: AssetTypeOption[] }>('/api/generalaffair/assets/lookup/types')
    assetTypes.value = res.rows ?? []
  } catch {
    // non-fatal lookup
  }
}

async function tampilkan() {
  loading.value = true
  try {
    const res = await api.get<{
      rows: ReportRow[]
      summary: {
        total_assets: number
        total_init_value: number
        total_accum_value: number
        total_book_value: number
      }
      pagination: { total: number; total_pages: number }
    }>('/api/generalaffair/report/assets', {
      ...buildQueryParams(),
      page: page.value,
      page_size: pageSize.value,
    })
    rows.value = res.rows ?? []
    summary.value = res.summary ?? {
      total_assets: 0,
      total_init_value: 0,
      total_accum_value: 0,
      total_book_value: 0,
    }
    total.value = res.pagination?.total ?? 0
    totalPages.value = res.pagination?.total_pages ?? 0
    hasData.value = true
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat laporan daftar aset')
  } finally {
    loading.value = false
  }
}

async function exportXlsx() {
  exporting.value = true
  try {
    const qs = new URLSearchParams()
    for (const [k, v] of Object.entries(buildQueryParams())) {
      if (v !== undefined && v !== null && v !== '') qs.set(k, String(v))
    }
    await api.downloadBlob('/api/generalaffair/report/assets/export.xlsx', 'laporan-daftar-aset.xlsx', qs)
    toast.success('File Excel laporan daftar aset berhasil diunduh')
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengekspor Excel')
  } finally {
    exporting.value = false
  }
}

// NO auto-load report data on mount (Rule #5 / Rule 7)
onMounted(loadAssetTypes)
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Laporan Daftar Aset" subtitle="Laporan daftar aset tetap dan aset kelolaan berdasarkan filter." />
    <!-- Filter card -->
    <div class="rounded-xl border border-border bg-surface p-4 space-y-3" data-guide="asset-report.filters">
      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Jenis Asset</label>
          <SearchSelect
            v-model="filterTypeId"
            :options="typeOptions"
            all-label="Seluruh Jenis Asset"
            placeholder="Pilih jenis asset..."
          />
        </div>

        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Kategori Aset</label>
          <Select v-model="filterCategory">
            <option value="A">Aset Tetap &amp; Aset Kelolaan</option>
            <option value="T">Aset Tetap</option>
            <option value="K">Aset Kelolaan</option>
          </Select>
        </div>

        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Status</label>
          <Select v-model="filterStatus">
            <option value="">Semua Status</option>
            <option value="1">Tersedia</option>
            <option value="2">Dihapuskan</option>
          </Select>
        </div>

        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Tgl Perolehan Dari</label>
          <DateField v-model="filterDateFrom" />
        </div>

        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Tgl Perolehan Sampai</label>
          <DateField v-model="filterDateTo" />
        </div>

        <div v-if="isAllBranch">
          <label class="mb-1 block text-xs font-medium text-muted">Cabang</label>
          <BranchSelect
            v-model="filterBranch"
            endpoint="/api/generalaffair/assets/lookup/branches"
            placeholder="Semua Cabang"
          />
        </div>
      </div>

      <div class="flex flex-wrap items-center gap-2 pt-1">
        <Button size="sm" :disabled="loading" data-guide="asset-report.show" @click="page = 1; tampilkan()">
          <Search class="w-3.5 h-3.5 mr-1.5" aria-hidden="true" />
          {{ loading ? 'Memuat...' : 'Tampilkan' }}
        </Button>
        <Button variant="outline" size="sm" :disabled="!hasData || exporting" data-guide="asset-report.export" @click="exportXlsx">
          <Download class="w-3.5 h-3.5 mr-1.5" aria-hidden="true" />
          {{ exporting ? 'Mengekspor...' : 'Export Excel' }}
        </Button>
      </div>
    </div>

    <!-- Empty state before user clicks Tampilkan -->
    <div v-if="!hasData" class="rounded-xl border border-border bg-surface flex items-center justify-center h-48 text-xs text-muted" data-guide="asset-report.empty">
      Pilih filter dan klik "Tampilkan" untuk melihat laporan daftar aset.
    </div>

    <template v-else>
      <!-- Summary -->
      <div class="grid grid-cols-2 lg:grid-cols-4 gap-3" data-guide="asset-report.summary">
        <div class="rounded-lg border border-border bg-surface p-3">
          <p class="text-2xs text-muted uppercase">Total Aset</p>
          <p class="mt-1 text-base font-bold text-foreground tabular-nums">{{ summary.total_assets }}</p>
        </div>
        <div class="rounded-lg border border-border bg-surface p-3">
          <p class="text-2xs text-muted uppercase">Total Nilai Perolehan</p>
          <p class="mt-1 text-base font-bold text-foreground tabular-nums">{{ rp(summary.total_init_value) }}</p>
        </div>
        <div class="rounded-lg border border-border bg-surface p-3">
          <p class="text-2xs text-muted uppercase">Total Akum. Penyusutan</p>
          <p class="mt-1 text-base font-bold text-foreground tabular-nums">{{ rp(summary.total_accum_value) }}</p>
        </div>
        <div class="rounded-lg border border-border bg-surface p-3">
          <p class="text-2xs text-muted uppercase">Total Nilai Buku</p>
          <p class="mt-1 text-base font-bold text-foreground tabular-nums">{{ rp(summary.total_book_value) }}</p>
        </div>
      </div>

      <!-- Table card with pagination on top -->
      <div class="rounded-xl border border-border bg-surface overflow-hidden">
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
            :total-pages="totalPages || 1"
            :total="total"
            :page-size="pageSize"
            :loading="loading"
            @prev="page > 1 && (page--, tampilkan())"
            @next="page < totalPages && (page++, tampilkan())"
            @update:page-size="(s) => { pageSize = s; page = 1; tampilkan() }"
          />
        </div>

        <div class="overflow-x-auto">
          <table class="data-table">
            <thead>
              <tr>
                <th>Jenis</th>
                <th>No. Register</th>
                <th>Nama Asset</th>
                <th>Kategori</th>
                <th>Model</th>
                <th>Tgl Perolehan</th>
                <th class="text-right">Nilai Perolehan</th>
                <th class="text-right">Akum. Penyusutan</th>
                <th class="text-right">Nilai Buku</th>
                <th class="text-center">Status</th>
                <th>Keterangan</th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="!rows.length">
                <td colspan="11" class="py-8 text-center text-muted italic">
                  Tidak ada data aset sesuai filter.
                </td>
              </tr>
              <tr v-for="r in rows" :key="r.deprasset_id">
                <td class="text-secondary">{{ r.asset_type_name || '—' }}</td>
                <td class="font-mono text-secondary">{{ r.register_number }}</td>
                <td class="font-medium text-foreground">{{ r.asset_name }}</td>
                <td class="text-secondary">
                  {{ r.category === 'K' ? 'Aset Kelolaan' : 'Aset Tetap' }}
                </td>
                <td class="text-secondary">{{ r.model || '—' }}</td>
                <td class="whitespace-nowrap">{{ dmy(r.register_date) }}</td>
                <td class="text-right tabular-nums whitespace-nowrap">{{ rp(r.init_value) }}</td>
                <td class="text-right tabular-nums whitespace-nowrap">{{ rp(r.depreciation_accum_value) }}</td>
                <td class="text-right font-semibold tabular-nums whitespace-nowrap">{{ rp(r.book_value) }}</td>
                <td class="text-center">
                  <span
                    class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold"
                    :class="r.status === '1'
                      ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300'
                      : 'bg-red-100 text-red-700 dark:bg-red-500/20 dark:text-red-300'"
                  >
                    {{ r.status === '1' ? 'Tersedia' : 'Dihapuskan' }}
                  </span>
                </td>
                <td class="text-secondary max-w-[180px] truncate">{{ r.description || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>
  </div>
</template>
