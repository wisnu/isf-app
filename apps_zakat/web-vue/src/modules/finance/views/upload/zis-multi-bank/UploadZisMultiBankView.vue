<script setup lang="ts">
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileCheck,
  RotateCcw,
  Upload,
} from 'lucide-vue-next'
import { computed, ref, shallowRef } from 'vue'
import { useRouter } from 'vue-router'

import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'

interface ParsedRow {
  row_no: number
  bank_account_no: string
  transaction_date: string
  description: string
  reference_no: string
  amount: number
  donor_id: number
  donor_name_from_desc: string
  is_donor_registered: string
  zakat_profesi: number
  zakat_maal: number
  zakat_fitrah: number
  zakat_perusahaan: number
  infaq: number
  infaq_terikat: number
  dpu: number
  anak_yatim: number
  anak_asuh: number
  titipan_wakaf: number
  titipan_qurban: number
  qurban: number
  non_halal: number
  fidyah: number
  is_valid: boolean
  process_message: string
}

interface InvalidRow {
  row_no: number
  invalid_message: string
}

interface ParseSummary {
  total_record: number
  total_valid: number
  total_invalid: number
  total_amount: number
}

interface ParseResponse {
  filename: string
  summary: ParseSummary
  rows: ParsedRow[]
  invalid_rows: InvalidRow[]
}

interface SubmitResponse {
  submission_id: number
  status: string
  kode_entri: string
  entity_type: string
}

const router = useRouter()
const toast = useToast()

const phase = shallowRef<'idle' | 'preview' | 'submitted'>('idle')
const activeTab = shallowRef<'data' | 'invalid'>('data')
const selectedFile = ref<File | null>(null)
const fileInputRef = ref<HTMLInputElement | null>(null)
const description = ref('')

const parsedFilename = shallowRef('')
const summary = ref<ParseSummary>({
  total_record: 0,
  total_valid: 0,
  total_invalid: 0,
  total_amount: 0,
})
const rows = ref<ParsedRow[]>([])
const invalidRows = ref<InvalidRow[]>([])

const page = shallowRef(1)
const pageSize = shallowRef(25)

const parsing = shallowRef(false)
const submitting = shallowRef(false)
const downloading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const submissionId = shallowRef<number | null>(null)
const submissionStatus = shallowRef<string | null>(null)

const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0 })
const fmt = (n: number) => idr.format(n)

const totalPages = computed(() => Math.max(1, Math.ceil(rows.value.length / pageSize.value)))
const pagedRows = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return rows.value.slice(start, start + pageSize.value)
})

const canSubmit = computed(
  () =>
    description.value.trim().length > 0 &&
    rows.value.length > 0 &&
    summary.value.total_invalid === 0 &&
    !submitting.value,
)

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  selectedFile.value = input.files?.[0] ?? null
  errorMsg.value = null
}

function resetUpload() {
  phase.value = 'idle'
  activeTab.value = 'data'
  selectedFile.value = null
  description.value = ''
  parsedFilename.value = ''
  summary.value = { total_record: 0, total_valid: 0, total_invalid: 0, total_amount: 0 }
  rows.value = []
  invalidRows.value = []
  page.value = 1
  errorMsg.value = null
  submissionId.value = null
  submissionStatus.value = null
  if (fileInputRef.value) {
    fileInputRef.value.value = ''
  }
}

async function downloadTemplate() {
  downloading.value = true
  try {
    await api.downloadBlob(
      '/api/finance/upload/zis-multi-bank/template',
      'template-upload-zis-multi-bank.xlsx',
    )
    toast.success('Template berhasil diunduh')
  } catch (e: unknown) {
    const msg = e instanceof ApiError ? e.message : 'Gagal mengunduh template'
    toast.error(msg)
  } finally {
    downloading.value = false
  }
}

async function parseFile() {
  if (!selectedFile.value) return
  parsing.value = true
  errorMsg.value = null
  try {
    const form = new FormData()
    form.append('file', selectedFile.value)
    const result = await api.upload<ParseResponse>(
      '/api/finance/upload/zis-multi-bank/parse',
      form,
    )
    parsedFilename.value = result.filename
    summary.value = result.summary
    rows.value = result.rows ?? []
    invalidRows.value = result.invalid_rows ?? []
    page.value = 1
    activeTab.value = result.summary.total_invalid > 0 ? 'invalid' : 'data'
    phase.value = 'preview'
    if (result.summary.total_invalid > 0) {
      toast.warning(`Ditemukan ${result.summary.total_invalid} baris tidak valid`)
    } else {
      toast.success(`Berhasil membaca ${result.summary.total_record} baris data`)
    }
  } catch (e: unknown) {
    const msg = e instanceof ApiError ? e.message : String(e)
    errorMsg.value = msg
    toast.error(msg)
  } finally {
    parsing.value = false
  }
}

async function submitBatch() {
  if (!canSubmit.value) return
  submitting.value = true
  errorMsg.value = null
  try {
    const result = await api.post<SubmitResponse>(
      '/api/finance/upload/zis-multi-bank/submit',
      {
        filename: parsedFilename.value || selectedFile.value?.name || 'upload.xlsx',
        description: description.value.trim().toUpperCase(),
        rows: rows.value,
      },
    )
    submissionId.value = result.submission_id
    submissionStatus.value = result.status
    phase.value = 'submitted'
    toast.success('Upload ZIS Multi Bank disubmit untuk otorisasi SPVKEU')
  } catch (e: unknown) {
    const msg = e instanceof ApiError ? e.message : String(e)
    errorMsg.value = msg
    toast.error(msg)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="p-3 sm:p-4 space-y-3">
    <Alert v-if="errorMsg" variant="destructive">{{ errorMsg }}</Alert>

    <!-- Card Form Upload -->
    <div class="rounded-lg border border-border bg-surface overflow-hidden">
      <div class="flex items-center justify-between bg-slate-800 px-4 py-2">
        <div class="flex items-center gap-2">
          <Upload class="h-4 w-4 text-white" />
          <h2 class="font-bold text-xs tracking-widest text-white uppercase">
            Upload Data Penerimaan ZIS Multi Bank
          </h2>
        </div>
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
              File Excel (.xls / .xlsx) <span class="text-red-500">*</span>
            </label>
            <input
              ref="fileInputRef"
              type="file"
              accept=".xls,.xlsx"
              :disabled="phase === 'submitted'"
              class="block w-full rounded border border-border px-3 py-1.5 text-sm file:mr-3 file:rounded file:border-0 file:bg-surface-muted file:px-3 file:py-1 file:text-xs file:font-semibold file:text-foreground hover:file:bg-slate-200"
              @change="onFileChange"
            />
            <p class="mt-1 text-xs text-muted">
              Format tanggal pada Excel: DD/MM/YYYY. TotalKredit harus sama dengan jumlah 14 kolom produk.
            </p>
          </div>

          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
              Keterangan Batch <span class="text-red-500">*</span>
            </label>
            <input
              v-model="description"
              type="text"
              maxlength="200"
              :disabled="phase === 'submitted'"
              placeholder="Contoh: UPLOAD MUTASI MULTI BANK DESEMBER 2026"
              class="w-full rounded border border-border px-3 py-1.5 text-sm uppercase focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
        </div>

        <div class="flex flex-wrap items-center gap-2">
          <Button
            :disabled="!selectedFile || parsing || phase === 'submitted'"
            size="sm"
            @click="parseFile"
          >
            <FileCheck class="h-4 w-4 mr-1" />
            {{ parsing ? 'Membaca File...' : 'Baca & Validasi File' }}
          </Button>
          <Button
            v-if="phase !== 'idle'"
            variant="outline"
            size="sm"
            @click="resetUpload"
          >
            <RotateCcw class="h-3.5 w-3.5 mr-1" /> Reset
          </Button>
        </div>
      </div>
    </div>

    <!-- Fase Submitted -->
    <div
      v-if="phase === 'submitted'"
      class="rounded-xl border border-emerald-200 dark:border-emerald-500/30 bg-emerald-50 dark:bg-emerald-500/15 p-5 space-y-3"
    >
      <div class="flex items-center gap-2 text-emerald-800 dark:text-emerald-300 font-semibold text-sm">
        <CheckCircle2 class="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
        Upload ZIS Multi Bank berhasil disubmit ke antrian otorisasi
      </div>
      <p class="text-xs text-emerald-700 dark:text-emerald-300">
        Submission ID: <span class="font-mono font-bold">#{{ submissionId }}</span> ·
        Status: <span class="font-semibold">{{ submissionStatus }}</span> ·
        Total: <span class="font-semibold">{{ summary.total_record }} transaksi (Rp {{ fmt(summary.total_amount) }})</span>
      </p>
      <div class="flex flex-wrap gap-2">
        <Button size="sm" @click="router.push({ name: 'finance-upload-zis-multi-bank-list' })">
          Lihat Daftar Upload ZIS Multi Bank
        </Button>
        <Button variant="outline" size="sm" @click="resetUpload">
          Upload File Lain
        </Button>
      </div>
    </div>

    <!-- Fase Preview -->
    <template v-if="phase === 'preview'">
      <!-- Summary Cards -->
      <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div class="rounded-lg border border-border bg-surface px-4 py-3">
          <div class="text-xs uppercase tracking-wider text-muted">Total Data</div>
          <div class="mt-1 text-lg font-bold tabular-nums">{{ summary.total_record }} baris</div>
        </div>
        <div class="rounded-lg border border-border bg-surface px-4 py-3">
          <div class="text-xs uppercase tracking-wider text-muted">Total Data Invalid</div>
          <div
            class="mt-1 text-lg font-bold tabular-nums"
            :class="summary.total_invalid > 0 ? 'text-red-600 dark:text-red-400' : 'text-emerald-600 dark:text-emerald-400'"
          >
            {{ summary.total_invalid }} baris
          </div>
        </div>
        <div class="rounded-lg border border-border bg-surface px-4 py-3">
          <div class="text-xs uppercase tracking-wider text-muted">Total Nominal</div>
          <div class="mt-1 text-lg font-bold tabular-nums">Rp {{ fmt(summary.total_amount) }}</div>
        </div>
      </div>

      <!-- Tabs + Data Card -->
      <div class="rounded-xl border border-border bg-surface overflow-hidden">
        <!-- Toolbar Tabs & Action -->
        <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center justify-between gap-3">
          <div class="flex items-center gap-2">
            <button
              type="button"
              class="rounded-md px-3 py-1.5 text-xs font-semibold transition-colors"
              :class="activeTab === 'data'
                ? 'bg-primary text-primary-foreground'
                : 'bg-background text-muted hover:text-foreground border border-border'"
              @click="activeTab = 'data'"
            >
              Data Upload ({{ rows.length }})
            </button>
            <button
              type="button"
              class="rounded-md px-3 py-1.5 text-xs font-semibold transition-colors flex items-center gap-1.5"
              :class="activeTab === 'invalid'
                ? 'bg-red-600 text-white'
                : 'bg-background text-muted hover:text-foreground border border-border'"
              @click="activeTab = 'invalid'"
            >
              <AlertTriangle v-if="invalidRows.length > 0" class="h-3.5 w-3.5" />
              Data Invalid ({{ invalidRows.length }})
            </button>
          </div>

          <button
            type="button"
            :disabled="!canSubmit"
            class="rounded bg-emerald-600 hover:bg-emerald-700 text-white font-bold px-4 py-1.5 text-xs shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
            @click="submitBatch"
          >
            {{ submitting ? 'Memproses...' : 'Proses Transaksi' }}
          </button>
        </div>

        <!-- Tab 1: Data Upload (Pagination di atas) -->
        <template v-if="activeTab === 'data'">
          <div class="px-4 py-2 border-b border-border flex items-center justify-between">
            <span class="text-xs text-muted tabular-nums">
              <template v-if="rows.length > 0">
                {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, rows.length) }} dari {{ rows.length }} data
              </template>
              <template v-else>Tidak ada data</template>
            </span>
            <TablePagination
              :page="page"
              :total-pages="totalPages"
              :total="rows.length"
              :page-size="pageSize"
              :page-size-options="[25, 50, 100]"
              @prev="page > 1 && page--"
              @next="page < totalPages && page++"
              @update:page-size="(s) => { pageSize = s; page = 1 }"
            />
          </div>

          <div class="overflow-x-auto">
            <table class="w-full text-sm whitespace-nowrap">
              <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border">
                <tr>
                  <th class="px-3 py-2 text-left font-medium">No</th>
                  <th class="px-3 py-2 text-left font-medium">Status</th>
                  <th class="px-3 py-2 text-left font-medium">No. Rekening</th>
                  <th class="px-3 py-2 text-left font-medium">Tgl Transaksi</th>
                  <th class="px-3 py-2 text-left font-medium">Keterangan</th>
                  <th class="px-3 py-2 text-right font-medium">Nominal</th>
                  <th class="px-3 py-2 text-left font-medium">Donatur (Ekstrak)</th>
                  <th class="px-3 py-2 text-left font-medium">Status Donatur</th>
                  <th class="px-3 py-2 text-right font-medium">Z. Profesi</th>
                  <th class="px-3 py-2 text-right font-medium">Z. Maal</th>
                  <th class="px-3 py-2 text-right font-medium">Z. Fitrah</th>
                  <th class="px-3 py-2 text-right font-medium">Z. Perusahaan</th>
                  <th class="px-3 py-2 text-right font-medium">Infaq</th>
                  <th class="px-3 py-2 text-right font-medium">Infaq Terikat</th>
                  <th class="px-3 py-2 text-right font-medium">DPU</th>
                  <th class="px-3 py-2 text-right font-medium">Anak Yatim</th>
                  <th class="px-3 py-2 text-right font-medium">Anak Asuh</th>
                  <th class="px-3 py-2 text-right font-medium">T. Wakaf</th>
                  <th class="px-3 py-2 text-right font-medium">T. Qurban</th>
                  <th class="px-3 py-2 text-right font-medium">Qurban</th>
                  <th class="px-3 py-2 text-right font-medium">Non Halal</th>
                  <th class="px-3 py-2 text-right font-medium">Fidyah</th>
                  <th class="px-3 py-2 text-left font-medium">Keterangan Validasi</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-border">
                <tr v-if="!pagedRows.length">
                  <td colspan="23" class="px-4 py-8 text-center text-muted-foreground text-xs italic">
                    Tidak ada data transaksi (pastikan TotalKredit &gt; 0 mulai baris 2).
                  </td>
                </tr>
                <tr
                  v-for="r in pagedRows"
                  :key="r.row_no"
                  class="hover:bg-muted/30 transition-colors"
                >
                  <td class="px-3 py-1 text-xs tabular-nums">{{ r.row_no }}</td>
                  <td class="px-3 py-1 text-xs">
                    <span
                      class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold"
                      :class="r.is_valid
                        ? 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'
                        : 'bg-red-100 dark:bg-red-500/20 text-red-700 dark:text-red-300'"
                    >
                      {{ r.is_valid ? 'Valid' : 'Invalid' }}
                    </span>
                  </td>
                  <td class="px-3 py-1 text-xs font-mono">{{ r.bank_account_no || '—' }}</td>
                  <td class="px-3 py-1 text-xs tabular-nums">{{ r.transaction_date ? dmy(r.transaction_date) : '—' }}</td>
                  <td class="px-3 py-1 text-xs max-w-[220px] truncate" :title="r.description">{{ r.description }}</td>
                  <td class="px-3 py-1 text-xs text-right tabular-nums font-medium">{{ fmt(r.amount) }}</td>
                  <td class="px-3 py-1 text-xs">{{ r.donor_name_from_desc || '—' }}</td>
                  <td class="px-3 py-1 text-xs">
                    <span
                      class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold"
                      :class="r.is_donor_registered === 'T'
                        ? 'bg-blue-100 dark:bg-blue-500/20 text-blue-700 dark:text-blue-300'
                        : r.donor_name_from_desc
                          ? 'bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300'
                          : 'bg-surface-muted text-secondary'"
                    >
                      {{
                        r.is_donor_registered === 'T'
                          ? 'Terdaftar'
                          : r.donor_name_from_desc
                            ? 'Baru (Auto)'
                            : 'Default'
                      }}
                    </span>
                  </td>
                  <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(r.zakat_profesi) }}</td>
                  <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(r.zakat_maal) }}</td>
                  <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(r.zakat_fitrah) }}</td>
                  <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(r.zakat_perusahaan) }}</td>
                  <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(r.infaq) }}</td>
                  <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(r.infaq_terikat) }}</td>
                  <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(r.dpu) }}</td>
                  <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(r.anak_yatim) }}</td>
                  <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(r.anak_asuh) }}</td>
                  <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(r.titipan_wakaf) }}</td>
                  <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(r.titipan_qurban) }}</td>
                  <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(r.qurban) }}</td>
                  <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(r.non_halal) }}</td>
                  <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(r.fidyah) }}</td>
                  <td class="px-3 py-1 text-xs text-red-600 dark:text-red-400">{{ r.is_valid ? 'Valid' : r.process_message }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>

        <!-- Tab 2: Data Invalid -->
        <template v-else>
          <div class="overflow-x-auto">
            <table class="w-full text-sm">
              <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border">
                <tr>
                  <th class="px-4 py-2 text-left font-medium w-20">No</th>
                  <th class="px-4 py-2 text-left font-medium">Keterangan Validasi</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-border">
                <tr v-if="!invalidRows.length">
                  <td colspan="2" class="px-4 py-8 text-center text-muted-foreground text-xs italic">
                    Semua baris data valid. Silakan isi Keterangan Batch dan klik Proses Transaksi.
                  </td>
                </tr>
                <tr v-for="inv in invalidRows" :key="inv.row_no" class="hover:bg-muted/30 transition-colors">
                  <td class="px-4 py-1 text-xs tabular-nums font-semibold">{{ inv.row_no }}</td>
                  <td class="px-4 py-1 text-xs text-red-600 dark:text-red-400">{{ inv.invalid_message }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </div>
    </template>
  </div>
</template>
