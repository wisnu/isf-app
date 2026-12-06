<script setup lang="ts">
import { Calculator, Play } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import BranchSelect from '@/shared/components/BranchSelect.vue'
import Button from '@/shared/components/Button.vue'
import Modal from '@/shared/components/Modal.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import { dmy, dmyt } from '@/shared/utils/date'

interface AccountingYear {
  periode_code: string
  description: string | null
  periode_status: string | null
}

interface PreviewRow {
  data_no: number
  asset_id: number
  register_number: string
  asset_name: string
  model: string
  asset_type_name: string
  process_date: string
  depreciation_sequence: number
  amount: number
}

interface DeprLogRow {
  process_id: number
  process_date: string
  process_time: string
  user_id: string
  total_transactions: number
  total_amount: number
}

const auth = useAuthStore()
const toast = useToast()
const { canAdd } = usePermission('generalaffair.asset.depreciation')

const activeTab = shallowRef<'calc' | 'logs'>('calc')
const isAllBranch = computed(() => auth.user?.branch_access === 'all')

const years = ref<AccountingYear[]>([])
const selectedYear = shallowRef<number>(new Date().getFullYear())
const selectedBranch = shallowRef<string>(auth.user?.primary_branch ?? '001')

const hasPreview = shallowRef(false)
const loadingPreview = shallowRef(false)
const submitting = shallowRef(false)
const confirmOpen = shallowRef(false)

const previewRows = ref<PreviewRow[]>([])
const summary = ref({ total_assets: 0, total_transactions: 0, total_amount: 0 })
const issues = ref<string[]>([])
const canProcess = shallowRef(false)

// Logs tab state
const logs = ref<DeprLogRow[]>([])
const logsLoading = shallowRef(false)
const logsPage = shallowRef(1)
const logsPageSize = shallowRef(25)
const logsTotal = shallowRef(0)
const logsTotalPages = shallowRef(0)

const fmtIdr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0, maximumFractionDigits: 2 })
const rp = (n: number) => 'Rp ' + fmtIdr.format(n || 0)

async function loadYears() {
  try {
    const res = await api.get<{ rows: AccountingYear[] }>('/api/generalaffair/assets/accounting-years')
    years.value = res.rows ?? []
    const active = years.value.find(y => y.periode_status === 'A')
    if (active) {
      selectedYear.value = Number(active.periode_code)
    } else if (years.value.length) {
      selectedYear.value = Number(years.value[years.value.length - 1].periode_code)
    }
  } catch {
    // fallback current year
  }
}

async function loadPreview() {
  loadingPreview.value = true
  try {
    const res = await api.get<{
      summary: { total_assets: number; total_transactions: number; total_amount: number }
      rows: PreviewRow[]
      issues: string[]
      can_process: boolean
    }>('/api/generalaffair/assets/depreciation/preview', {
      year: selectedYear.value,
      branch_code: isAllBranch.value ? (selectedBranch.value || undefined) : undefined,
    })
    summary.value = res.summary ?? { total_assets: 0, total_transactions: 0, total_amount: 0 }
    previewRows.value = res.rows ?? []
    issues.value = res.issues ?? []
    canProcess.value = Boolean(res.can_process)
    hasPreview.value = true
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal menghitung kalkulasi depresiasi')
  } finally {
    loadingPreview.value = false
  }
}

async function submitDepreciation() {
  submitting.value = true
  try {
    await api.post('/api/generalaffair/assets/depreciation', {
      year: selectedYear.value,
      branch_code: isAllBranch.value ? (selectedBranch.value || undefined) : undefined,
    })
    toast.success('Proses depresiasi diajukan untuk otorisasi SPVGA')
    confirmOpen.value = false
    hasPreview.value = false
    previewRows.value = []
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengajukan proses depresiasi')
  } finally {
    submitting.value = false
  }
}

async function loadLogs() {
  logsLoading.value = true
  try {
    const res = await api.get<{ rows: DeprLogRow[]; pagination: { total: number; total_pages: number } }>(
      '/api/generalaffair/assets/depreciation/logs',
      {
        branch_code: isAllBranch.value ? (selectedBranch.value || undefined) : undefined,
        page: logsPage.value,
        page_size: logsPageSize.value,
      },
    )
    logs.value = res.rows ?? []
    logsTotal.value = res.pagination?.total ?? 0
    logsTotalPages.value = res.pagination?.total_pages ?? 0
  } catch {
    toast.error('Gagal memuat riwayat proses depresiasi')
  } finally {
    logsLoading.value = false
  }
}

function switchTab(tab: 'calc' | 'logs') {
  activeTab.value = tab
  if (tab === 'logs') loadLogs()
}

// NO preview auto-load on mount (sesuai aturan #5 / plan.md)
onMounted(loadYears)
</script>

<template>
  <div class="p-3 sm:p-4 space-y-3">
    <!-- Tabs -->
    <div class="flex gap-1 border-b border-border">
      <button
        type="button"
        class="px-4 py-2 text-xs font-semibold border-b-2 transition-colors"
        :class="activeTab === 'calc' ? 'border-primary text-primary' : 'border-transparent text-muted hover:text-foreground'"
        @click="switchTab('calc')"
      >
        Kalkulasi &amp; Proses
      </button>
      <button
        type="button"
        class="px-4 py-2 text-xs font-semibold border-b-2 transition-colors"
        :class="activeTab === 'logs' ? 'border-primary text-primary' : 'border-transparent text-muted hover:text-foreground'"
        @click="switchTab('logs')"
      >
        Riwayat Proses
      </button>
    </div>

    <!-- Tab 1: Kalkulasi & Proses -->
    <div v-if="activeTab === 'calc'" class="space-y-3">
      <div class="rounded-xl border border-border bg-surface p-4 flex flex-wrap items-end gap-3">
        <div>
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tahun Proses</label>
          <Select v-model.number="selectedYear" class="w-36">
            <option v-for="y in years" :key="y.periode_code" :value="Number(y.periode_code)">
              {{ y.periode_code }} {{ y.periode_status === 'C' ? '(Tutup)' : '' }}
            </option>
          </Select>
        </div>

        <div v-if="isAllBranch" class="w-56">
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Cabang</label>
          <BranchSelect
            v-model="selectedBranch"
            endpoint="/api/generalaffair/assets/lookup/branches"
            placeholder="Pilih cabang..."
          />
        </div>

        <Button size="sm" :disabled="loadingPreview" @click="loadPreview">
          <Calculator class="w-3.5 h-3.5 mr-1.5" aria-hidden="true" />
          {{ loadingPreview ? 'Menghitung...' : 'Tampilkan Kalkulasi' }}
        </Button>

        <Button
          v-if="canAdd"
          size="sm"
          class="ml-auto bg-emerald-600 hover:bg-emerald-700 text-white"
          :disabled="!hasPreview || !canProcess || !previewRows.length || submitting"
          @click="confirmOpen = true"
        >
          <Play class="w-3.5 h-3.5 mr-1.5" aria-hidden="true" />
          Proses Depresiasi
        </Button>
      </div>

      <Alert v-for="(msg, i) in issues" :key="i" variant="destructive">{{ msg }}</Alert>

      <div v-if="!hasPreview" class="rounded-xl border border-border bg-surface flex items-center justify-center h-48 text-xs text-muted">
        Pilih tahun proses dan klik "Tampilkan Kalkulasi" untuk melihat jadwal depresiasi jatuh tempo.
      </div>

      <template v-else>
        <!-- Summary cards -->
        <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div class="rounded-lg border border-border bg-surface p-3">
            <p class="text-2xs text-muted uppercase">Total Aset</p>
            <p class="mt-1 text-lg font-bold text-foreground tabular-nums">{{ summary.total_assets }}</p>
          </div>
          <div class="rounded-lg border border-border bg-surface p-3">
            <p class="text-2xs text-muted uppercase">Total Transaksi (Aset-Bulan)</p>
            <p class="mt-1 text-lg font-bold text-foreground tabular-nums">{{ summary.total_transactions }}</p>
          </div>
          <div class="rounded-lg border border-border bg-surface p-3">
            <p class="text-2xs text-muted uppercase">Total Nilai Penyusutan</p>
            <p class="mt-1 text-lg font-bold text-foreground tabular-nums">{{ rp(summary.total_amount) }}</p>
          </div>
        </div>

        <!-- Preview table -->
        <div class="rounded-xl border border-border bg-surface overflow-hidden">
          <div class="overflow-x-auto">
            <table class="w-full text-sm">
              <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border bg-surface-muted">
                <tr>
                  <th class="px-4 py-2 text-left font-medium w-12">No</th>
                  <th class="px-4 py-2 text-left font-medium">Tgl Proses</th>
                  <th class="px-4 py-2 text-left font-medium">No. Register</th>
                  <th class="px-4 py-2 text-left font-medium">Nama Asset</th>
                  <th class="px-4 py-2 text-left font-medium">Model</th>
                  <th class="px-4 py-2 text-left font-medium">Jenis Asset</th>
                  <th class="px-4 py-2 text-center font-medium">Ke-</th>
                  <th class="px-4 py-2 text-right font-medium">Nilai Penyusutan</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-border">
                <tr v-if="!previewRows.length">
                  <td colspan="8" class="px-4 py-8 text-center text-muted text-xs italic">
                    Tidak ada aset jatuh tempo depresiasi pada periode ini.
                  </td>
                </tr>
                <tr v-for="r in previewRows" :key="`${r.asset_id}-${r.depreciation_sequence}`" class="hover:bg-surface-muted/60 transition-colors">
                  <td class="px-4 py-1 text-xs tabular-nums text-muted">{{ r.data_no }}</td>
                  <td class="px-4 py-1 text-xs whitespace-nowrap">{{ dmy(r.process_date) }}</td>
                  <td class="px-4 py-1 text-xs font-mono text-secondary">{{ r.register_number }}</td>
                  <td class="px-4 py-1 text-xs font-medium text-foreground">{{ r.asset_name }}</td>
                  <td class="px-4 py-1 text-xs text-secondary">{{ r.model || '—' }}</td>
                  <td class="px-4 py-1 text-xs text-secondary">{{ r.asset_type_name }}</td>
                  <td class="px-4 py-1 text-xs text-center tabular-nums">{{ r.depreciation_sequence }}</td>
                  <td class="px-4 py-1 text-xs text-right font-semibold tabular-nums">{{ rp(r.amount) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </template>
    </div>

    <!-- Tab 2: Riwayat Proses -->
    <div v-else class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2 border-b border-border flex items-center justify-between gap-2">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="logsLoading">Memuat...</template>
          <template v-else-if="logsTotal > 0">
            {{ (logsPage - 1) * logsPageSize + 1 }}–{{ Math.min(logsPage * logsPageSize, logsTotal) }} dari {{ logsTotal }} proses
          </template>
          <template v-else>Tidak ada riwayat proses</template>
        </span>
        <TablePagination
          :page="logsPage"
          :total-pages="logsTotalPages || 1"
          :total="logsTotal"
          :page-size="logsPageSize"
          :loading="logsLoading"
          @prev="logsPage > 1 && (logsPage--, loadLogs())"
          @next="logsPage < logsTotalPages && (logsPage++, loadLogs())"
          @update:page-size="(s) => { logsPageSize = s; logsPage = 1; loadLogs() }"
        />
      </div>

      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border bg-surface-muted">
            <tr>
              <th class="px-4 py-2 text-left font-medium">ID Proses</th>
              <th class="px-4 py-2 text-left font-medium">Waktu Proses</th>
              <th class="px-4 py-2 text-left font-medium">User</th>
              <th class="px-4 py-2 text-right font-medium">Jml Transaksi</th>
              <th class="px-4 py-2 text-right font-medium">Total Penyusutan</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="logsLoading">
              <td colspan="5" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!logs.length">
              <td colspan="5" class="px-4 py-8 text-center text-muted text-xs italic">
                Belum ada riwayat proses depresiasi.
              </td>
            </tr>
            <tr v-for="l in logs" :key="l.process_id" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs font-mono text-secondary">#{{ l.process_id }}</td>
              <td class="px-4 py-1 text-xs whitespace-nowrap">{{ dmyt(l.process_time || l.process_date) }}</td>
              <td class="px-4 py-1 text-xs text-foreground">{{ l.user_id }}</td>
              <td class="px-4 py-1 text-xs text-right tabular-nums">{{ l.total_transactions }}</td>
              <td class="px-4 py-1 text-xs text-right font-semibold tabular-nums">{{ rp(l.total_amount) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Modal Konfirmasi Submit Otorisasi -->
    <Modal v-model:open="confirmOpen" title="Konfirmasi Proses Depresiasi" size="sm">
      <div class="space-y-2 text-xs text-foreground">
        <p>
          Ajukan proses depresiasi tahun <strong>{{ selectedYear }}</strong> untuk cabang
          <strong>{{ isAllBranch ? selectedBranch : (auth.user?.primary_branch || '001') }}</strong>?
        </p>
        <p class="text-muted">
          Total: <strong>{{ summary.total_assets }} aset</strong> ·
          <strong>{{ summary.total_transactions }} transaksi</strong> ·
          <strong>{{ rp(summary.total_amount) }}</strong>
        </p>
        <p class="text-muted">
          Pengajuan akan masuk antrean otorisasi SPVGA sebelum jurnal GL diposting.
        </p>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="confirmOpen = false">Batal</Button>
          <Button size="sm" :disabled="submitting" @click="submitDepreciation">
            {{ submitting ? 'Mengajukan...' : 'Ajukan Otorisasi' }}
          </Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
