<script setup lang="ts">
import { computed } from 'vue'

import HcZisPreview from '@/modules/finance/components/upload/HcZisPreview.vue'
import type { HCZisItem } from '@/modules/finance/components/upload/hc-zis'
import type { SubmissionRow } from '@/types/authorization'

// Otorisator melihat preview yang sama dengan inputer (Upload ZIS Rutin). Hanya membaca `payload`.
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

const items = computed<HCZisItem[]>(() => (Array.isArray(props.payload.items) ? props.payload.items : []))
</script>

<template>
  <div class="px-6 py-5">
    <HcZisPreview
      :items="items"
      :batch-period-desc="String(payload.batch_period_desc ?? '')"
      :transaction-date="String(payload.tanggal_transaksi ?? '')"
      :filename="String(payload.namafile ?? '')"
    />
  </div>
</template>
