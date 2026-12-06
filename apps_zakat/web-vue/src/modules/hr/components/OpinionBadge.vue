<script setup lang="ts">
import { OPINION_LABEL, type OpinionCode } from '../types/performance'

defineProps<{ opinion: OpinionCode | null }>()
</script>

<template>
  <span
    v-if="opinion"
    class="inline-flex rounded-full px-1.5 py-px text-2xs font-semibold"
    :class="opinion === 'ST'
      ? 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'
      : opinion === 'SC'
        ? 'bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300'
        : 'bg-red-100 dark:bg-red-500/20 text-red-700 dark:text-red-300'"
  >{{ OPINION_LABEL[opinion] }}</span>
  <span v-else class="inline-flex rounded-full px-1.5 py-px text-2xs font-semibold bg-surface-muted text-muted">Menunggu tanggapan</span>
</template>
