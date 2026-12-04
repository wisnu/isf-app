<script setup lang="ts">
import { Download, UserX } from 'lucide-vue-next'
import { computed, ref, shallowRef } from 'vue'

import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { usePermission } from '@/shared/composables/usePermission'
import { dmy, toIsoDate } from '@/shared/utils/date'

interface Candidate {
  donor_id: number
  donor_no: string | null
  donor_name: string | null
  last_transaction_date: string | null
}
interface CandidatesResponse {
  rows: Candidate[]
  pagination: { page: number; limit: number; total: number; total_pages: number }
  total_count: number
}

const toast = useToast()
const perm = usePermission('fundraising.donor.inactivation')

const today = toIsoDate(new Date())
function defaultCutoff(): string {
  const d = new Date()
  d.setMonth(d.getMonth() - 3)
  return toIsoDate(d)
}

const cutoff = ref(defaultCutoff())
const result = ref<CandidatesResponse | null>(null)
// cutoff yang dipakai saat preview terakhir — proses selalu memakai nilai ini (bukan field yang mungkin sudah diubah).
const previewCutoff = shallowRef('')
const loading = shallowRef(false)
const exporting = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const pageSize = shallowRef(25)

const total = computed(() => result.value?.total_count ?? 0)
const from = computed(() => (total.value === 0 ? 0 : (page.value - 1) * pageSize.value + 1))
const to = computed(() => Math.min(page.value * pageSize.value, total.value))

async function load() {
  loading.value = true
  errorMsg.value = null
  try {
    result.value = await api.get<CandidatesResponse>('/api/fundraising/donors/inactivation/candidates', {
      cutoff_date: cutoff.value, page: page.value, page_size: pageSize.value,
    })
    previewCutoff.value = cutoff.value
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat daftar donatur'
    toast.error(errorMsg.value)
    result.value = null
  } finally {
    loading.value = false
  }
}

function show() {
  if (!cutoff.value) {
    toast.warning('Isi batas tanggal donasi terakhir.')
    return
  }
  page.value = 1
  load()
}
function prevPage() { if (page.value > 1) { page.value--; load() } }
function nextPage() { if (page.value < (result.value?.pagination.total_pages ?? 1)) { page.value++; load() } }
function changePageSize(s: number) { pageSize.value = s; page.value = 1; load() }

async function exportXlsx() {
  exporting.value = true
  try {
    await api.downloadBlob(
      '/api/fundraising/donors/inactivation/candidates/export.xlsx',
      'non-aktivasi-donatur.xlsx',
      new URLSearchParams({ cutoff_date: previewCutoff.value }),
    )
    toast.success('Berkas Excel diunduh.')
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengekspor Excel.')
  } finally {
    exporting.value = false
  }
}

// ── Proses massal (konfirmasi dengan mengetik jumlah) ─────────────────────
const confirmOpen = shallowRef(false)
const processing = shallowRef(false)
const confirmError = shallowRef<string | null>(null)
const typedCount = shallowRef('')

function openConfirm() {
  typedCount.value = ''
  confirmError.value = null
  confirmOpen.value = true
}

async function process() {
  processing.value = true
  confirmError.value = null
  try {
    const res = await api.post<{ batch_id: number; affected: number }>(
      '/api/fundraising/donors/inactivation/process',
      { cutoff_date: previewCutoff.value, expected_count: total.value },
    )
    toast.success(`${res.affected} donatur dinonaktifkan (batch ${res.batch_id}).`)
    confirmOpen.value = false
    page.value = 1
    await load()
  } catch (e) {
    const msg = e instanceof ApiError ? e.message : 'Gagal memproses non aktivasi.'
    confirmError.value = msg
    toast.error(msg)
    if (e instanceof ApiError && e.code === 'COUNT_MISMATCH') {
      confirmOpen.value = false
      await load()
    }
  } finally {
    processing.value = false
  }
}
</script>

<template>
  <div class="space-y-4">
    <PageHeader
      title="Non Aktivasi Donatur (Autodebet)"
      subtitle="Donatur individu aktif yang donasi terakhirnya pada atau sebelum batas tanggal"
    />

    <div class="rounded-xl border border-border bg-surface p-4">
      <div class="grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium">Batas Tanggal Donasi Terakhir</label>
          <DateField v-model="cutoff" :max="today" />
        </div>
        <div class="flex gap-2 sm:col-span-3">
          <Button :disabled="loading" @click="show">{{ loading ? 'Memuat...' : 'Tampilkan' }}</Button>
          <Button variant="outline" :disabled="total === 0 || exporting" @click="exportXlsx">
            <Download class="w-4 h-4" /> Ekspor Excel
          </Button>
          <Button
            v-if="perm.canEdit.value"
            variant="destructive"
            :disabled="total === 0 || loading"
            @click="openConfirm"
          >
            <UserX class="w-4 h-4" /> Proses Nonaktifasi
          </Button>
        </div>
      </div>
      <p class="mt-2 text-2xs text-muted-foreground">
        Daftar mencakup seluruh donatur individu aktif (bukan karyawan internal) — tidak terbatas pada donatur autodebet.
      </p>
    </div>

    <div v-if="errorMsg" class="rounded-lg border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-4 py-3 text-sm text-red-700 dark:text-red-300">{{ errorMsg }}</div>

    <div v-if="!result && !errorMsg" class="rounded-xl border border-border bg-surface px-4 py-12 text-center">
      <p class="text-muted-foreground text-sm">Isi batas tanggal lalu klik "Tampilkan" untuk melihat kandidat donatur.</p>
    </div>

    <div v-if="result" class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2 border-b border-border flex items-center justify-between">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="total > 0">Showing {{ from }}–{{ to }} of {{ total }} records</template>
          <template v-else>Tidak ada donatur yang memenuhi kriteria</template>
        </span>
        <TablePagination
          :page="page"
          :total-pages="result.pagination.total_pages || 1"
          :total="total"
          :page-size="pageSize"
          @prev="prevPage"
          @next="nextPage"
          @update:page-size="changePageSize"
        />
      </div>
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border bg-muted/30">
            <tr>
              <th class="px-4 py-2 text-left font-medium">Tgl Transaksi Terakhir</th>
              <th class="px-4 py-2 text-left font-medium">ID Donatur</th>
              <th class="px-4 py-2 text-left font-medium">Nama Donatur</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="result.rows.length === 0">
              <td colspan="3" class="px-4 py-8 text-center text-muted-foreground text-xs italic">Tidak ada data.</td>
            </tr>
            <tr v-for="r in result.rows" :key="r.donor_id" class="hover:bg-muted/30">
              <td class="px-4 py-1 text-xs">{{ dmy(r.last_transaction_date) }}</td>
              <td class="px-4 py-1 text-xs font-mono text-muted-foreground">{{ r.donor_no || '—' }}</td>
              <td class="px-4 py-1 text-xs">{{ r.donor_name || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <Modal v-if="confirmOpen" max-width="max-w-md" @close="confirmOpen = false">
      <template #header>
        <h2 class="text-base font-semibold">Konfirmasi Non Aktivasi Massal</h2>
      </template>
      <div class="space-y-3 text-sm">
        <div v-if="confirmError" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ confirmError }}</div>
        <p>
          <strong>{{ total }}</strong> donatur dengan donasi terakhir pada atau sebelum
          <strong>{{ dmy(previewCutoff) }}</strong> akan dinonaktifkan. Donatur dapat diaktifkan kembali satu per satu dari daftar donatur.
        </p>
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium">Ketik jumlah donatur ({{ total }}) untuk melanjutkan</label>
          <Input v-model="typedCount" size="sm" class="w-full" inputmode="numeric" />
        </div>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="confirmOpen = false">Batal</Button>
          <Button variant="destructive" size="sm" :disabled="processing || typedCount.trim() !== String(total)" @click="process">
            {{ processing ? 'Memproses...' : 'Nonaktifkan' }}
          </Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
