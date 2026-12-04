<script setup lang="ts">
import { Search } from 'lucide-vue-next'

import Button from '@/shared/components/Button.vue'
import { dmy } from '@/shared/utils/date'

import { formatAmount } from './helpers'
import type { ReturnFormState } from './types'

// Panel "Data Realisasi" (pemilih realisasi) + ringkasan total pencairan/pengembalian/biaya.
defineProps<{
  form: ReturnFormState
  readonly: boolean
  totalReturn: number
  totalCost: number
  totalBalance: number
  balanceOk: boolean
}>()

const emit = defineEmits<{ 'pick-realization': [] }>()
</script>

<template>
  <!-- Realization selector -->
  <div class="col-span-2 rounded-md border border-dashed border-border-strong bg-surface-muted p-3 dark:bg-surface-muted/50">
    <div class="flex items-center justify-between mb-2">
      <span class="text-xs font-semibold text-secondary">Data Realisasi</span>
      <Button
        v-if="!readonly"
        variant="outline"
        :icon="Search"
        size="sm"
        @click="emit('pick-realization')"
      >
        Pilih Realisasi
      </Button>
    </div>
    <div v-if="!form.realization_id" class="text-xs text-subtle italic">
      Belum dipilih — klik Pilih Realisasi
    </div>
    <div v-else class="grid grid-cols-3 gap-3 text-sm">
      <div class="flex flex-col gap-1">
        <span class="text-xs text-muted">No Memo</span>
        <span class="font-medium">{{ form.memo_number || '-' }}</span>
      </div>
      <div class="flex flex-col gap-1">
        <span class="text-xs text-muted">Tgl Realisasi</span>
        <span>{{ dmy(form.realization_date) || '-' }}</span>
      </div>
      <div class="flex flex-col gap-1">
        <span class="text-xs text-muted">Total Pencairan</span>
        <span class="font-mono font-semibold">{{ formatAmount(form.total_realization) }}</span>
      </div>
      <div class="col-span-3 flex flex-col gap-1">
        <span class="text-xs text-muted">Keterangan Realisasi</span>
        <span class="text-foreground dark:text-secondary">{{ form.realization_description || '-' }}</span>
      </div>
    </div>
  </div>

  <!-- Summary totals -->
  <div
    v-if="form.realization_id"
    class="col-span-2 grid grid-cols-3 gap-3 rounded-md border px-4 py-3 text-sm"
    :class="balanceOk ? 'border-emerald-200 bg-emerald-50 dark:border-emerald-700 dark:bg-emerald-900/20' : 'border-amber-300 bg-amber-50 dark:border-amber-600 dark:bg-amber-900/20'"
  >
    <div class="flex flex-col gap-1">
      <span class="text-xs text-muted">Total Pencairan</span>
      <span class="font-mono font-semibold">{{ formatAmount(form.total_realization) }}</span>
    </div>
    <div class="flex flex-col gap-1">
      <span class="text-xs text-muted">Total Pengembalian</span>
      <span class="font-mono font-semibold text-emerald-700 dark:text-emerald-400">{{ formatAmount(totalReturn) }}</span>
    </div>
    <div class="flex flex-col gap-1">
      <span class="text-xs text-muted">Total Biaya</span>
      <span class="font-mono font-semibold text-blue-700 dark:text-blue-400">{{ formatAmount(totalCost) }}</span>
    </div>
    <div v-if="!balanceOk" class="col-span-3 text-xs text-amber-700 dark:text-amber-400">
      ⚠ Total pengembalian + total biaya ({{ formatAmount(totalBalance) }}) belum sama dengan total pencairan ({{ formatAmount(form.total_realization) }})
    </div>
  </div>
</template>
