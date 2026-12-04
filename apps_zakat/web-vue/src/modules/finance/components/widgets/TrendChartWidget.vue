<script setup lang="ts">
import { AlertTriangle, BarChart3, Loader2 } from 'lucide-vue-next'
import { computed } from 'vue'
import { Line } from 'vue-chartjs'

import Card from '@/shared/components/Card.vue'
import CardContent from '@/shared/components/CardContent.vue'
import CardDescription from '@/shared/components/CardDescription.vue'
import CardHeader from '@/shared/components/CardHeader.vue'
import CardTitle from '@/shared/components/CardTitle.vue'
import { useChartTheme } from '@/shared/composables/useChartTheme'

const props = withDefaults(
  defineProps<{
    labels: string[]
    collection: number[]
    distribution: number[]
    loading?: boolean
    error?: boolean
    errorMessage?: string
  }>(),
  { loading: false, error: false },
)

const hasAnyValue = computed(
  () =>
    props.labels.length > 0 &&
    (props.collection.some((v) => v > 0) || props.distribution.some((v) => v > 0)),
)

const chartTheme = useChartTheme()

function formatIdr(n: number): string {
  return new Intl.NumberFormat('id-ID', {
    style: 'currency',
    currency: 'IDR',
    maximumFractionDigits: 0,
  }).format(n)
}

function formatShortIdr(n: number): string {
  if (n >= 1e9) return 'Rp ' + (n / 1e9).toFixed(1) + ' M'
  if (n >= 1e6) return 'Rp ' + (n / 1e6).toFixed(0) + ' jt'
  if (n >= 1e3) return 'Rp ' + (n / 1e3).toFixed(0) + ' rb'
  return 'Rp ' + n
}

const chartData = computed(() => ({
  labels: props.labels,
  datasets: [
    {
      label: 'Penerimaan',
      data: props.collection,
      borderColor: chartTheme.value.palette[0],
      backgroundColor: chartTheme.value.alpha(chartTheme.value.palette[0], 0.1),
      fill: true,
      tension: 0.35,
      pointRadius: 3,
      pointHoverRadius: 5,
      borderWidth: 2,
    },
    {
      label: 'Penyaluran',
      data: props.distribution,
      borderColor: chartTheme.value.palette[2],
      backgroundColor: chartTheme.value.alpha(chartTheme.value.palette[2], 0.08),
      fill: true,
      tension: 0.35,
      pointRadius: 3,
      pointHoverRadius: 5,
      borderWidth: 2,
    },
  ],
}))

const options = computed(() => ({
  responsive: true,
  maintainAspectRatio: false,
  interaction: { mode: 'index' as const, intersect: false },
  plugins: {
    legend: {
      position: 'bottom' as const,
      labels: {
        color: chartTheme.value.text,
        boxWidth: 12,
        boxHeight: 12,
        usePointStyle: true,
      },
    },
    tooltip: {
      callbacks: {
        label: (ctx: { dataset: { label?: string }; parsed: { y: number | null } }) =>
          `${ctx.dataset.label}: ${formatIdr(ctx.parsed.y ?? 0)}`,
      },
    },
  },
  scales: {
    x: {
      grid: { color: chartTheme.value.grid },
      ticks: { color: chartTheme.value.text },
    },
    y: {
      grid: { color: chartTheme.value.grid },
      ticks: {
        color: chartTheme.value.text,
        callback: (v: string | number) => formatShortIdr(Number(v)),
      },
    },
  },
}))
</script>

<template>
  <Card class="h-full">
    <CardHeader>
      <CardTitle>Tren 6 Bulan</CardTitle>
      <CardDescription>Penerimaan vs Penyaluran</CardDescription>
    </CardHeader>
    <CardContent>
      <div class="h-64 flex items-center justify-center" v-if="loading">
        <div class="flex items-center gap-2 text-muted text-sm">
          <Loader2 class="w-4 h-4 animate-spin" />
          Memuat tren...
        </div>
      </div>
      <div class="h-64 flex items-center justify-center" v-else-if="error">
        <div class="flex flex-col items-center gap-1 text-destructive text-sm max-w-md text-center px-4">
          <AlertTriangle class="w-5 h-5 mb-1" />
          <span class="font-medium">Gagal memuat data tren</span>
          <span v-if="errorMessage" class="text-xs text-muted">{{ errorMessage }}</span>
        </div>
      </div>
      <div class="h-64 flex items-center justify-center" v-else-if="!hasAnyValue">
        <div class="flex flex-col items-center gap-1.5 text-center max-w-md px-4">
          <BarChart3 class="w-6 h-6 text-muted/70 mb-1" />
          <p class="text-sm font-medium text-foreground">Belum ada data tren untuk periode ini</p>
          <p class="text-xs text-muted">
            Tidak ada transaksi penerimaan maupun penyaluran tercatat dalam 6 bulan terakhir pada periode yang dipilih. Silakan pilih bulan atau tahun lain.
          </p>
        </div>
      </div>
      <div v-else class="h-64">
        <Line :data="chartData" :options="options" />
      </div>
    </CardContent>
  </Card>
</template>
