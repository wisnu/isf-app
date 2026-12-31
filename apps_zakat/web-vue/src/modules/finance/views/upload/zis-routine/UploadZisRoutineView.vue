<script setup lang="ts">
import { FileCheck, FileSpreadsheet, List, RotateCcw, Send, Upload, X } from 'lucide-vue-next'
import { computed, ref, shallowRef, useTemplateRef } from 'vue'
import { useRouter } from 'vue-router'

import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Modal from '@/shared/components/Modal.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import { api } from '@/shared/api/client'
import { dmy, todayIso } from '@/shared/utils/date'
import { useToast } from '@/shared/composables/useToast'
import HcZisPreview from '@/modules/finance/components/upload/HcZisPreview.vue'
import {
  computeHcTotals,
  hcPostedSummary,
  type HCZisItem,
  type HCZisTotals,
} from '@/modules/finance/components/upload/hc-zis'

interface HCZisParseResult {
  batch_period_desc: string
  tanggal_transaksi: string
  namafile: string
  is_duplicate: boolean
  totals: HCZisTotals
  items: HCZisItem[]
}

const router = useRouter()
const toast = useToast()

const phase = shallowRef<'idle' | 'preview' | 'submitted'>('idle')
const selectedFile = shallowRef<File | null>(null)
const transactionDate = ref(todayIso())
const parseResult = shallowRef<HCZisParseResult | null>(null)
const submissionId = shallowRef<number | null>(null)
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const dragOver = shallowRef(false)
const confirmOpen = shallowRef(false)
const fileInput = useTemplateRef<HTMLInputElement>('fileInput')

const idr = new Intl.NumberFormat('id-ID', { maximumFractionDigits: 2 })
const fmt = (n: number) => idr.format(n)
const fmtCount = (n: number) => n.toLocaleString('id-ID')

const items = computed(() => parseResult.value?.items ?? [])
const totals = computed(() => computeHcTotals(items.value))
const posted = computed(() => hcPostedSummary(items.value))

const canSubmit = computed(
  () =>
    phase.value === 'preview' &&
    !!parseResult.value &&
    !parseResult.value.is_duplicate &&
    posted.value.count > 0 &&
    !!transactionDate.value &&
    !loading.value,
)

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
  transactionDate.value = todayIso()
  submissionId.value = null
  confirmOpen.value = false
  phase.value = 'idle'
  clearPreview()
}

// Tanggal transaksi berubah setelah dibaca → payload memakai nilai terbaru saat submit.
async function parseFile() {
  if (!selectedFile.value || !transactionDate.value) {
    errorMsg.value = 'Pilih file dan tanggal transaksi terlebih dahulu'
    return
  }
  loading.value = true
  errorMsg.value = null
  try {
    const formData = new FormData()
    formData.append('file', selectedFile.value)
    const params = new URLSearchParams({ tanggal_transaksi: transactionDate.value })
    parseResult.value = await api.upload<HCZisParseResult>(
      `/api/finance/upload/hc-zis/parse?${params}`,
      formData,
    )
    phase.value = 'preview'
    toast.success(`File terbaca: ${fmtCount(parseResult.value.items.length)} baris`)
  } catch (e: unknown) {
    parseResult.value = null
    errorMsg.value = e instanceof Error ? e.message : String(e)
    toast.error('Gagal membaca file')
  } finally {
    loading.value = false
  }
}

async function submitForAuthorization() {
  if (!parseResult.value || !canSubmit.value) return
  loading.value = true
  errorMsg.value = null
  try {
    const { batch_period_desc, namafile, items: rows } = parseResult.value
    const result = await api.post<{ submission_id: number }>('/api/finance/upload/hc-zis/submit', {
      batch_period_desc,
      tanggal_transaksi: transactionDate.value,
      namafile,
      totals: computeHcTotals(rows),
      items: rows,
    })
    submissionId.value = result.submission_id
    confirmOpen.value = false
    phase.value = 'submitted'
    toast.success('Upload ZIS Rutin disimpan dan dikirim ke otorisasi')
  } catch (e: unknown) {
    confirmOpen.value = false
    errorMsg.value = e instanceof Error ? e.message : String(e)
    toast.error('Gagal menyimpan upload')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="max-w-full space-y-4">
    <PageHeader
      title="Upload ZIS Rutin"
      subtitle="Upload transaksi penghimpunan dana rutin (potongan ZIS pegawai / Human Capital) dari file Excel."
    >
      <template #actions>
        <Button size="sm" variant="outline" data-guide="upload-zis-routine.list" @click="router.push({ name: 'finance-upload-zis-routine-list' })">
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
      <p class="text-lg font-medium">Data ZIS Rutin berhasil disimpan</p>
      <p v-if="submissionId" class="text-sm text-muted">
        Submission #{{ submissionId }} menunggu otorisasi supervisor.
      </p>
      <p class="text-center text-sm text-muted">
        Transaksi diposting setelah supervisor menyetujui di menu Otorisasi.
      </p>
      <div class="flex gap-3">
        <Button variant="outline" @click="resetUpload">Upload Lagi</Button>
        <Button @click="router.push({ name: 'finance-upload-zis-routine-list' })">Lihat Daftar Upload</Button>
      </div>
    </div>

    <template v-else>
      <!-- ── Langkah 1: file + tanggal ────────────────────────── -->
      <section class="rounded-xl border border-border bg-surface p-4">
        <div class="grid gap-4 lg:grid-cols-[1fr_auto]">
          <div
            data-guide="upload-zis-routine.file"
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
                  Format .xls / .xlsx · periode di sel A2 · data mulai baris 8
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
              data-testid="hc-zis-file"
              @change="onFileChange"
            />
          </div>

          <div class="flex flex-wrap items-end gap-3">
            <div class="flex flex-col gap-1">
              <label class="text-xs font-medium text-muted">Tanggal Transaksi</label>
              <DateField v-model="transactionDate" data-guide="upload-zis-routine.date" />
            </div>
            <Button data-guide="upload-zis-routine.parse" :disabled="!selectedFile || !transactionDate || loading" @click="parseFile">
              <Upload class="mr-1 h-4 w-4" aria-hidden="true" />
              {{ loading && phase === 'idle' ? 'Membaca…' : phase === 'preview' ? 'Baca Ulang' : 'Proses Baca File' }}
            </Button>
          </div>
        </div>
      </section>

      <Alert v-if="errorMsg" variant="destructive" :message="errorMsg" />

      <div
        v-if="phase === 'idle' && !errorMsg"
        class="rounded-xl border border-dashed border-border px-4 py-10 text-center text-sm text-muted"
      >
        Pilih file dan tanggal transaksi, lalu klik <strong>Proses Baca File</strong> untuk melihat rincian
        sebelum disimpan.
      </div>

      <!-- ── Langkah 2: preview ───────────────────────────────── -->
      <template v-if="phase === 'preview' && parseResult">
        <Alert
          v-if="parseResult.is_duplicate"
          variant="destructive"
          :message="`File periode &quot;${parseResult.batch_period_desc}&quot; sudah pernah diupload atau masih menunggu otorisasi. Data tidak dapat disimpan lagi.`"
        />

        <HcZisPreview
          data-guide="upload-zis-routine.preview"
          :items="items"
          :batch-period-desc="parseResult.batch_period_desc"
          :transaction-date="transactionDate"
          :filename="parseResult.namafile"
        />

        <!-- Aksi -->
        <div class="sticky bottom-0 z-10 -mx-1 flex flex-wrap items-center justify-end gap-3 border-t border-border bg-background/95 px-1 py-3 backdrop-blur">
          <span class="mr-auto text-xs text-muted tabular-nums">
            {{ fmtCount(posted.count) }} transaksi · Rp {{ fmt(posted.amount) }} akan diposting
          </span>
          <Button variant="outline" :disabled="loading" @click="resetUpload">
            <RotateCcw class="mr-1 h-4 w-4" aria-hidden="true" /> Batal
          </Button>
          <Button data-guide="upload-zis-routine.submit" :disabled="!canSubmit" @click="confirmOpen = true">
            <Send class="mr-1 h-4 w-4" aria-hidden="true" /> Simpan &amp; Kirim ke Otorisasi
          </Button>
        </div>
      </template>
    </template>

    <Modal v-model:open="confirmOpen" title="Kirim ke Otorisasi?" size="sm">
      <div v-if="parseResult && totals" class="space-y-3 text-sm">
        <p>Data berikut akan disimpan dan menunggu persetujuan supervisor:</p>
        <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-xs">
          <dt class="text-muted">Periode</dt>
          <dd class="font-medium">{{ parseResult.batch_period_desc }}</dd>
          <dt class="text-muted">Tanggal Transaksi</dt>
          <dd class="font-medium">{{ dmy(transactionDate) }}</dd>
          <dt class="text-muted">Transaksi diposting</dt>
          <dd class="font-medium tabular-nums">{{ fmtCount(posted.count) }} dari {{ fmtCount(items.length) }} baris</dd>
          <dt class="text-muted">Grand Total</dt>
          <dd class="font-semibold tabular-nums text-primary">Rp {{ fmt(totals.grand_total) }}</dd>
        </dl>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" :disabled="loading" @click="confirmOpen = false">Kembali</Button>
          <Button size="sm" :disabled="!canSubmit" @click="submitForAuthorization">
            {{ loading ? 'Menyimpan…' : 'Ya, Kirim' }}
          </Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
