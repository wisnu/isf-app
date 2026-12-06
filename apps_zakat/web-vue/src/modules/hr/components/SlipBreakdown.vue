<script setup lang="ts">
import { rupiah, type SlipItem, type SlipTotals } from '../types/payroll'

// Rincian slip (read-only): pendapatan, potongan, total. Semua teks di-escape oleh interpolasi Vue.
defineProps<{ incomeItems: SlipItem[]; deductionItems: SlipItem[]; totals: SlipTotals }>()
</script>

<template>
  <div class="space-y-3">
    <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
      <section aria-label="Pendapatan" class="rounded border border-border">
        <h4 class="px-3 py-1.5 border-b border-border text-2xs font-semibold uppercase tracking-wide text-muted">Pendapatan</h4>
        <ul class="divide-y divide-border">
          <li v-if="!incomeItems.length" class="px-3 py-2 text-xs text-muted italic">Tidak ada komponen.</li>
          <li v-for="it in incomeItems" :key="`i-${it.salary_item_scheme_id}`" class="px-3 py-1 text-xs flex justify-between gap-3">
            <span>{{ it.item_name }}</span>
            <span class="tabular-nums">{{ rupiah(it.item_value) }}</span>
          </li>
          <li class="px-3 py-1.5 text-xs flex justify-between gap-3 font-semibold bg-surface-muted">
            <span>Total Pendapatan</span><span class="tabular-nums">{{ rupiah(totals.gross_total) }}</span>
          </li>
        </ul>
      </section>
      <section aria-label="Potongan" class="rounded border border-border">
        <h4 class="px-3 py-1.5 border-b border-border text-2xs font-semibold uppercase tracking-wide text-muted">Potongan</h4>
        <ul class="divide-y divide-border">
          <li v-if="!deductionItems.length" class="px-3 py-2 text-xs text-muted italic">Tidak ada komponen.</li>
          <li v-for="it in deductionItems" :key="`d-${it.salary_item_scheme_id}`" class="px-3 py-1 text-xs flex justify-between gap-3">
            <span>{{ it.item_name }}</span>
            <span class="tabular-nums">{{ rupiah(it.item_value) }}</span>
          </li>
          <li class="px-3 py-1.5 text-xs flex justify-between gap-3 font-semibold bg-surface-muted">
            <span>Total Potongan</span><span class="tabular-nums">{{ rupiah(totals.deduction_total) }}</span>
          </li>
        </ul>
      </section>
    </div>
    <div class="rounded border border-border bg-surface-muted px-3 py-2 flex justify-between items-center">
      <span class="text-xs font-semibold uppercase tracking-wide text-muted">Gaji Bersih</span>
      <span class="text-sm font-bold tabular-nums text-foreground" data-testid="net-salary">{{ rupiah(totals.net_salary) }}</span>
    </div>
  </div>
</template>
