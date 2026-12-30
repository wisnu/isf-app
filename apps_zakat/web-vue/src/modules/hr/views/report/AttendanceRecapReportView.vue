<script setup lang="ts">
import { Download, Search } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import { api, ApiError } from '@/shared/api/client'
import BranchSelect from '@/shared/components/BranchSelect.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { useToast } from '@/shared/composables/useToast'
import { dmy, todayIso } from '@/shared/utils/date'

import { useEmployeeLookups } from '@/modules/hr/composables/useEmployeeLookups'
import type { AttendanceRecapResponse, AttendanceRecapRow } from '@/modules/hr/types/attendance'

// Laporan rekapitulasi absensi (report, read-only). TIDAK auto-load: data hanya diambil
// saat "Tampilkan". Export Excel nonaktif sampai ada data. Tanpa kolom nominal rupiah.
const auth = useAuthStore()
const toast = useToast()
const { workUnits, loadWorkUnits } = useEmployeeLookups()

const isAllBranch = computed(() => auth.user?.branch_access === 'all')

function firstOfMonthIso(): string {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-01`
}

const dateFrom = shallowRef(firstOfMonthIso())
const dateTo = shallowRef(todayIso())
const branchCode = shallowRef('')
const workUnitId = shallowRef<string>('')

const hasData = shallowRef(false)
const loading = shallowRef(false)
const exporting = shallowRef(false)
const rows = ref<AttendanceRecapRow[]>([])
const page = shallowRef(1)
const pageSize = shallowRef(25)
const total = shallowRef(0)
const totalPages = shallowRef(0)

function buildParams(): Record<string, string | undefined> {
  return {
    date_from: dateFrom.value,
    date_to: dateTo.value,
    branch: isAllBranch.value ? branchCode.value || undefined : undefined,
    work_unit_id: workUnitId.value || undefined,
  }
}

function validRange(): boolean {
  if (!dateFrom.value || !dateTo.value) {
    toast.warning('Tanggal awal dan akhir wajib diisi')
    return false
  }
  if (dateTo.value < dateFrom.value) {
    toast.warning('Tanggal akhir tidak boleh sebelum tanggal awal')
    return false
  }
  return true
}

async function tampilkan() {
  if (!validRange()) return
  loading.value = true
  try {
    const res = await api.get<AttendanceRecapResponse>('/api/hr/report/attendance-recap', {
      ...buildParams(),
      page: page.value,
      page_size: pageSize.value,
    })
    rows.value = res.rows
    total.value = res.pagination.total
    totalPages.value = res.pagination.total_pages
    hasData.value = true
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat laporan rekap absensi')
  } finally {
    loading.value = false
  }
}

async function exportXlsx() {
  if (!validRange()) return
  exporting.value = true
  try {
    const qs = new URLSearchParams()
    for (const [k, v] of Object.entries(buildParams())) {
      if (v !== undefined && v !== '') qs.set(k, v)
    }
    await api.downloadBlob('/api/hr/report/attendance-recap/export.xlsx', 'laporan-rekap-absensi.xlsx', qs)
    toast.success('File Excel laporan rekap absensi berhasil diunduh', 3000)
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengekspor Excel', 3000)
  } finally {
    exporting.value = false
  }
}

function applyFilter() {
  page.value = 1
  tampilkan()
}

// Hanya lookup bidang kerja (filter). Tidak memuat data laporan.
onMounted(() => { loadWorkUnits() })
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Rekap Absensi" subtitle="Rekapitulasi kehadiran karyawan per periode.">
      <template #actions>
        <Button variant="outline" size="sm" :disabled="!hasData || exporting" data-guide="attendance-recap.export" @click="exportXlsx">
          <Download class="w-3.5 h-3.5 mr-1.5" aria-hidden="true" />
          {{ exporting ? 'Mengekspor...' : 'Export Excel' }}
        </Button>
      </template>
    </PageHeader>
    <!-- Filter -->
    <div class="rounded-xl border border-border bg-surface p-4 space-y-3" data-guide="attendance-recap.filters">
      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Tanggal Awal</label>
          <DateField v-model="dateFrom" :max="dateTo || undefined" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Tanggal Akhir</label>
          <DateField v-model="dateTo" :min="dateFrom || undefined" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Bidang Kerja</label>
          <SearchSelect
            v-model="workUnitId"
            :options="workUnits"
            all-label="Semua Bidang Kerja"
            placeholder="Pilih bidang kerja..."
          />
        </div>
        <div v-if="isAllBranch">
          <label class="mb-1 block text-xs font-medium text-muted">Cabang</label>
          <BranchSelect v-model="branchCode" endpoint="/api/hr/lookups/branches" placeholder="Semua Cabang" />
        </div>
      </div>

      <div class="flex flex-wrap items-center gap-2 pt-1">
        <Button size="sm" :disabled="loading" data-guide="attendance-recap.show" @click="applyFilter">
          <Search class="w-3.5 h-3.5 mr-1.5" aria-hidden="true" />
          {{ loading ? 'Memuat...' : 'Tampilkan' }}
        </Button>
      </div>
    </div>

    <!-- State kosong sebelum Tampilkan -->
    <div
      v-if="!hasData"
      class="rounded-xl border border-border bg-surface flex items-center justify-center h-48 text-xs text-muted"
    >
      Pilih periode dan klik "Tampilkan" untuk melihat laporan rekap absensi.
    </div>

    <div v-else class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2 border-b border-border flex flex-wrap items-center justify-between gap-2 gap-y-2">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="total > 0">
            {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, total) }} dari {{ total }} karyawan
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
        <table class="data-table data-table-compact">
          <thead>
            <tr>
              <th>NIP</th>
              <th>Nama</th>
              <th>Bidang Kerja</th>
              <th>Jabatan</th>
              <th>Cabang</th>
              <th class="text-right">Hadir</th>
              <th class="text-right">Cuti</th>
              <th class="text-right">Izin</th>
              <th class="text-right">Sakit</th>
              <th class="text-right">Alpa</th>
              <th class="text-right">Tdk Efektif</th>
              <th class="text-right">Lembur (jam)</th>
              <th class="text-right">Total Hari</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td colspan="13" class="py-8 text-center text-muted">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td colspan="13" class="py-8 text-center text-muted italic">Tidak ada data rekap sesuai filter.</td>
            </tr>
            <template v-else>
              <tr v-for="r in rows" :key="r.employee_id">
                <td class="font-mono text-secondary">{{ r.employee_id }}</td>
                <td class="font-medium text-foreground">{{ r.full_name }}</td>
                <td class="text-secondary">{{ r.work_unit_name || '—' }}</td>
                <td class="text-secondary">{{ r.position_name || '—' }}</td>
                <td class="text-secondary">{{ r.branch_code || '—' }}</td>
                <td class="text-right tabular-nums">{{ r.present_count }}</td>
                <td class="text-right tabular-nums">{{ r.leave_count }}</td>
                <td class="text-right tabular-nums">{{ r.permit_count }}</td>
                <td class="text-right tabular-nums">{{ r.sick_count }}</td>
                <td class="text-right tabular-nums">{{ r.absent_count }}</td>
                <td class="text-right tabular-nums">{{ r.ineffective_count }}</td>
                <td class="text-right tabular-nums">{{ Number(r.total_overtime_hours).toFixed(2) }}</td>
                <td class="text-right font-semibold tabular-nums">{{ r.total_days }}</td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
      <p class="px-4 py-2 border-t border-border text-2xs text-muted">
        Periode {{ dmy(dateFrom) }} s/d {{ dmy(dateTo) }}.
      </p>
    </div>
  </div>
</template>
