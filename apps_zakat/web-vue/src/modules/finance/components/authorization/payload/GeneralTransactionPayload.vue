<script setup lang="ts">
import { AlertTriangle } from 'lucide-vue-next'
import { computed } from 'vue'

import { ITEM_BADGES, ITEM_LABELS } from '@/modules/finance/components/general-transaction/constants'
import { codeWithLabel, fmtRp, nameMismatch, show } from '@/modules/finance/components/authorization/payload/display'
import type { DisplayNamespace } from '@/modules/finance/components/authorization/payload/display'
import { dmy } from '@/shared/utils/date'
import type { SubmissionRow } from '@/types/authorization'

// Transaksi Umum: jurnal per item_type (G/B/C/D). Hanya membaca payload.
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

interface Line {
  type: string
  ns: DisplayNamespace
  code: unknown
  clientName: unknown
  text: string
  mismatch: boolean
  item: Record<string, any>
}

function lineOf(item: Record<string, any>): Line {
  const type = String(item.item_type ?? '')
  let ns: DisplayNamespace = 'account'
  let code: unknown = item.account_code
  let clientName: unknown = item.account_name
  if (type === 'B') { ns = 'cash_account'; code = item.account_no }
  else if (type === 'C') { ns = 'account'; code = item.product_account_no; clientName = item.product_name }
  else if (type === 'D') { ns = 'account'; code = item.dist_account_no; clientName = item.dist_account_name }
  return {
    type, ns, code, clientName, item,
    text: codeWithLabel(props.payload, ns, code, clientName),
    mismatch: nameMismatch(props.payload, ns, code, clientName),
  }
}

const lines = computed<Line[]>(() => (Array.isArray(props.payload.items) ? props.payload.items : []).map(lineOf))
const sum = (m: string) => lines.value.filter((l) => l.item.mutation_type === m).reduce((s, l) => s + (Number(l.item.amount) || 0), 0)
const totalDebit = computed(() => sum('D'))
const totalCredit = computed(() => sum('C'))
const balanced = computed(() => lines.value.length > 0 && Math.abs(totalDebit.value - totalCredit.value) < 0.01)
</script>

<template>
  <div class="max-lg:min-w-0 max-lg:break-words px-4 lg:px-6 py-5 space-y-5 text-sm">
    <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3">
      <div><dt class="text-xs text-muted">Tanggal</dt><dd class="font-semibold tabular-nums">{{ payload.actual_date ? dmy(String(payload.actual_date)) : '—' }}</dd></div>
      <div><dt class="text-xs text-muted">No. Referensi</dt><dd>{{ show(payload.reference_no) }}</dd></div>
      <div class="sm:col-span-2"><dt class="text-xs text-muted">Keterangan</dt><dd class="break-words">{{ show(payload.description) }}</dd></div>
    </dl>

    <div>
      <p class="text-2xs font-semibold uppercase tracking-wider text-subtle mb-2">Detail Jurnal ({{ lines.length }} item)</p>
      <div class="overflow-x-auto rounded-lg border border-border">
        <table class="data-table">
          <thead>
            <tr>
              <th class="w-7">#</th>
              <th>Tipe</th>
              <th>Akun / Rekening</th>
              <th>Keterangan</th>
              <th class="text-right">Debit</th>
              <th class="text-right">Kredit</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="!lines.length"><td colspan="6" class="text-center text-muted italic">Tidak ada item.</td></tr>
            <tr v-for="(l, i) in lines" :key="i">
              <td class="text-subtle">{{ i + 1 }}</td>
              <td>
                <span :class="['px-1.5 py-px text-2xs font-semibold rounded', ITEM_BADGES[l.type]]">{{ ITEM_LABELS[l.type] ?? show(l.type) }}</span>
                <span v-if="l.item.is_reversal" class="ml-1 px-1.5 py-px text-2xs font-semibold rounded bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300">Reversal</span>
                <span v-if="l.item.is_correction" class="ml-1 px-1.5 py-px text-2xs font-semibold rounded bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300">Koreksi</span>
              </td>
              <td>
                <p class="font-medium text-foreground">{{ l.text }}</p>
                <p v-if="l.mismatch" class="inline-flex max-lg:min-w-0 items-center gap-1 text-2xs text-amber-600 dark:text-amber-400">
                  <AlertTriangle class="w-3 h-3" aria-hidden="true" />nama input: {{ l.clientName }}
                </p>
                <p v-if="l.type === 'D' && l.item.fund_account_no" class="text-subtle">Sumber: {{ codeWithLabel(payload, 'account', l.item.fund_account_no, l.item.fund_account_name) }}</p>
                <p v-if="l.type === 'C' && (l.item.donor_id || l.item.donor_name)" class="text-subtle">Donatur: {{ show(l.item.donor_name) }}</p>
                <p v-if="l.type === 'G' && l.item.kode_anggaran" class="text-subtle">Anggaran: {{ l.item.kode_anggaran }}{{ l.item.ket_anggaran ? ` — ${l.item.ket_anggaran}` : '' }}</p>
              </td>
              <td class="text-muted">{{ show(l.item.description) }}</td>
              <td class="text-right whitespace-nowrap tabular-nums">{{ l.item.mutation_type === 'D' ? fmtRp(l.item.amount) : '' }}</td>
              <td class="text-right whitespace-nowrap tabular-nums">{{ l.item.mutation_type === 'C' ? fmtRp(l.item.amount) : '' }}</td>
            </tr>
            <tr class="border-t-2 bg-surface-muted">
              <td colspan="4" class="text-right font-semibold text-muted">Total</td>
              <td class="text-right font-bold text-foreground whitespace-nowrap tabular-nums">{{ fmtRp(totalDebit) }}</td>
              <td class="text-right font-bold text-foreground whitespace-nowrap tabular-nums">{{ fmtRp(totalCredit) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="mt-2">
        <span
          v-if="balanced"
          class="px-1.5 py-px text-2xs font-semibold rounded bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300"
        >Seimbang</span>
        <span
          v-else
          class="px-1.5 py-px text-2xs font-semibold rounded bg-red-100 dark:bg-red-500/20 text-red-700 dark:text-red-300"
        >Tidak seimbang (selisih {{ fmtRp(Math.abs(totalDebit - totalCredit)) }})</span>
      </p>
    </div>
  </div>
</template>
