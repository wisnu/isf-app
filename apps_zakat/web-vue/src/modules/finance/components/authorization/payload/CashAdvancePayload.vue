<script setup lang="ts">
import { AlertTriangle } from 'lucide-vue-next'
import { computed } from 'vue'

import { ASHNAF, FUND_ENTITY, codeWithLabel, fmtRp, labelOf, nameMismatch, show } from '@/modules/finance/components/authorization/payload/display'
import { dmy } from '@/shared/utils/date'
import type { SubmissionRow } from '@/types/authorization'

// Uang muka penyerahan (`uang_muka`) & pengembalian (`uang_muka_pengembalian`). Hanya membaca `payload`.
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

const isReturn = computed(() => props.submission.entity_type === 'uang_muka_pengembalian')
const employee = computed(() => {
  const id = props.payload.employee_id
  const name = labelOf(props.payload, 'employee', id) ?? props.payload.employee_name
  return name ? String(name) : id ? `#${id}` : '—'
})
const employeeMismatch = computed(() => nameMismatch(props.payload, 'employee', props.payload.employee_id, props.payload.employee_name))
const hasBudget = computed(() => Number(props.payload.budget_id) > 0)
const hasMemo = computed(() => Number(props.payload.real_memo_id) > 0)
interface ReturnItem {
  item_type?: string
  amount?: number
  description?: string
  product_account_no?: string
  product_account_name?: string
  gl_code?: string
  gl_name?: string
  ashnaf?: string
  fund_entity?: number
}
const returnItems = computed<ReturnItem[]>(() => (Array.isArray(props.payload.items) ? props.payload.items : []))
const itemTarget = (it: ReturnItem): string => {
  if (it.item_type === 'G') {
    const name = labelOf(props.payload, 'account', it.gl_code) ?? it.gl_name
    return it.gl_code ? (name ? `${it.gl_code} — ${name}` : it.gl_code) : '—'
  }
  const name = labelOf(props.payload, 'account', it.product_account_no) ?? it.product_account_name
  return it.product_account_no ? (name ? `${it.product_account_no} — ${name}` : it.product_account_no) : '—'
}
const ashnafText = (it: ReturnItem): string => (it.item_type === 'G' ? '—' : (ASHNAF[it.ashnaf ?? ''] ?? (it.ashnaf === 'L' ? 'Lainnya' : show(it.ashnaf))))
</script>

<template>
  <div class="max-lg:min-w-0 max-lg:break-words px-4 lg:px-6 py-4 space-y-3 text-sm">
    <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
      <div><dt class="text-xs text-muted">Tanggal</dt><dd class="tabular-nums">{{ payload.actual_date ? dmy(String(payload.actual_date)) : '—' }}</dd></div>
      <div>
        <dt class="text-xs text-muted">Karyawan</dt>
        <dd>
          {{ employee }}
          <span v-if="employeeMismatch" class="ml-1 inline-flex items-center gap-1 text-2xs text-amber-700 dark:text-amber-300">
            <AlertTriangle class="w-3 h-3" aria-hidden="true" />nama input: {{ payload.employee_name }}
          </span>
        </dd>
      </div>
      <div>
        <dt class="text-xs text-muted">{{ isReturn ? 'Rekening kas/bank (dana kembali ke)' : 'Rekening kas/bank' }}</dt>
        <dd>{{ codeWithLabel(payload, 'cash_account', payload.cash_account_no) }}</dd>
      </div>

      <template v-if="isReturn">
        <div><dt class="text-xs text-muted">No. transaksi penyerahan</dt><dd class="font-semibold">{{ show(payload.ref_transaction_no) }}</dd></div>
        <div><dt class="text-xs text-muted">Nominal penyerahan awal</dt><dd class="tabular-nums">{{ fmtRp(payload.ref_amount) }}</dd></div>
        <div><dt class="text-xs text-muted">Total penyaluran</dt><dd class="tabular-nums">{{ fmtRp(payload.total_amount) }}</dd></div>
        <div><dt class="text-xs text-muted">Nominal dikembalikan ke kas</dt><dd class="font-semibold tabular-nums">{{ fmtRp(payload.amount) }}</dd></div>
        <div v-if="payload.fund_account_no">
          <dt class="text-xs text-muted">Sumber dana</dt>
          <dd>{{ codeWithLabel(payload, 'account', payload.fund_account_no) }}</dd>
        </div>
        <div><dt class="text-xs text-muted">Diterima oleh</dt><dd>{{ payload.paid_to ? payload.paid_to : show(payload.employee_name) }}</dd></div>
      </template>
      <template v-else>
        <div><dt class="text-xs text-muted">Jumlah</dt><dd class="font-semibold tabular-nums">{{ fmtRp(payload.amount) }}</dd></div>
        <div><dt class="text-xs text-muted">Anggaran</dt><dd>{{ hasBudget ? codeWithLabel(payload, 'budget', payload.budget_id) : '—' }}</dd></div>
        <div><dt class="text-xs text-muted">Memo realisasi</dt><dd>{{ hasMemo ? payload.real_memo_id : '—' }}</dd></div>
        <div><dt class="text-xs text-muted">Diterima oleh</dt><dd>{{ show(payload.received_from) }}</dd></div>
      </template>

      <div><dt class="text-xs text-muted">No. referensi</dt><dd>{{ show(payload.reference_no) }}</dd></div>
      <div><dt class="text-xs text-muted">Keterangan</dt><dd>{{ show(payload.description) }}</dd></div>
    </dl>

    <div v-if="isReturn && returnItems.length" class="overflow-x-auto rounded border border-border">
      <table class="w-full text-xs">
        <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border">
          <tr>
            <th class="px-3 py-2 text-left font-medium">Tipe</th>
            <th class="px-3 py-2 text-left font-medium">Produk / Kode GL</th>
            <th class="px-3 py-2 text-left font-medium">Ashnaf</th>
            <th class="px-3 py-2 text-left font-medium">Jenis Dana</th>
            <th class="px-3 py-2 text-right font-medium">Nilai</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-border">
          <tr v-for="(it, i) in returnItems" :key="i">
            <td class="px-3 py-1">{{ it.item_type === 'G' ? 'Amil' : 'Penyaluran' }}</td>
            <td class="px-3 py-1">{{ itemTarget(it) }}</td>
            <td class="px-3 py-1">{{ ashnafText(it) }}</td>
            <td class="px-3 py-1">{{ it.item_type === 'G' ? '—' : (FUND_ENTITY[Number(it.fund_entity)] ?? show(it.fund_entity)) }}</td>
            <td class="px-3 py-1 text-right tabular-nums">{{ fmtRp(it.amount) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
