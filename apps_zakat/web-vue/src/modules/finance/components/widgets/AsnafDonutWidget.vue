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

interface AsnafItem {
  label: string
  value: number
}

const props = withDefaults(
  defineProps<{
    items: AsnafItem[]
    valueFormat?: 'currency' | 'count'
    loading?: boolean
    error?: boolean
    errorMessage?: string
  }>(),
  { loading: false, error: false },
)

const chartTheme = useChartTheme()

function formatValue(n: number): string {
  if (props.valueFormat === 'count') {
    return new Intl.NumberFormat('id-ID').format(n)
  }
  return new Intl.NumberFormat('id-ID', {
    style: 'currency',
    currency: 'IDR',
    maximumFractionDigits: 0,
  }).format(n)
}

const chartData = computed(() => ({
  labels: props.items.map((i) => i.label),
  datasets: [
    {
      data: props.items.map((i) => i.value),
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
    legend: {
      position: 'bottom' as const,
      labels: {
        color: chartTheme.value.text,
        boxWidth: 10,
        boxHeight: 10,
        font: { size: 11 },
        usePointStyle: true,
        padding: 8,
      },
    },
    tooltip: {
      callbacks: {
        label: (ctx: { label?: string; parsed: number }) =>
          `${ctx.label}: ${formatValue(ctx.parsed)}`,
      },
    },
  },
}))
</script>

<template>
  <Card class="h-full max-lg:min-w-0">
    <CardHeader>
      <CardTitle>Distribusi Asnaf</CardTitle>
      <CardDescription>Penyaluran zakat per kategori</CardDescription>
    </CardHeader>
    <CardContent class="max-lg:px-3">
      <div class="h-72 flex items-center justify-center" v-if="loading">
        <div class="flex items-center gap-2 text-muted text-sm">
          <Loader2 class="w-4 h-4 animate-spin" />
          Memuat...
        </div>
      </div>
      <div class="h-72 flex items-center justify-center" v-else-if="error">
        <div class="flex flex-col items-center gap-1 text-destructive text-sm max-w-md text-center px-4">
          <AlertTriangle class="w-5 h-5 mb-1" />
          <span class="font-medium">Gagal memuat data asnaf</span>
          <span v-if="errorMessage" class="text-xs text-muted">{{ errorMessage }}</span>
        </div>
      </div>
      <div
        v-else-if="items.length === 0"
        class="h-72 flex flex-col items-center justify-center gap-1.5 text-center px-4"
      >
        <Inbox class="w-6 h-6 text-muted/70 mb-1" />
        <p class="text-sm font-medium text-foreground">Belum ada data distribusi asnaf</p>
        <p class="text-xs text-muted max-w-xs">
          Tidak ada penyaluran zakat tercatat pada periode yang dipilih. Coba pilih bulan atau tahun lain.
        </p>
      </div>
      <div v-else class="h-72 max-lg:relative max-lg:w-full">
        <Doughnut :data="chartData" :options="options" />
      </div>
    </CardContent>
  </Card>
</template>
