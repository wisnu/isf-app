<script setup lang="ts">
import { computed } from 'vue'

import { codeWithLabel, fmtRp, getBefore, show } from '@/modules/finance/components/authorization/payload/display'
import { dmy } from '@/shared/utils/date'
import type { SubmissionRow } from '@/types/authorization'

// Hapus/rollback batch Upload ZIS Multi Bank (`zis_multi_bank_delete`). Status & identitas batch dari server.
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

type Rec = Record<string, any>
const before = computed<Rec>(() => (getBefore(props.payload) as Rec | null) ?? {})
const hasBefore = computed(() => Object.keys(before.value).length > 0)
const AUTH_STATUS: Record<string, string> = { A: 'Sudah diotorisasi', P: 'Menunggu otorisasi', Q: 'Diproses', F: 'Gagal' }
const total = computed(() => before.value.total_amount ?? props.payload.total_amount)
const rows = computed(() => before.value.total_rows ?? props.payload.total_rows)
</script>

<template>
  <div class="max-lg:min-w-0 max-lg:break-words px-4 lg:px-6 py-4 space-y-3 text-sm">
    <p class="text-xs text-red-600 dark:text-red-400">Batch upload berikut akan dihapus (rollback) bila disetujui:</p>
    <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
      <div><dt class="text-xs text-muted">ID Batch</dt><dd class="tabular-nums">#{{ show(payload.batch_id) }}</dd></div>
      <div><dt class="text-xs text-muted">File</dt><dd class="break-words">{{ show(before.filename ?? payload.filename) }}</dd></div>
      <div class="sm:col-span-2"><dt class="text-xs text-muted">Keterangan</dt><dd>{{ show(before.description ?? payload.description) }}</dd></div>
      <div><dt class="text-xs text-muted">Jumlah baris</dt><dd class="tabular-nums">{{ show(rows) }}</dd></div>
      <div><dt class="text-xs text-muted">Total</dt><dd class="font-semibold tabular-nums">{{ total != null ? fmtRp(total) : '—' }}</dd></div>
      <template v-if="hasBefore">
        <div><dt class="text-xs text-muted">Diupload</dt><dd>{{ before.upload_date ? dmy(String(before.upload_date).slice(0, 10)) : '—' }} oleh {{ show(before.upload_user) }}</dd></div>
        <div><dt class="text-xs text-muted">Status batch</dt><dd>{{ AUTH_STATUS[String(before.auth_status)] ?? show(before.auth_status) }}</dd></div>
        <div v-if="before.branch_code"><dt class="text-xs text-muted">Cabang batch</dt><dd>{{ codeWithLabel(payload, 'branch', before.branch_code) }}</dd></div>
      </template>
    </dl>
    <p v-if="!hasBefore" class="text-xs text-muted">Detail batch dari sistem tidak tersedia (pengajuan lama atau batch sudah tidak ada).</p>
  </div>
</template>
