<script setup lang="ts">
import { AlertTriangle } from 'lucide-vue-next'
import { computed } from 'vue'

import { codeWithLabel, FUND_ENTITY, fmtRp, labelOf, nameMismatch, PAYMENT_TYPE, show } from '@/modules/finance/components/authorization/payload/display'
import { dmy } from '@/shared/utils/date'
import type { SubmissionRow } from '@/types/authorization'

// Penghimpunan: tampilan setara layar input (hanya membaca payload; label dari `_display`).
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

const items = computed<Record<string, any>[]>(() => (Array.isArray(props.payload.items) ? props.payload.items : []))
const total = computed(() => items.value.reduce((s, i) => s + (Number(i.amount) || 0), 0))
const hasAmil = computed(() => items.value.some((i) => Number(i.percentage_of_amil) > 0))

const donorText = computed(() => {
  const p = props.payload
  const label = labelOf(p, 'donor', p.donor_id)
  const name = label ?? p.donor_name
  return [p.donor_no, name].filter(Boolean).join(' — ') || (p.donor_id ? `#${p.donor_id}` : '—')
})
const donorMismatch = computed(() => nameMismatch(props.payload, 'donor', props.payload.donor_id, props.payload.donor_name))
</script>

<template>
  <div class="max-lg:min-w-0 max-lg:break-words px-4 lg:px-6 py-5 space-y-5 text-sm">
    <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3">
      <div><dt class="text-xs text-muted">Tanggal</dt><dd class="font-semibold tabular-nums">{{ payload.actual_date ? dmy(String(payload.actual_date)) : '—' }}</dd></div>
      <div><dt class="text-xs text-muted">No. Referensi</dt><dd>{{ show(payload.reference_no) }}</dd></div>
      <div><dt class="text-xs text-muted">Jenis Bayar</dt><dd>{{ PAYMENT_TYPE[payload.payment_type] ?? show(payload.payment_type) }}</dd></div>
      <div>
        <dt class="text-xs text-muted">Rekening</dt>
        <dd>{{ codeWithLabel(payload, 'cash_account', payload.payment_account_no) }}</dd>
      </div>
      <div>
        <dt class="text-xs text-muted">Donatur</dt>
        <dd>
          {{ donorText }}
          <span v-if="donorMismatch" class="ml-1 inline-flex items-center gap-1 text-2xs text-amber-600 dark:text-amber-400">
            <AlertTriangle class="w-3 h-3" aria-hidden="true" />nama input: {{ payload.donor_name }}
          </span>
        </dd>
      </div>
      <div><dt class="text-xs text-muted">Disetor Oleh</dt><dd>{{ show(payload.paid_to) }}</dd></div>
      <div><dt class="text-xs text-muted">Mata Uang / Kurs</dt><dd class="tabular-nums">{{ show(payload.currency_code) }} / {{ show(payload.rate) }}</dd></div>
      <div><dt class="text-xs text-muted">Cabang Produk</dt><dd>{{ codeWithLabel(payload, 'branch', payload.product_branch_code) }}</dd></div>
      <div class="sm:col-span-2"><dt class="text-xs text-muted">Keterangan</dt><dd class="break-words">{{ show(payload.description) }}</dd></div>
    </dl>

    <div>
      <p class="text-2xs font-semibold uppercase tracking-wider text-subtle mb-2">Detail Produk Dana ({{ items.length }} item)</p>
      <div class="overflow-x-auto rounded-lg border border-border">
        <table class="data-table">
          <thead>
            <tr>
              <th class="w-7">#</th>
              <th>Produk</th>
              <th>Jenis Dana</th>
              <th v-if="hasAmil" class="text-right">% Amil</th>
              <th class="text-right">Jumlah</th>
              <th>Keterangan</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="!items.length"><td colspan="6" class="text-center text-muted italic">Tidak ada item.</td></tr>
            <tr v-for="(item, i) in items" :key="i">
              <td class="text-subtle">{{ i + 1 }}</td>
              <td>
                <p class="font-medium text-foreground">{{ labelOf(payload, 'product', item.product_id) ?? item.product_name ?? `Produk #${item.product_id}` }}</p>
                <p v-if="item.account_no" class="text-subtle">{{ codeWithLabel(payload, 'account', item.account_no) }}</p>
              </td>
              <td class="text-muted">{{ item.fund_entity != null ? (FUND_ENTITY[Number(item.fund_entity)] ?? item.fund_entity) : '—' }}</td>
              <td v-if="hasAmil" class="text-right text-muted tabular-nums">{{ Number(item.percentage_of_amil) > 0 ? item.percentage_of_amil + '%' : '—' }}</td>
              <td class="text-right font-semibold text-foreground whitespace-nowrap tabular-nums">{{ fmtRp(item.amount) }}</td>
              <td class="text-muted">{{ show(item.description) }}</td>
            </tr>
            <tr class="border-t-2 bg-surface-muted">
              <td :colspan="hasAmil ? 4 : 3" class="text-right font-semibold text-muted">Total</td>
              <td class="text-right font-bold text-foreground whitespace-nowrap tabular-nums">{{ fmtRp(total) }}</td>
              <td />
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
