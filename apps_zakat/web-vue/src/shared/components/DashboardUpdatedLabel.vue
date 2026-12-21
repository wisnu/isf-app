<script setup lang="ts">
import { RefreshCw } from 'lucide-vue-next'
import { computed } from 'vue'

import { dmyt, toIsoDate } from '@/shared/utils/date'

const props = defineProps<{ updatedAt: Date | null; busy: boolean }>()

const label = computed(() => {
  if (!props.updatedAt) return ''
  const formatted = dmyt(props.updatedAt.toISOString())
  return toIsoDate(props.updatedAt) === toIsoDate(new Date()) ? formatted.slice(11) : formatted
})
</script>

<template>
  <p v-if="updatedAt" class="flex items-center gap-1 text-xs text-muted" aria-live="polite">
    <RefreshCw v-if="busy" class="h-3 w-3 animate-spin motion-reduce:animate-none" aria-hidden="true" />
    Diperbarui {{ label }}
  </p>
</template>
