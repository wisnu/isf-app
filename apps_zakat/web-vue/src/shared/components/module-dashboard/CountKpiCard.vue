<script setup lang="ts">
import { AlertTriangle, ChevronRight, Loader2 } from 'lucide-vue-next'
import { computed, onMounted } from 'vue'

import { api, type QueryParams } from '@/shared/api/client'
import Card from '@/shared/components/Card.vue'
import { useFetch } from '@/shared/composables/useFetch'

import type { ModuleKpi } from './types'

const props = defineProps<{ kpi: ModuleKpi }>()

/** Ambil jumlah record dari berbagai bentuk respons list BFF. */
function extractCount(res: unknown): number {
  if (Array.isArray(res)) return res.length
  if (res && typeof res === 'object') {
    const r = res as { pagination?: { total?: number }; total?: number; rows?: unknown[]; data?: unknown[] }
    if (typeof r.pagination?.total === 'number') return r.pagination.total
    if (typeof r.total === 'number') return r.total
    if (Array.isArray(r.rows)) return r.rows.length
    if (Array.isArray(r.data)) return r.data.length
  }
  return 0
}

function resolveParams(): QueryParams {
  const p = props.kpi.params
  return typeof p === 'function' ? p() : (p ?? {})
}

// Minta 1 baris saja — yang dibutuhkan hanya pagination.total.
const countQ = useFetch<number>(async () =>
  extractCount(await api.get<unknown>(props.kpi.path, { page: 1, page_size: 1, limit: 1, ...resolveParams() })),
)

const formatted = computed(() => new Intl.NumberFormat('id-ID').format(countQ.data.value ?? 0))
const highlight = computed(() => props.kpi.tone === 'warning' && (countQ.data.value ?? 0) > 0)

onMounted(() => void countQ.load())
</script>

<template>
  <RouterLink :to="kpi.to" class="group block max-lg:min-w-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 rounded-2xl">
    <Card
      class="h-full p-5 flex flex-col gap-3 transition-colors group-hover:border-blue-300 dark:group-hover:border-blue-500/40"
      :class="highlight ? 'border-amber-300 dark:border-amber-500/40' : ''"
    >
      <div class="flex items-start justify-between gap-3">
        <div class="text-xs uppercase tracking-wide text-muted">{{ kpi.label }}</div>
        <span
          class="w-9 h-9 rounded-xl grid place-items-center shrink-0"
          :class="highlight
            ? 'bg-amber-100 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300'
            : 'bg-blue-50 text-blue-600 dark:bg-blue-500/15 dark:text-blue-300'"
        >
          <component :is="kpi.icon" class="w-4.5 h-4.5" aria-hidden="true" />
        </span>
      </div>

      <div v-if="countQ.loading.value" class="flex items-center gap-2 text-muted text-sm py-1.5">
        <Loader2 class="w-4 h-4 animate-spin" aria-hidden="true" />
        Memuat...
      </div>
      <div v-else-if="countQ.error.value" class="flex items-start gap-2 text-destructive text-sm">
        <AlertTriangle class="w-4 h-4 mt-0.5 shrink-0" aria-hidden="true" />
        <span class="truncate" :title="countQ.error.value">Gagal memuat</span>
      </div>
      <div v-else class="text-3xl font-bold tabular-nums max-lg:wrap-anywhere">{{ formatted }}</div>

      <div class="mt-auto flex items-center justify-between text-xs text-muted">
        <span>{{ kpi.hint ?? 'Total data' }}</span>
        <ChevronRight class="w-4 h-4 transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
      </div>
    </Card>
  </RouterLink>
</template>
