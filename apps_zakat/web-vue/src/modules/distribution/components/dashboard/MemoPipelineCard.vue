<script setup lang="ts">
import { AlertTriangle, Clock, Undo2 } from 'lucide-vue-next'
import { computed } from 'vue'

import { dmy } from '@/shared/utils/date'
import { formatIdr } from '@/shared/utils/format'

import { AGING_STAGES, agingTier, type MemoCard, type MemoStage } from './types'

const props = defineProps<{ card: MemoCard; stage: MemoStage }>()
const emit = defineEmits<{ select: [card: MemoCard] }>()
const tier = computed(() => AGING_STAGES.includes(props.stage) ? agingTier(props.card) : null)
const tierClasses = {
  30: 'bg-surface-muted text-secondary',
  60: 'bg-amber-100 text-amber-700 dark:bg-amber-500/20 dark:text-amber-300',
  90: 'bg-red-50 text-red-700 dark:bg-red-500/15 dark:text-red-300',
}
const pct = computed(() => Math.min(100, Math.max(0, props.card.realized_pct)))
const widths = [
  'w-[0%]', 'w-[5%]', 'w-[10%]', 'w-[15%]', 'w-[20%]', 'w-[25%]', 'w-[30%]', 'w-[35%]',
  'w-[40%]', 'w-[45%]', 'w-[50%]', 'w-[55%]', 'w-[60%]', 'w-[65%]', 'w-[70%]', 'w-[75%]',
  'w-[80%]', 'w-[85%]', 'w-[90%]', 'w-[95%]', 'w-[100%]',
]
</script>

<template>
  <button type="button" class="w-full text-left rounded-lg border border-border bg-surface p-2.5 space-y-1.5 hover:border-blue-300 dark:hover:border-blue-500/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
    :aria-label="`Lihat detail memo ${card.memo_number}`" @click="emit('select', card)">
    <div class="flex flex-wrap items-start justify-between gap-1">
      <span class="max-w-full truncate whitespace-nowrap text-xs font-semibold text-foreground" :title="card.memo_number">{{ card.memo_number }}</span>
      <span class="px-1.5 py-px text-2xs font-semibold rounded"
        :class="card.memo_type === 'R' ? 'bg-blue-50 text-blue-700 dark:bg-blue-500/15 dark:text-blue-300' : 'bg-surface-muted text-muted'">
        {{ card.memo_type === 'R' ? 'Rutin' : 'Non Rutin' }}
      </span>
    </div>
    <p class="text-xs text-foreground truncate" :title="card.memo_subject ?? ''">{{ card.memo_subject || '-' }}</p>
    <div class="space-y-1">
      <div class="h-1.5 w-full rounded-full bg-surface-muted overflow-hidden" role="progressbar"
        aria-label="Persentase terealisasi" :aria-valuenow="pct" aria-valuemin="0" aria-valuemax="100" :aria-valuetext="`${card.realized_pct}%`">
        <div class="h-full rounded-full" :class="[widths[Math.round(pct / 5)], card.over_realized ? 'bg-red-500' : 'bg-emerald-500']" />
      </div>
      <div class="text-2xs font-medium text-foreground tabular-nums">
        {{ card.realized_pct }}%<template v-if="card.remaining_amount > 0"> · sisa {{ formatIdr(card.remaining_amount) }}</template>
      </div>
    </div>
    <div class="flex flex-wrap items-center gap-1 text-2xs text-muted tabular-nums">
      <span>{{ card.branch_code || '-' }} · {{ dmy(card.memo_date) }}</span>
      <span v-if="tier" class="inline-flex items-center gap-0.5 px-1.5 py-px font-semibold rounded" :class="tierClasses[tier]">
        <Clock class="w-3 h-3" aria-hidden="true" /> &gt;{{ tier }} hr
      </span>
      <span v-if="card.over_realized" class="inline-flex items-center gap-0.5 px-1.5 py-px font-semibold rounded bg-red-50 text-red-700 dark:bg-red-500/15 dark:text-red-300" title="Realisasi melebihi nilai memo">
        <AlertTriangle class="w-3 h-3" aria-hidden="true" /> Lebih
      </span>
      <span v-if="card.lpj_pending_days !== null" class="px-1.5 py-px font-semibold rounded bg-amber-100 text-amber-700 dark:bg-amber-500/20 dark:text-amber-300" title="Uang muka belum LPJ">
        LPJ {{ card.lpj_pending_days }} hr
      </span>
      <span v-if="card.has_return" class="inline-flex items-center px-1 py-px rounded bg-surface-muted" title="Ada pengembalian">
        <Undo2 class="w-3 h-3" aria-label="Ada pengembalian" />
      </span>
    </div>
  </button>
</template>
