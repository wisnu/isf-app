<script setup lang="ts">
import { computed } from 'vue'

import { ASHNAF, codeWithLabel, FUND_ENTITY, fmtRp, labelOf, PAYMENT_TYPE, show } from '@/modules/finance/components/authorization/payload/display'
import { dmy } from '@/shared/utils/date'
import type { SubmissionRow } from '@/types/authorization'

// Penyaluran: tampilan setara layar input (hanya membaca payload; label dari `_display`).
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

const items = computed<Record<string, any>[]>(() => (Array.isArray(props.payload.items) ? props.payload.items : []))
const total = computed(() => items.value.reduce((s, i) => s + (Number(i.amount) || 0), 0))
const hasDistAccount = computed(() => items.value.some((i) => i.dist_item_account))
const hasCategory = computed(() => items.value.some((i) => i.distribution_category))
const colCount = computed(() => 6 + (hasDistAccount.value ? 1 : 0) + (hasCategory.value ? 1 : 0))
</script>

<template>
  <div class="max-lg:min-w-0 max-lg:break-words px-4 lg:px-6 py-5 space-y-5 text-sm">
    <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3">
      <div><dt class="text-xs text-muted">Tanggal</dt><dd class="font-semibold tabular-nums">{{ payload.actual_date ? dmy(String(payload.actual_date)) : '—' }}</dd></div>
      <div><dt class="text-xs text-muted">No. Referensi</dt><dd>{{ show(payload.reference_no) }}</dd></div>
      <div><dt class="text-xs text-muted">Jenis Bayar</dt><dd>{{ PAYMENT_TYPE[payload.payment_type] ?? show(payload.payment_type) }}</dd></div>
      <div><dt class="text-xs text-muted">Rekening Bayar</dt><dd>{{ codeWithLabel(payload, 'cash_account', payload.payment_account_no) }}</dd></div>
      <div><dt class="text-xs text-muted">Sumber Dana</dt><dd>{{ codeWithLabel(payload, 'account', payload.fund_account_no) }}</dd></div>
      <div><dt class="text-xs text-muted">Dibayarkan Kepada</dt><dd>{{ show(payload.paid_to) }}</dd></div>
      <div><dt class="text-xs text-muted">Mata Uang / Kurs</dt><dd class="tabular-nums">{{ show(payload.currency_code) }} / {{ show(payload.rate) }}</dd></div>
      <div><dt class="text-xs text-muted">Cabang Produk</dt><dd>{{ codeWithLabel(payload, 'branch', payload.product_branch_code) }}</dd></div>
      <div class="sm:col-span-2"><dt class="text-xs text-muted">Keterangan</dt><dd class="break-words">{{ show(payload.description) }}</dd></div>
    </dl>

    <div>
      <p class="text-2xs font-semibold uppercase tracking-wider text-subtle mb-2">Detail Produk Penyaluran ({{ items.length }} item)</p>
      <div class="overflow-x-auto rounded-lg border border-border">
        <table class="data-table">
          <thead>
            <tr>
              <th class="w-7">#</th>
              <th>Produk</th>
              <th>Jenis Dana</th>
              <th>Ashnaf</th>
              <th v-if="hasDistAccount">Rek. Penyaluran</th>
              <th v-if="hasCategory">Kategori</th>
              <th class="text-right">Jumlah</th>
              <th>Keterangan</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="!items.length"><td :colspan="colCount" class="text-center text-muted italic">Tidak ada item.</td></tr>
            <tr v-for="(item, i) in items" :key="i">
              <td class="text-subtle">{{ i + 1 }}</td>
              <td>
                <p class="font-medium text-foreground">{{ labelOf(payload, 'product', item.product_id) ?? item.product_name ?? `Produk #${item.product_id}` }}</p>
                <p v-if="item.account_no" class="text-subtle">{{ codeWithLabel(payload, 'account', item.account_no) }}</p>
              </td>
              <td class="text-muted">{{ item.fund_entity != null ? (FUND_ENTITY[Number(item.fund_entity)] ?? item.fund_entity) : '—' }}</td>
              <td class="text-muted">{{ Number(item.fund_entity) === 1 && item.ashnaf ? (ASHNAF[item.ashnaf] ?? item.ashnaf) : '—' }}</td>
              <td v-if="hasDistAccount" class="text-muted">{{ codeWithLabel(payload, 'account', item.dist_item_account) }}</td>
              <td v-if="hasCategory" class="text-muted">{{ show(item.distribution_category) }}</td>
              <td class="text-right font-semibold text-foreground whitespace-nowrap tabular-nums">{{ fmtRp(item.amount) }}</td>
              <td class="text-muted">{{ show(item.description) }}</td>
            </tr>
            <tr class="border-t-2 bg-surface-muted">
              <td :colspan="colCount - 2" class="text-right font-semibold text-muted">Total</td>
              <td class="text-right font-bold text-foreground whitespace-nowrap tabular-nums">{{ fmtRp(total) }}</td>
              <td />
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
