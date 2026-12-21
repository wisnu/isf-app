<script setup lang="ts">
import { computed } from 'vue'

import ZisNonRoutinePreview from '@/modules/finance/components/upload/ZisNonRoutinePreview.vue'
import type { ZnrRow } from '@/modules/finance/components/upload/zis-non-routine'
import type { SubmissionRow } from '@/types/authorization'

import { codeWithLabel } from './display'

// Renderer approver untuk `zis_non_routine_upload` & `zis_non_routine_delete`.
// Hanya membaca `payload` yang distempel server; semua nilai dirender sebagai teks (tanpa v-html).
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

const isDelete = computed(() => props.submission.entity_type === 'zis_non_routine_delete')
const allRows = computed<Record<string, any>[]>(() =>
  Array.isArray(props.payload.rows) ? props.payload.rows : [],
)
const totalRows = computed(() => props.payload.total_rows ?? allRows.value.length)

const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0 })
const show = (v: unknown) => (v === null || v === undefined || v === '' ? '—' : String(v))
const showRp = (v: unknown) => (typeof v === 'number' ? `Rp ${idr.format(v)}` : show(v))
const showNum = (v: unknown) => (typeof v === 'number' ? idr.format(v) : show(v))

const previewRows = computed(() => allRows.value as ZnrRow[])
// Label server (payload._display) diutamakan; degrade ke kode bila tidak ada.
const bankLabel = computed(() => codeWithLabel(props.payload, 'cash_account', props.payload.account_no))
const productLabel = computed(() => codeWithLabel(props.payload, 'product', props.payload.product_id))
</script>

<template>
  <div v-if="!isDelete" class="max-lg:min-w-0 max-lg:break-words max-sm:[&_.grid-cols-2]:grid-cols-1 max-sm:[&_.grid-cols-2>.col-span-2]:col-span-1 max-lg:[&_.grid_.whitespace-nowrap]:whitespace-normal max-lg:[&_.grid>div]:min-w-0 px-4 lg:px-6 py-5">
    <ZisNonRoutinePreview
      :rows="previewRows"
      :filename="String(payload.filename ?? '')"
      :description="String(payload.description ?? '')"
      :bank-label="bankLabel"
      :product-label="payload.product_id != null ? productLabel : undefined"
    />
  </div>
  <div v-else class="max-lg:break-words px-4 lg:px-6 py-4 space-y-3 text-sm">
    <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
      <div>
        <dt class="text-xs text-muted">Aksi</dt>
        <dd class="font-semibold">HAPUS BATCH</dd>
      </div>
      <div>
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
      class="rounded bg-warning/10 border border-warning/30 p-2 text-xs text-warning"
    >
      Bila disetujui, seluruh transaksi &amp; jurnal batch ini akan dibalik (rollback).
    </p>
  </div>
</template>
