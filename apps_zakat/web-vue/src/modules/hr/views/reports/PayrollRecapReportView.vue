<script setup lang="ts">
import { Download } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import { api, ApiError, type QueryParams } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { useToast } from '@/shared/composables/useToast'

import { useEmployeeLookups } from '../../composables/useEmployeeLookups'
import { currentYear, MONTH_NAMES, rupiah, type Pagination, type RecapRow } from '../../types/payroll'

type Summary = Partial<Record<keyof RecapRow, number>>

const toast = useToast()
const auth = useAuthStore()
const lookups = useEmployeeLookups()

const month = shallowRef(String(new Date().getMonth() + 1))
const year = shallowRef(String(currentYear()))
const workUnit = shallowRef('')
const branch = shallowRef('')
const canPickBranch = computed(() => auth.user?.branch_access === 'all' && (auth.user?.branches.length ?? 0) > 1)

const rows = ref<RecapRow[]>([])
const summary = ref<Summary | null>(null)
const loading = shallowRef(false)
const exporting = shallowRef(false)
const hasData = shallowRef(false) // kosong sampai user klik Tampilkan
const page = shallowRef(1)
const pageSize = shallowRef(25)
const total = shallowRef(0)
const totalPages = shallowRef(1)

const NUM_COLS: { key: keyof RecapRow; label: string }[] = [
  { key: 'basic_salary', label: 'Gaji Pokok' },
  { key: 'attendance_allowance', label: 'Tunj. Kehadiran' },
  { key: 'dplk_allowance', label: 'Tunj. DPLK' },
  { key: 'phone_allowance', label: 'Tunj. Telepon' },
  { key: 'overtime_pay', label: 'Lembur' },
  { key: 'meal_allowance', label: 'Uang Makan' },
  { key: 'jamsostek_allowance', label: 'Tunj. Jamsostek' },
  { key: 'other_income', label: 'Pendapatan Lain' },
  { key: 'gross_salary', label: 'Gaji Kotor' },
  { key: 'dplk_deduction', label: 'Pot. DPLK' },
  { key: 'jamsostek_deduction', label: 'Pot. Jamsostek' },
  { key: 'qardhul_hasan_deduction', label: 'Pot. Qardhul Hasan' },
  { key: 'tax_deduction', label: 'Pot. Pajak' },
  { key: 'other_deduction', label: 'Pot. Lain' },
  { key: 'total_deduction', label: 'Total Potongan' },
  { key: 'net_salary', label: 'Gaji Bersih' },
]

function filters(): QueryParams {
  return {
    month: month.value,
    year: year.value,
    work_unit: workUnit.value || undefined,
    branch_code: branch.value || undefined,
  }
}

function validate(): string | null {
  if (!month.value) return 'Bulan wajib dipilih'
  if (!/^\d{4}$/.test(year.value)) return 'Tahun harus 4 digit'
  return null
}

async function load() {
  loading.value = true
  try {
    const res = await api.get<{ rows: RecapRow[]; summary?: Summary; pagination: Pagination }>('/api/hr/report/payroll-recap', {
      ...filters(),
      page: page.value,
      page_size: pageSize.value,
    })
    rows.value = res.rows
    summary.value = res.summary ?? null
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
  const err = validate()
  if (err) {
    toast.error(err)
    return
  }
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
    await api.downloadBlob('/api/hr/report/payroll-recap/export.xlsx', 'rekap-gaji-karyawan.xlsx', qs)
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
        <div class="flex flex-col gap-1">
          <label for="pr-month" class="text-xs font-semibold text-muted uppercase tracking-wide">Bulan <span class="text-red-500">*</span></label>
          <Select id="pr-month" v-model="month">
            <option v-for="(n, i) in MONTH_NAMES" :key="n" :value="String(i + 1)">{{ n }}</option>
          </Select>
        </div>
        <div class="flex flex-col gap-1">
          <label for="pr-year" class="text-xs font-semibold text-muted uppercase tracking-wide">Tahun <span class="text-red-500">*</span></label>
          <Input id="pr-year" v-model="year" class="w-24" inputmode="numeric" maxlength="4" />
        </div>
        <div class="flex flex-col gap-1 w-56">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Bidang Kerja</span>
          <SearchSelect v-model="workUnit" :options="lookups.workUnits.value" all-label="Semua Bidang Kerja" placeholder="Bidang kerja" />
        </div>
        <div v-if="canPickBranch" class="flex flex-col gap-1">
          <label for="pr-branch" class="text-xs font-semibold text-muted uppercase tracking-wide">Cabang</label>
          <Select id="pr-branch" v-model="branch">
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
      Pilih periode dan klik "Tampilkan" untuk melihat laporan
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
              <th class="px-4 py-2 text-left font-medium">Bidang Kerja</th>
              <th v-for="c in NUM_COLS" :key="c.key" class="px-4 py-2 text-right font-medium whitespace-nowrap">{{ c.label }}</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading">
              <td :colspan="3 + NUM_COLS.length" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td :colspan="3 + NUM_COLS.length" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada data yang ditemukan.</td>
            </tr>
            <tr v-for="row in rows" :key="row.salary_history_id" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs font-mono text-secondary">{{ row.employee_id }}</td>
              <td class="px-4 py-1 text-xs font-medium text-foreground">{{ row.employee_name ?? '—' }}</td>
              <td class="px-4 py-1 text-xs text-secondary">{{ row.work_unit_name ?? '—' }}</td>
              <td v-for="c in NUM_COLS" :key="c.key" class="px-4 py-1 text-xs text-right tabular-nums whitespace-nowrap">{{ rupiah(row[c.key] as number) }}</td>
            </tr>
          </tbody>
          <tfoot v-if="summary && !loading && rows.length" class="border-t border-border bg-surface-muted">
            <tr>
              <td colspan="3" class="px-4 py-2 text-xs font-semibold uppercase tracking-wide text-muted">Total</td>
              <td v-for="c in NUM_COLS" :key="c.key" class="px-4 py-2 text-xs text-right tabular-nums font-semibold whitespace-nowrap">{{ rupiah(summary[c.key]) }}</td>
            </tr>
          </tfoot>
        </table>
      </div>
    </div>
  </div>
</template>
