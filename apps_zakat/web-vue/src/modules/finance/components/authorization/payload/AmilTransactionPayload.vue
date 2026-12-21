<script setup lang="ts">
import { AlertTriangle } from 'lucide-vue-next'
import { computed } from 'vue'

import { codeWithLabel, fmtRp, labelOf, nameMismatch, PAYMENT_TYPE, show } from '@/modules/finance/components/authorization/payload/display'
import { dmy } from '@/shared/utils/date'
import type { SubmissionRow } from '@/types/authorization'

// Penerimaan (`amil_income`) & pengeluaran (`amil_expense`) amil. Hanya membaca `payload`.
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

const isIncome = computed(() => props.submission.entity_type === 'amil_income')
const items = computed<Record<string, any>[]>(() => (Array.isArray(props.payload.items) ? props.payload.items : []))
const paymentAccount = computed(() => {
  const p = props.payload
  const no = p.payment_type === 'B' ? p.bank_account_no : p.payment_type === 'K' ? p.petty_cash_account_no : null
  return no ? codeWithLabel(p, 'cash_account', no) : '—'
})
const eq = (it: Record<string, any>) => Number(it.ekuivalen_amount ?? Number(it.amount) * Number(it.rate ?? 1))
const total = computed(() => items.value.reduce((s, it) => s + eq(it), 0))
const isForeign = (it: Record<string, any>) => !!it.currency_code && it.currency_code !== 'IDR'
const accountMismatch = (it: Record<string, any>) => nameMismatch(props.payload, 'account', it.account_code, it.account_name)
const accountLabel = (it: Record<string, any>) => codeWithLabel(props.payload, 'account', it.account_code, it.account_name)
const sourceCash = (it: Record<string, any>) => (it.cash_account_no ? codeWithLabel(props.payload, 'cash_account', it.cash_account_no, it.cash_account_name) : null)
const sourceFund = (it: Record<string, any>) => {
  if (!it.fund_account_no) return null
  return codeWithLabel(props.payload, 'account', it.fund_account_no, it.fund_product_name)
}
const budget = (it: Record<string, any>) => {
  if (!it.budget_id && !it.budget_code) return null
  const server = labelOf(props.payload, 'budget', it.budget_id)
  return server ?? ([it.budget_code, it.budget_owner].filter(Boolean).join(' — ') || String(it.budget_id))
}
</script>

<template>
  <div class="max-lg:min-w-0 max-lg:break-words px-4 lg:px-6 py-4 space-y-4 text-sm">
    <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
      <div><dt class="text-xs text-muted">Tanggal</dt><dd class="tabular-nums">{{ payload.actual_date ? dmy(String(payload.actual_date)) : '—' }}</dd></div>
      <div><dt class="text-xs text-muted">Jenis bayar</dt><dd>{{ PAYMENT_TYPE[String(payload.payment_type)] ?? show(payload.payment_type) }}</dd></div>
      <div><dt class="text-xs text-muted">Rekening {{ payload.payment_type === 'B' ? 'bank' : 'kas' }}</dt><dd>{{ paymentAccount }}</dd></div>
      <div><dt class="text-xs text-muted">No. referensi</dt><dd>{{ show(payload.reference_no) }}</dd></div>
      <div><dt class="text-xs text-muted">{{ isIncome ? 'Diterima dari' : 'Dibayar kepada' }}</dt><dd>{{ show(isIncome ? payload.received_from : payload.paid_to) }}</dd></div>
      <div><dt class="text-xs text-muted">{{ isIncome ? 'Dibayar kepada' : 'Diterima oleh' }}</dt><dd>{{ show(isIncome ? payload.paid_to : payload.received_from) }}</dd></div>
      <div class="sm:col-span-2"><dt class="text-xs text-muted">Keterangan</dt><dd>{{ show(payload.description) }}</dd></div>
    </dl>

    <div class="rounded-xl border border-border overflow-hidden">
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border">
            <tr>
              <th class="px-3 py-2 text-left font-medium">Akun</th>
              <th class="px-3 py-2 text-left font-medium">Keterangan</th>
              <th class="px-3 py-2 text-right font-medium">Jumlah</th>
              <th class="px-3 py-2 text-right font-medium">Ekuivalen</th>
              <th v-if="isIncome" class="px-3 py-2 text-left font-medium">Sumber dana</th>
              <th class="px-3 py-2 text-left font-medium">Anggaran</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="!items.length"><td :colspan="isIncome ? 6 : 5" class="px-3 py-8 text-center text-muted text-xs italic">Tidak ada item.</td></tr>
            <tr v-for="(it, i) in items" :key="i" class="align-top">
              <td class="px-3 py-1 text-xs">
                {{ accountLabel(it) }}
                <div v-if="accountMismatch(it)" class="inline-flex max-lg:min-w-0 items-center gap-1 text-2xs text-amber-700 dark:text-amber-300">
                  <AlertTriangle class="w-3 h-3" aria-hidden="true" />nama input: {{ it.account_name }}
                </div>
              </td>
              <td class="px-3 py-1 text-xs">{{ show(it.description) }}</td>
              <td class="px-3 py-1 text-xs text-right tabular-nums">
                {{ isForeign(it) ? `${it.currency_code} ${it.amount}` : fmtRp(it.amount) }}
                <div v-if="isForeign(it)" class="text-2xs text-muted">kurs {{ it.rate }}</div>
              </td>
              <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmtRp(eq(it)) }}</td>
              <td v-if="isIncome" class="px-3 py-1 text-xs">
                <div v-if="sourceCash(it)">{{ sourceCash(it) }}</div>
                <div v-if="sourceFund(it)" class="text-muted">{{ sourceFund(it) }}</div>
                <template v-if="!sourceCash(it) && !sourceFund(it)">—</template>
              </td>
              <td class="px-3 py-1 text-xs">{{ show(budget(it)) }}</td>
            </tr>
          </tbody>
          <tfoot v-if="items.length" class="border-t border-border">
            <tr>
              <td :colspan="3" class="px-3 py-2 text-xs font-semibold text-right">Total</td>
              <td class="px-3 py-2 text-xs font-semibold text-right tabular-nums">{{ fmtRp(total) }}</td>
              <td :colspan="isIncome ? 2 : 1" />
            </tr>
          </tfoot>
        </table>
      </div>
    </div>
  </div>
</template>
