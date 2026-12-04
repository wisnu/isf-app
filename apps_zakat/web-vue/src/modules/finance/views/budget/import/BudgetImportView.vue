<script setup lang="ts">
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Download,
  FileCheck,
  RotateCcw,
  Save,
} from 'lucide-vue-next'
import { computed, ref, shallowRef } from 'vue'
import { useRouter } from 'vue-router'

import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import type { MenuKey } from '@/shared/constants/menu-keys'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'

// ── Types ─────────────────────────────────────────────────────────────────────

interface Period { period_id: number; period_value: number; is_open: string }
interface SelectOption { value: string; label: string }

interface PreviewRow {
  row_number: number
  owner_code: string
  item_group: string
  item_name: string
  budget_code: string
  amount: string | null
  errors: string[]
}

interface PreviewResponse {
  period_id: number
  period_value: number | null
  rows: PreviewRow[]
  total_rows: number
  valid_rows: number
  error_rows: number
  total_amount: string
}

interface SubmitResponse {
  submission_id: number | null
  status: string
  entity_type: string
}

const MENU_KEY: MenuKey = 'finance.budget.import'

// ── State ─────────────────────────────────────────────────────────────────────

const router = useRouter()
const toast = useToast()
const { canAdd } = usePermission(MENU_KEY)

const periods = ref<SelectOption[]>([])
const periodsLoading = shallowRef(false)
const selectedPeriod = ref('')
const selectedFile = ref<File | null>(null)
const fileInputRef = ref<HTMLInputElement | null>(null)

const phase = shallowRef<'idle' | 'preview' | 'submitted'>('idle')
const preview = ref<PreviewResponse | null>(null)
const onlyErrors = shallowRef(false)
const page = shallowRef(1)
const pageSize = shallowRef(25)

const parsing = shallowRef(false)
const submitting = shallowRef(false)
const downloading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const submission = ref<SubmitResponse | null>(null)

const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0, maximumFractionDigits: 2 })
const fmt = (v: string | number | null) => (v === null || v === '' ? '—' : idr.format(Number(v)))

// ── Derived ───────────────────────────────────────────────────────────────────

const visibleRows = computed(() => {
  const rows = preview.value?.rows ?? []
  return onlyErrors.value ? rows.filter((r) => r.errors.length > 0) : rows
})
const totalPages = computed(() => Math.max(1, Math.ceil(visibleRows.value.length / pageSize.value)))
const pagedRows = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return visibleRows.value.slice(start, start + pageSize.value)
})
const rangeStart = computed(() => (visibleRows.value.length ? (page.value - 1) * pageSize.value + 1 : 0))
const rangeEnd = computed(() => Math.min(page.value * pageSize.value, visibleRows.value.length))
const periodLabel = computed(
  () => periods.value.find((p) => p.value === selectedPeriod.value)?.label ?? '',
)

// All-or-nothing: satu baris error → tidak bisa disimpan.
const canSubmit = computed(
  () =>
    phase.value === 'preview' &&
    !!preview.value &&
    preview.value.total_rows > 0 &&
    preview.value.error_rows === 0 &&
    !submitting.value,
)

// ── Load periods ──────────────────────────────────────────────────────────────

async function loadPeriods() {
  periodsLoading.value = true
  try {
    const res = await api.get<{ data: Period[] }>('/api/finance/budget/periods')
    periods.value = (res.data ?? [])
      .filter((p) => p.is_open === 'T')
      .map((p) => ({ value: String(p.period_id), label: String(p.period_value) }))
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat tahun anggaran')
  } finally {
    periodsLoading.value = false
  }
}

// ── File / reset ──────────────────────────────────────────────────────────────

function clearPreview() {
  phase.value = 'idle'
  preview.value = null
  submission.value = null
  onlyErrors.value = false
  page.value = 1
  errorMsg.value = null
}

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  selectedFile.value = input.files?.[0] ?? null
  clearPreview()
}

function onPeriodChange(value: string) {
  if (phase.value === 'submitted') return
  selectedPeriod.value = value
  if (phase.value === 'preview') clearPreview()
}

function resetUpload() {
  clearPreview()
  selectedFile.value = null
  if (fileInputRef.value) fileInputRef.value.value = ''
}

// ── Template ──────────────────────────────────────────────────────────────────

async function downloadTemplate() {
  downloading.value = true
  try {
    await api.downloadBlob('/api/finance/budget/import/template', 'template-import-anggaran.xlsx')
    toast.success('Template berhasil diunduh')
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengunduh template')
  } finally {
    downloading.value = false
  }
}

// ── Preview ───────────────────────────────────────────────────────────────────

async function parseFile() {
  if (!selectedPeriod.value || !selectedFile.value) return
  parsing.value = true
  errorMsg.value = null
  try {
    const form = new FormData()
    form.append('file', selectedFile.value)
    const params = new URLSearchParams({ period_id: selectedPeriod.value })
    const result = await api.upload<PreviewResponse>(`/api/finance/budget/import/preview?${params}`, form)
    preview.value = result
    page.value = 1
    onlyErrors.value = result.error_rows > 0
    phase.value = 'preview'
    if (result.error_rows > 0) {
      toast.warning(`Ditemukan ${result.error_rows} baris tidak valid — perbaiki file lalu unggah ulang`)
    } else {
      toast.success(`${result.total_rows} baris valid, siap disimpan`)
    }
  } catch (e) {
    const msg = e instanceof ApiError ? e.message : 'Gagal membaca file Excel'
    errorMsg.value = msg
    toast.error(msg)
  } finally {
    parsing.value = false
  }
}

// ── Submit ────────────────────────────────────────────────────────────────────

async function submitImport() {
  if (!canSubmit.value || !preview.value) return
  submitting.value = true
  errorMsg.value = null
  try {
    const rows = preview.value.rows.map((r) => ({
      row_number: r.row_number,
      owner_code: r.owner_code,
      item_group: r.item_group,
      item_name: r.item_name,
      budget_code: r.budget_code,
      amount: r.amount,
    }))
    submission.value = await api.post<SubmitResponse>('/api/finance/budget/import', {
      period_id: preview.value.period_id,
      rows,
    })
    phase.value = 'submitted'
    toast.success('Import anggaran disimpan. Silakan diotorisasi di menu Otorisasi.')
  } catch (e) {
    const msg = e instanceof ApiError
      ? (e.code === 'VALIDATION_ERROR' ? `${e.message}. Baca & validasi ulang file.` : e.message)
      : 'Gagal menyimpan import anggaran'
    errorMsg.value = msg
    toast.error(msg)
  } finally {
    submitting.value = false
  }
}

loadPeriods()
</script>

<template>
  <div class="p-3 sm:p-4 space-y-3">
    <!-- Back button -->
    <div class="flex items-center gap-2">
      <button
        class="flex items-center gap-1 rounded px-2 py-1 text-xs text-muted hover:bg-surface-muted hover:text-foreground"
        @click="router.push({ name: 'finance-budget-inquiry' })"
      >
        <ArrowLeft class="h-3.5 w-3.5" />
        Kembali
      </button>
      <span class="text-xs text-subtle">Impor anggaran dari file Excel</span>
    </div>

    <Alert v-if="errorMsg" variant="destructive">{{ errorMsg }}</Alert>

    <!-- Form card -->
    <div class="rounded-lg border border-border bg-surface overflow-hidden">
      <div class="flex items-center justify-between bg-slate-800 px-4 py-2">
        <h2 class="font-bold text-xs tracking-widest text-white uppercase">Impor Anggaran</h2>
        <Button
          variant="outline"
          size="sm"
          :disabled="downloading"
          class="h-7 bg-white/10 border-white/25 text-white hover:bg-white/20 text-xs"
          @click="downloadTemplate"
        >
          <Download class="h-3.5 w-3.5 mr-1" />
          {{ downloading ? 'Mengunduh...' : 'Download Template' }}
        </Button>
      </div>

      <div class="p-4 space-y-4">
        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
              Tahun Anggaran <span class="text-red-500">*</span>
            </label>
            <SearchSelect
              :model-value="selectedPeriod"
              :options="periods"
              :loading="periodsLoading"
              placeholder="Pilih tahun anggaran..."
              @update:model-value="onPeriodChange"
            />
          </div>

          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
              File Excel (.xlsx / .xls) <span class="text-red-500">*</span>
            </label>
            <input
              ref="fileInputRef"
              type="file"
              accept=".xlsx,.xls"
              :disabled="phase === 'submitted'"
              class="block w-full rounded border border-border px-3 py-1.5 text-sm file:mr-3 file:rounded file:border-0 file:bg-surface-muted file:px-3 file:py-1 file:text-xs file:font-semibold file:text-foreground hover:file:bg-slate-200"
              @change="onFileChange"
            />
            <p class="mt-1 text-xs text-muted">
              Kolom: Kode Pemilik, Kelompok Kegiatan, Rincian Kebutuhan, Kode Budget, Nilai Anggaran
              (angka tanpa Rp). Maks. 10 MB.
            </p>
          </div>
        </div>

        <div class="flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            :disabled="!selectedPeriod || !selectedFile || parsing || phase === 'submitted'"
            @click="parseFile"
          >
            <FileCheck class="h-4 w-4 mr-1" />
            {{ parsing ? 'Membaca File...' : 'Baca & Validasi File' }}
          </Button>
          <Button v-if="phase !== 'idle'" variant="outline" size="sm" @click="resetUpload">
            <RotateCcw class="h-3.5 w-3.5 mr-1" /> Reset
          </Button>
        </div>
      </div>
    </div>

    <!-- Submitted -->
    <div
      v-if="phase === 'submitted' && submission"
      class="rounded-xl border border-emerald-200 dark:border-emerald-500/30 bg-emerald-50 dark:bg-emerald-500/15 p-5 space-y-3"
    >
      <div class="flex items-center gap-2 text-emerald-800 dark:text-emerald-300 font-semibold text-sm">
        <CheckCircle2 class="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
        Import anggaran berhasil diajukan ke antrian otorisasi
      </div>
      <p class="text-xs text-emerald-700 dark:text-emerald-300">
        Submission ID: <span class="font-mono font-bold">#{{ submission.submission_id }}</span> ·
        Status: <span class="font-semibold">{{ submission.status }}</span> ·
        Tahun {{ periodLabel }} ·
        <span class="font-semibold">{{ preview?.total_rows }} anggaran (Rp {{ fmt(preview?.total_amount ?? null) }})</span>
      </p>
      <div class="flex flex-wrap gap-2">
        <Button size="sm" @click="router.push({ name: 'finance-monitoring-authorization' })">
          Lihat Otorisasi
        </Button>
        <Button variant="outline" size="sm" @click="resetUpload">Import File Lain</Button>
      </div>
    </div>

    <!-- Preview -->
    <template v-if="phase === 'preview' && preview">
      <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div class="rounded-lg border border-border bg-surface px-4 py-3">
          <div class="text-xs uppercase tracking-wider text-muted">Total Baris</div>
          <div class="mt-1 text-lg font-bold tabular-nums">{{ preview.total_rows }} baris</div>
        </div>
        <div class="rounded-lg border border-border bg-surface px-4 py-3">
          <div class="text-xs uppercase tracking-wider text-muted">Baris Error</div>
          <div
            class="mt-1 text-lg font-bold tabular-nums"
            :class="preview.error_rows > 0 ? 'text-red-600 dark:text-red-400' : 'text-emerald-600 dark:text-emerald-400'"
          >
            {{ preview.error_rows }} baris
          </div>
        </div>
        <div class="rounded-lg border border-border bg-surface px-4 py-3">
          <div class="text-xs uppercase tracking-wider text-muted">Total Nilai (baris valid)</div>
          <div class="mt-1 text-lg font-bold tabular-nums">Rp {{ fmt(preview.total_amount) }}</div>
        </div>
      </div>

      <Alert v-if="preview.error_rows > 0" variant="destructive">
        <span class="inline-flex items-center gap-1.5">
          <AlertTriangle class="h-4 w-4" />
          Import bersifat all-or-nothing: perbaiki {{ preview.error_rows }} baris error di file lalu baca ulang.
        </span>
      </Alert>

      <div class="rounded-xl border border-border bg-surface overflow-hidden">
        <!-- Toolbar -->
        <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center justify-between gap-3">
          <label class="flex items-center gap-2 text-xs text-muted select-none">
            <input
              v-model="onlyErrors"
              type="checkbox"
              class="rounded border-border"
              @change="page = 1"
            />
            Hanya baris error
          </label>
          <button
            v-if="canAdd"
            type="button"
            :disabled="!canSubmit"
            class="inline-flex items-center gap-1.5 rounded bg-emerald-600 hover:bg-emerald-700 text-white font-bold px-4 py-1.5 text-xs shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
            @click="submitImport"
          >
            <Save class="h-3.5 w-3.5" />
            {{ submitting ? 'Menyimpan...' : 'Simpan' }}
          </button>
        </div>

        <!-- Pagination (atas) -->
        <div class="px-4 py-2 border-b border-border flex items-center justify-between">
          <span class="text-xs text-muted tabular-nums">
            <template v-if="visibleRows.length">
              Menampilkan {{ rangeStart }}–{{ rangeEnd }} dari {{ visibleRows.length }} baris
            </template>
            <template v-else>Tidak ada data</template>
          </span>
          <TablePagination
            :page="page"
            :total-pages="totalPages"
            :page-size="pageSize"
            :page-size-options="[25, 50, 100]"
            @prev="page > 1 && page--"
            @next="page < totalPages && page++"
            @update:page-size="(s) => { pageSize = s; page = 1 }"
          />
        </div>

        <div class="overflow-x-auto">
          <table class="w-full text-sm">
            <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border">
              <tr>
                <th class="px-3 py-2 text-left font-medium">Baris</th>
                <th class="px-3 py-2 text-left font-medium">Status</th>
                <th class="px-3 py-2 text-left font-medium">Kode Pemilik</th>
                <th class="px-3 py-2 text-left font-medium">Kelompok Kegiatan</th>
                <th class="px-3 py-2 text-left font-medium">Rincian Kebutuhan</th>
                <th class="px-3 py-2 text-left font-medium">Kode Budget</th>
                <th class="px-3 py-2 text-right font-medium">Nilai Anggaran</th>
                <th class="px-3 py-2 text-left font-medium">Keterangan</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-border">
              <tr v-if="!pagedRows.length">
                <td colspan="8" class="px-4 py-8 text-center text-muted text-xs italic">
                  Tidak ada baris untuk ditampilkan.
                </td>
              </tr>
              <tr
                v-for="r in pagedRows"
                :key="r.row_number"
                class="hover:bg-muted/30 transition-colors"
                :class="r.errors.length ? 'bg-red-50/60 dark:bg-red-950/20' : ''"
              >
                <td class="px-3 py-1 text-xs tabular-nums">{{ r.row_number }}</td>
                <td class="px-3 py-1 text-xs">
                  <span
                    class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold"
                    :class="r.errors.length ? 'bg-red-100 dark:bg-red-500/20 text-red-700 dark:text-red-300' : 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'"
                  >
                    {{ r.errors.length ? 'Error' : 'Valid' }}
                  </span>
                </td>
                <td class="px-3 py-1 text-xs font-mono">{{ r.owner_code || '—' }}</td>
                <td class="px-3 py-1 text-xs max-w-[220px] truncate" :title="r.item_group">{{ r.item_group || '—' }}</td>
                <td class="px-3 py-1 text-xs max-w-[220px] truncate" :title="r.item_name">{{ r.item_name || '—' }}</td>
                <td class="px-3 py-1 text-xs font-mono">{{ r.budget_code || '—' }}</td>
                <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(r.amount) }}</td>
                <td class="px-3 py-1 text-xs text-red-600 dark:text-red-400">
                  <ul v-if="r.errors.length" class="list-disc ml-4">
                    <li v-for="(msg, i) in r.errors" :key="i">{{ msg }}</li>
                  </ul>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>
  </div>
</template>
