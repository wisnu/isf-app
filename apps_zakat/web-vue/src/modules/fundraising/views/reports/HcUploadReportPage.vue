<script setup lang="ts">
import { computed, onMounted, shallowRef, watch } from 'vue'

import ReportActions from '@/modules/fundraising/components/ReportActions.vue'
import ReportTable from '@/modules/fundraising/components/ReportTable.vue'
import type { ReportColumn } from '@/modules/fundraising/components/ReportTable.vue'
import { useFundraisingReport } from '@/modules/fundraising/composables/useFundraisingReport'
import { ApiError, api } from '@/shared/api/client'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'
import { formatNumber } from '@/shared/utils/format'

type TabKey = 'donation_rows' | 'new_donors' | 'resigned_donors' | 'not_yet_si'

interface BatchLookup {
  batch_id: number
  batch_period_desc: string
  batch_date: string
}

const toast = useToast()
const tab = shallowRef<TabKey>('donation_rows')
const batchId = shallowRef<number | string | null>(null)
const batchOptions = shallowRef<{ value: number | string; label: string }[]>([])
const batchLoading = shallowRef(false)

const tabs: { key: TabKey; label: string }[] = [
  { key: 'donation_rows', label: 'Data Donasi' },
  { key: 'new_donors', label: 'Donatur Baru' },
  { key: 'resigned_donors', label: 'Donatur Resign' },
  { key: 'not_yet_si', label: 'Donatur Belum SI' },
]

const report = useFundraisingReport({
  path: '/api/fundraising/report/hc-upload',
  filename: 'UploadHumanCapital.xlsx',
  validate: () => (batchId.value === null || batchId.value === '' ? 'Pilih batch upload terlebih dahulu' : null),
  params: () => ({ batch_id: batchId.value === null ? null : String(batchId.value), tab: tab.value }),
  exportOmit: ['tab'],
  extract: (data) => {
    const d = (data ?? {}) as Record<string, { rows?: Record<string, unknown>[]; total?: number } | null>
    const list = d[tab.value]
    const rows = list?.rows ?? []
    return {
      rows,
      total: list?.total ?? rows.length,
      summary: (d.summary as unknown as Record<string, number> | null) ?? undefined,
    }
  },
})

// Batch/tab berubah: batch -> hasil usang (reset); tab -> muat ulang bila sudah pernah ditampilkan
watch(batchId, () => report.reset())
watch(tab, () => {
  if (report.hasLoaded.value) report.run()
})

async function loadBatches(): Promise<void> {
  batchLoading.value = true
  try {
    const res = await api.get<BatchLookup[] | { rows: BatchLookup[] }>('/api/fundraising/report/lookup/hc-batches')
    const list = Array.isArray(res) ? res : res.rows
    batchOptions.value = list.map((b) => ({
      value: b.batch_id,
      label: b.batch_period_desc + ' - ' + dmy(b.batch_date),
    }))
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat daftar batch')
  } finally {
    batchLoading.value = false
  }
}
onMounted(loadBatches) // lookup ringan, bukan data laporan

const donationCols: ReportColumn[] = [
  { key: 'donor_no', label: 'No. Donatur' },
  { key: 'employee_number', label: 'NIP' },
  { key: 'donor_name', label: 'Nama Donatur' },
  { key: 'amount_zakat', label: 'Zakat', type: 'number' },
  { key: 'amount_infaq', label: 'Infaq', type: 'number' },
  { key: 'amount_anak_asuh', label: 'Anak Asuh', type: 'number' },
  { key: 'amount_anak_yatim', label: 'Anak Yatim', type: 'number' },
  { key: 'amount_wakaf', label: 'Wakaf', type: 'number' },
  { key: 'amount_qurban', label: 'Qurban', type: 'number' },
]
const newDonorCols: ReportColumn[] = [
  { key: 'donor_no', label: 'No. Donatur' },
  { key: 'employee_number', label: 'NIP' },
  { key: 'donor_name', label: 'Nama Donatur' },
]
const notYetSiCols: ReportColumn[] = [
  { key: 'donor_no', label: 'No. Donatur' },
  { key: 'work_identity_number', label: 'NIP/Identitas' },
  { key: 'donor_name', label: 'Nama Donatur' },
  { key: 'commitment_zakat', label: 'Komitmen Zakat', type: 'number' },
  { key: 'commitment_infaq', label: 'Komitmen Infaq', type: 'number' },
  { key: 'commitment_anak_asuh', label: 'Komitmen Anak Asuh', type: 'number' },
  { key: 'commitment_anak_yatim', label: 'Komitmen Anak Yatim', type: 'number' },
  { key: 'commitment_wakaf', label: 'Komitmen Wakaf', type: 'number' },
  { key: 'commitment_qurban', label: 'Komitmen Qurban', type: 'number' },
]
const columns = computed<ReportColumn[]>(() => {
  if (tab.value === 'donation_rows') return donationCols
  return tab.value === 'not_yet_si' ? notYetSiCols : newDonorCols
})
const grandTotal = computed(() => formatNumber(Number(report.summary.value?.total ?? 0)))
</script>

<template>
  <div class="space-y-4">
    <div>
      <h1 class="text-xl font-bold tracking-tight">Laporan Upload Data Human Capital</h1>
      <p class="text-sm text-muted">Hasil upload donasi karyawan per batch: donasi, donatur baru, resign, dan belum SI</p>
    </div>
    <div class="space-y-4 rounded-xl border border-border bg-surface p-4" data-guide="hc-upload.filters">
      <div class="flex flex-col gap-1">
        <label class="text-xs font-medium text-muted">Batch Upload</label>
        <div class="min-w-full sm:min-w-[24rem]">
          <SearchSelect
            v-model="batchId"
            :options="batchOptions"
            placeholder="Pilih batch upload…"
            :loading="batchLoading"
          />
        </div>
      </div>
      <ReportActions :report="report" />
    </div>

    <div v-if="!report.hasLoaded.value" class="rounded-xl border border-border bg-surface/30 p-10 text-center text-sm italic text-muted">Pilih filter lalu klik Tampilkan</div>
    <template v-else>
      <div class="flex gap-1 border-b border-border" data-guide="hc-upload.tabs">
        <button
          v-for="t in tabs"
          :key="t.key"
          type="button"
          class="-mb-px border-b-2 px-3 py-2 text-sm"
          :class="tab === t.key ? 'border-primary font-medium text-primary' : 'border-transparent text-muted hover:text-foreground'"
          @click="tab = t.key"
        >
          {{ t.label }}
        </button>
      </div>
      <div v-if="tab === 'donation_rows' && report.summary.value" class="rounded-xl border border-border bg-surface p-3">
        <div class="text-xs text-muted">Total Donasi Batch</div>
        <div class="text-lg font-semibold tabular-nums">{{ grandTotal }}</div>
      </div>
      <ReportTable :report="report" :columns="columns" />
    </template>
  </div>
</template>
