<script setup lang="ts">
import { CalendarRange, Pencil, Plus, RefreshCw, RotateCcw, Search } from 'lucide-vue-next'
import { computed, onMounted, reactive, ref, shallowRef } from 'vue'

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
import { dmy } from '@/shared/utils/date'

import { useAttendanceLookups } from '@/modules/hr/composables/useAttendanceLookups'
import type {
  QuotaListResponse,
  QuotaRow,
  YearRolloverResponse,
} from '@/modules/hr/types/leave'

// Plafond & tutup tahun cuti (HR/ADM). Semua aksi tulis memakai actor dari session (BFF).
// Tanpa kolom nominal rupiah: tunjangan hanya ditampilkan sebagai status & tanggal.
const MENU_KEY: MenuKey = 'hr.leave.quota'
const ALLOWANCE_LABEL = { T: 'Sudah', F: 'Belum' } as const

const toast = useToast()
const { canAdd, canEdit } = usePermission(MENU_KEY)
const { employeeLoading, employeeOptions, searchEmployees } = useAttendanceLookups()

const currentYear = new Date().getFullYear()

// Filter
const search = shallowRef('')
const year = shallowRef(String(currentYear))
const allowanceFilter = shallowRef<'' | 'T' | 'F'>('')

// Data
const rows = ref<QuotaRow[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const total = shallowRef(0)
const totalPages = shallowRef(0)
const busy = shallowRef(false)

async function loadList() {
  loading.value = true
  errorMsg.value = null
  try {
    const res = await api.get<QuotaListResponse>('/api/hr/leave/quotas', {
      search: search.value.trim() || undefined,
      year: year.value.trim() || undefined,
      allowance_taken: allowanceFilter.value || undefined,
      page: page.value,
      page_size: pageSize.value,
    })
    rows.value = res.rows
    total.value = res.pagination.total
    totalPages.value = res.pagination.total_pages
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat plafond cuti'
    toast.error(errorMsg.value)
  } finally {
    loading.value = false
  }
}

function applyFilter() {
  page.value = 1
  loadList()
}

// ── Tambah / ubah plafond ────────────────────────────────────────────────────

const YEAR_RE = /^[0-9]{4}$/

const createOpen = shallowRef(false)
const editOpen = shallowRef(false)
const editTarget = ref<QuotaRow | null>(null)
const saving = shallowRef(false)

const createForm = reactive({
  employee_id: null as string | null,
  current_year: String(currentYear),
  current_year_plafond: 12 as number | null,
})

const editForm = reactive({
  previous_year_plafond: 0 as number | null,
  current_year_plafond: 0 as number | null,
  is_previous_allowance_taken: 'F' as 'T' | 'F',
  previous_allowance_date: null as string | null,
  is_current_allowance_taken: 'F' as 'T' | 'F',
  current_allowance_date: null as string | null,
})

function isPlafond(n: number | null): n is number {
  return n !== null && Number.isInteger(n) && n >= 0 && n <= 365
}

function openCreate() {
  createForm.employee_id = null
  createForm.current_year = String(currentYear)
  createForm.current_year_plafond = 12
  createOpen.value = true
  searchEmployees('')
}

async function submitCreate() {
  if (!createForm.employee_id) {
    toast.error('Pilih karyawan terlebih dahulu')
    return
  }
  if (!YEAR_RE.test(createForm.current_year)) {
    toast.error('Tahun harus 4 digit')
    return
  }
  if (!isPlafond(createForm.current_year_plafond)) {
    toast.error('Plafond harus bilangan bulat 0–365')
    return
  }
  saving.value = true
  try {
    await api.post('/api/hr/leave/quotas', {
      employee_id: createForm.employee_id,
      current_year: createForm.current_year,
      current_year_plafond: createForm.current_year_plafond,
    })
    toast.success('Plafond cuti berhasil ditambahkan', 3000)
    createOpen.value = false
    loadList()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal menambah plafond cuti', 3000)
  } finally {
    saving.value = false
  }
}

function openEdit(row: QuotaRow) {
  editTarget.value = row
  editForm.previous_year_plafond = row.previous_year_plafond
  editForm.current_year_plafond = row.current_year_plafond
  editForm.is_previous_allowance_taken = row.is_previous_allowance_taken
  editForm.previous_allowance_date = row.previous_allowance_date
  editForm.is_current_allowance_taken = row.is_current_allowance_taken
  editForm.current_allowance_date = row.current_allowance_date
  editOpen.value = true
}

async function submitEdit() {
  if (!editTarget.value) return
  if (!isPlafond(editForm.previous_year_plafond) || !isPlafond(editForm.current_year_plafond)) {
    toast.error('Plafond harus bilangan bulat 0–365')
    return
  }
  saving.value = true
  try {
    await api.put(`/api/hr/leave/quotas/${encodeURIComponent(editTarget.value.employee_id)}`, {
      previous_year_plafond: editForm.previous_year_plafond,
      current_year_plafond: editForm.current_year_plafond,
      is_previous_allowance_taken: editForm.is_previous_allowance_taken,
      previous_allowance_date: editForm.previous_allowance_date,
      is_current_allowance_taken: editForm.is_current_allowance_taken,
      current_allowance_date: editForm.current_allowance_date,
    })
    toast.success('Plafond cuti berhasil diperbarui', 3000)
    editOpen.value = false
    loadList()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memperbarui plafond cuti', 3000)
  } finally {
    saving.value = false
  }
}

// ── Aksi massal (sinkron, reset, tutup tahun) ───────────────────────────────

async function syncMissing() {
  busy.value = true
  try {
    const res = await api.post<{ created: number; candidates: number }>('/api/hr/leave/quotas/sync-missing', {})
    toast.success(`Sinkron selesai: ${res.created} plafond dibuat dari ${res.candidates} kandidat`, 4000)
    loadList()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal menyinkronkan karyawan baru', 4000)
  } finally {
    busy.value = false
  }
}

type ConfirmKind = 'reset-previous' | 'year-rollover'
const confirmKind = shallowRef<ConfirmKind | null>(null)
const confirmOpen = shallowRef(false)
const rolloverYear = shallowRef(String(currentYear))

function openConfirm(kind: ConfirmKind) {
  confirmKind.value = kind
  rolloverYear.value = String(currentYear)
  confirmOpen.value = true
}

const confirmTitle = computed(() =>
  confirmKind.value === 'year-rollover' ? 'Tutup Tahun Cuti' : 'Reset Plafond Tahun Lalu',
)

async function runConfirmed() {
  if (confirmKind.value === 'reset-previous') {
    busy.value = true
    try {
      const res = await api.post<{ updated: number }>('/api/hr/leave/quotas/reset-previous', {})
      toast.success(`Plafond tahun lalu direset: ${res.updated} karyawan`, 4000)
      confirmOpen.value = false
      loadList()
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : 'Gagal mereset plafond tahun lalu', 4000)
    } finally {
      busy.value = false
    }
    return
  }
  if (confirmKind.value === 'year-rollover') {
    if (!YEAR_RE.test(rolloverYear.value)) {
      toast.error('Tahun harus 4 digit')
      return
    }
    busy.value = true
    try {
      const res = await api.post<YearRolloverResponse>('/api/hr/leave/quotas/year-rollover', {
        year: rolloverYear.value,
      })
      if (res.already_done) {
        toast.warning(`Tutup tahun ${res.year} sudah pernah dijalankan`, 4000)
      } else {
        toast.success(`Tutup tahun ${res.year} → ${res.new_year}: ${res.rolled} diproses, ${res.skipped} dilewati`, 5000)
      }
      confirmOpen.value = false
      loadList()
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : 'Gagal menutup tahun cuti', 4000)
    } finally {
      busy.value = false
    }
  }
}

function allowanceText(taken: 'T' | 'F', date: string | null): string {
  const base = ALLOWANCE_LABEL[taken]
  return taken === 'T' && date ? `${base} (${dmy(date)})` : base
}

onMounted(loadList)
</script>

<template>
  <div class="p-3 sm:p-4 space-y-3">
    <Alert v-if="errorMsg" variant="destructive">{{ errorMsg }}</Alert>

    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <!-- Toolbar -->
      <div class="px-4 py-2.5 border-b border-border space-y-3">
        <div class="flex flex-wrap items-end justify-between gap-3">
          <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 flex-1 min-w-0">
            <div class="relative">
              <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" aria-hidden="true" />
              <Input v-model="search" size="sm" class="w-full pl-8" placeholder="Cari NIP atau nama..." aria-label="Cari plafond cuti" />
            </div>
            <Input v-model="year" size="sm" placeholder="Tahun (YYYY)" aria-label="Filter tahun" />
            <Select v-model="allowanceFilter" size="sm" aria-label="Filter tunjangan tahun ini">
              <option value="">Semua tunjangan</option>
              <option value="T">Sudah diambil</option>
              <option value="F">Belum diambil</option>
            </Select>
          </div>
          <div class="flex flex-wrap items-center gap-2">
            <Button size="sm" :disabled="loading" @click="applyFilter">Tampilkan</Button>
            <Button v-if="canAdd" variant="outline" size="sm" @click="openCreate">
              <Plus class="w-3.5 h-3.5 mr-1" aria-hidden="true" /> Tambah Plafond
            </Button>
            <Button v-if="canEdit" variant="outline" size="sm" :disabled="busy" @click="syncMissing">
              <RefreshCw class="w-3.5 h-3.5 mr-1" aria-hidden="true" /> Sinkron Karyawan Baru
            </Button>
            <Button v-if="canEdit" variant="outline" size="sm" :disabled="busy" @click="openConfirm('reset-previous')">
              <RotateCcw class="w-3.5 h-3.5 mr-1" aria-hidden="true" /> Reset Plafond Tahun Lalu
            </Button>
            <Button v-if="canEdit" variant="destructive" size="sm" :disabled="busy" @click="openConfirm('year-rollover')">
              <CalendarRange class="w-3.5 h-3.5 mr-1" aria-hidden="true" /> Tutup Tahun
            </Button>
          </div>
        </div>
      </div>

      <!-- Pagination (di atas tabel) -->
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
          :total-pages="totalPages || 1"
          :total="total"
          :page-size="pageSize"
          :loading="loading"
          @prev="page > 1 && (page--, loadList())"
          @next="page < totalPages && (page++, loadList())"
          @update:page-size="(s) => { pageSize = s; page = 1; loadList() }"
        />
      </div>

      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border bg-surface-muted">
            <tr>
              <th class="px-4 py-2 text-left font-medium">NIP</th>
              <th class="px-4 py-2 text-left font-medium">Nama</th>
              <th class="px-4 py-2 text-left font-medium">Cabang</th>
              <th class="px-4 py-2 text-left font-medium">Tahun</th>
              <th class="px-4 py-2 text-right font-medium">Plafond Lalu</th>
              <th class="px-4 py-2 text-right font-medium">Plafond Tahun Ini</th>
              <th class="px-4 py-2 text-left font-medium">Tunjangan Lalu</th>
              <th class="px-4 py-2 text-left font-medium">Tunjangan Tahun Ini</th>
              <th class="px-4 py-2 text-center font-medium">Cuti Besar</th>
              <th class="px-4 py-2 text-right font-medium w-16">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading">
              <td colspan="10" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td colspan="10" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada data plafond cuti.</td>
            </tr>
            <template v-else>
              <tr v-for="r in rows" :key="r.employee_id" class="hover:bg-surface-muted transition-colors">
                <td class="px-4 py-1 text-xs font-mono text-secondary">{{ r.employee_id }}</td>
                <td class="px-4 py-1 text-xs font-medium text-foreground">{{ r.full_name }}</td>
                <td class="px-4 py-1 text-xs text-secondary">{{ r.branch_code || '—' }}</td>
                <td class="px-4 py-1 text-xs tabular-nums">{{ r.current_year }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ r.previous_year_plafond }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ r.current_year_plafond }}</td>
                <td class="px-4 py-1 text-xs text-secondary">{{ allowanceText(r.is_previous_allowance_taken, r.previous_allowance_date) }}</td>
                <td class="px-4 py-1 text-xs text-secondary">{{ allowanceText(r.is_current_allowance_taken, r.current_allowance_date) }}</td>
                <td class="px-4 py-1 text-xs text-center">{{ r.is_cuti_besar ? 'Ya' : '—' }}</td>
                <td class="px-4 py-1 text-right">
                  <div class="flex items-center justify-end gap-1">
                    <button
                      v-if="canEdit"
                      aria-label="Ubah plafond"
                      title="Ubah"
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
    </div>

    <!-- Modal tambah plafond -->
    <Modal v-model:open="createOpen" title="Tambah Plafond Cuti" size="md">
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div class="sm:col-span-2">
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Karyawan</label>
          <SearchSelect
            v-model="createForm.employee_id"
            :options="employeeOptions(createForm.employee_id)"
            :remote="true"
            :loading="employeeLoading"
            placeholder="Cari NIP atau nama..."
            @search="searchEmployees"
          />
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tahun</label>
          <Input v-model="createForm.current_year" placeholder="YYYY" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Plafond (hari)</label>
          <Input v-model.number="createForm.current_year_plafond" type="number" />
        </div>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="createOpen = false">Batal</Button>
          <Button size="sm" :disabled="saving" @click="submitCreate">{{ saving ? 'Menyimpan...' : 'Simpan' }}</Button>
        </div>
      </template>
    </Modal>

    <!-- Modal ubah plafond -->
    <Modal v-model:open="editOpen" title="Ubah Plafond Cuti" size="lg">
      <div v-if="editTarget" class="space-y-4">
        <p class="text-xs text-muted">
          <span class="font-mono">{{ editTarget.employee_id }}</span> — {{ editTarget.full_name }} ({{ editTarget.current_year }})
        </p>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Plafond Tahun Lalu (hari)</label>
            <Input v-model.number="editForm.previous_year_plafond" type="number" />
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Plafond Tahun Ini (hari)</label>
            <Input v-model.number="editForm.current_year_plafond" type="number" />
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tunjangan Tahun Lalu</label>
            <Select v-model="editForm.is_previous_allowance_taken">
              <option value="F">Belum diambil</option>
              <option value="T">Sudah diambil</option>
            </Select>
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tgl Tunjangan Tahun Lalu</label>
            <DateField v-model="editForm.previous_allowance_date" />
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tunjangan Tahun Ini</label>
            <Select v-model="editForm.is_current_allowance_taken">
              <option value="F">Belum diambil</option>
              <option value="T">Sudah diambil</option>
            </Select>
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tgl Tunjangan Tahun Ini</label>
            <DateField v-model="editForm.current_allowance_date" />
          </div>
        </div>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="editOpen = false">Batal</Button>
          <Button size="sm" :disabled="saving" @click="submitEdit">{{ saving ? 'Menyimpan...' : 'Simpan' }}</Button>
        </div>
      </template>
    </Modal>

    <!-- Modal konfirmasi aksi destruktif -->
    <Modal v-model:open="confirmOpen" :title="confirmTitle" size="sm">
      <div class="space-y-3 text-xs text-secondary">
        <template v-if="confirmKind === 'reset-previous'">
          <p>Plafond tahun lalu akan direset untuk karyawan dalam cakupan cabang Anda. Tindakan ini tidak dapat dibatalkan.</p>
        </template>
        <template v-else>
          <p>
            Tutup tahun akan memindahkan sisa plafond tahun yang ditutup ke tahun berikutnya dan menghitung ulang plafond
            sesuai masa kerja. Setiap tahun hanya dapat ditutup satu kali per cabang.
          </p>
          <div class="max-w-[10rem]">
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tahun yang ditutup</label>
            <Input v-model="rolloverYear" placeholder="YYYY" />
          </div>
        </template>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="confirmOpen = false">Batal</Button>
          <Button variant="destructive" size="sm" :disabled="busy" @click="runConfirmed">
            {{ busy ? 'Memproses...' : 'Ya, Jalankan' }}
          </Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
