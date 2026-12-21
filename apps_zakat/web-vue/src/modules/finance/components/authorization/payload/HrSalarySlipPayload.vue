<script setup lang="ts">
import { computed } from 'vue'

import type { SubmissionRow } from '@/types/authorization'

import { monthName, rupiah } from '@/modules/hr/types/payroll'

// Renderer payload `hr_salary_slip` (action create). Item & total = hasil hitung ulang server (kanonik).
// Teks ter-escape (tanpa v-html). Nominal gaji = PII: komponen ini hanya dirender pada detail yang sudah di-gate server.
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

const items = computed<Record<string, any>[]>(() => (Array.isArray(props.payload.items) ? props.payload.items : []))
const income = computed(() => items.value.filter((i) => i.direction === 'M' || i.direction === 'M;P'))
const deduction = computed(() => items.value.filter((i) => i.direction === 'P' || i.direction === 'M;P'))
const totals = computed<Record<string, any>>(() => (props.payload.totals ?? {}) as Record<string, any>)
</script>

<template>
  <div class="max-lg:min-w-0 max-lg:break-words max-lg:px-4 space-y-3">
    <div class="rounded border border-border bg-surface-muted px-3 py-2 text-xs">
      <span class="font-semibold">Slip gaji baru</span>
      · NIP <span class="font-mono">{{ payload.employee_id }}</span>
      · {{ monthName(Number(payload.month_period)) }} {{ payload.year_period }}
    </div>
    <p v-if="payload.description" class="text-xs text-secondary">{{ payload.description }}</p>

    <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
      <div class="rounded border border-border">
        <p class="px-3 py-1.5 border-b border-border text-2xs font-semibold uppercase tracking-wide text-muted">Pendapatan</p>
        <ul class="divide-y divide-border">
          <li v-if="!income.length" class="px-3 py-1 text-xs text-muted italic">—</li>
          <li v-for="(it, i) in income" :key="`i-${i}`" class="px-3 py-1 text-xs flex justify-between gap-3">
            <span class="max-lg:min-w-0">{{ it.item_name }}</span><span class="tabular-nums">{{ rupiah(it.item_value) }}</span>
          </li>
        </ul>
      </div>
      <div class="rounded border border-border">
        <p class="px-3 py-1.5 border-b border-border text-2xs font-semibold uppercase tracking-wide text-muted">Potongan</p>
        <ul class="divide-y divide-border">
          <li v-if="!deduction.length" class="px-3 py-1 text-xs text-muted italic">—</li>
          <li v-for="(it, i) in deduction" :key="`d-${i}`" class="px-3 py-1 text-xs flex justify-between gap-3">
            <span class="max-lg:min-w-0">{{ it.item_name }}</span><span class="tabular-nums">{{ rupiah(it.item_value) }}</span>
          </li>
        </ul>
      </div>
    </div>

    <dl class="rounded border border-border divide-y divide-border">
      <div class="px-3 py-1 text-xs flex justify-between"><dt>Total Pendapatan</dt><dd class="tabular-nums">{{ rupiah(totals.gross_total) }}</dd></div>
      <div class="px-3 py-1 text-xs flex justify-between"><dt>Total Potongan</dt><dd class="tabular-nums">{{ rupiah(totals.deduction_total) }}</dd></div>
      <div class="px-3 py-1.5 text-xs flex justify-between font-semibold bg-surface-muted"><dt>Gaji Bersih</dt><dd class="tabular-nums">{{ rupiah(totals.net_salary) }}</dd></div>
    </dl>
  </div>
</template>
