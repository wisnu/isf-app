<script setup lang="ts">
import { ChevronLeft, ChevronRight } from 'lucide-vue-next'

const props = defineProps<{
  page: number
  totalPages: number
  total?: number
  loading?: boolean
  unit?: string
  pageSize?: number
  pageSizeOptions?: number[]
}>()

const emit = defineEmits<{
  prev: []
  next: []
  'update:pageSize': [number]
}>()

const sizes = props.pageSizeOptions ?? [25, 50, 100]
</script>

<template>
  <!-- HP: boleh turun baris; navigasi halaman tidak pernah terpotong/terlipat (#42). -->
  <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
    <span v-if="total !== undefined" class="text-xs text-muted tabular-nums whitespace-nowrap">
      {{ total.toLocaleString('id-ID') }} {{ unit ?? 'baris' }}
    </span>

    <!-- Rows per page selector -->
    <div v-if="pageSize !== undefined" class="flex shrink-0 items-center gap-1.5 text-xs text-muted">
      <span class="max-sm:sr-only">Tampilkan</span>
      <select
        :value="pageSize"
        aria-label="Baris per halaman"
        class="rounded border border-border bg-surface px-1.5 py-1 text-xs focus:outline-none focus:ring-1 focus:ring-primary"
        :disabled="loading"
        @change="emit('update:pageSize', Number(($event.target as HTMLSelectElement).value))"
      >
        <option v-for="s in sizes" :key="s" :value="s">{{ s }}</option>
      </select>
    </div>

    <div class="flex shrink-0 items-center rounded-lg border border-border overflow-hidden text-xs">
      <button aria-label="Halaman sebelumnya"
        :disabled="page <= 1 || loading"
        class="px-2 py-1.5 border-r border-border text-muted disabled:opacity-30 hover:bg-muted/10 transition-colors"
        @click="emit('prev')"
      >
        <ChevronLeft aria-hidden="true" class="w-3.5 h-3.5" />
      </button>
      <span class="px-3 py-1.5 tabular-nums whitespace-nowrap select-none bg-background/50">
        {{ page }} / {{ totalPages }}
      </span>
      <button aria-label="Halaman berikutnya"
        :disabled="page >= totalPages || loading"
        class="px-2 py-1.5 border-l border-border text-muted disabled:opacity-30 hover:bg-muted/10 transition-colors"
        @click="emit('next')"
      >
        <ChevronRight aria-hidden="true" class="w-3.5 h-3.5" />
      </button>
    </div>
  </div>
</template>
