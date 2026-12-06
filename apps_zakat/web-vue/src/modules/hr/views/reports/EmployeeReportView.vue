<script setup lang="ts">
import { Download } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import { api, ApiError, type QueryParams } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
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
    <div class="rounded-xl border border-border bg-surface p-4">
      <div class="flex flex-wrap items-end gap-4">
        <div class="flex flex-col gap-1 w-56">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Bidang Kerja</span>
          <SearchSelect v-model="workUnit" :options="lookups.workUnits.value" all-label="Semua Bidang Kerja" placeholder="Bidang kerja" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="rp-status" class="text-xs font-semibold text-muted uppercase tracking-wide">Status Karyawan</label>
          <Select id="rp-status" v-model="status">
            <option value="">Semua Status</option>
            <option value="T">Tetap</option>
            <option value="K">Kontrak</option>
            <option value="M">Magang</option>
            <option value="S">Staff Ahli</option>
          </Select>
        </div>
        <div class="flex flex-col gap-1">
          <label for="rp-active" class="text-xs font-semibold text-muted uppercase tracking-wide">Keaktifan</label>
          <Select id="rp-active" v-model="active">
            <option value="">Aktif &amp; Nonaktif</option>
            <option value="T">Aktif</option>
            <option value="F">Nonaktif</option>
          </Select>
        </div>
        <div v-if="canPickBranch" class="flex flex-col gap-1">
          <label for="rp-branch" class="text-xs font-semibold text-muted uppercase tracking-wide">Cabang</label>
          <Select id="rp-branch" v-model="branch">
            <option value="">Semua Cabang</option>
            <option v-for="b in auth.user?.branches ?? []" :key="b" :value="b">{{ b }}</option>
          </Select>
        </div>
        <Button :disabled="loading" @click="show">{{ loading ? 'Memuat...' : 'Tampilkan' }}</Button>
        <Button variant="outline" :disabled="!hasData || exporting" @click="exportXlsx">
          <Download aria-hidden="true" class="w-3.5 h-3.5 mr-1" />
          {{ exporting ? 'Mengekspor...' : 'Export Excel' }}
        </Button>
      </div>
    </div>

    <div v-if="!hasData" class="flex items-center justify-center h-48 text-sm text-muted">
      Pilih filter dan klik "Tampilkan" untuk melihat laporan
    </div>

    <div v-else class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2 border-b border-border flex items-center justify-between gap-2">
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
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border">
            <tr>
              <th class="px-4 py-2 text-left font-medium w-28">NIP</th>
              <th class="px-4 py-2 text-left font-medium">Nama</th>
              <th class="px-4 py-2 text-left font-medium w-24">JK</th>
              <th class="px-4 py-2 text-left font-medium">Bidang Kerja</th>
              <th class="px-4 py-2 text-left font-medium">Jabatan</th>
              <th class="px-4 py-2 text-left font-medium w-16">Grade</th>
              <th class="px-4 py-2 text-left font-medium w-28">Status</th>
              <th class="px-4 py-2 text-left font-medium w-28">Tgl Masuk</th>
              <th class="px-4 py-2 text-left font-medium w-24">Aktif</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading">
              <td colspan="9" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td colspan="9" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada data yang ditemukan.</td>
            </tr>
            <tr v-for="row in rows" :key="row.employee_id" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs font-mono text-secondary">{{ row.employee_id }}</td>
              <td class="px-4 py-1 text-xs font-medium text-foreground">{{ row.full_name ?? '—' }}</td>
              <td class="px-4 py-1 text-xs">{{ genderLabel(row.gender) }}</td>
              <td class="px-4 py-1 text-xs text-secondary">{{ row.work_unit_name ?? '—' }}</td>
              <td class="px-4 py-1 text-xs text-secondary">{{ row.position_name ?? '—' }}</td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ row.rank ?? '—' }}</td>
              <td class="px-4 py-1 text-xs">{{ employmentStatusLabel(row.employment_status) }}</td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ dmy(row.entry_date) }}</td>
              <td class="px-4 py-1">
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
