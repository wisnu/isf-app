<script setup lang="ts">
import { Download, Search } from 'lucide-vue-next'

import type { FundraisingReport } from '@/modules/fundraising/composables/useFundraisingReport'
import Button from '@/shared/components/Button.vue'

defineProps<{ report: FundraisingReport }>()
</script>

<template>
  <div class="flex items-center gap-3" data-guide="report.actions">
    <Button :loading="report.loading.value" :disabled="report.loading.value" @click="report.run()">
      <Search class="mr-1 h-3.5 w-3.5" />
      Tampilkan
    </Button>
    <Button
      variant="outline"
      :loading="report.exporting.value"
      :disabled="!report.canExport.value"
      @click="report.exportXlsx()"
    >
      <Download class="mr-1 h-3.5 w-3.5" />
      Export Excel
    </Button>
  </div>
</template>
