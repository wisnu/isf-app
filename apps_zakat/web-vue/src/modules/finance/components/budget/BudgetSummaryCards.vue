<script setup lang="ts">
// Kartu ringkasan anggaran (Inquiry Anggaran & rincian per pemilik):
// Total Anggaran · Realisasi · Sisa (KpiCardWidget standar dashboard) + kartu Penyerapan berbar.
import { Gauge, PiggyBank, Receipt, Wallet } from 'lucide-vue-next'
import { computed } from 'vue'

import Card from '@/shared/components/Card.vue'
import CardContent from '@/shared/components/CardContent.vue'
import KpiCardWidget from '@/modules/finance/components/widgets/KpiCardWidget.vue'

const props = withDefaults(
  defineProps<{
    budget: number
    realization: number
    loading?: boolean
    /** Label kartu pertama, mis. "Total Anggaran 2026". */
    budgetLabel?: string
    /** Jumlah baris (pemilik/item) yang realisasinya melebihi anggaran. */
    overCount?: number
    overUnit?: string
  }>(),
  { loading: false, budgetLabel: 'Total Anggaran', overCount: 0, overUnit: 'pemilik anggaran' },
)

const remaining = computed(() => props.budget - props.realization)
const pct = computed(() => (props.budget > 0 ? (props.realization / props.budget) * 100 : null))
const pctText = computed(() =>
  pct.value === null ? '—' : `${pct.value.toLocaleString('id-ID', { maximumFractionDigits: 1 })}%`,
)
const barTone = computed(() => {
  if (pct.value === null) return 'bg-border'
  if (pct.value > 100) return 'bg-destructive'
  if (pct.value >= 80) return 'bg-warning'
  return 'bg-primary'
})
</script>

<template>
  <div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3">
    <KpiCardWidget :label="budgetLabel" :amount="budget" :icon="Wallet" :show-delta="false" :loading="loading" />
    <KpiCardWidget
      label="Realisasi"
      :amount="realization"
      :icon="Receipt"
      :show-delta="false"
      :loading="loading"
      subtitle="Sudah terpakai"
    />
    <KpiCardWidget
      label="Sisa Anggaran"
      :amount="remaining"
      :icon="PiggyBank"
      :show-delta="false"
      :loading="loading"
      :tone="remaining < 0 ? 'warning' : 'default'"
      :subtitle="remaining < 0 ? 'Melebihi anggaran' : 'Masih tersedia'"
    />
    <Card>
      <CardContent class="p-5 flex flex-col gap-2 min-h-[7rem]">
        <div class="flex items-start justify-between gap-3">
          <div class="text-xs uppercase tracking-wide text-muted">Penyerapan</div>
          <span class="w-9 h-9 rounded-xl grid place-items-center shrink-0 bg-blue-50 text-blue-600 dark:bg-blue-500/15 dark:text-blue-300">
            <Gauge class="w-4.5 h-4.5" aria-hidden="true" />
          </span>
        </div>
        <div class="text-xl 2xl:text-3xl font-bold tabular-nums leading-tight" :class="loading ? 'text-muted' : ''">
          {{ loading ? '—' : pctText }}
        </div>
        <div
          class="h-2 rounded-full bg-surface-muted overflow-hidden"
          role="progressbar"
          :aria-valuenow="pct ?? 0"
          aria-valuemin="0"
          aria-valuemax="100"
          aria-label="Penyerapan anggaran"
        >
          <div class="h-full rounded-full transition-all" :class="barTone" :style="{ width: `${Math.min(pct ?? 0, 100)}%` }" />
        </div>
        <p v-if="!loading && overCount > 0" class="text-xs text-destructive">
          {{ overCount }} {{ overUnit }} melebihi anggaran
        </p>
        <p v-else class="text-xs text-muted">Realisasi dibanding anggaran</p>
      </CardContent>
    </Card>
  </div>
</template>
