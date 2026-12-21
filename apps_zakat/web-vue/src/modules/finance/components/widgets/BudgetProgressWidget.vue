<script setup lang="ts">
import { AlertTriangle, Inbox, Loader2 } from 'lucide-vue-next'
import Card from '@/shared/components/Card.vue'
import CardContent from '@/shared/components/CardContent.vue'
import CardHeader from '@/shared/components/CardHeader.vue'
import CardTitle from '@/shared/components/CardTitle.vue'

interface AnggaranItem {
  owner_id: number
  owner_name: string
  budget: number
  realization: number
  pct: number
}

withDefaults(
  defineProps<{
    items: AnggaranItem[]
    loading?: boolean
    error?: boolean
    errorMessage?: string
  }>(),
  {
    loading: false,
    error: false,
  }
)

function progressColor(pct: number): string {
  if (pct > 95) return 'bg-red-500'
  if (pct > 80) return 'bg-amber-500'
  if (pct > 50) return 'bg-blue-600'
  return 'bg-blue-400'
}

function displayPct(pct: number): string {
  return pct >= 999 ? '999+' : pct.toFixed(1)
}
</script>

<template>
  <Card class="max-lg:min-w-0">
    <CardHeader class="pb-2">
      <CardTitle>Realisasi Anggaran</CardTitle>
    </CardHeader>
    <CardContent class="p-5 pt-0">
      <div v-if="loading" class="flex items-center justify-center gap-2 text-muted text-sm py-8">
        <Loader2 class="w-4 h-4 animate-spin" />
        Memuat budget...
      </div>
      <div v-else-if="error" class="flex flex-col items-center gap-1 text-destructive text-sm py-8 text-center px-4">
        <AlertTriangle class="w-5 h-5 mb-1" />
        <span class="font-medium">Gagal memuat budget</span>
        <span v-if="errorMessage" class="text-xs text-muted">{{ errorMessage }}</span>
      </div>
      <div v-else-if="items.length === 0" class="flex flex-col items-center justify-center gap-1.5 text-center py-8 px-4">
        <Inbox class="w-6 h-6 text-muted/70 mb-1" />
        <p class="text-sm font-medium text-foreground">Belum ada data realisasi anggaran</p>
        <p class="text-xs text-muted max-w-xs">
          Tidak ada data anggaran tercatat pada tahun yang dipilih.
        </p>
      </div>
      <div v-else class="space-y-3">
        <div v-for="item in items" :key="item.owner_id">
          <div class="flex justify-between text-sm mb-1">
            <span class="text-foreground truncate max-lg:min-w-0">{{ item.owner_name }}</span>
            <span class="text-muted tabular-nums ml-2 max-lg:shrink-0">{{ displayPct(item.pct) }}%</span>
          </div>
          <div class="w-full h-2 rounded-full bg-border overflow-hidden">
            <div
              class="h-full rounded-full transition-all"
              :class="progressColor(item.pct)"
              :style="{ width: `${Math.min(item.pct, 100)}%` }"
            />
          </div>
        </div>
      </div>
    </CardContent>
  </Card>
</template>
