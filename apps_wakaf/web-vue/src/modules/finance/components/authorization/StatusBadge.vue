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
  DRAFT:      { label: 'Draft',        class: 'bg-gray-100 text-gray-600' },
  PENDING:    { label: 'Menunggu',     class: 'bg-yellow-100 text-yellow-700' },
  PROCESSING: { label: 'Diproses',    class: 'bg-amber-100 text-amber-700' },
  AUTHORIZED: { label: 'Terotorisasi', class: 'bg-green-100 text-green-700' },
  REJECTED:   { label: 'Ditolak',      class: 'bg-red-100 text-red-700' },
} as const

const isManual = computed(() => props.manualCheck && props.status === 'PROCESSING')
</script>

<template>
  <span
    v-if="isManual"
    class="inline-flex items-center gap-1 px-1.5 py-px rounded text-[10px] font-semibold bg-red-100 text-red-700"
    title="Dispatcher dimulai tetapi tidak tercatat selesai — perlu pemeriksaan manual"
  >
    <AlertTriangle class="w-3 h-3" />
    Perlu cek manual
  </span>
  <span v-else :class="['inline-flex items-center gap-1 px-1.5 py-px rounded text-[10px] font-semibold', config[status].class]">
    <span
      v-if="status === 'PROCESSING'"
      class="inline-block w-1.5 h-1.5 rounded-full bg-amber-500 animate-pulse"
    />
    {{ config[status].label }}
  </span>
</template>
