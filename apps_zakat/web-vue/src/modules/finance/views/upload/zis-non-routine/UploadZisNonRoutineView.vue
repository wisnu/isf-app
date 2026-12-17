<script setup lang="ts">
import { AlertTriangle, CheckCircle2, FileCheck, RotateCcw, Upload } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'

import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'

interface BankOption {
  account_no: string
  bank_account_no: string
  account_name: string
  bank_code: string
  bank_name: string
  has_default_product: boolean
  supported: boolean
  accepted_extensions: string[]
}

interface BankDefaults {
  account_no: string
  bank_account_no: string
  bank_code: string
  bank_name: string
  supported: boolean
  accepted_extensions: string[]
  default_product_id: number
  default_product_name: string
  default_donor_id: number
  default_donor_name: string
}

interface ParsedRow {
  row_no: number
  bank_account_no?: string
  transaction_date: string
  description: string
  amount: number
  donor_id: number
  donor_name_from_desc: string
  is_donor_registered: string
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
  bank_code: string
  bank_name: string
  summary: ParseSummary
  rows: ParsedRow[]
  invalid_rows: InvalidRow[]
}

interface SubmitResponse {
  submission_id: number
  status: string
  entity_type: string
}

const BASE = '/api/finance/upload/zis-non-routine'

const router = useRouter()
const toast = useToast()
const { canAdd } = usePermission('finance.upload.zis_non_routine')

const phase = shallowRef<'idle' | 'preview' | 'submitted'>('idle')
const activeTab = shallowRef<'data' | 'invalid'>('data')

// Bank & defaults
const banks = ref<BankOption[]>([])
const loadingBanks = shallowRef(false)
const accountNo = shallowRef('')
const defaults = ref<BankDefaults | null>(null)
const loadingDefaults = shallowRef(false)
const defaultsError = shallowRef<string | null>(null)

const selectedFile = ref<File | null>(null)
const fileInputRef = ref<HTMLInputElement | null>(null)
const description = ref('')

const parsedFilename = shallowRef('')
const summary = ref<ParseSummary>({ total_record: 0, total_valid: 0, total_invalid: 0, total_amount: 0 })
const rows = ref<ParsedRow[]>([])
const invalidRows = ref<InvalidRow[]>([])

const page = shallowRef(1)
const pageSize = shallowRef(25)

const parsing = shallowRef(false)
const submitting = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const submissionId = shallowRef<number | null>(null)
const submissionStatus = shallowRef<string | null>(null)

const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0 })
const fmt = (n: number) => idr.format(n)

const bankOptions = computed(() =>
  banks.value.map((b) => ({
    value: b.account_no,
    label: `${b.bank_code} · ${b.bank_name} · ${b.bank_account_no} — ${b.account_name}${
      b.supported ? '' : ' (belum didukung)'
    }`,
  })),
)

const acceptAttr = computed(() => {
  const exts = defaults.value?.accepted_extensions ?? []
  return exts.map((e) => `.${e.replace(/^\./, '')}`).join(',')
})
const acceptLabel = computed(() => (acceptAttr.value ? acceptAttr.value.replace(/,/g, ' / ') : '—'))

const totalPages = computed(() => Math.max(1, Math.ceil(rows.value.length / pageSize.value)))
const pagedRows = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return rows.value.slice(start, start + pageSize.value)
})

const canParse = computed(
  () =>
    !!defaults.value &&
    defaults.value.supported &&
    !!selectedFile.value &&
    description.value.trim().length > 0 &&
    !parsing.value &&
    !loadingDefaults.value &&
    phase.value !== 'submitted',
)

const canSubmit = computed(
  () =>
    canAdd.value &&
    description.value.trim().length > 0 &&
    rows.value.length > 0 &&
    summary.value.total_invalid === 0 &&
    !submitting.value,
)

function donorStatusLabel(r: ParsedRow) {
  if (r.is_donor_registered === 'T') return 'Terdaftar'
  return r.donor_name_from_desc ? 'Baru (Auto)' : 'Default'
}

function donorStatusClass(r: ParsedRow) {
  if (r.is_donor_registered === 'T') return 'bg-blue-100 dark:bg-blue-500/20 text-blue-700 dark:text-blue-300'
  if (r.donor_name_from_desc) return 'bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300'
  return 'bg-surface-muted text-secondary'
}

async function loadBanks() {
  loadingBanks.value = true
  try {
    const res = await api.get<{ rows: BankOption[] }>(`${BASE}/banks`)
    banks.value = res.rows ?? []
  } catch (e: unknown) {
    const msg = e instanceof ApiError ? e.message : 'Gagal memuat daftar bank'
    errorMsg.value = msg
    toast.error(msg)
  } finally {
    loadingBanks.value = false
  }
}

onMounted(loadBanks)

function clearFile() {
  selectedFile.value = null
  if (fileInputRef.value) fileInputRef.value.value = ''
}

function clearParseResult() {
  phase.value = 'idle'
  activeTab.value = 'data'
  parsedFilename.value = ''
  summary.value = { total_record: 0, total_valid: 0, total_invalid: 0, total_amount: 0 }
  rows.value = []
  invalidRows.value = []
  page.value = 1
}

let defaultsSeq = 0
async function loadDefaults(acc: string) {
  const seq = ++defaultsSeq
  loadingDefaults.value = true
  defaultsError.value = null
  defaults.value = null
  try {
    const res = await api.get<BankDefaults>(`${BASE}/banks/${encodeURIComponent(acc)}/defaults`)
    if (seq !== defaultsSeq) return
    defaults.value = res
  } catch (e: unknown) {
    if (seq !== defaultsSeq) return
    defaultsError.value = e instanceof ApiError ? e.message : 'Gagal memuat produk default bank'
  } finally {
    if (seq === defaultsSeq) loadingDefaults.value = false
  }
}

// Ganti bank → reset file, hasil parse, dan defaults.
watch(accountNo, (acc, prev) => {
  if (acc === prev) return
  clearFile()
  clearParseResult()
  errorMsg.value = null
  defaults.value = null
  defaultsError.value = null
  defaultsSeq++
  if (!acc) {
    loadingDefaults.value = false
    return
  }
  const bank = banks.value.find((b) => b.account_no === acc)
  if (bank && !bank.supported) {
    toast.error(`Format mutasi bank ${bank.bank_name} belum didukung`)
    accountNo.value = ''
    return
  }
  loadDefaults(acc)
})

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  selectedFile.value = input.files?.[0] ?? null
  errorMsg.value = null
  if (phase.value === 'preview') clearParseResult()
}

function resetUpload() {
  clearParseResult()
  clearFile()
  accountNo.value = ''
  description.value = ''
  errorMsg.value = null
  submissionId.value = null
  submissionStatus.value = null
}

async function parseFile() {
  if (!canParse.value || !selectedFile.value) return
  parsing.value = true
  errorMsg.value = null
  try {
    const form = new FormData()
    form.append('file', selectedFile.value)
    form.append('account_no', accountNo.value)
    const result = await api.upload<ParseResponse>(`${BASE}/parse`, form)
    parsedFilename.value = result.filename
    summary.value = result.summary
    rows.value = result.rows ?? []
    invalidRows.value = result.invalid_rows ?? []
    page.value = 1
    activeTab.value = result.summary.total_invalid > 0 ? 'invalid' : 'data'
    phase.value = 'preview'
    if (result.summary.total_record === 0) {
      toast.warning('Tidak ada data transaksi yang dapat diproses')
    } else if (result.summary.total_invalid > 0) {
      toast.warning(`Ditemukan ${result.summary.total_invalid} baris tidak valid`)
    } else {
      toast.success(`Berhasil membaca ${result.summary.total_record} baris data`)
    }
  } catch (e: unknown) {
    const msg = e instanceof ApiError ? e.message : 'Gagal membaca file'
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
    const result = await api.post<SubmitResponse>(`${BASE}/submit`, {
      filename: parsedFilename.value || selectedFile.value?.name || 'upload',
      description: description.value.trim().toUpperCase(),
      account_no: accountNo.value,
      rows: rows.value.map((r) => ({
        row_no: r.row_no,
        transaction_date: r.transaction_date,
        description: r.description,
        amount: r.amount,
        donor_id: r.donor_id,
        donor_name_from_desc: r.donor_name_from_desc,
        is_donor_registered: r.is_donor_registered,
        is_valid: r.is_valid,
        process_message: r.process_message,
      })),
    })
    submissionId.value = result.submission_id
    submissionStatus.value = result.status
    phase.value = 'submitted'
    toast.success(
      result.status === 'AUTHORIZED'
        ? 'Upload ZIS Non Rutin berhasil diproses'
        : 'Upload ZIS Non Rutin disubmit untuk otorisasi',
    )
  } catch (e: unknown) {
    const msg = e instanceof ApiError ? e.message : 'Gagal mengirim upload'
    errorMsg.value = msg
    toast.error(msg)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="space-y-4">
    <PageHeader
      title="Upload ZIS Non Rutin"
      subtitle="Unggah mutasi rekening bank (Mandiri / BSI) untuk penerimaan ZIS non rutin."
    />

    <Alert v-if="errorMsg" variant="destructive">{{ errorMsg }}</Alert>

    <!-- Card Form Upload -->
    <div class="rounded-lg border border-border bg-surface overflow-hidden">
      <div class="flex items-center gap-2 bg-slate-800 px-4 py-2">
        <Upload class="h-4 w-4 text-white" aria-hidden="true" />
        <h2 class="font-bold text-xs tracking-widest text-white uppercase">
          Upload Mutasi Rekening Bank
        </h2>
      </div>

      <div class="p-4 space-y-4">
        <Alert>
          <ul class="list-disc pl-4 space-y-0.5 text-xs">
            <li>Pilih rekening bank terlebih dahulu.</li>
            <li>Pilih file mutasi rekening koran lewat tombol "Pilih File".</li>
            <li>Lengkapi keterangan, lalu klik "Baca &amp; Validasi File".</li>
            <li class="text-muted">
              Format yang didukung: Mandiri (.xls / .xlsx) dan BSI (.xlsx / .xls / .csv). Bank lain belum didukung.
            </li>
          </ul>
        </Alert>

        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div class="md:col-span-2">
            <label class="mb-1 block text-xs font-medium text-muted">
              Bank <span class="text-red-500">*</span>
            </label>
            <SearchSelect
              v-model="accountNo"
              :options="bankOptions"
              :loading="loadingBanks"
              placeholder="Pilih rekening bank..."
            />
            <Alert v-if="defaultsError" variant="destructive" class="mt-2">{{ defaultsError }}</Alert>
          </div>

          <div>
            <label class="mb-1 block text-xs font-medium text-muted">Nama Produk Default</label>
            <Input
              :model-value="loadingDefaults ? 'Memuat...' : (defaults?.default_product_name ?? '')"
              type="text"
              readonly
              disabled
              placeholder="Terisi otomatis dari bank"
            />
          </div>
          <div>
            <label class="mb-1 block text-xs font-medium text-muted">Nama Donatur Default</label>
            <Input
              :model-value="loadingDefaults ? 'Memuat...' : (defaults?.default_donor_name ?? '')"
              type="text"
              readonly
              disabled
              placeholder="Terisi otomatis"
            />
          </div>

          <div>
            <label class="mb-1 block text-xs font-medium text-muted">
              File Mutasi ({{ acceptLabel }}) <span class="text-red-500">*</span>
            </label>
            <input
              ref="fileInputRef"
              type="file"
              :accept="acceptAttr"
              :disabled="!defaults || !defaults.supported || phase === 'submitted'"
              aria-label="Pilih file mutasi bank"
              class="block w-full rounded border border-border px-3 py-1.5 text-sm file:mr-3 file:rounded file:border-0 file:bg-surface-muted file:px-3 file:py-1 file:text-xs file:font-semibold file:text-foreground disabled:opacity-50"
              @change="onFileChange"
            />
          </div>

          <div>
            <label class="mb-1 block text-xs font-medium text-muted">
              Keterangan <span class="text-red-500">*</span>
            </label>
            <Input
              v-model="description"
              type="text"
              maxlength="200"
              :disabled="phase === 'submitted'"
              placeholder="Contoh: PENERIMAAN ZIS NON RUTIN DESEMBER 2026"
              class="uppercase"
            />
          </div>
        </div>

        <div class="flex flex-wrap items-center gap-2">
          <Button :disabled="!canParse" size="sm" @click="parseFile">
            <FileCheck class="h-4 w-4 mr-1" aria-hidden="true" />
            {{ parsing ? 'Membaca File...' : 'Baca & Validasi File' }}
          </Button>
          <Button v-if="phase !== 'idle' || accountNo" variant="outline" size="sm" @click="resetUpload">
            <RotateCcw class="h-3.5 w-3.5 mr-1" aria-hidden="true" /> Reset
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
        <CheckCircle2 class="h-5 w-5 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
        Upload ZIS Non Rutin berhasil disubmit ke antrian otorisasi
      </div>
      <p class="text-xs text-emerald-700 dark:text-emerald-300">
        Submission ID: <span class="font-mono font-bold">#{{ submissionId }}</span> ·
        Status: <span class="font-semibold">{{ submissionStatus }}</span> ·
        Total: <span class="font-semibold">{{ summary.total_record }} transaksi (Rp {{ fmt(summary.total_amount) }})</span>
      </p>
      <div class="flex flex-wrap gap-2">
        <Button size="sm" @click="router.push({ name: 'finance-upload-zis-non-routine-list' })">
          Lihat Daftar Upload ZIS Non Rutin
        </Button>
        <Button variant="outline" size="sm" @click="resetUpload">Upload File Lain</Button>
      </div>
    </div>

    <!-- Fase Preview -->
    <template v-if="phase === 'preview'">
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

      <div class="rounded-xl border border-border bg-surface overflow-hidden">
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
              <AlertTriangle v-if="invalidRows.length > 0" class="h-3.5 w-3.5" aria-hidden="true" />
              Data Invalid ({{ invalidRows.length }})
            </button>
          </div>

          <button
            v-if="canAdd"
            type="button"
            :disabled="!canSubmit"
            class="rounded bg-emerald-600 hover:bg-emerald-700 text-white font-bold px-4 py-1.5 text-xs shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
            @click="submitBatch"
          >
            {{ submitting ? 'Memproses...' : 'Proses Transaksi' }}
          </button>
        </div>

        <!-- Tab 1: Data Upload (pagination di atas) -->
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
            <table class="data-table whitespace-nowrap">
              <thead>
                <tr>
                  <th>No</th>
                  <th>Status</th>
                  <th>Tgl</th>
                  <th>Keterangan</th>
                  <th class="text-right">Nominal</th>
                  <th>Nama Donatur</th>
                  <th>Status Donatur</th>
                  <th>Keterangan Proses Upload</th>
                </tr>
              </thead>
              <tbody>
                <tr v-if="!pagedRows.length">
                  <td colspan="8" class="py-8 text-center text-muted-foreground italic">
                    Tidak ada data transaksi yang dapat diproses.
                  </td>
                </tr>
                <tr v-for="r in pagedRows" :key="r.row_no">
                  <td class="tabular-nums">{{ r.row_no }}</td>
                  <td>
                    <span
                      class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold"
                      :class="r.is_valid
                        ? 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'
                        : 'bg-red-100 dark:bg-red-500/20 text-red-700 dark:text-red-300'"
                    >
                      {{ r.is_valid ? 'Valid' : 'Invalid' }}
                    </span>
                  </td>
                  <td class="tabular-nums">{{ r.transaction_date ? dmy(r.transaction_date) : '—' }}</td>
                  <td class="max-w-[260px] truncate" :title="r.description">{{ r.description }}</td>
                  <td class="text-right tabular-nums font-medium">{{ fmt(r.amount) }}</td>
                  <td>{{ r.donor_name_from_desc || '—' }}</td>
                  <td>
                    <span
                      class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold"
                      :class="donorStatusClass(r)"
                    >
                      {{ donorStatusLabel(r) }}
                    </span>
                  </td>
                  <td :class="r.is_valid ? '' : 'text-red-600 dark:text-red-400'">
                    {{ r.is_valid ? 'Valid' : r.process_message }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <!-- Footer total -->
          <div class="px-4 py-2 border-t border-border flex flex-wrap items-center justify-between gap-2 text-xs">
            <span class="text-muted">Total data: <span class="font-semibold text-foreground tabular-nums">{{ summary.total_record }}</span></span>
            <span class="text-muted">Total nominal: <span class="font-semibold text-foreground tabular-nums">Rp {{ fmt(summary.total_amount) }}</span></span>
          </div>
        </template>

        <!-- Tab 2: Data Invalid -->
        <template v-else>
          <div class="overflow-x-auto">
            <table class="data-table">
              <thead>
                <tr>
                  <th class="w-20">No</th>
                  <th>Keterangan Validasi</th>
                </tr>
              </thead>
              <tbody>
                <tr v-if="!invalidRows.length">
                  <td colspan="2" class="py-8 text-center text-muted-foreground italic">
                    Semua baris data valid. Silakan klik Proses Transaksi.
                  </td>
                </tr>
                <tr v-for="inv in invalidRows" :key="inv.row_no">
                  <td class="tabular-nums font-semibold">{{ inv.row_no }}</td>
                  <td class="text-red-600 dark:text-red-400">{{ inv.invalid_message }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </div>
    </template>
  </div>
</template>
