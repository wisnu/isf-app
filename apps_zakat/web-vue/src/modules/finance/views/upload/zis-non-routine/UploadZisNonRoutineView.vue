<script setup lang="ts">
import { FileCheck, FileSpreadsheet, List, RotateCcw, Send, Upload, X } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef, useTemplateRef, watch } from 'vue'
import { useRouter } from 'vue-router'

import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import ZisNonRoutinePreview from '@/modules/finance/components/upload/ZisNonRoutinePreview.vue'
import {
  computeZnrSummary,
  type ZnrRow,
  type ZnrSummary,
} from '@/modules/finance/components/upload/zis-non-routine'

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

interface InvalidRow {
  row_no: number
  invalid_message: string
}

interface ParseResponse {
  filename: string
  bank_code: string
  bank_name: string
  summary: ZnrSummary
  rows: ZnrRow[]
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

// Bank & defaults
const banks = ref<BankOption[]>([])
const loadingBanks = shallowRef(false)
const accountNo = shallowRef('')
const defaults = ref<BankDefaults | null>(null)
const loadingDefaults = shallowRef(false)
const defaultsError = shallowRef<string | null>(null)

const selectedFile = shallowRef<File | null>(null)
const fileInput = useTemplateRef<HTMLInputElement>('fileInput')
const description = ref('')
const dragOver = shallowRef(false)
const confirmOpen = shallowRef(false)

const parsedFilename = shallowRef('')
const parsedRows = shallowRef<ZnrRow[]>([])

const parsing = shallowRef(false)
const submitting = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const submissionId = shallowRef<number | null>(null)
const submissionStatus = shallowRef<string | null>(null)

const idr = new Intl.NumberFormat('id-ID', { maximumFractionDigits: 2 })
const fmt = (n: number) => idr.format(n)
const fmtCount = (n: number) => n.toLocaleString('id-ID')

const bankOptions = computed(() =>
  banks.value.map((b) => ({
    value: b.account_no,
    label: `${b.bank_code} · ${b.bank_name} · ${b.bank_account_no} — ${b.account_name}${
      b.supported ? '' : ' (belum didukung)'
    }`,
  })),
)
const bankLabel = computed(() => bankOptions.value.find((o) => o.value === accountNo.value)?.label ?? '')

const acceptedExts = computed(() =>
  (defaults.value?.accepted_extensions ?? []).map((e) => e.replace(/^\./, '').toLowerCase()),
)
const acceptAttr = computed(() => acceptedExts.value.map((e) => `.${e}`).join(','))
const acceptLabel = computed(() => (acceptAttr.value ? acceptAttr.value.replace(/,/g, ' / ') : '—'))
const fileEnabled = computed(() => !!defaults.value?.supported && phase.value !== 'submitted')

const rows = computed(() => parsedRows.value)
// Dihitung dari baris (sama dengan tampilan otorisator), bukan dari ringkasan respons.
const summary = computed(() => computeZnrSummary(rows.value))
const validRows = computed(() => rows.value.filter((r) => r.is_valid))
const validSummary = computed(() => computeZnrSummary(validRows.value))

const canParse = computed(
  () => fileEnabled.value && !!selectedFile.value && !parsing.value && !loadingDefaults.value,
)

const canSubmit = computed(
  () =>
    canAdd.value &&
    phase.value === 'preview' &&
    description.value.trim().length > 0 &&
    validRows.value.length > 0 &&
    summary.value.total_invalid === 0 &&
    !submitting.value,
)
const submitBlockReason = computed(() => {
  if (summary.value.total_record === 0) return 'Tidak ada data transaksi yang dapat diproses'
  if (summary.value.total_invalid > 0) return `Perbaiki ${fmtCount(summary.value.total_invalid)} baris invalid lalu baca ulang file`
  if (!description.value.trim()) return 'Isi Keterangan terlebih dahulu'
  return ''
})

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
  if (fileInput.value) fileInput.value.value = ''
}

function clearParseResult() {
  phase.value = 'idle'
  parsedFilename.value = ''
  parsedRows.value = []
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

function pickFile(file: File | null | undefined) {
  if (!file || !fileEnabled.value) return
  const ext = file.name.split('.').pop()?.toLowerCase() ?? ''
  if (acceptedExts.value.length && !acceptedExts.value.includes(ext)) {
    errorMsg.value = `Hanya file ${acceptLabel.value} yang diterima untuk bank ini`
    return
  }
  selectedFile.value = file
  errorMsg.value = null
  if (phase.value === 'preview') clearParseResult()
}

function onFileChange(e: Event) {
  const input = e.target as HTMLInputElement
  pickFile(input.files?.[0])
  input.value = ''
}

function onDrop(e: DragEvent) {
  dragOver.value = false
  pickFile(e.dataTransfer?.files?.[0])
}

function openFilePicker() {
  if (fileEnabled.value) fileInput.value?.click()
}

function removeFile() {
  clearFile()
  clearParseResult()
  errorMsg.value = null
}

function resetUpload() {
  clearParseResult()
  clearFile()
  accountNo.value = ''
  description.value = ''
  errorMsg.value = null
  submissionId.value = null
  submissionStatus.value = null
  confirmOpen.value = false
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
    parsedRows.value = result.rows ?? []
    phase.value = 'preview'
    const s = computeZnrSummary(parsedRows.value)
    if (s.total_record === 0) {
      toast.warning('Tidak ada data transaksi yang dapat diproses')
    } else if (s.total_invalid > 0) {
      toast.warning(`Ditemukan ${fmtCount(s.total_invalid)} baris tidak valid`)
    } else {
      toast.success(`Berhasil membaca ${fmtCount(s.total_record)} baris data`)
    }
  } catch (e: unknown) {
    parsedRows.value = []
    phase.value = 'idle'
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
      rows: validRows.value.map((r) => ({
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
    confirmOpen.value = false
    phase.value = 'submitted'
    toast.success(
      result.status === 'AUTHORIZED'
        ? 'Upload ZIS Non Rutin berhasil diproses'
        : 'Upload ZIS Non Rutin disubmit untuk otorisasi',
    )
  } catch (e: unknown) {
    confirmOpen.value = false
    const msg = e instanceof ApiError ? e.message : 'Gagal mengirim upload'
    errorMsg.value = msg
    toast.error(msg)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="max-w-full space-y-4">
    <PageHeader
      title="Upload ZIS Non Rutin"
      subtitle="Unggah mutasi rekening bank (Mandiri / BSI) untuk penerimaan ZIS non rutin."
    >
      <template #actions>
        <Button size="sm" variant="outline" data-guide="upload-zis-non-routine.list" @click="router.push({ name: 'finance-upload-zis-non-routine-list' })">
          <List class="mr-1 h-3.5 w-3.5" aria-hidden="true" /> Daftar Upload
        </Button>
      </template>
    </PageHeader>

    <!-- ── Sukses ─────────────────────────────────────────────── -->
    <div
      v-if="phase === 'submitted'"
      class="flex flex-col items-center gap-4 rounded-xl border border-border bg-surface py-12"
    >
      <FileCheck class="h-12 w-12 text-positive" aria-hidden="true" />
      <p class="text-lg font-medium">Data ZIS Non Rutin berhasil disimpan</p>
      <p v-if="submissionId" class="text-sm text-muted">
        Submission #{{ submissionId }}
        <template v-if="submissionStatus === 'AUTHORIZED'">langsung terotorisasi (dalam limit).</template>
        <template v-else>menunggu otorisasi supervisor.</template>
      </p>
      <p class="text-center text-sm text-muted tabular-nums">
        {{ fmtCount(validSummary.total_record) }} transaksi · Rp {{ fmt(validSummary.total_amount) }}
      </p>
      <div class="flex gap-3">
        <Button variant="outline" @click="resetUpload">Upload Lagi</Button>
        <Button @click="router.push({ name: 'finance-upload-zis-non-routine-list' })">Lihat Daftar Upload</Button>
      </div>
    </div>

    <template v-else>
      <!-- ── Langkah 1: bank + file + keterangan ──────────────── -->
      <section class="rounded-xl border border-border bg-surface p-4">
        <div class="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div class="md:col-span-2" data-guide="upload-zis-non-routine.bank">
            <label class="mb-1 block text-xs font-medium text-muted">
              Rekening Bank <span class="text-destructive">*</span>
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
        </div>

        <div class="mt-4 grid gap-4 lg:grid-cols-[1fr_auto]">
          <div
            data-guide="upload-zis-non-routine.file"
            role="button"
            :tabindex="fileEnabled ? 0 : -1"
            :aria-disabled="!fileEnabled"
            :class="[
              'flex items-center gap-3 rounded-lg border-2 border-dashed px-4 py-4 transition-colors',
              fileEnabled ? 'cursor-pointer' : 'cursor-not-allowed opacity-50',
              dragOver && fileEnabled
                ? 'border-primary bg-primary/5'
                : 'border-border hover:border-primary/60 hover:bg-background',
            ]"
            @click="openFilePicker"
            @keydown.enter.prevent="openFilePicker"
            @keydown.space.prevent="openFilePicker"
            @dragover.prevent="dragOver = true"
            @dragleave.prevent="dragOver = false"
            @drop.prevent="onDrop"
          >
            <FileSpreadsheet class="h-8 w-8 shrink-0 text-primary" aria-hidden="true" />
            <div class="min-w-0 flex-1">
              <template v-if="selectedFile">
                <p class="truncate text-sm font-medium">{{ selectedFile.name }}</p>
                <p class="text-xs text-muted">
                  {{ (selectedFile.size / 1024).toLocaleString('id-ID', { maximumFractionDigits: 0 }) }} KB ·
                  klik untuk ganti file
                </p>
              </template>
              <template v-else>
                <p class="text-sm font-medium">Pilih atau seret file mutasi ke sini</p>
                <p class="text-xs text-muted">
                  <template v-if="fileEnabled">Format {{ acceptLabel }} · mutasi rekening koran bank terpilih</template>
                  <template v-else>Pilih rekening bank terlebih dahulu</template>
                </p>
              </template>
            </div>
            <button
              v-if="selectedFile"
              type="button"
              aria-label="Hapus file"
              class="rounded p-1 text-muted hover:bg-background hover:text-foreground"
              @click.stop="removeFile"
            >
              <X class="h-4 w-4" aria-hidden="true" />
            </button>
            <input
              ref="fileInput"
              type="file"
              :accept="acceptAttr"
              :disabled="!fileEnabled"
              class="hidden"
              aria-label="Pilih file mutasi bank"
              data-testid="zis-non-routine-file"
              @change="onFileChange"
            />
          </div>

          <div class="flex flex-wrap items-end gap-3">
            <Button data-guide="upload-zis-non-routine.parse" :disabled="!canParse" @click="parseFile">
              <Upload class="mr-1 h-4 w-4" aria-hidden="true" />
              {{ parsing ? 'Membaca…' : phase === 'preview' ? 'Baca Ulang' : 'Proses Baca File' }}
            </Button>
          </div>
        </div>

        <div class="mt-4 flex flex-col gap-1" data-guide="upload-zis-non-routine.description">
          <label for="znr-description" class="text-xs font-medium text-muted">
            Keterangan <span class="text-destructive">*</span>
          </label>
          <Input
            id="znr-description"
            v-model="description"
            type="text"
            maxlength="200"
            placeholder="Contoh: PENERIMAAN ZIS NON RUTIN DESEMBER 2026"
            class="uppercase"
          />
        </div>
      </section>

      <Alert v-if="errorMsg" variant="destructive" :message="errorMsg" />

      <div
        v-if="phase === 'idle' && !errorMsg"
        class="rounded-xl border border-dashed border-border px-4 py-10 text-center text-sm text-muted"
      >
        Pilih rekening bank dan file mutasi, lalu klik <strong>Proses Baca File</strong> untuk melihat rincian dan
        hasil validasi sebelum disimpan.
      </div>

      <!-- ── Langkah 2: preview ───────────────────────────────── -->
      <template v-if="phase === 'preview'">
        <ZisNonRoutinePreview
          data-guide="upload-zis-non-routine.preview"
          :rows="rows"
          :filename="parsedFilename"
          :bank-label="bankLabel"
          :product-label="defaults?.default_product_name"
        />

        <!-- Aksi -->
        <div class="sticky bottom-0 z-10 -mx-1 flex flex-wrap items-center justify-end gap-3 border-t border-border bg-background/95 px-1 py-3 backdrop-blur">
          <span class="mr-auto text-xs tabular-nums" :class="submitBlockReason ? 'text-warning' : 'text-muted'">
            <template v-if="submitBlockReason">{{ submitBlockReason }}</template>
            <template v-else>
              {{ fmtCount(validSummary.total_record) }} transaksi · Rp {{ fmt(validSummary.total_amount) }} akan diposting
            </template>
          </span>
          <Button variant="outline" :disabled="submitting" @click="resetUpload">
            <RotateCcw class="mr-1 h-4 w-4" aria-hidden="true" /> Batal
          </Button>
          <Button v-if="canAdd" data-guide="upload-zis-non-routine.submit" :disabled="!canSubmit" @click="confirmOpen = true">
            <Send class="mr-1 h-4 w-4" aria-hidden="true" /> Proses Transaksi
          </Button>
        </div>
      </template>
    </template>

    <Modal v-model:open="confirmOpen" title="Kirim ke Otorisasi?" size="sm">
      <div class="space-y-3 text-sm">
        <p>Data berikut akan disimpan dan diproses melalui otorisasi:</p>
        <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-xs">
          <dt class="text-muted">Keterangan</dt>
          <dd class="font-medium uppercase">{{ description.trim() }}</dd>
          <dt class="text-muted">Rekening</dt>
          <dd class="font-medium">{{ bankLabel || '—' }}</dd>
          <dt class="text-muted">Transaksi</dt>
          <dd class="font-medium tabular-nums">{{ fmtCount(validSummary.total_record) }} baris</dd>
          <dt class="text-muted">Grand Total</dt>
          <dd class="font-semibold tabular-nums text-primary">Rp {{ fmt(validSummary.total_amount) }}</dd>
        </dl>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" :disabled="submitting" @click="confirmOpen = false">Kembali</Button>
          <Button size="sm" :disabled="!canSubmit" @click="submitBatch">
            {{ submitting ? 'Menyimpan…' : 'Ya, Kirim' }}
          </Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
