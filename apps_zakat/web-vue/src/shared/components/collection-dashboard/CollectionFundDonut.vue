<script setup lang="ts">
import { AlertTriangle, Inbox, Loader2 } from 'lucide-vue-next'
import { computed } from 'vue'
import { Doughnut } from 'vue-chartjs'

import Card from '@/shared/components/Card.vue'
import CardContent from '@/shared/components/CardContent.vue'
import CardDescription from '@/shared/components/CardDescription.vue'
import CardHeader from '@/shared/components/CardHeader.vue'
import CardTitle from '@/shared/components/CardTitle.vue'
import { useChartTheme } from '@/shared/composables/useChartTheme'
import { formatIdr } from '@/shared/utils/format'

import type { CompositionData } from './types'

const props = defineProps<{
  data: CompositionData | null
  loading: boolean
  error: string | null
}>()

defineEmits<{ retry: [] }>()

const chartTheme = useChartTheme()
const items = computed(() => props.data?.items ?? [])
// Donut tak bisa menggambar nilai negatif; legenda tetap menampilkan nilai apa adanya.
const hasPositive = computed(() => items.value.some((i) => i.amount > 0))

const chartData = computed(() => ({
  labels: items.value.map((i) => i.label),
  datasets: [
    {
      data: items.value.map((i) => Math.max(0, i.amount)),
      backgroundColor: chartTheme.value.palette,
      borderWidth: 0,
      hoverOffset: 6,
    },
  ],
}))

const options = computed(() => ({
  responsive: true,
  maintainAspectRatio: false,
  cutout: '62%',
  plugins: {
    legend: { display: false },
    tooltip: {
      callbacks: {
        label: (ctx: { label?: string; parsed: number }) => `${ctx.label}: ${formatIdr(ctx.parsed)}`,
      },
    },
  },
}))

// Kelas bg literal per indeks palet (kelas dinamis tidak terdeteksi Tailwind).
const SWATCH = [
  'bg-(--color-chart-1)', 'bg-(--color-chart-2)', 'bg-(--color-chart-3)', 'bg-(--color-chart-4)',
  'bg-(--color-chart-5)', 'bg-(--color-chart-6)', 'bg-(--color-chart-7)', 'bg-(--color-chart-8)',
]
</script>

<template>
  <Card class="h-full max-lg:min-w-0">
    <CardHeader>
      <CardTitle>Komposisi per Dana</CardTitle>
      <CardDescription>Realisasi periode terpilih</CardDescription>
    </CardHeader>
    <CardContent class="max-lg:px-3">
      <div v-if="loading" class="h-72 flex items-center justify-center">
        <div class="flex items-center gap-2 text-muted text-sm">
          <Loader2 class="w-4 h-4 animate-spin" aria-hidden="true" />
          Memuat...
        </div>
      </div>
      <div v-else-if="error" class="h-72 flex items-center justify-center">
        <div class="flex flex-col items-center gap-1 text-destructive text-sm text-center px-4">
          <AlertTriangle class="w-5 h-5 mb-1" aria-hidden="true" />
          <span class="font-medium">Gagal memuat komposisi</span>
          <span class="text-xs text-muted">{{ error }}</span>
          <button
            type="button"
            class="mt-1 text-xs text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
            @click="$emit('retry')"
          >
            Coba lagi
          </button>
        </div>
      </div>
      <div v-else-if="!items.length" class="h-72 flex items-center justify-center">
        <div class="flex flex-col items-center gap-1.5 text-center px-4">
          <Inbox class="w-6 h-6 text-muted/70 mb-1" aria-hidden="true" />
          <p class="text-sm font-medium text-foreground">Belum ada penghimpunan pada periode ini</p>
        </div>
      </div>
      <div v-else class="space-y-3">
        <div v-if="hasPositive" class="h-44 max-lg:relative max-lg:w-full">
          <Doughnut :data="chartData" :options="options" />
        </div>
        <ul class="space-y-1.5">
          <li v-for="(it, idx) in items" :key="it.fund_entity" class="flex items-center gap-2 text-xs">
            <span class="w-2.5 h-2.5 rounded-sm shrink-0" :class="SWATCH[idx % SWATCH.length]" aria-hidden="true" />
            <span class="flex-1 lg:truncate max-lg:min-w-0 max-lg:wrap-anywhere">{{ it.label }}</span>
            <span class="tabular-nums text-muted">{{ it.share_pct.toFixed(1) }}%</span>
            <span class="tabular-nums font-medium max-lg:max-w-[48%] max-lg:wrap-anywhere max-lg:text-right">{{ formatIdr(it.amount) }}</span>
          </li>
        </ul>
      </div>
    </CardContent>
  </Card>
</template>
