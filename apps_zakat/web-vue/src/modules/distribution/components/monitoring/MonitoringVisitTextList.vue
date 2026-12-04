<script setup lang="ts">
import { Plus, Trash2 } from 'lucide-vue-next'

import Button from '@/shared/components/Button.vue'

// Daftar textarea dinamis (Tujuan / Hasil / Tindak Lanjut Kunjungan).
defineProps<{
  title: string
  emptyText: string
  placeholder: string
  readonly: boolean
}>()

const items = defineModel<string[]>({ required: true })

function addItem() {
  items.value.push('')
}

function removeItem(idx: number) {
  items.value.splice(idx, 1)
}
</script>

<template>
  <div class="space-y-3 pr-4">
    <div class="flex items-center justify-between">
      <h3 class="text-sm font-semibold text-foreground">{{ title }} <span class="text-red-500">*</span></h3>
      <Button
        v-if="!readonly"
        size="sm"
        variant="outline"
        @click="addItem"
      >
        <Plus class="w-3.5 h-3.5 mr-1" /> Tambah
      </Button>
    </div>
    <div v-if="items.length === 0" class="text-center text-muted-foreground text-xs italic py-4">
      {{ emptyText }}
    </div>
    <div v-for="(_, idx) in items" :key="idx" class="flex gap-2">
      <textarea class="w-full rounded-md border border-border-strong bg-surface px-3 py-2 text-sm text-foreground placeholder:text-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        v-model="items[idx]"
        :disabled="readonly"
        maxlength="200"
        rows="2"
        :placeholder="placeholder"
      />
      <button aria-label="Hapus baris"
        v-if="!readonly"
        class="p-1 rounded hover:bg-muted transition-colors mt-1"
        @click="removeItem(idx)"
      >
        <Trash2 aria-hidden="true" class="w-3.5 h-3.5 text-red-500" />
      </button>
    </div>
  </div>
</template>
