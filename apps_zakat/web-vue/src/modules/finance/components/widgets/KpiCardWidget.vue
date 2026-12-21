<script setup lang="ts">
import { AlertTriangle, Loader2, TrendingDown, TrendingUp } from 'lucide-vue-next'
import { computed, type FunctionalComponent } from 'vue'

import Card from '@/shared/components/Card.vue'
import CardContent from '@/shared/components/CardContent.vue'

const props = withDefaults(
  defineProps<{
    label: string
    amount: number
    deltaPct?: number | null
    showDelta?: boolean
    subtitle?: string
    format?: 'currency' | 'count'
    loading?: boolean
    error?: boolean
    errorMessage?: string
    /** Ikon Lucide di chip kanan atas — samakan dengan kartu dashboard modul. */
    icon?: FunctionalComponent
    /** `warning` = antrean yang butuh tindakan; kartu disorot kuning bila nilainya > 0. */
    tone?: 'default' | 'warning'
  }>(),
  { loading: false, error: false, deltaPct: null, showDelta: true, tone: 'default' },
)

const formatted = computed(() => {
  if (props.format === 'count') {
    return new Intl.NumberFormat('id-ID').format(props.amount)
  }
  return new Intl.NumberFormat('id-ID', {
    style: 'currency',
    currency: 'IDR',
    maximumFractionDigits: 0,
  }).format(props.amount)
})

const hasDelta = computed(() => props.showDelta && props.deltaPct !== null && props.deltaPct !== undefined)
const highlight = computed(() => props.tone === 'warning' && !props.loading && !props.error && props.amount > 0)
const positive = computed(() => (props.deltaPct ?? 0) >= 0)
</script>

<template>
  <Card class="max-lg:min-w-0" :class="highlight ? 'border-amber-300 dark:border-amber-500/40' : ''">
    <CardContent class="p-5 flex flex-col gap-2 min-h-[7rem]">
      <div class="flex items-start justify-between gap-3">
        <div class="text-xs uppercase tracking-wide text-muted">{{ label }}</div>
        <span
          v-if="icon"
          class="w-9 h-9 rounded-xl grid place-items-center shrink-0"
          :class="highlight
            ? 'bg-amber-100 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300'
            : 'bg-blue-50 text-blue-600 dark:bg-blue-500/15 dark:text-blue-300'"
        >
          <component :is="icon" class="w-4.5 h-4.5" aria-hidden="true" />
        </span>
      </div>
      <template v-if="loading">
        <div class="flex items-center gap-2 text-muted text-sm py-2">
          <Loader2 class="w-4 h-4 animate-spin" />
          Memuat...
        </div>
      </template>
      <template v-else-if="error">
        <div class="flex items-start gap-2 text-destructive text-sm py-2">
          <AlertTriangle class="w-4 h-4 mt-0.5 shrink-0" />
          <div class="min-w-0">
            <p class="font-medium">Gagal memuat</p>
            <p v-if="errorMessage" class="text-xs text-muted truncate" :title="errorMessage">
              {{ errorMessage }}
            </p>
          </div>
        </div>
        <div class="text-2xl 2xl:text-3xl font-bold tabular-nums text-muted">—</div>
      </template>
      <template v-else>
        <div
          class="font-bold tabular-nums leading-tight max-lg:break-all lg:whitespace-nowrap"
          :class="format === 'count' ? 'text-2xl 2xl:text-3xl' : 'text-xl 2xl:text-3xl'"
          :title="formatted"
        >{{ formatted }}</div>
        <div v-if="hasDelta" class="flex items-center gap-1 text-xs max-lg:flex-wrap">
          <TrendingUp v-if="positive" class="w-3.5 h-3.5 text-positive" />
          <TrendingDown v-else class="w-3.5 h-3.5 text-destructive" />
          <span
            class="tabular-nums"
            :class="positive ? 'text-positive' : 'text-destructive'"
          >
            {{ positive ? '+' : '' }}{{ (deltaPct ?? 0).toFixed(1) }}%
          </span>
          <span class="text-muted">vs bulan lalu</span>
        </div>
        <div v-else-if="showDelta" class="text-xs text-muted">
          {{ amount === 0 ? 'Belum ada transaksi di periode ini' : 'Belum ada pembanding bulan lalu' }}
        </div>
        <div v-else-if="subtitle" class="text-xs text-muted">
          {{ subtitle }}
        </div>
      </template>
    </CardContent>
  </Card>
</template>
