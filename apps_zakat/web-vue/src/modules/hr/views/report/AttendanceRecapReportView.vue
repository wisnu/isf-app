<script setup lang="ts">
import { Download, Search } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import { api, ApiError } from '@/shared/api/client'
import BranchSelect from '@/shared/components/BranchSelect.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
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
  <div class="p-3 sm:p-4 space-y-3">
    <!-- Filter -->
    <div class="rounded-xl border border-border bg-surface p-4 space-y-3">
      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div>
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tanggal Awal</label>
          <DateField v-model="dateFrom" :max="dateTo || undefined" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tanggal Akhir</label>
          <DateField v-model="dateTo" :min="dateFrom || undefined" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Bidang Kerja</label>
          <SearchSelect
            v-model="workUnitId"
            :options="workUnits"
            all-label="Semua Bidang Kerja"
            placeholder="Pilih bidang kerja..."
          />
        </div>
        <div v-if="isAllBranch">
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Cabang</label>
          <BranchSelect v-model="branchCode" endpoint="/api/hr/lookups/branches" placeholder="Semua Cabang" />
        </div>
      </div>

      <div class="flex flex-wrap items-center gap-2 pt-1">
        <Button size="sm" :disabled="loading" @click="applyFilter">
          <Search class="w-3.5 h-3.5 mr-1.5" aria-hidden="true" />
          {{ loading ? 'Memuat...' : 'Tampilkan' }}
        </Button>
        <Button variant="outline" size="sm" :disabled="!hasData || exporting" @click="exportXlsx">
          <Download class="w-3.5 h-3.5 mr-1.5" aria-hidden="true" />
          {{ exporting ? 'Mengekspor...' : 'Export Excel' }}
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
      <div class="px-4 py-2 border-b border-border flex items-center justify-between gap-2">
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
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border bg-surface-muted">
            <tr>
              <th class="px-4 py-2 text-left font-medium">NIP</th>
              <th class="px-4 py-2 text-left font-medium">Nama</th>
              <th class="px-4 py-2 text-left font-medium">Bidang Kerja</th>
              <th class="px-4 py-2 text-left font-medium">Jabatan</th>
              <th class="px-4 py-2 text-left font-medium">Cabang</th>
              <th class="px-4 py-2 text-right font-medium">Hadir</th>
              <th class="px-4 py-2 text-right font-medium">Cuti</th>
              <th class="px-4 py-2 text-right font-medium">Izin</th>
              <th class="px-4 py-2 text-right font-medium">Sakit</th>
              <th class="px-4 py-2 text-right font-medium">Alpa</th>
              <th class="px-4 py-2 text-right font-medium">Tdk Efektif</th>
              <th class="px-4 py-2 text-right font-medium">Lembur (jam)</th>
              <th class="px-4 py-2 text-right font-medium">Total Hari</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading">
              <td colspan="13" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td colspan="13" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada data rekap sesuai filter.</td>
            </tr>
            <template v-else>
              <tr v-for="r in rows" :key="r.employee_id" class="hover:bg-surface-muted/60 transition-colors">
                <td class="px-4 py-1 text-xs font-mono text-secondary">{{ r.employee_id }}</td>
                <td class="px-4 py-1 text-xs font-medium text-foreground">{{ r.full_name }}</td>
                <td class="px-4 py-1 text-xs text-secondary">{{ r.work_unit_name || '—' }}</td>
                <td class="px-4 py-1 text-xs text-secondary">{{ r.position_name || '—' }}</td>
                <td class="px-4 py-1 text-xs text-secondary">{{ r.branch_code || '—' }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ r.present_count }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ r.leave_count }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ r.permit_count }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ r.sick_count }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ r.absent_count }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ r.ineffective_count }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ Number(r.total_overtime_hours).toFixed(2) }}</td>
                <td class="px-4 py-1 text-xs text-right font-semibold tabular-nums">{{ r.total_days }}</td>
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
