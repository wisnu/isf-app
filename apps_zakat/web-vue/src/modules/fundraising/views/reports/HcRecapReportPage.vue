<script setup lang="ts">
import { computed, shallowRef, watch } from 'vue'

import ReportActions from '@/modules/fundraising/components/ReportActions.vue'
import ReportTable from '@/modules/fundraising/components/ReportTable.vue'
import type { ReportColumn } from '@/modules/fundraising/components/ReportTable.vue'
import { useFundraisingReport } from '@/modules/fundraising/composables/useFundraisingReport'
import { MAX_RANGE_DAYS, validateDateRange } from '@/modules/fundraising/utils/report-validation'
import { formatNumber } from '@/shared/utils/format'
import DateField from '@/shared/components/DateField.vue'

const dateFrom = shallowRef<string | null>(null)
const dateTo = shallowRef<string | null>(null)

const report = useFundraisingReport({
  path: '/api/fundraising/report/hc-recap',
  filename: 'RekapHumanCapital.xlsx',
  validate: () => validateDateRange(dateFrom.value, dateTo.value, MAX_RANGE_DAYS),
  params: () => ({ date_from: dateFrom.value, date_to: dateTo.value }),
})
watch([dateFrom, dateTo], () => report.reset())

const columns: ReportColumn[] = [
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

const grandTotal = computed(() => formatNumber(Number(report.summary.value?.total ?? 0)))
</script>

<template>
  <div class="space-y-4">
    <div>
      <h1 class="text-xl font-bold tracking-tight">Laporan Rekap Data Human Capital</h1>
      <p class="text-sm text-muted">Rekap donasi karyawan (upload HC) per donatur pada rentang tanggal batch</p>
    </div>
    <div class="space-y-4 rounded-xl border border-border bg-surface p-4" data-guide="hc-recap.filters">
      <div class="flex flex-wrap items-end gap-4">
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Tanggal Dari</label>
          <DateField v-model="dateFrom" />
        </div>
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Sampai</label>
          <DateField v-model="dateTo" />
        </div>
      </div>
      <ReportActions :report="report" />
    </div>

    <div v-if="!report.hasLoaded.value" class="rounded-xl border border-border bg-surface/30 p-10 text-center text-sm italic text-muted">Pilih filter lalu klik Tampilkan</div>
    <template v-else>
      <div class="rounded-xl border border-border bg-surface p-3">
        <div class="text-xs text-muted">Total Donasi</div>
        <div class="text-lg font-semibold tabular-nums">{{ grandTotal }}</div>
      </div>
      <ReportTable :report="report" :columns="columns" />
    </template>
  </div>
</template>
