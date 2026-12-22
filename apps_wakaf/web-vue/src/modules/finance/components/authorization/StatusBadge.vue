<script setup lang="ts">
import { computed } from 'vue'
import { AlertTriangle } from 'lucide-vue-next'

import type { SubmissionStatus } from '@/types/authorization'

const props = defineProps<{
  status: SubmissionStatus
  /** PROCESSING dengan dispatch_error PERLU_CEK_MANUAL — tidak akan selesai sendiri. */
  manualCheck?: boolean
}>()

const config = {
  DRAFT:      { label: 'Draft',        class: 'bg-surface-muted text-secondary' },
  PENDING:    { label: 'Menunggu',     class: 'bg-yellow-100 dark:bg-yellow-500/20 text-yellow-700 dark:text-yellow-300' },
  PROCESSING: { label: 'Diproses',    class: 'bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300' },
  AUTHORIZED: { label: 'Terotorisasi', class: 'bg-green-100 dark:bg-green-500/20 text-green-700 dark:text-green-300' },
  REJECTED:   { label: 'Ditolak',      class: 'bg-red-100 dark:bg-red-500/20 text-red-700 dark:text-red-300' },
} as const

const isManual = computed(() => props.manualCheck && props.status === 'PROCESSING')
</script>

<template>
  <span
    v-if="isManual"
    class="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium lg:px-1.5 lg:py-px lg:text-2xs lg:font-semibold bg-red-100 dark:bg-red-500/20 text-red-700 dark:text-red-300"
    title="Dispatcher dimulai tetapi tidak tercatat selesai — perlu pemeriksaan manual"
  >
    <AlertTriangle class="w-3 h-3" />
    Perlu cek manual
  </span>
  <span v-else :class="['inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium lg:px-1.5 lg:py-px lg:text-2xs lg:font-semibold', config[status].class]">
    <span
      v-if="status === 'PROCESSING'"
      class="inline-block w-1.5 h-1.5 rounded-full bg-amber-500 animate-pulse"
    />
    {{ config[status].label }}
  </span>
</template>
