<script setup lang="ts">
import { ArrowLeft, Download, FileDown, Printer } from 'lucide-vue-next'
import { computed, onMounted, shallowRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api, ApiError, blob } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'
import { downloadBlob } from '@/shared/utils/download'

import AppraisalItemRows from '../../components/AppraisalItemRows.vue'
import OpinionBadge from '../../components/OpinionBadge.vue'
import { OPINION_LABEL, type AppraisalDetail, type OpinionCode } from '../../types/performance'

// Dipakai dua route (appraisals/:id dan appraisal-reviews/:id). Panel tanggapan hanya muncul bila
// server menandai viewer = karyawan yang dinilai (viewer_role 'owner') dan belum menanggapi.
const route = useRoute()
const router = useRouter()
const toast = useToast()

const id = computed(() => Number(route.params.id))
const isReview = computed(() => route.meta.menu_key === 'hr.performance.appraisal-reviews')
const data = shallowRef<AppraisalDetail | null>(null)
const loading = shallowRef(false)
const busy = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)

const opinion = shallowRef<OpinionCode | ''>('')
const note = shallowRef('')
const reviewError = shallowRef<string | null>(null)

const canRespond = computed(() => data.value?.viewer_role === 'owner' && !data.value.employee_opinion)
const needsNote = computed(() => opinion.value === 'SC' || opinion.value === 'TS')
const opinionOptions: OpinionCode[] = ['ST', 'SC', 'TS']

async function load() {
  loading.value = true
  errorMsg.value = null
  try {
    data.value = await api.get<AppraisalDetail>(`/api/hr/performance/appraisals/${id.value}`)
  } catch (e) {
    data.value = null
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat penilaian'
  } finally {
    loading.value = false
  }
}

async function submitReview() {
  reviewError.value = null
  if (!opinion.value) return void (reviewError.value = 'Pilih tanggapan Anda')
  if (needsNote.value && !note.value.trim()) return void (reviewError.value = 'Catatan wajib diisi untuk tanggapan ini')
  busy.value = true
  try {
    await api.post(`/api/hr/performance/appraisals/${id.value}/review`, {
      employee_opinion: opinion.value,
      opinion_annotation: note.value.trim() || null,
    })
    toast.success('Tanggapan berhasil dikirim')
    await load()
  } catch (e) {
    reviewError.value = e instanceof ApiError ? e.message : 'Gagal mengirim tanggapan'
    toast.error(reviewError.value)
  } finally {
    busy.value = false
  }
}

async function exportXlsx() {
  busy.value = true
  try {
    const res = await blob(`/api/hr/performance/appraisals/${id.value}/export`)
    downloadBlob(res.blob, `penilaian-kinerja-${id.value}.xlsx`)
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengekspor penilaian')
  } finally {
    busy.value = false
  }
}

async function downloadLegal() {
  busy.value = true
  try {
    await api.downloadBlob(`/api/hr/performance/appraisals/${id.value}/legal-file`, `penilaian-${id.value}-legal`)
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengunduh file legal')
  } finally {
    busy.value = false
  }
}

function printPage() {
  window.print()
}

function back() {
  void router.push({ name: isReview.value ? 'hr-performance-appraisal-reviews' : 'hr-performance-appraisals' })
}

onMounted(() => void load())
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center gap-2 print:hidden">
      <button type="button" class="inline-flex items-center gap-1 text-xs text-muted hover:text-foreground" @click="back">
        <ArrowLeft aria-hidden="true" class="w-3.5 h-3.5" /> Kembali
      </button>
      <div v-if="data" class="ml-auto flex flex-wrap gap-2">
        <Button v-if="data.has_legal_file" variant="outline" size="sm" :disabled="busy" @click="downloadLegal">
          <Download aria-hidden="true" class="w-3.5 h-3.5" /> File Legal
        </Button>
        <Button variant="outline" size="sm" :disabled="busy" @click="exportXlsx">
          <FileDown aria-hidden="true" class="w-3.5 h-3.5" /> Export Excel
        </Button>
        <Button variant="outline" size="sm" @click="printPage">
          <Printer aria-hidden="true" class="w-3.5 h-3.5" /> Cetak
        </Button>
      </div>
    </div>

    <div v-if="loading" class="text-xs text-muted">Memuat...</div>
    <div v-else-if="errorMsg" role="alert" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ errorMsg }}</div>

    <div v-else-if="data" id="appraisal-print" class="space-y-4">
      <div class="rounded-xl border border-border bg-surface p-4">
        <h2 class="text-base font-semibold text-foreground mb-3">Penilaian Kinerja Karyawan</h2>
        <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-1.5 text-xs">
          <div class="flex gap-2"><dt class="w-36 text-muted">NIP / Nama</dt><dd class="text-foreground">{{ data.employee_id }} — {{ data.full_name ?? '—' }}</dd></div>
          <div class="flex gap-2"><dt class="w-36 text-muted">Bidang Kerja</dt><dd class="text-foreground">{{ data.work_unit_name ?? data.work_unit_id ?? '—' }}</dd></div>
          <div class="flex gap-2"><dt class="w-36 text-muted">Jabatan</dt><dd class="text-foreground">{{ data.position_name ?? data.position_id ?? '—' }}</dd></div>
          <div class="flex gap-2"><dt class="w-36 text-muted">Golongan</dt><dd class="text-foreground">{{ data.rank ?? '—' }}</dd></div>
          <div class="flex gap-2"><dt class="w-36 text-muted">Periode</dt><dd class="text-foreground tabular-nums">{{ dmy(data.initial_period) }} s.d. {{ dmy(data.ending_period) }}</dd></div>
          <div class="flex gap-2"><dt class="w-36 text-muted">Tanggal Penilaian</dt><dd class="text-foreground tabular-nums">{{ dmy(data.appraisal_date) }}</dd></div>
          <div class="flex gap-2"><dt class="w-36 text-muted">Penilai</dt><dd class="text-foreground">{{ data.evaluator_employee_id ?? '—' }}</dd></div>
          <div class="flex gap-2"><dt class="w-36 text-muted">Total Nilai</dt><dd class="text-foreground font-semibold tabular-nums">{{ data.total_value ?? '—' }} ({{ data.general_value_scale ?? '—' }})</dd></div>
          <div class="flex gap-2 sm:col-span-2"><dt class="w-36 text-muted shrink-0">Catatan Penilai</dt><dd class="text-foreground whitespace-pre-line">{{ data.appraisal_annotation ?? '—' }}</dd></div>
        </dl>
      </div>

      <div class="rounded-xl border border-border bg-surface overflow-hidden">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border">
            <tr>
              <th class="px-4 py-2 text-left font-medium">Faktor Penilaian</th>
              <th class="px-4 py-2 text-right font-medium w-20">Nilai</th>
              <th class="px-4 py-2 text-right font-medium w-24">Bobot (%)</th>
              <th class="px-4 py-2 text-right font-medium w-24">Subtotal</th>
              <th class="px-4 py-2 text-left font-medium w-28">Skala</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="!data.items.length">
              <td colspan="5" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada rincian penilaian.</td>
            </tr>
            <AppraisalItemRows :nodes="data.items" :depth="0" />
          </tbody>
        </table>
      </div>

      <div class="rounded-xl border border-border bg-surface p-4 space-y-2">
        <h3 class="text-sm font-semibold text-foreground">Tanggapan Karyawan</h3>
        <template v-if="data.employee_opinion">
          <OpinionBadge :opinion="data.employee_opinion" />
          <p v-if="data.opinion_annotation" class="text-xs text-foreground whitespace-pre-line">{{ data.opinion_annotation }}</p>
          <p v-if="data.opinion_at" class="text-2xs text-muted">Ditanggapi pada {{ dmy(data.opinion_at.slice(0, 10)) }} {{ data.opinion_at.slice(11) }}</p>
        </template>
        <p v-else-if="!canRespond" class="text-xs text-muted italic">Menunggu tanggapan karyawan yang dinilai.</p>

        <form v-if="canRespond" class="space-y-3 print:hidden" @submit.prevent="submitReview">
          <p class="text-xs text-secondary">Tanggapan hanya dapat dikirim satu kali dan tidak dapat diubah.</p>
          <div v-if="reviewError" role="alert" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ reviewError }}</div>
          <div class="flex flex-wrap gap-4">
            <label v-for="o in opinionOptions" :key="o" class="inline-flex items-center gap-1.5 text-xs text-foreground">
              <input v-model="opinion" type="radio" name="opinion" :value="o" />
              {{ OPINION_LABEL[o] }}
            </label>
          </div>
          <div class="flex flex-col gap-1">
            <label for="op-note" class="text-xs font-semibold text-muted uppercase tracking-wide">
              Catatan <span v-if="needsNote" class="text-red-500">*</span>
            </label>
            <textarea
              id="op-note"
              v-model="note"
              rows="3"
              maxlength="500"
              class="w-full rounded-md border border-border-strong bg-surface px-3 py-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            />
          </div>
          <Button type="submit" variant="success" size="sm" :disabled="busy">{{ busy ? 'Mengirim...' : 'Kirim Tanggapan' }}</Button>
        </form>
      </div>
    </div>
  </div>
</template>

<style>
@media print {
  aside,
  header,
  nav {
    display: none !important;
  }
}
</style>
