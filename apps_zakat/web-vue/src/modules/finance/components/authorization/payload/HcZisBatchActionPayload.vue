<script setup lang="ts">
import { computed } from 'vue'

import { codeWithLabel, fmtRp, getBefore, show } from '@/modules/finance/components/authorization/payload/display'
import { dmy } from '@/shared/utils/date'
import type { SubmissionRow } from '@/types/authorization'

// Hapus batch (`hc_zis_delete`) & ubah tanggal transaksi batch (`hc_zis_update_date`) — Upload ZIS Rutin (HC).
// Detail batch dari snapshot server (`_display.before`); payload hanya memuat ID + tanggal.
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

type Rec = Record<string, any>
const isDelete = computed(() => props.submission.entity_type === 'hc_zis_delete')
const before = computed<Rec>(() => (getBefore(props.payload) as Rec | null) ?? {})
const hasBefore = computed(() => Object.keys(before.value).length > 0)
const d = (v: unknown) => (v ? dmy(String(v).slice(0, 10)) : '—')
const oldDate = computed(() => d(before.value.transaction_date ?? props.payload.tanggal_lama ?? props.payload.transaction_date))
const newDate = computed(() => d(props.payload.tanggal_baru))
</script>

<template>
  <div class="max-lg:min-w-0 max-lg:break-words px-4 lg:px-6 py-4 space-y-3 text-sm">
    <p v-if="isDelete" class="text-xs text-red-600 dark:text-red-400">Batch berikut akan dihapus bila disetujui:</p>
    <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
      <div><dt class="text-xs text-muted">ID Batch</dt><dd class="tabular-nums">#{{ show(payload.batch_id) }}</dd></div>
      <div><dt class="text-xs text-muted">Periode</dt><dd class="font-semibold">{{ show(before.batch_period_desc ?? payload.batch_period_desc) }}</dd></div>
      <template v-if="hasBefore">
        <div><dt class="text-xs text-muted">Jumlah baris</dt><dd class="tabular-nums">{{ show(before.total_rows) }}</dd></div>
        <div><dt class="text-xs text-muted">Total</dt><dd class="tabular-nums">{{ fmtRp(before.total_amount) }}</dd></div>
        <div><dt class="text-xs text-muted">Diupload</dt><dd>{{ d(before.upload_date) }} oleh {{ show(before.upload_user) }}</dd></div>
        <div v-if="before.branch_code"><dt class="text-xs text-muted">Cabang batch</dt><dd>{{ codeWithLabel(payload, 'branch', before.branch_code) }}</dd></div>
        <div v-if="before.description" class="sm:col-span-2"><dt class="text-xs text-muted">Keterangan</dt><dd>{{ before.description }}</dd></div>
      </template>
      <div v-if="!isDelete" class="sm:col-span-2">
        <dt class="text-xs text-muted">Tanggal transaksi</dt>
        <dd class="tabular-nums"><span class="text-secondary line-through">{{ oldDate }}</span> → <span class="font-semibold text-foreground">{{ newDate }}</span></dd>
      </div>
      <div v-else><dt class="text-xs text-muted">Tanggal transaksi</dt><dd class="tabular-nums">{{ oldDate }}</dd></div>
    </dl>
    <p v-if="!hasBefore" class="text-xs text-muted">Detail batch tidak tersedia (pengajuan lama atau batch sudah tidak ada).</p>
  </div>
</template>
