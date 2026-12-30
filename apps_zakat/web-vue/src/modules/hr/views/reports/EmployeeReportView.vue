<script setup lang="ts">
import { Download } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import { api, ApiError, type QueryParams } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'

import { useEmployeeLookups } from '../../composables/useEmployeeLookups'
import { employmentStatusLabel, genderLabel, type Pagination } from '../../types/employee'

interface ReportRow {
  employee_id: string
  full_name: string | null
  gender: string | null
  mobile_phone: string | null
  rank: number | null
  address_city: string | null
  work_unit_name: string | null
  position_name: string | null
  employment_status: string | null
  is_active: string | null
  entry_date: string | null
  branch_code: string | null
}

const toast = useToast()
const auth = useAuthStore()
const lookups = useEmployeeLookups()

const workUnit = shallowRef('')
const status = shallowRef('')
const active = shallowRef('')
const branch = shallowRef('')
const canPickBranch = computed(() => auth.user?.branch_access === 'all' && (auth.user?.branches.length ?? 0) > 1)

const rows = ref<ReportRow[]>([])
const loading = shallowRef(false)
const exporting = shallowRef(false)
const hasData = shallowRef(false) // kosong sampai user klik Tampilkan
const page = shallowRef(1)
const pageSize = shallowRef(25)
const total = shallowRef(0)
const totalPages = shallowRef(1)

function filters(): QueryParams {
  return {
    work_unit_id: workUnit.value || undefined,
    employment_status: status.value || undefined,
    is_active: active.value || undefined,
    branch: branch.value || undefined,
  }
}

async function load() {
  loading.value = true
  try {
    const res = await api.get<{ rows: ReportRow[]; pagination: Pagination }>('/api/hr/report/employee-list', {
      ...filters(),
      page: page.value,
      page_size: pageSize.value,
    })
    rows.value = res.rows
    total.value = res.pagination.total
    totalPages.value = Math.max(1, res.pagination.total_pages)
    hasData.value = true
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat laporan')
  } finally {
    loading.value = false
  }
}

function show() {
  page.value = 1
  void load()
}
function prev() {
  if (page.value > 1) {
    page.value--
    void load()
  }
}
function next() {
  if (page.value < totalPages.value) {
    page.value++
    void load()
  }
}
function changePageSize(s: number) {
  pageSize.value = s
  page.value = 1
  void load()
}

async function exportXlsx() {
  exporting.value = true
  try {
    const qs = new URLSearchParams()
    for (const [k, v] of Object.entries(filters())) if (v) qs.set(k, String(v))
    await api.downloadBlob('/api/hr/report/employee-list/export.xlsx', 'laporan-daftar-karyawan.xlsx', qs)
    toast.success('Laporan berhasil diunduh')
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengekspor laporan')
  } finally {
    exporting.value = false
  }
}

onMounted(() => void lookups.loadWorkUnits()) // hanya lookup filter; data laporan TIDAK dimuat otomatis
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Laporan Daftar Karyawan" subtitle="Daftar karyawan berdasarkan filter bidang kerja, status, dan cabang.">
      <template #actions>
        <Button variant="outline" size="sm" data-guide="employee-report.export" :disabled="!hasData || exporting" @click="exportXlsx">
          <Download aria-hidden="true" class="w-3.5 h-3.5 mr-1" />
          {{ exporting ? 'Mengekspor...' : 'Export Excel' }}
        </Button>
      </template>
    </PageHeader>
    <div data-guide="employee-report.filters" class="rounded-xl border border-border bg-surface p-4">
      <div class="flex flex-wrap items-end gap-4">
        <div class="flex flex-col gap-1 w-56">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Bidang Kerja</span>
          <SearchSelect v-model="workUnit" :options="lookups.workUnits.value" all-label="Semua Bidang Kerja" placeholder="Bidang kerja" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="rp-status" class="text-xs font-medium text-muted">Status Karyawan</label>
          <Select id="rp-status" v-model="status">
            <option value="">Semua Status</option>
            <option value="T">Tetap</option>
            <option value="K">Kontrak</option>
            <option value="M">Magang</option>
            <option value="S">Staff Ahli</option>
          </Select>
        </div>
        <div class="flex flex-col gap-1">
          <label for="rp-active" class="text-xs font-medium text-muted">Keaktifan</label>
          <Select id="rp-active" v-model="active">
            <option value="">Aktif &amp; Nonaktif</option>
            <option value="T">Aktif</option>
            <option value="F">Nonaktif</option>
          </Select>
        </div>
        <div v-if="canPickBranch" class="flex flex-col gap-1">
          <label for="rp-branch" class="text-xs font-medium text-muted">Cabang</label>
          <Select id="rp-branch" v-model="branch">
            <option value="">Semua Cabang</option>
            <option v-for="b in auth.user?.branches ?? []" :key="b" :value="b">{{ b }}</option>
          </Select>
        </div>
        <Button data-guide="employee-report.show" :disabled="loading" @click="show">{{ loading ? 'Memuat...' : 'Tampilkan' }}</Button>
      </div>
    </div>

    <div v-if="!hasData" class="flex items-center justify-center h-48 text-sm text-muted">
      Pilih filter dan klik "Tampilkan" untuk melihat laporan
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
          @prev="prev"
          @next="next"
          @update:page-size="changePageSize"
        />
      </div>
      <div class="overflow-x-auto">
        <table class="data-table data-table-compact">
          <thead>
            <tr>
              <th class="w-28">NIP</th>
              <th>Nama</th>
              <th class="w-24">JK</th>
              <th>Bidang Kerja</th>
              <th>Jabatan</th>
              <th class="w-16">Grade</th>
              <th class="w-28">Status</th>
              <th class="w-28">Tgl Masuk</th>
              <th class="w-24">Aktif</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td colspan="9" class="py-8 text-center text-muted">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td colspan="9" class="py-8 text-center text-muted italic">Tidak ada data yang ditemukan.</td>
            </tr>
            <tr v-for="row in rows" :key="row.employee_id">
              <td class="font-mono text-secondary">{{ row.employee_id }}</td>
              <td class="font-medium text-foreground">{{ row.full_name ?? '—' }}</td>
              <td>{{ genderLabel(row.gender) }}</td>
              <td class="text-secondary">{{ row.work_unit_name ?? '—' }}</td>
              <td class="text-secondary">{{ row.position_name ?? '—' }}</td>
              <td class="tabular-nums">{{ row.rank ?? '—' }}</td>
              <td>{{ employmentStatusLabel(row.employment_status) }}</td>
              <td class="tabular-nums">{{ dmy(row.entry_date) }}</td>
              <td>
                <span
                  :class="row.is_active === 'T'
                    ? 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'
                    : 'bg-surface-muted text-muted'"
                  class="inline-flex items-center rounded-full px-1.5 py-px text-2xs font-semibold"
                >{{ row.is_active === 'T' ? 'Aktif' : 'Nonaktif' }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
