<script setup lang="ts">
import { computed } from 'vue'

import { dmy } from '@/shared/utils/date'
import type { SubmissionRow } from '@/types/authorization'

// Renderer approver untuk `zis_non_routine_upload` & `zis_non_routine_delete`.
// Hanya membaca `payload` yang distempel server; semua nilai dirender sebagai teks (tanpa v-html).
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

const PREVIEW_LIMIT = 50

const isDelete = computed(() => props.submission.entity_type === 'zis_non_routine_delete')
const allRows = computed<Record<string, any>[]>(() =>
  Array.isArray(props.payload.rows) ? props.payload.rows : [],
)
const previewRows = computed(() => allRows.value.slice(0, PREVIEW_LIMIT))
const totalRows = computed(() => props.payload.total_rows ?? allRows.value.length)

const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0 })
const show = (v: unknown) => (v === null || v === undefined || v === '' ? '—' : String(v))
const showRp = (v: unknown) => (typeof v === 'number' ? `Rp ${idr.format(v)}` : show(v))
const showNum = (v: unknown) => (typeof v === 'number' ? idr.format(v) : show(v))
const showDate = (v: unknown) => (v ? dmy(String(v)) : '—')

function donorLabel(r: Record<string, any>) {
  if (r.is_donor_registered === 'T') return 'Terdaftar'
  return r.donor_name_from_desc ? 'Baru' : 'Default'
}
</script>

<template>
  <div class="px-6 py-4 space-y-3 text-sm">
    <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
      <div>
        <dt class="text-xs text-muted">Aksi</dt>
        <dd class="font-semibold">{{ isDelete ? 'HAPUS BATCH' : 'UPLOAD MUTASI BANK' }}</dd>
      </div>
      <div v-if="isDelete">
        <dt class="text-xs text-muted">Batch ID</dt>
        <dd class="font-semibold tabular-nums">{{ payload.batch_id != null ? `#${payload.batch_id}` : '—' }}</dd>
      </div>
      <div>
        <dt class="text-xs text-muted">File</dt>
        <dd>{{ show(payload.filename) }}</dd>
      </div>
      <div>
        <dt class="text-xs text-muted">Rekening Bank</dt>
        <dd class="font-mono">{{ show(payload.account_no) }}</dd>
      </div>
      <div v-if="!isDelete">
        <dt class="text-xs text-muted">Kode Bank / Produk Default</dt>
        <dd class="tabular-nums">{{ show(payload.bank_code) }} / {{ show(payload.product_id) }}</dd>
      </div>
      <div class="sm:col-span-2">
        <dt class="text-xs text-muted">Keterangan</dt>
        <dd class="whitespace-pre-line">{{ show(payload.description) }}</dd>
      </div>
      <div>
        <dt class="text-xs text-muted">Total Baris</dt>
        <dd class="font-semibold tabular-nums">{{ showNum(totalRows) }}</dd>
      </div>
      <div>
        <dt class="text-xs text-muted">Total Nominal</dt>
        <dd class="font-semibold tabular-nums">{{ showRp(payload.total_amount) }}</dd>
      </div>
    </dl>

    <p
      v-if="isDelete"
      class="rounded bg-amber-50 dark:bg-amber-500/15 border border-amber-200 dark:border-amber-500/30 p-2 text-xs text-amber-800 dark:text-amber-300"
    >
      Bila disetujui, seluruh transaksi &amp; jurnal batch ini akan dibalik (rollback).
    </p>

    <div v-if="!isDelete && allRows.length" class="rounded-lg border border-border overflow-hidden">
      <div class="overflow-x-auto max-h-72">
        <table class="data-table whitespace-nowrap">
          <thead>
            <tr>
              <th>No</th>
              <th>Tgl</th>
              <th>Keterangan</th>
              <th class="text-right">Nominal</th>
              <th>Donatur</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(r, i) in previewRows" :key="r.row_no ?? i">
              <td class="tabular-nums">{{ show(r.row_no) }}</td>
              <td class="tabular-nums">{{ showDate(r.transaction_date) }}</td>
              <td class="max-w-[220px] truncate" :title="String(r.description ?? '')">{{ show(r.description) }}</td>
              <td class="text-right tabular-nums">{{ showNum(r.amount) }}</td>
              <td>{{ show(r.donor_name_from_desc) }}</td>
              <td>{{ donorLabel(r) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="allRows.length > PREVIEW_LIMIT" class="px-3 py-1.5 text-2xs text-muted border-t border-border">
        Menampilkan {{ PREVIEW_LIMIT }} dari {{ allRows.length }} baris.
      </p>
    </div>
  </div>
</template>
