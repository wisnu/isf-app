<script setup lang="ts">
import { computed } from 'vue'

import { dmy } from '@/shared/utils/date'
import type { SubmissionRow } from '@/types/authorization'

// Renderer approver (ADM) → hanya membaca `payload` yang distempel server; tidak memanggil endpoint lain.
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

const isBackdate = computed(() => props.submission.entity_type === 'accounting_backdate')
const summary = computed<Record<string, any>>(() => props.payload.summary ?? {})

const show = (v: unknown) => (v === null || v === undefined || v === '' ? '—' : String(v))
const showDate = (v: unknown) => (v ? dmy(String(v)) : '—')
const showNum = (v: unknown) => (typeof v === 'number' ? v.toLocaleString('id-ID') : show(v))
</script>

<template>
  <div class="max-lg:min-w-0 max-lg:break-words px-4 lg:px-6 py-4 space-y-3 text-sm">
    <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
      <div>
        <dt class="text-xs text-muted">Aksi</dt>
        <dd class="font-semibold">{{ isBackdate ? 'BackDate (buka ulang buku)' : 'Tutup Buku' }}</dd>
      </div>
      <div>
        <dt class="text-xs text-muted">{{ isBackdate ? 'Buka ulang ke tanggal' : 'Tutup sampai tanggal' }}</dt>
        <dd class="font-semibold tabular-nums">{{ showDate(payload.process_date) }}</dd>
      </div>
      <div>
        <dt class="text-xs text-muted">Hari aktif saat diajukan</dt>
        <dd class="tabular-nums">{{ showDate(payload.expected_active_date) }}</dd>
      </div>

      <template v-if="isBackdate">
        <div>
          <dt class="text-xs text-muted">Tanggal tutup terakhir</dt>
          <dd class="tabular-nums">{{ showDate(summary.last_closed_date) }}</dd>
        </div>
        <div>
          <dt class="text-xs text-muted">Saldo acuan (snapshot)</dt>
          <dd class="tabular-nums">{{ showDate(summary.snapshot_date) }}</dd>
        </div>
        <div>
          <dt class="text-xs text-muted">Baris daily balance dihapus</dt>
          <dd class="tabular-nums">{{ showNum(summary.dailybalance_rows_deleted) }}</dd>
        </div>
        <div>
          <dt class="text-xs text-muted">Hari dibuka kembali</dt>
          <dd class="tabular-nums">{{ showNum(summary.days_reopened) }}</dd>
        </div>
        <div class="sm:col-span-2">
          <dt class="text-xs text-muted">Alasan</dt>
          <dd class="whitespace-pre-line">{{ show(payload.reason) }}</dd>
        </div>
      </template>
      <template v-else>
        <div>
          <dt class="text-xs text-muted">Mulai dari</dt>
          <dd class="tabular-nums">{{ showDate(summary.from_date) }}</dd>
        </div>
        <div>
          <dt class="text-xs text-muted">Tanggal tutup terakhir</dt>
          <dd class="tabular-nums">{{ showDate(summary.last_closed_date) }}</dd>
        </div>
        <div>
          <dt class="text-xs text-muted">Jumlah hari / tahap (bulan)</dt>
          <dd class="tabular-nums">{{ showNum(summary.day_count) }} / {{ showNum(summary.chunk_count) }}</dd>
        </div>
        <div>
          <dt class="text-xs text-muted">Hari aktif setelah tutup buku</dt>
          <dd class="tabular-nums">{{ showDate(summary.next_active_date) }}</dd>
        </div>
        <div class="sm:col-span-2">
          <dt class="text-xs text-muted">Catatan</dt>
          <dd class="whitespace-pre-line">{{ show(payload.notes) }}</dd>
        </div>
      </template>
    </dl>
  </div>
</template>
