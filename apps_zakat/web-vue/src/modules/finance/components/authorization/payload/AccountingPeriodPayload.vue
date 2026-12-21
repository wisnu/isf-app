<script setup lang="ts">
import { computed } from 'vue'

import { dmy } from '@/shared/utils/date'
import type { SubmissionRow } from '@/types/authorization'

// Renderer approver (SPVACC tidak punya `view` halaman Periode Akuntansi) → hanya membaca
// `payload` yang distempel server; tidak memanggil endpoint lain.
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

const isYear = computed(() => props.submission.entity_type === 'accounting_year_create')
const summary = computed<Record<string, any>>(() => props.payload.summary ?? {})
const before = computed<Record<string, any>>(() => props.payload.before ?? {})
const holidays = computed<string[]>(() => (Array.isArray(props.payload.holiday_dates) ? props.payload.holiday_dates : []))

const STATUS_LABEL: Record<string, string> = { O: 'Buka', A: 'Aktif', C: 'Tutup' }
const workdayLabel = (v: unknown) => (v === true || v === 'T' ? 'Hari kerja' : v === false || v === 'F' ? 'Libur' : '—')
const show = (v: unknown) => (v === null || v === undefined || v === '' ? '—' : String(v))
</script>

<template>
  <div class="max-lg:min-w-0 max-lg:break-words px-4 lg:px-6 py-4 space-y-3 text-sm">
    <template v-if="isYear">
      <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
        <div><dt class="text-xs text-muted">Tahun akuntansi</dt><dd class="font-semibold tabular-nums">{{ show(payload.year) }}</dd></div>
        <div><dt class="text-xs text-muted">Keterangan</dt><dd>{{ show(payload.description) }}</dd></div>
        <div><dt class="text-xs text-muted">Jumlah hari</dt><dd class="tabular-nums">{{ show(summary.day_count) }}</dd></div>
        <div><dt class="text-xs text-muted">Hari libur</dt><dd class="tabular-nums">{{ summary.holiday_count ?? holidays.length }}</dd></div>
        <div><dt class="text-xs text-muted">Akhir bulan / akhir tahun</dt><dd class="tabular-nums">{{ show(summary.end_of_month) }} / {{ show(summary.end_of_year) }}</dd></div>
        <div>
          <dt class="text-xs text-muted">Periode anggaran</dt>
          <dd>{{ summary.budget_period === 'create' ? 'Dibuat baru' : summary.budget_period === 'exists' ? 'Sudah ada (dilewati)' : '—' }}</dd>
        </div>
      </dl>
      <div v-if="holidays.length">
        <div class="text-xs text-muted mb-1">Tanggal libur</div>
        <div class="flex flex-wrap gap-1">
          <span v-for="d in holidays" :key="d" class="px-1.5 py-px text-2xs font-semibold rounded bg-surface-muted text-muted tabular-nums">{{ dmy(d) }}</span>
        </div>
      </div>
    </template>
    <template v-else>
      <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
        <div><dt class="text-xs text-muted">Tanggal</dt><dd class="font-semibold tabular-nums">{{ payload.date ? dmy(String(payload.date)) : '—' }}</dd></div>
        <div><dt class="text-xs text-muted">Status hari saat ini</dt><dd>{{ STATUS_LABEL[String(before.status)] ?? show(before.status) }}</dd></div>
        <div><dt class="text-xs text-muted">Sebelum</dt><dd>{{ workdayLabel(before.is_workday) }}</dd></div>
        <div><dt class="text-xs text-muted">Sesudah</dt><dd class="font-semibold">{{ workdayLabel(payload.is_workday) }}</dd></div>
        <div><dt class="text-xs text-muted">Keterangan sebelum</dt><dd>{{ show(before.description) }}</dd></div>
        <div><dt class="text-xs text-muted">Keterangan sesudah</dt><dd>{{ payload.description ? payload.description : 'Tidak diubah' }}</dd></div>
      </dl>
    </template>
  </div>
</template>
