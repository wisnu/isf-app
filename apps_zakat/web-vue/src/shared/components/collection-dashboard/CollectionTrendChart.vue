<script setup lang="ts">
import { AlertTriangle, BarChart3, Loader2 } from 'lucide-vue-next'
import { computed } from 'vue'
import type { ChartData } from 'chart.js'
import { Chart } from 'vue-chartjs'

import Card from '@/shared/components/Card.vue'
import CardContent from '@/shared/components/CardContent.vue'
import CardDescription from '@/shared/components/CardDescription.vue'
import CardHeader from '@/shared/components/CardHeader.vue'
import CardTitle from '@/shared/components/CardTitle.vue'
import { useBreakpoint } from '@/shared/composables/useBreakpoint'
import { useChartTheme } from '@/shared/composables/useChartTheme'
import { formatIdr, formatIdrShort } from '@/shared/utils/format'

import type { TrendData } from './types'

const props = defineProps<{
  data: TrendData | null
  loading: boolean
  error: string | null
}>()

defineEmits<{ retry: [] }>()

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des']

/** `2026-10` → `Okt 26` */
function monthLabel(ym: string): string {
  const [y, m] = ym.split('-')
  return `${MONTHS[Number(m) - 1] ?? m} ${y.slice(2)}`
}

const chartTheme = useChartTheme()
const { isDesktop } = useBreakpoint()

const points = computed(() => props.data?.points ?? [])
const hasAnyValue = computed(() => points.value.some((p) => p.realized !== 0))
const hasTarget = computed(() => points.value.some((p) => p.target !== null))

const chartData = computed<ChartData<'bar'>>(() => {
  const t = chartTheme.value
  const datasets: object[] = [
    {
      type: 'bar' as const,
      label: 'Realisasi',
      data: points.value.map((p) => p.realized),
      backgroundColor: t.alpha(t.palette[0], 0.85),
      borderRadius: 4,
      order: 2,
    },
  ]
  if (hasTarget.value) {
    datasets.push({
      type: 'line' as const,
      label: 'Target rata-rata bulanan',
      data: points.value.map((p) => p.target),
      borderColor: t.palette[2],
      backgroundColor: t.palette[2],
      borderWidth: 2,
      borderDash: [6, 4],
      pointRadius: 0,
      order: 1,
    })
  }
  return {
    labels: points.value.map((p) => monthLabel(p.month)),
    // Dataset campuran bar+line: tipe per-dataset valid di runtime Chart.js.
    datasets: datasets as unknown as ChartData<'bar'>['datasets'],
  }
})

const options = computed(() => ({
  responsive: true,
  maintainAspectRatio: false,
  interaction: { mode: 'index' as const, intersect: false },
  plugins: {
    legend: {
      position: 'bottom' as const,
      labels: { color: chartTheme.value.text, boxWidth: 12, boxHeight: 12, usePointStyle: true },
    },
    tooltip: {
      callbacks: {
        label: (ctx: { dataset: { label?: string }; parsed: { y: number | null } }) =>
          `${ctx.dataset.label}: ${formatIdr(ctx.parsed.y ?? 0)}`,
      },
    },
  },
  scales: {
    x: { grid: { color: chartTheme.value.grid }, ticks: { color: chartTheme.value.text, ...(!isDesktop.value && { maxTicksLimit: 4, maxRotation: 0 }) } },
    y: {
      grid: { color: chartTheme.value.grid },
      ticks: { color: chartTheme.value.text, callback: (v: string | number) => formatIdrShort(Number(v)) },
    },
  },
}))
</script>

<template>
  <Card class="h-full max-lg:min-w-0">
    <CardHeader>
      <CardTitle>Tren 12 Bulan</CardTitle>
      <CardDescription>Realisasi penghimpunan{{ hasTarget ? ' vs target rata-rata bulanan' : '' }}</CardDescription>
    </CardHeader>
    <CardContent class="max-lg:px-3">
      <div v-if="loading" class="h-72 flex items-center justify-center">
        <div class="flex items-center gap-2 text-muted text-sm">
          <Loader2 class="w-4 h-4 animate-spin" aria-hidden="true" />
          Memuat tren...
        </div>
      </div>
      <div v-else-if="error" class="h-72 flex items-center justify-center">
        <div class="flex flex-col items-center gap-1 text-destructive text-sm max-w-md text-center px-4">
          <AlertTriangle class="w-5 h-5 mb-1" aria-hidden="true" />
          <span class="font-medium">Gagal memuat data tren</span>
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
      <div v-else-if="!hasAnyValue" class="h-72 flex items-center justify-center">
        <div class="flex flex-col items-center gap-1.5 text-center px-4">
          <BarChart3 class="w-6 h-6 text-muted/70 mb-1" aria-hidden="true" />
          <p class="text-sm font-medium text-foreground">Belum ada penghimpunan pada periode ini</p>
          <p class="text-xs text-muted">Tidak ada realisasi dalam 12 bulan yang berakhir pada periode terpilih.</p>
        </div>
      </div>
      <div v-else class="max-lg:relative max-lg:w-full h-72">
        <Chart type="bar" :data="chartData" :options="options" />
      </div>
      <p v-if="data && !data.target_available && !loading && !error" class="mt-2 text-xs text-muted">
        {{
          data.branch
            ? 'Target bersifat global (seluruh cabang) — garis target tidak ditampilkan per cabang.'
            : 'Target penghimpunan belum diatur — garis target tidak ditampilkan.'
        }}
      </p>
    </CardContent>
  </Card>
</template>
