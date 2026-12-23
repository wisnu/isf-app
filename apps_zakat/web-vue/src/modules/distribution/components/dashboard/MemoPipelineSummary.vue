<script setup lang="ts">
import { AlertTriangle, Clock, Wallet, FileClock } from 'lucide-vue-next'
import { computed } from 'vue'

import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import { formatIdr } from '@/shared/utils/format'

import type { MemoPipelineSummary } from './types'

const props = defineProps<{
  summary?: MemoPipelineSummary
  loading: boolean
  error: string | null
  agedOnly: boolean
  overRealizedOnly: boolean
  focused: 'open' | 'awaiting_lpj' | null
}>()
const emit = defineEmits<{ select: [tile: 'open' | 'aged' | 'awaiting_lpj' | 'over']; retry: [] }>()
const tiles = computed(() => [
  { key: 'open', label: 'Sisa belum direalisasi', value: formatIdr(props.summary?.open_remaining_amount ?? 0), caption: `${props.summary?.open_count ?? 0} memo`, icon: Wallet, active: props.focused === 'open', color: 'text-foreground' },
  { key: 'aged', label: 'Memo > 90 hari', value: props.summary?.aged_count, caption: 'memo', icon: Clock, active: props.agedOnly, color: 'text-red-700 dark:text-red-300' },
  { key: 'awaiting_lpj', label: 'Menunggu LPJ', value: props.summary?.awaiting_lpj_count, caption: 'memo', icon: FileClock, active: props.focused === 'awaiting_lpj', color: 'text-amber-700 dark:text-amber-300' },
  { key: 'over', label: 'Lebih realisasi', value: props.summary?.over_realized_count, caption: 'memo', icon: AlertTriangle, active: props.overRealizedOnly, color: 'text-red-700 dark:text-red-300' },
] as const)
</script>

<template>
  <div v-if="loading" class="grid grid-cols-2 lg:grid-cols-4 gap-2" aria-busy="true" aria-label="Memuat ringkasan memo">
    <div v-for="n in 4" :key="n" class="h-24 rounded-xl border border-border bg-surface-muted animate-pulse" />
  </div>
  <Alert v-else-if="error" variant="destructive">
    <AlertTriangle class="w-4 h-4 shrink-0" aria-hidden="true" />
    <span class="flex-1">{{ error }}</span>
    <Button variant="outline" size="sm" @click="emit('retry')">Coba lagi</Button>
  </Alert>
  <div v-else-if="summary" class="grid grid-cols-2 lg:grid-cols-4 gap-2">
    <button v-for="tile in tiles" :key="tile.key" type="button"
      class="min-w-0 rounded-xl border bg-surface p-3 space-y-1 text-left hover:border-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
      :class="tile.active ? 'border-primary ring-1 ring-primary' : 'border-border'"
      :aria-pressed="tile.active" @click="emit('select', tile.key)">
      <div class="flex items-center gap-1.5 text-xs font-medium text-muted">
        <component :is="tile.icon" class="w-4 h-4 shrink-0" aria-hidden="true" />
        <span>{{ tile.label }}</span>
      </div>
      <div class="text-sm sm:text-base font-semibold tabular-nums break-words" :class="tile.color">{{ tile.value }}</div>
      <div class="text-2xs text-muted">{{ tile.caption }}</div>
    </button>
  </div>
</template>
