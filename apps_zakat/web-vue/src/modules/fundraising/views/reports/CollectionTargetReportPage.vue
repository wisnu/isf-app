<script setup lang="ts">
import { shallowRef, watch } from 'vue'

import ReportActions from '@/modules/fundraising/components/ReportActions.vue'
import ReportTable from '@/modules/fundraising/components/ReportTable.vue'
import type { ReportColumn } from '@/modules/fundraising/components/ReportTable.vue'
import { useFundraisingReport } from '@/modules/fundraising/composables/useFundraisingReport'
import { validateYear } from '@/modules/fundraising/utils/report-validation'
import Alert from '@/shared/components/Alert.vue'
import { formatNumber } from '@/shared/utils/format'

const year = shallowRef<string>(String(new Date().getFullYear()))

const report = useFundraisingReport({
  path: '/api/fundraising/report/collection-target',
  filename: 'TargetPenghimpunan.xlsx',
  validate: () => validateYear(year.value),
  params: () => ({ year: year.value }),
})
watch(year, () => report.reset())

const columns: ReportColumn[] = [
  { key: 'product_name', label: 'Produk' },
  { key: 'target_amount', label: 'Target', type: 'number' },
  { key: 'realization_amount', label: 'Realisasi', type: 'number' },
  { key: 'achievement_percent', label: 'Pencapaian (%)', type: 'number' },
]

function sum(key: string): string {
  return formatNumber(Number(report.summary.value?.[key] ?? 0))
}
</script>

<template>
  <div class="space-y-4">
    <div>
      <h1 class="text-xl font-bold tracking-tight">Laporan Target Penghimpunan</h1>
      <p class="text-sm text-muted">Target dan realisasi penghimpunan per produk per tahun</p>
    </div>
    <Alert variant="warning">Realisasi mengikuti cabang user; target bersifat global.</Alert>
    <div class="space-y-4 rounded-xl border border-border bg-surface p-4" data-guide="collection-target.filters">
      <div class="flex flex-col gap-1">
        <label class="text-xs font-medium text-muted">Tahun</label>
        <input
          v-model="year"
          type="number"
          min="2000"
          max="2100"
          class="h-9 w-32 rounded-md border border-border-strong bg-surface px-3 text-sm"
        />
      </div>
      <ReportActions :report="report" />
    </div>

    <div v-if="!report.hasLoaded.value" class="rounded-xl border border-border bg-surface/30 p-10 text-center text-sm italic text-muted">Pilih filter lalu klik Tampilkan</div>
    <template v-else>
      <div class="grid gap-3 sm:grid-cols-3">
        <div class="rounded-xl border border-border bg-surface p-3">
          <div class="text-xs text-muted">Total Target</div>
          <div class="text-lg font-semibold tabular-nums">{{ sum('total_target') }}</div>
        </div>
        <div class="rounded-xl border border-border bg-surface p-3">
          <div class="text-xs text-muted">Total Realisasi</div>
          <div class="text-lg font-semibold tabular-nums">{{ sum('total_realization') }}</div>
        </div>
        <div class="rounded-xl border border-border bg-surface p-3">
          <div class="text-xs text-muted">Pencapaian (%)</div>
          <div class="text-lg font-semibold tabular-nums">{{ sum('achievement_percent') }}</div>
        </div>
      </div>
      <ReportTable :report="report" :columns="columns" />
    </template>
  </div>
</template>
