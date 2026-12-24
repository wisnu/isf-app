<script setup lang="ts">
import { AlertTriangle, Clock } from 'lucide-vue-next'

import { formatIdr } from '@/shared/utils/format'

import type { MemoPipelineSummary } from './types'

defineProps<{
  summary?: MemoPipelineSummary
  loading: boolean
  agedOnly: boolean
  overRealizedOnly: boolean
}>()
const emit = defineEmits<{ toggle: [filter: 'aged' | 'over'] }>()

const chipBase = 'inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary'
</script>

<template>
  <div v-if="loading && !summary" class="h-7 w-80 max-w-full rounded bg-surface-muted animate-pulse" aria-busy="true" />
  <div v-else-if="summary" class="flex flex-wrap items-center gap-x-4 gap-y-2">
    <p class="text-sm text-muted">
      <span class="font-semibold text-foreground tabular-nums">{{ formatIdr(summary.open_remaining_amount) }}</span>
      belum direalisasi · <span class="tabular-nums">{{ summary.open_count }}</span> memo
    </p>
    <div class="flex flex-wrap gap-2" role="group" aria-label="Filter cepat">
      <button type="button" :class="[chipBase, agedOnly
        ? 'border-red-600 bg-red-50 text-red-700 dark:border-red-400 dark:bg-red-500/15 dark:text-red-300'
        : 'border-border text-red-700 hover:border-red-300 dark:text-red-300']"
        :aria-pressed="agedOnly" title="Tampilkan hanya memo berumur lebih dari 90 hari" @click="emit('toggle', 'aged')">
        <Clock class="w-3.5 h-3.5" aria-hidden="true" /> {{ summary.aged_count }} &gt; 90 hari
      </button>
      <button type="button" :class="[chipBase, overRealizedOnly
        ? 'border-red-600 bg-red-50 text-red-700 dark:border-red-400 dark:bg-red-500/15 dark:text-red-300'
        : 'border-border text-red-700 hover:border-red-300 dark:text-red-300']"
        :aria-pressed="overRealizedOnly" title="Tampilkan hanya memo yang realisasinya melebihi nilai memo" @click="emit('toggle', 'over')">
        <AlertTriangle class="w-3.5 h-3.5" aria-hidden="true" /> {{ summary.over_realized_count }} lebih realisasi
      </button>
    </div>
  </div>
</template>
