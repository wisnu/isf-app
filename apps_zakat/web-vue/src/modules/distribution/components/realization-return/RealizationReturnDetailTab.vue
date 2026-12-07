<script setup lang="ts">
import Input from '@/shared/components/Input.vue'

import { formatAmount } from './helpers'
import type { FormDetailRow } from './types'

// Tab "Detail Realisasi": grid nominal pengembalian per detail realisasi.
defineProps<{
  details: FormDetailRow[]
  readonly: boolean
}>()
</script>

<template>
  <div class="overflow-x-auto">
    <table class="data-table border-collapse">
      <thead>
        <tr class="bg-surface-muted text-left">
          <th class="border">Program</th>
          <th class="border">Sumber Dana</th>
          <th class="border text-right">Nominal Realisasi</th>
          <th class="border text-right w-[160px]">
            Nominal Pengembalian <span v-if="!readonly" class="text-red-500">*</span>
          </th>
          <th class="border">Keterangan</th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="details.length === 0">
          <td colspan="5" class="border py-4 text-center text-subtle italic">
            Memuat detail...
          </td>
        </tr>
        <tr
          v-for="d in details"
          :key="d.realization_detail_id"
        >
          <td class="border">{{ d.mustahiq_product_name || '-' }}</td>
          <td class="border">{{ d.account_name || d.account_no || '-' }}</td>
          <td class="border text-right font-mono">{{ formatAmount(d.realization_amount) }}</td>
          <td class="border">
            <Input size="sm" class="w-full text-right font-mono"
              v-if="!readonly"
              v-model.number="d.return_amount"
              type="number"
              min="0"
              :max="d.realization_amount"
              step="0.01"
              placeholder="0"
            />
            <span v-else class="block px-3 font-mono text-right">{{ formatAmount(d.return_amount) }}</span>
          </td>
          <td class="border">
            <Input size="sm" class="w-full"
              v-if="!readonly"
              v-model="d.detail_description"
              type="text"
              placeholder="Keterangan..."
            />
            <span v-else class="block px-3">{{ d.detail_description || '-' }}</span>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
