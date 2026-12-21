<script setup lang="ts">
import { ArrowRight } from 'lucide-vue-next'

import { codeWithLabel, fmtRp, show } from '@/modules/finance/components/authorization/payload/display'
import { dmy } from '@/shared/utils/date'
import type { SubmissionRow } from '@/types/authorization'

// Transfer antar rekening kas/bank. Hanya membaca `payload` (tanpa API).
defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()
</script>

<template>
  <div class="max-lg:min-w-0 max-lg:break-words px-4 lg:px-6 py-4 space-y-4 text-sm">
    <div class="grid grid-cols-1 sm:grid-cols-[1fr_auto_1fr] items-center gap-3">
      <div class="max-lg:min-w-0 rounded-lg border border-border bg-surface-muted px-3 py-2">
        <div class="text-xs text-muted">Rekening asal</div>
        <div class="font-semibold">{{ codeWithLabel(payload, 'cash_account', payload.source_account_no) }}</div>
      </div>
      <ArrowRight class="w-4 h-4 text-muted hidden sm:block" aria-hidden="true" />
      <div class="max-lg:min-w-0 rounded-lg border border-border bg-surface-muted px-3 py-2">
        <div class="text-xs text-muted">Rekening tujuan</div>
        <div class="font-semibold">{{ codeWithLabel(payload, 'cash_account', payload.dest_account_no) }}</div>
      </div>
    </div>
    <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
      <div><dt class="text-xs text-muted">Jumlah</dt><dd class="font-semibold tabular-nums">{{ fmtRp(payload.amount) }}</dd></div>
      <div><dt class="text-xs text-muted">Tanggal</dt><dd class="tabular-nums">{{ payload.actual_date ? dmy(String(payload.actual_date)) : '—' }}</dd></div>
      <div><dt class="text-xs text-muted">No. referensi</dt><dd>{{ show(payload.reference_no) }}</dd></div>
      <div><dt class="text-xs text-muted">Keterangan</dt><dd>{{ show(payload.description) }}</dd></div>
    </dl>
  </div>
</template>
