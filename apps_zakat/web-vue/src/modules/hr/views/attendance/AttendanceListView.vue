<script setup lang="ts">
import { Eye, Pencil, Plus, Search } from 'lucide-vue-next'
import { computed, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import { useRoute } from 'vue-router'

import { useAuthStore } from '@/app/stores/auth.store'
import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import Select from '@/shared/components/Select.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { useToast } from '@/shared/composables/useToast'
import { usePermission } from '@/shared/composables/usePermission'
import type { MenuKey } from '@/shared/constants/menu-keys'
import { dmy, todayIso } from '@/shared/utils/date'

import { useAttendanceLookups } from '@/modules/hr/composables/useAttendanceLookups'
import {
  ATTENDANCE_STATUS_LABEL,
  ATTENDANCE_STATUS_OPTIONS,
  type AttendanceDetail,
  type AttendanceListResponse,
  type AttendanceRow,
  type AttendanceStatus,
  type AttendanceSummaryRow,
} from '@/modules/hr/types/attendance'

// Daftar & rekap kehadiran. STAFF hanya melihat miliknya (dipaksa di BFF/API).
// Aksi tulis (absensi manual & koreksi) HANYA tampil bila auth.menus memuat hr.attendance.manual.
const LIST_KEY: MenuKey = 'hr.attendance.list'
const MANUAL_KEY: MenuKey = 'hr.attendance.manual'
const TIME_RE = /^([01]\d|2[0-3]):[0-5]\d$/

const auth = useAuthStore()
const route = useRoute()
const toast = useToast()
const { canDetail } = usePermission(LIST_KEY)
const { employeeLoading, employeeOptions, searchEmployees, symbolOptions, loadSymbols } = useAttendanceLookups()

const isHrAdmin = computed(() => auth.hasMenu(MANUAL_KEY))

function firstOfMonthIso(): string {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-01`
}

type Tab = 'detail' | 'recap'
const tab = shallowRef<Tab>('detail')

// Filter
const dateFrom = shallowRef(firstOfMonthIso())
const dateTo = shallowRef(todayIso())
const statusFilter = shallowRef<'' | AttendanceStatus>('')
const employeeId = shallowRef<string | null>(null)

// Data
const rows = ref<AttendanceRow[]>([])
const summary = ref<AttendanceSummaryRow[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const total = shallowRef(0)
const totalPages = shallowRef(0)

async function loadList() {
  if (!dateFrom.value || !dateTo.value) {
    toast.warning('Pilih rentang tanggal terlebih dahulu')
    return
  }
  loading.value = true
  errorMsg.value = null
  try {
    const res = await api.get<AttendanceListResponse>('/api/hr/attendance', {
      date_from: dateFrom.value,
      date_to: dateTo.value,
      employee_id: employeeId.value || undefined,
      status: statusFilter.value || undefined,
      page: page.value,
      page_size: pageSize.value,
    })
    rows.value = res.rows
    summary.value = res.summary_by_employee
    total.value = res.pagination.total
    totalPages.value = res.pagination.total_pages
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data kehadiran'
    toast.error(errorMsg.value)
  } finally {
    loading.value = false
  }
}

function applyFilter() {
  page.value = 1
  loadList()
}

// Detail & edit (HRD)
const detailOpen = shallowRef(false)
const detail = ref<AttendanceDetail | null>(null)
const detailLoading = shallowRef(false)

async function openDetail(row: AttendanceRow) {
  detailOpen.value = true
  detail.value = null
  detailLoading.value = true
  try {
    detail.value = await api.get<AttendanceDetail>(`/api/hr/attendance/${row.attendance_id}`)
  } catch (e) {
    detailOpen.value = false
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat detail absensi')
  } finally {
    detailLoading.value = false
  }
}

const manualOpen = shallowRef(false)
const editOpen = shallowRef(false)
const editTarget = ref<AttendanceDetail | null>(null)
const submitting = shallowRef(false)

interface AttendanceForm {
  employee_id: string | null
  attendance_date: string
  attendance_status: AttendanceStatus
  arrive_time: string
  return_time: string
  attendance_symbol: string | null
  notes: string
}

const form = reactive<AttendanceForm>(blankForm())

function blankForm(): AttendanceForm {
  return {
    employee_id: null,
    attendance_date: todayIso(),
    attendance_status: 'H',
    arrive_time: '',
    return_time: '',
    attendance_symbol: null,
    notes: '',
  }
}

async function openManual() {
  if (!isHrAdmin.value) return
  Object.assign(form, blankForm())
  manualOpen.value = true
  await Promise.all([loadSymbols(), searchEmployees('')])
}

async function openEdit(row: AttendanceRow) {
  if (!isHrAdmin.value) return
  try {
    const d = await api.get<AttendanceDetail>(`/api/hr/attendance/${row.attendance_id}`)
    editTarget.value = d
    Object.assign(form, {
      ...blankForm(),
      employee_id: d.employee_id,
      attendance_date: d.attendance_date,
      attendance_status: d.attendance_status,
      arrive_time: d.arrive_time ?? '',
      return_time: d.return_time ?? '',
      attendance_symbol: d.attendance_symbol,
      notes: d.notes ?? '',
    })
    await loadSymbols()
    editOpen.value = true
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat data absensi')
  }
}

function validateTimes(): string | null {
  if (form.arrive_time && !TIME_RE.test(form.arrive_time)) return 'Jam masuk harus format HH:MM'
  if (form.return_time && !TIME_RE.test(form.return_time)) return 'Jam pulang harus format HH:MM'
  return null
}

function payloadFields() {
  return {
    attendance_status: form.attendance_status,
    arrive_time: form.arrive_time.trim() || null,
    return_time: form.return_time.trim() || null,
    attendance_symbol: form.attendance_symbol || null,
    notes: form.notes.trim() || null,
  }
}

async function submitManual() {
  if (!form.employee_id) {
    toast.error('Pilih karyawan terlebih dahulu')
    return
  }
  if (form.attendance_date > todayIso()) {
    toast.error('Tanggal absensi tidak boleh melewati hari ini')
    return
  }
  const bad = validateTimes()
  if (bad) {
    toast.error(bad)
    return
  }
  submitting.value = true
  try {
    await api.post('/api/hr/attendance/manual', {
      employee_id: form.employee_id,
      attendance_date: form.attendance_date,
      ...payloadFields(),
    })
    toast.success('Absensi manual berhasil disimpan', 3000)
    manualOpen.value = false
    loadList()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal menyimpan absensi manual', 3000)
  } finally {
    submitting.value = false
  }
}

async function submitEdit() {
  if (!editTarget.value) return
  const bad = validateTimes()
  if (bad) {
    toast.error(bad)
    return
  }
  submitting.value = true
  try {
    await api.put(`/api/hr/attendance/${editTarget.value.attendance_id}`, payloadFields())
    toast.success('Koreksi absensi berhasil disimpan', 3000)
    editOpen.value = false
    loadList()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal menyimpan koreksi absensi', 3000)
  } finally {
    submitting.value = false
  }
}

// Absensi manual dibuka langsung bila pengguna masuk lewat /hr/attendance/manual.
watch(
  () => route.path,
  (p) => { if (p.endsWith('/manual')) openManual() },
  { immediate: false },
)

function fmtHours(n: number | null | undefined): string {
  return n === null || n === undefined ? '—' : String(Number(n).toFixed(2))
}

function setPageSize(s: number) {
  pageSize.value = s
  page.value = 1
  loadList()
}

onMounted(() => {
  loadList()
  if (route.path.endsWith('/manual')) openManual()
})
</script>

<template>
  <div class="p-3 sm:p-4 space-y-3">
    <Alert v-if="errorMsg" variant="destructive">{{ errorMsg }}</Alert>

    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <!-- Toolbar: filter + aksi HRD -->
      <div class="px-4 py-2.5 border-b border-border space-y-3">
        <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end">
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tanggal Awal</label>
            <DateField v-model="dateFrom" />
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tanggal Akhir</label>
            <DateField v-model="dateTo" />
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Status</label>
            <Select v-model="statusFilter">
              <option value="">Semua Status</option>
              <option v-for="o in ATTENDANCE_STATUS_OPTIONS" :key="o.value" :value="o.value">{{ o.label }}</option>
            </Select>
          </div>
          <div class="sm:col-span-2 lg:col-span-1">
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Karyawan</label>
            <SearchSelect
              v-model="employeeId"
              :options="employeeOptions(employeeId)"
              :remote="true"
              :loading="employeeLoading"
              all-label="Semua Karyawan"
              placeholder="Cari NIP atau nama..."
              @search="searchEmployees"
            />
          </div>
          <div class="flex items-center gap-2">
            <Button size="sm" :disabled="loading" @click="applyFilter">
              <Search class="w-3.5 h-3.5 mr-1" aria-hidden="true" />
              Tampilkan
            </Button>
            <Button v-if="isHrAdmin" variant="outline" size="sm" @click="openManual">
              <Plus class="w-3.5 h-3.5 mr-1" aria-hidden="true" /> Absensi Manual
            </Button>
          </div>
        </div>

        <!-- Tab Detail | Rekap -->
        <div role="tablist" aria-label="Tampilan kehadiran" class="flex gap-1">
          <button
            role="tab"
            :aria-selected="tab === 'detail'"
            class="px-3 py-1.5 text-xs rounded transition-colors"
            :class="tab === 'detail' ? 'bg-indigo-50 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300 font-semibold' : 'text-muted hover:bg-surface-muted'"
            @click="tab = 'detail'"
          >
            Detail
          </button>
          <button
            role="tab"
            :aria-selected="tab === 'recap'"
            class="px-3 py-1.5 text-xs rounded transition-colors"
            :class="tab === 'recap' ? 'bg-indigo-50 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300 font-semibold' : 'text-muted hover:bg-surface-muted'"
            @click="tab = 'recap'"
          >
            Rekap per Karyawan
          </button>
        </div>
      </div>

      <!-- Info jumlah data (detail) -->
      <div v-if="tab === 'detail'" class="px-4 py-2 border-b border-border flex items-center justify-between gap-2">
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
          @prev="page > 1 && (page--, loadList())"
          @next="page < totalPages && (page++, loadList())"
          @update:page-size="setPageSize"
        />
      </div>

      <!-- Tabel Detail -->
      <div v-if="tab === 'detail'" class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border bg-surface-muted">
            <tr>
              <th class="px-4 py-2 text-left font-medium">Tanggal</th>
              <th class="px-4 py-2 text-left font-medium">NIP</th>
              <th class="px-4 py-2 text-left font-medium">Nama</th>
              <th class="px-4 py-2 text-left font-medium">Bidang Kerja</th>
              <th class="px-4 py-2 text-left font-medium">Status</th>
              <th class="px-4 py-2 text-left font-medium">Masuk</th>
              <th class="px-4 py-2 text-left font-medium">Pulang</th>
              <th class="px-4 py-2 text-right font-medium">Jam Kerja</th>
              <th class="px-4 py-2 text-right font-medium">Telat (mnt)</th>
              <th class="px-4 py-2 text-right font-medium">Lembur (jam)</th>
              <th v-if="isHrAdmin" class="px-4 py-2 text-center font-medium">Makan Malam</th>
              <th class="px-4 py-2 text-right font-medium w-24">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading">
              <td :colspan="isHrAdmin ? 12 : 11" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td :colspan="isHrAdmin ? 12 : 11" class="px-4 py-8 text-center text-muted text-xs italic">
                Tidak ada data kehadiran pada periode ini.
              </td>
            </tr>
            <template v-else>
              <tr v-for="r in rows" :key="r.attendance_id" class="hover:bg-surface-muted transition-colors">
                <td class="px-4 py-1 text-xs whitespace-nowrap">{{ dmy(r.attendance_date) }}</td>
                <td class="px-4 py-1 text-xs font-mono text-secondary">{{ r.employee_id }}</td>
                <td class="px-4 py-1 text-xs font-medium text-foreground">{{ r.full_name }}</td>
                <td class="px-4 py-1 text-xs text-secondary">{{ r.work_unit_name || '—' }}</td>
                <td class="px-4 py-1 text-xs">{{ ATTENDANCE_STATUS_LABEL[r.attendance_status] }}</td>
                <td class="px-4 py-1 text-xs tabular-nums">{{ r.arrive_time || '—' }}</td>
                <td class="px-4 py-1 text-xs tabular-nums">{{ r.return_time || '—' }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ fmtHours(r.work_hours) }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ r.late_minutes || '—' }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ fmtHours(r.overtime_hours) }}</td>
                <td v-if="isHrAdmin" class="px-4 py-1 text-xs text-center">{{ r.meal_night ? 'Ya' : '—' }}</td>
                <td class="px-4 py-1 text-right">
                  <div class="flex items-center justify-end gap-1">
                    <button
                      v-if="canDetail"
                      aria-label="Lihat detail"
                      title="Detail"
                      class="p-1.5 rounded text-indigo-500 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                      @click="openDetail(r)"
                    >
                      <Eye class="w-3.5 h-3.5" aria-hidden="true" />
                    </button>
                    <button
                      v-if="isHrAdmin"
                      aria-label="Koreksi absensi"
                      title="Koreksi"
                      class="p-1.5 rounded text-indigo-500 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                      @click="openEdit(r)"
                    >
                      <Pencil class="w-3.5 h-3.5" aria-hidden="true" />
                    </button>
                  </div>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>

      <!-- Tabel Rekap per karyawan (ringkasan periode yang sama) -->
      <div v-else class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border bg-surface-muted">
            <tr>
              <th class="px-4 py-2 text-left font-medium">NIP</th>
              <th class="px-4 py-2 text-left font-medium">Nama</th>
              <th class="px-4 py-2 text-right font-medium">Hari</th>
              <th class="px-4 py-2 text-right font-medium">Hadir</th>
              <th class="px-4 py-2 text-right font-medium">Cuti</th>
              <th class="px-4 py-2 text-right font-medium">Izin</th>
              <th class="px-4 py-2 text-right font-medium">Sakit</th>
              <th class="px-4 py-2 text-right font-medium">Alpa</th>
              <th class="px-4 py-2 text-right font-medium">Tdk Efektif</th>
              <th class="px-4 py-2 text-right font-medium">Hari Telat</th>
              <th class="px-4 py-2 text-right font-medium">Menit Telat</th>
              <th class="px-4 py-2 text-right font-medium">Lembur (jam)</th>
              <th v-if="isHrAdmin" class="px-4 py-2 text-right font-medium">Makan Malam (hari)</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading">
              <td :colspan="isHrAdmin ? 13 : 12" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!summary.length">
              <td :colspan="isHrAdmin ? 13 : 12" class="px-4 py-8 text-center text-muted text-xs italic">
                Tidak ada data rekap pada periode ini.
              </td>
            </tr>
            <template v-else>
              <tr v-for="s in summary" :key="s.employee_id" class="hover:bg-surface-muted transition-colors">
                <td class="px-4 py-1 text-xs font-mono text-secondary">{{ s.employee_id }}</td>
                <td class="px-4 py-1 text-xs font-medium text-foreground">{{ s.full_name }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ s.total_days }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ s.present_count }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ s.leave_count }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ s.permit_count }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ s.sick_count }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ s.absent_count }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ s.ineffective_count }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ s.late_days }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ s.late_minutes_total }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ fmtHours(s.overtime_hours_total) }}</td>
                <td v-if="isHrAdmin" class="px-4 py-1 text-xs text-right tabular-nums">{{ s.meal_night_days }}</td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Modal detail (read-only). Catatan HRD hanya terisi untuk HRD. -->
    <Modal v-model:open="detailOpen" title="Detail Absensi" size="md">
      <div v-if="detailLoading" class="py-6 text-center text-muted text-xs">Memuat...</div>
      <dl v-else-if="detail" class="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-3 text-xs">
        <div><dt class="text-muted">NIP</dt><dd class="font-mono text-foreground">{{ detail.employee_id }}</dd></div>
        <div><dt class="text-muted">Nama</dt><dd class="text-foreground">{{ detail.full_name }}</dd></div>
        <div><dt class="text-muted">Tanggal</dt><dd class="text-foreground">{{ dmy(detail.attendance_date) }}</dd></div>
        <div><dt class="text-muted">Status</dt><dd class="text-foreground">{{ ATTENDANCE_STATUS_LABEL[detail.attendance_status] }}</dd></div>
        <div><dt class="text-muted">Masuk</dt><dd class="tabular-nums text-foreground">{{ detail.arrive_time || '—' }}</dd></div>
        <div><dt class="text-muted">Pulang</dt><dd class="tabular-nums text-foreground">{{ detail.return_time || '—' }}</dd></div>
        <div><dt class="text-muted">Jam Kerja</dt><dd class="tabular-nums text-foreground">{{ fmtHours(detail.work_hours) }}</dd></div>
        <div><dt class="text-muted">Telat (menit)</dt><dd class="tabular-nums text-foreground">{{ detail.late_minutes || 0 }}</dd></div>
        <div><dt class="text-muted">Lembur (jam)</dt><dd class="tabular-nums text-foreground">{{ fmtHours(detail.overtime_hours) }}</dd></div>
        <div v-if="isHrAdmin" class="sm:col-span-2"><dt class="text-muted">Catatan HRD</dt><dd class="text-foreground">{{ detail.notes || '—' }}</dd></div>
      </dl>
    </Modal>

    <!-- Modal absensi manual HRD -->
    <Modal v-if="isHrAdmin" v-model:open="manualOpen" title="Absensi Manual HRD" size="lg">
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div class="sm:col-span-2">
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Karyawan</label>
          <SearchSelect
            v-model="form.employee_id"
            :options="employeeOptions(form.employee_id)"
            :remote="true"
            :loading="employeeLoading"
            placeholder="Cari NIP atau nama..."
            @search="searchEmployees"
          />
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tanggal</label>
          <DateField v-model="form.attendance_date" :max="todayIso()" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Status</label>
          <Select v-model="form.attendance_status">
            <option v-for="o in ATTENDANCE_STATUS_OPTIONS" :key="o.value" :value="o.value">{{ o.label }}</option>
          </Select>
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Jam Masuk (HH:MM)</label>
          <Input v-model="form.arrive_time" placeholder="08:00" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Jam Pulang (HH:MM)</label>
          <Input v-model="form.return_time" placeholder="17:00" />
        </div>
        <div class="sm:col-span-2">
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Simbol Absensi</label>
          <SearchSelect
            v-model="form.attendance_symbol"
            :options="symbolOptions"
            all-label="Tanpa simbol"
            placeholder="Pilih simbol..."
          />
        </div>
        <div class="sm:col-span-2">
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Catatan</label>
          <Input v-model="form.notes" placeholder="Catatan HRD (opsional)" />
        </div>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="manualOpen = false">Batal</Button>
          <Button size="sm" :disabled="submitting" @click="submitManual">
            {{ submitting ? 'Menyimpan...' : 'Simpan' }}
          </Button>
        </div>
      </template>
    </Modal>

    <!-- Modal koreksi absensi HRD (karyawan & tanggal tidak bisa diubah) -->
    <Modal v-if="isHrAdmin" v-model:open="editOpen" title="Koreksi Absensi" size="lg">
      <div v-if="editTarget" class="space-y-4">
        <p class="text-xs text-muted">
          <span class="font-mono">{{ editTarget.employee_id }}</span> — {{ editTarget.full_name }},
          {{ dmy(editTarget.attendance_date) }}
        </p>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Status</label>
            <Select v-model="form.attendance_status">
              <option v-for="o in ATTENDANCE_STATUS_OPTIONS" :key="o.value" :value="o.value">{{ o.label }}</option>
            </Select>
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Simbol Absensi</label>
            <SearchSelect
              v-model="form.attendance_symbol"
              :options="symbolOptions"
              all-label="Tanpa simbol"
              placeholder="Pilih simbol..."
            />
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Jam Masuk (HH:MM)</label>
            <Input v-model="form.arrive_time" placeholder="08:00" />
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Jam Pulang (HH:MM)</label>
            <Input v-model="form.return_time" placeholder="17:00" />
          </div>
          <div class="sm:col-span-2">
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Catatan</label>
            <Input v-model="form.notes" placeholder="Catatan HRD (opsional)" />
          </div>
        </div>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="editOpen = false">Batal</Button>
          <Button size="sm" :disabled="submitting" @click="submitEdit">
            {{ submitting ? 'Menyimpan...' : 'Simpan Koreksi' }}
          </Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
