<script setup lang="ts">
import { Download, FileCheck, FileSpreadsheet, List, RotateCcw, Send, Upload, X } from 'lucide-vue-next'
import { computed, ref, shallowRef, useTemplateRef } from 'vue'
import { useRouter } from 'vue-router'

import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import { useToast } from '@/shared/composables/useToast'
import ZisMultiBankPreview from '@/modules/finance/components/upload/ZisMultiBankPreview.vue'
import {
  computeZmbSummary,
  type ZmbRow,
  type ZmbSummary,
} from '@/modules/finance/components/upload/zis-multi-bank'

interface InvalidRow {
  row_no: number
  invalid_message: string
}

interface ParseResponse {
  filename: string
  summary: ZmbSummary
  rows: ZmbRow[]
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
const selectedFile = shallowRef<File | null>(null)
const description = ref('')
const parseResult = shallowRef<ParseResponse | null>(null)
const submissionId = shallowRef<number | null>(null)
const submissionStatus = shallowRef<string | null>(null)
const parsing = shallowRef(false)
const submitting = shallowRef(false)
const downloading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const dragOver = shallowRef(false)
const confirmOpen = shallowRef(false)
const fileInput = useTemplateRef<HTMLInputElement>('fileInput')

const idr = new Intl.NumberFormat('id-ID', { maximumFractionDigits: 2 })
const fmt = (n: number) => idr.format(n)
const fmtCount = (n: number) => n.toLocaleString('id-ID')

const rows = computed(() => parseResult.value?.rows ?? [])
// Dihitung dari baris (sama dengan tampilan otorisator), bukan dari ringkasan respons.
const summary = computed(() => computeZmbSummary(rows.value))
const bankAccounts = computed(() => new Set(rows.value.map((r) => r.bank_account_no).filter(Boolean)).size)

const canSubmit = computed(
  () =>
    phase.value === 'preview' &&
    description.value.trim().length > 0 &&
    rows.value.length > 0 &&
    summary.value.total_invalid === 0 &&
    !submitting.value,
)
const submitBlockReason = computed(() => {
  if (summary.value.total_invalid > 0) return `Perbaiki ${fmtCount(summary.value.total_invalid)} baris invalid lalu baca ulang file`
  if (!description.value.trim()) return 'Isi Keterangan Batch terlebih dahulu'
  return ''
})

function clearPreview() {
  parseResult.value = null
  errorMsg.value = null
  if (phase.value !== 'submitted') phase.value = 'idle'
}

function pickFile(file: File | null | undefined) {
  if (!file) return
  if (!/\.xlsx?$/i.test(file.name)) {
    errorMsg.value = 'Hanya file .xls atau .xlsx yang diterima'
    return
  }
  selectedFile.value = file
  clearPreview()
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

function resetUpload() {
  selectedFile.value = null
  description.value = ''
  submissionId.value = null
  submissionStatus.value = null
  confirmOpen.value = false
  phase.value = 'idle'
  clearPreview()
}

async function downloadTemplate() {
  downloading.value = true
  try {
    await api.downloadBlob('/api/finance/upload/zis-multi-bank/template', 'template-upload-zis-multi-bank.xlsx')
    toast.success('Template berhasil diunduh')
  } catch (e: unknown) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengunduh template')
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
    const result = await api.upload<ParseResponse>('/api/finance/upload/zis-multi-bank/parse', form)
    parseResult.value = { ...result, rows: result.rows ?? [], invalid_rows: result.invalid_rows ?? [] }
    phase.value = 'preview'
    if (result.summary.total_invalid > 0) {
      toast.warning(`Ditemukan ${fmtCount(result.summary.total_invalid)} baris tidak valid`)
    } else {
      toast.success(`File terbaca: ${fmtCount(result.summary.total_record)} baris`)
    }
  } catch (e: unknown) {
    parseResult.value = null
    errorMsg.value = e instanceof Error ? e.message : String(e)
    toast.error('Gagal membaca file')
  } finally {
    parsing.value = false
  }
}

async function submitBatch() {
  if (!canSubmit.value || !parseResult.value) return
  submitting.value = true
  errorMsg.value = null
  try {
    const result = await api.post<SubmitResponse>('/api/finance/upload/zis-multi-bank/submit', {
      filename: parseResult.value.filename || selectedFile.value?.name || 'upload.xlsx',
      description: description.value.trim().toUpperCase(),
      rows: rows.value,
    })
    submissionId.value = result.submission_id
    submissionStatus.value = result.status
    confirmOpen.value = false
    phase.value = 'submitted'
    toast.success('Upload ZIS Multi Bank disimpan dan dikirim ke otorisasi')
  } catch (e: unknown) {
    confirmOpen.value = false
    errorMsg.value = e instanceof Error ? e.message : String(e)
    toast.error('Gagal menyimpan upload')
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="max-w-full space-y-4">
    <PageHeader
      title="Upload ZIS Multi Bank"
      subtitle="Upload transaksi penerimaan ZIS dari mutasi beberapa rekening bank (file Excel)."
    >
      <template #actions>
        <Button size="sm" variant="outline" data-guide="upload-zis-multi-bank.template" :disabled="downloading" @click="downloadTemplate">
          <Download class="mr-1 h-3.5 w-3.5" aria-hidden="true" />
          {{ downloading ? 'Mengunduh…' : 'Template' }}
        </Button>
        <Button size="sm" variant="outline" data-guide="upload-zis-multi-bank.list" @click="router.push({ name: 'finance-upload-zis-multi-bank-list' })">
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
      <p class="text-lg font-medium">Data ZIS Multi Bank berhasil disimpan</p>
      <p v-if="submissionId" class="text-sm text-muted">
        Submission #{{ submissionId }}
        <template v-if="submissionStatus === 'AUTHORIZED'">langsung terotorisasi (dalam limit).</template>
        <template v-else>menunggu otorisasi supervisor.</template>
      </p>
      <p class="text-center text-sm text-muted tabular-nums">
        {{ fmtCount(summary.total_record) }} transaksi · Rp {{ fmt(summary.total_amount) }}
      </p>
      <div class="flex gap-3">
        <Button variant="outline" @click="resetUpload">Upload Lagi</Button>
        <Button @click="router.push({ name: 'finance-upload-zis-multi-bank-list' })">Lihat Daftar Upload</Button>
      </div>
    </div>

    <template v-else>
      <!-- ── Langkah 1: file + keterangan ─────────────────────── -->
      <section class="rounded-xl border border-border bg-surface p-4">
        <div class="grid gap-4 lg:grid-cols-[1fr_auto]">
          <div
            data-guide="upload-zis-multi-bank.file"
            role="button"
            tabindex="0"
            :class="[
              'flex cursor-pointer items-center gap-3 rounded-lg border-2 border-dashed px-4 py-4 transition-colors',
              dragOver ? 'border-primary bg-primary/5' : 'border-border hover:border-primary/60 hover:bg-background',
            ]"
            @click="fileInput?.click()"
            @keydown.enter.prevent="fileInput?.click()"
            @keydown.space.prevent="fileInput?.click()"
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
                <p class="text-sm font-medium">Pilih atau seret file Excel ke sini</p>
                <p class="text-xs text-muted">
                  Format .xls / .xlsx · tanggal DD/MM/YYYY · TotalKredit = jumlah 14 kolom produk
                </p>
              </template>
            </div>
            <button
              v-if="selectedFile"
              type="button"
              aria-label="Hapus file"
              class="rounded p-1 text-muted hover:bg-background hover:text-foreground"
              @click.stop="resetUpload"
            >
              <X class="h-4 w-4" aria-hidden="true" />
            </button>
            <input
              ref="fileInput"
              type="file"
              accept=".xls,.xlsx"
              class="hidden"
              data-testid="zis-multi-bank-file"
              @change="onFileChange"
            />
          </div>

          <div class="flex flex-wrap items-end gap-3">
            <Button data-guide="upload-zis-multi-bank.parse" :disabled="!selectedFile || parsing" @click="parseFile">
              <Upload class="mr-1 h-4 w-4" aria-hidden="true" />
              {{ parsing ? 'Membaca…' : phase === 'preview' ? 'Baca Ulang' : 'Proses Baca File' }}
            </Button>
          </div>
        </div>

        <div class="mt-4 flex flex-col gap-1" data-guide="upload-zis-multi-bank.description">
          <label for="zmb-description" class="text-xs font-medium text-muted">
            Keterangan Batch <span class="text-destructive">*</span>
          </label>
          <Input
            id="zmb-description"
            v-model="description"
            maxlength="200"
            placeholder="Contoh: UPLOAD MUTASI MULTI BANK DESEMBER 2026"
            class="uppercase"
          />
        </div>
      </section>

      <Alert v-if="errorMsg" variant="destructive" :message="errorMsg" />

      <div
        v-if="phase === 'idle' && !errorMsg"
        class="rounded-xl border border-dashed border-border px-4 py-10 text-center text-sm text-muted"
      >
        Pilih file mutasi, lalu klik <strong>Proses Baca File</strong> untuk melihat rincian dan hasil validasi
        sebelum disimpan.
      </div>

      <!-- ── Langkah 2: preview ───────────────────────────────── -->
      <template v-if="phase === 'preview' && parseResult">
        <ZisMultiBankPreview data-guide="upload-zis-multi-bank.preview" :rows="rows" :filename="parseResult.filename" />

        <!-- Aksi -->
        <div class="sticky bottom-0 z-10 -mx-1 flex flex-wrap items-center justify-end gap-3 border-t border-border bg-background/95 px-1 py-3 backdrop-blur">
          <span class="mr-auto text-xs tabular-nums" :class="submitBlockReason ? 'text-warning' : 'text-muted'">
            <template v-if="submitBlockReason">{{ submitBlockReason }}</template>
            <template v-else>
              {{ fmtCount(summary.total_record) }} transaksi · Rp {{ fmt(summary.total_amount) }} akan diposting
            </template>
          </span>
          <Button variant="outline" :disabled="submitting" @click="resetUpload">
            <RotateCcw class="mr-1 h-4 w-4" aria-hidden="true" /> Batal
          </Button>
          <Button data-guide="upload-zis-multi-bank.submit" :disabled="!canSubmit" @click="confirmOpen = true">
            <Send class="mr-1 h-4 w-4" aria-hidden="true" /> Simpan &amp; Kirim ke Otorisasi
          </Button>
        </div>
      </template>
    </template>

    <Modal v-model:open="confirmOpen" title="Kirim ke Otorisasi?" size="sm">
      <div v-if="parseResult" class="space-y-3 text-sm">
        <p>Data berikut akan disimpan dan diproses melalui otorisasi:</p>
        <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-xs">
          <dt class="text-muted">Keterangan</dt>
          <dd class="font-medium uppercase">{{ description.trim() }}</dd>
          <dt class="text-muted">Transaksi</dt>
          <dd class="font-medium tabular-nums">
            {{ fmtCount(summary.total_record) }} baris · {{ fmtCount(bankAccounts) }} rekening
          </dd>
          <dt class="text-muted">Grand Total</dt>
          <dd class="font-semibold tabular-nums text-primary">Rp {{ fmt(summary.total_amount) }}</dd>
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
