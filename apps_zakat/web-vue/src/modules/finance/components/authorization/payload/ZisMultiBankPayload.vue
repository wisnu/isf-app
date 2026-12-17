<script setup lang="ts">
import { computed } from 'vue'

import ZisMultiBankPreview from '@/modules/finance/components/upload/ZisMultiBankPreview.vue'
import type { ZmbRow } from '@/modules/finance/components/upload/zis-multi-bank'
import type { SubmissionRow } from '@/types/authorization'

// Otorisator melihat preview yang sama dengan inputer (Upload ZIS Multi Bank). Hanya membaca `payload`.
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

const rows = computed<ZmbRow[]>(() => (Array.isArray(props.payload.rows) ? props.payload.rows : []))
</script>

<template>
  <div class="px-6 py-5">
    <ZisMultiBankPreview
      :rows="rows"
      :filename="String(payload.filename ?? '')"
      :description="String(payload.description ?? '')"
    />
  </div>
</template>
