<script setup lang="ts">
import { shallowRef, watch } from 'vue'

import ReportActions from '@/modules/fundraising/components/ReportActions.vue'
import ReportTable from '@/modules/fundraising/components/ReportTable.vue'
import type { ReportColumn } from '@/modules/fundraising/components/ReportTable.vue'
import { useFundraisingReport } from '@/modules/fundraising/composables/useFundraisingReport'
import { validateOptionalDateRange } from '@/modules/fundraising/utils/report-validation'
import DateField from '@/shared/components/DateField.vue'

const marketerType = shallowRef<'I' | 'E'>('I')
const joinFrom = shallowRef<string | null>(null)
const joinTo = shallowRef<string | null>(null)

const report = useFundraisingReport({
  path: '/api/fundraising/report/marketer-data',
  filename: 'DataAccountManager.xlsx',
  validate: () =>
    marketerType.value !== 'I' && marketerType.value !== 'E'
      ? 'Jenis wajib dipilih'
      : validateOptionalDateRange(joinFrom.value, joinTo.value),
  params: () => ({
    marketer_type: marketerType.value,
    join_date_from: joinFrom.value,
    join_date_to: joinTo.value,
  }),
})
watch([marketerType, joinFrom, joinTo], () => report.reset())

const columns: ReportColumn[] = [
  { key: 'marketer_code', label: 'Kode' },
  { key: 'marketer_name', label: 'Nama' },
  { key: 'marketer_address', label: 'Alamat' },
]
</script>

<template>
  <div class="space-y-4">
    <div>
      <h1 class="text-xl font-bold tracking-tight">Laporan Data ZIS Account Manager</h1>
      <p class="text-sm text-muted">Daftar ZIS Account Manager internal / eksternal</p>
    </div>
    <div class="space-y-4 rounded-xl border border-border bg-surface p-4" data-guide="marketer-data.filters">
      <div class="flex flex-wrap items-end gap-4">
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Jenis</label>
          <select
            v-model="marketerType"
            class="h-9 rounded-md border border-border-strong bg-surface px-3 text-sm"
          >
            <option value="I">Internal</option>
            <option value="E">Eksternal</option>
          </select>
        </div>
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Tanggal Bergabung Dari (opsional)</label>
          <DateField v-model="joinFrom" />
        </div>
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Sampai</label>
          <DateField v-model="joinTo" />
        </div>
      </div>
      <ReportActions :report="report" />
    </div>

    <div v-if="!report.hasLoaded.value" class="rounded-xl border border-border bg-surface/30 p-10 text-center text-sm italic text-muted">Pilih filter lalu klik Tampilkan</div>
    <ReportTable v-else :report="report" :columns="columns" />
  </div>
</template>
