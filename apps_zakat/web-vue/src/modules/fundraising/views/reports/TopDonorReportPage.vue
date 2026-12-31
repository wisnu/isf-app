<script setup lang="ts">
import { shallowRef, watch } from 'vue'

import ReportActions from '@/modules/fundraising/components/ReportActions.vue'
import ReportTable from '@/modules/fundraising/components/ReportTable.vue'
import type { ReportColumn } from '@/modules/fundraising/components/ReportTable.vue'
import { useFundraisingReport } from '@/modules/fundraising/composables/useFundraisingReport'
import { MAX_RANGE_DAYS, validateDateRange } from '@/modules/fundraising/utils/report-validation'
import DateField from '@/shared/components/DateField.vue'

const dateFrom = shallowRef<string | null>(null)
const dateTo = shallowRef<string | null>(null)
const limit = shallowRef<string>('')

function validate(): string | null {
  const err = validateDateRange(dateFrom.value, dateTo.value, MAX_RANGE_DAYS)
  if (err) return err
  if (limit.value !== '') {
    const n = Number(limit.value)
    if (!Number.isInteger(n) || n < 1 || n > 1000) return 'Limit harus bilangan bulat 1–1000'
  }
  return null
}

const report = useFundraisingReport({
  path: '/api/fundraising/report/top-donor',
  filename: 'TopDonatur.xlsx',
  validate,
  params: () => ({ date_from: dateFrom.value, date_to: dateTo.value, limit: limit.value }),
})
watch([dateFrom, dateTo, limit], () => report.reset())

const columns: ReportColumn[] = [
  { key: 'rank', label: 'Peringkat', type: 'number' },
  { key: 'donor_no', label: 'No. Donatur' },
  { key: 'donor_name', label: 'Nama Donatur' },
  { key: 'donor_type_label', label: 'Jenis' },
  { key: 'work_identity_number', label: 'NIP/Identitas' },
  { key: 'total_donation', label: 'Total Donasi', type: 'number' },
]
</script>

<template>
  <div class="space-y-4">
    <div>
      <h1 class="text-xl font-bold tracking-tight">Laporan Top Donatur</h1>
      <p class="text-sm text-muted">Donatur dengan total donasi terbesar pada rentang tanggal</p>
    </div>
    <div class="space-y-4 rounded-xl border border-border bg-surface p-4" data-guide="top-donor.filters">
      <div class="flex flex-wrap items-end gap-4">
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Tanggal Dari</label>
          <DateField v-model="dateFrom" />
        </div>
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Sampai</label>
          <DateField v-model="dateTo" />
        </div>
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Limit (opsional)</label>
          <input
            v-model="limit"
            type="number"
            min="1"
            max="1000"
            placeholder="Semua"
            class="h-9 w-28 rounded-md border border-border-strong bg-surface px-3 text-sm"
          />
        </div>
      </div>
      <ReportActions :report="report" />
    </div>

    <div v-if="!report.hasLoaded.value" class="rounded-xl border border-border bg-surface/30 p-10 text-center text-sm italic text-muted">Pilih filter lalu klik Tampilkan</div>
    <ReportTable v-else :report="report" :columns="columns" />
  </div>
</template>
