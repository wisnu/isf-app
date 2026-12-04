<script setup lang="ts">
import { Plus, X } from 'lucide-vue-next'

import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'

import { formatAmount } from './helpers'
import type { FormCostRow } from './types'

// Tab "Rincian Biaya": grid biaya yang dikelola user.
defineProps<{
  costs: FormCostRow[]
  readonly: boolean
  costItemOptions: { value: string; label: string }[]
}>()

const emit = defineEmits<{
  add: []
  remove: [key: number]
  'select-cost-item': [row: FormCostRow, costItemId: string]
}>()
</script>

<template>
  <div class="mb-2 flex justify-end" v-if="!readonly">
    <Button variant="outline" :icon="Plus" size="sm" @click="emit('add')">Tambah Baris</Button>
  </div>
  <div class="overflow-x-auto">
    <table class="w-full text-sm border-collapse">
      <thead>
        <tr class="bg-surface-muted text-left">
          <th class="border px-3 py-2 text-xs font-semibold text-secondary">Jenis Biaya</th>
          <th class="border px-3 py-2 text-xs font-semibold text-secondary text-right w-[160px]">Nominal</th>
          <th v-if="!readonly" class="border px-3 py-2 text-xs font-semibold text-secondary text-center w-[50px]"></th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="costs.length === 0">
          <td :colspan="readonly ? 2 : 3" class="border px-3 py-4 text-center text-subtle italic text-xs">
            {{ readonly ? 'Tidak ada rincian biaya' : 'Klik Tambah Baris untuk menambah rincian biaya' }}
          </td>
        </tr>
        <tr
          v-for="c in costs"
          :key="c._key"
          class="hover:bg-surface-muted dark:hover:bg-surface-muted/50"
        >
          <td class="border px-1 py-1">
            <SearchSelect
              v-if="!readonly"
              :model-value="c.cost_item_id ? String(c.cost_item_id) : ''"
              :options="costItemOptions"
              placeholder="Pilih jenis biaya..."
              @update:model-value="(v) => emit('select-cost-item', c, v)"
            />
            <span v-else class="block px-3">{{ c.cost_item_description || '-' }}</span>
          </td>
          <td class="border px-1 py-1">
            <Input size="sm" class="w-full text-right font-mono"
              v-if="!readonly"
              v-model.number="c.cost_amount"
              type="number"
              min="0"
              step="0.01"
              placeholder="0"
            />
            <span v-else class="block px-3 font-mono text-right">{{ formatAmount(c.cost_amount) }}</span>
          </td>
          <td v-if="!readonly" class="border px-2 py-1 text-center">
            <button aria-label="Hapus baris"
              class="rounded p-1 text-red-500 hover:bg-red-50 dark:hover:bg-red-500/15 hover:text-red-700 dark:hover:text-red-300"
              @click="emit('remove', c._key)"
            >
              <X aria-hidden="true" :size="14" />
            </button>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
