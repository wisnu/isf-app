<script setup lang="ts">
import { AlertTriangle } from 'lucide-vue-next'
import { computed } from 'vue'

import { codeWithLabel, fmtRp, labelOf, nameMismatch, show } from '@/modules/finance/components/authorization/payload/display'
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
const amountDiffers = computed(
  () => isReturn.value && props.payload.ref_amount != null && Number(props.payload.ref_amount) !== Number(props.payload.amount),
)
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
        <div>
          <dt class="text-xs text-muted">Nominal dikembalikan</dt>
          <dd class="font-semibold tabular-nums">
            {{ fmtRp(payload.amount) }}
            <span v-if="amountDiffers" class="ml-1 inline-flex items-center gap-1 text-2xs font-normal text-amber-700 dark:text-amber-300">
              <AlertTriangle class="w-3 h-3" aria-hidden="true" />berbeda dari nominal awal
            </span>
          </dd>
        </div>
        <div><dt class="text-xs text-muted">Dibayar oleh</dt><dd>{{ payload.paid_to ? payload.paid_to : show(payload.employee_name) }}</dd></div>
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
  </div>
</template>
