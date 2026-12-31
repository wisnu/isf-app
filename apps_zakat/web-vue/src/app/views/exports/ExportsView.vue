<script setup lang="ts">
import { RefreshCw } from 'lucide-vue-next'
import { onMounted } from 'vue'

import { useExportsStore } from '@/app/stores/exports.store'
import Button from '@/shared/components/Button.vue'
import ExportJobList from '@/shared/components/ExportJobList.vue'

const store = useExportsStore()
onMounted(() => void store.refresh(false))
</script>

<template>
  <div class="space-y-4">
    <div class="flex items-start justify-between gap-3">
      <div>
        <h1 class="text-xl font-bold tracking-tight">Unduhan</h1>
        <p class="text-sm text-muted">
          Export laporan besar yang diproses di belakang layar. File tersimpan {{ store.config.retention_hours }} jam.
        </p>
      </div>
      <Button variant="outline" size="sm" class="gap-1.5" data-guide="exports.refresh" :disabled="store.loading" @click="store.refresh(false)">
        <RefreshCw class="w-4 h-4" :class="{ 'animate-spin': store.loading }" aria-hidden="true" /> Segarkan
      </Button>
    </div>
    <div class="rounded-xl border border-border bg-surface overflow-hidden" data-guide="exports.list">
      <ExportJobList />
    </div>
  </div>
</template>
