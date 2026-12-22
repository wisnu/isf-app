<script setup lang="ts">
import { AlertTriangle } from 'lucide-vue-next'
import { computed } from 'vue'

import { codeWithLabel, fmtRp, labelOf, nameMismatch, show } from '@/modules/finance/components/authorization/payload/display'
import { dmy } from '@/shared/utils/date'
import type { SubmissionRow } from '@/types/authorization'

// Piutang karyawan/non-karyawan: Pinjam (EAR) atau Bayar (PEAR). Hanya membaca `payload`.
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

const isLoan = computed(() => props.payload.transaction_type === 'P')
const debtorType = computed(() => (props.payload.debtor_type === 'E' ? 'Karyawan' : props.payload.debtor_type === 'X' ? 'Non-karyawan' : show(props.payload.debtor_type)))
const debtorName = computed(() => labelOf(props.payload, 'debtor', props.payload.debtor_id) ?? props.payload.debtor_name)
const debtorMismatch = computed(() => nameMismatch(props.payload, 'debtor', props.payload.debtor_id, props.payload.debtor_name))
const viaCash = computed(() => props.payload.channel_type === 'C')
</script>

<template>
  <div class="max-lg:min-w-0 max-lg:break-words px-4 lg:px-6 py-4 space-y-3 text-sm">
    <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
      <div>
        <dt class="text-xs text-muted">Jenis transaksi</dt>
        <dd>
          <span
            class="px-1.5 py-px text-2xs font-semibold rounded"
            :class="isLoan ? 'bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300' : 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'"
          >{{ isLoan ? 'Pinjam (EAR)' : payload.transaction_type === 'B' ? 'Bayar (PEAR)' : show(payload.transaction_type) }}</span>
        </dd>
      </div>
      <div><dt class="text-xs text-muted">Tanggal</dt><dd class="tabular-nums">{{ payload.actual_date ? dmy(String(payload.actual_date)) : '—' }}</dd></div>
      <div>
        <dt class="text-xs text-muted">Debitur</dt>
        <dd>
          <span class="font-semibold">{{ show(debtorName) }}</span>
          <span class="text-muted"> · {{ show(payload.debtor_code) }} · {{ debtorType }}</span>
          <span v-if="debtorMismatch" class="ml-1 inline-flex items-center gap-1 text-2xs text-amber-700 dark:text-amber-300">
            <AlertTriangle class="w-3 h-3" aria-hidden="true" />nama input: {{ payload.debtor_name }}
          </span>
        </dd>
      </div>
      <div><dt class="text-xs text-muted">Jumlah</dt><dd class="font-semibold tabular-nums">{{ fmtRp(payload.amount) }}</dd></div>
      <div>
        <dt class="text-xs text-muted">{{ isLoan ? 'Dibayar dari' : 'Diterima ke' }} ({{ viaCash ? 'Kas/Bank' : 'Rekening GL' }})</dt>
        <dd>
          {{ viaCash ? codeWithLabel(payload, 'cash_account', payload.cash_account_no) : codeWithLabel(payload, 'account', payload.gl_account_code) }}
        </dd>
      </div>
      <div><dt class="text-xs text-muted">Kasir</dt><dd>{{ show(payload.casher) }}</dd></div>
      <div><dt class="text-xs text-muted">No. referensi</dt><dd>{{ show(payload.reference_no) }}</dd></div>
      <div><dt class="text-xs text-muted">Keterangan</dt><dd>{{ show(payload.description) }}</dd></div>
      <div v-if="payload.original_transaction_id">
        <dt class="text-xs text-muted">Transaksi asal (revisi)</dt>
        <dd class="tabular-nums">#{{ payload.original_transaction_id }}</dd>
      </div>
    </dl>
  </div>
</template>
