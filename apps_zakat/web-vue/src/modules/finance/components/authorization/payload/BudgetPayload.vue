<script setup lang="ts">
import { AlertTriangle } from 'lucide-vue-next'
import { computed } from 'vue'

import { codeWithLabel, fmtRp, getBefore, show } from '@/modules/finance/components/authorization/payload/display'
import type { SubmissionRow } from '@/types/authorization'

// Anggaran tunggal: `budget` (buat), `budget_update` (ubah), `budget_delete` (hapus).
// Snapshot "sebelum" dibaca server dari DB (`_display.before`); `payload.previous` (kiriman submit) hanya cadangan.
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

type Rec = Record<string, any>
const kind = computed(() => props.submission.entity_type)
const before = computed<Rec>(() => (getBefore(props.payload) as Rec | null) ?? (props.payload.previous as Rec | undefined) ?? {})
const hasBefore = computed(() => Object.keys(before.value).length > 0)

// Hapus: tampilkan data milik DB (bukan kiriman klien) bila ada.
const current = computed<Rec>(() => (kind.value === 'budget_delete' && hasBefore.value ? before.value : props.payload))
const ownerId = computed(() => current.value.owner_id ?? props.payload.owner_id)
const periodId = computed(() => current.value.period_id ?? props.payload.period_id)

interface DiffRow { label: string; before: string; after: string; changed: boolean }
const diffRows = computed<DiffRow[]>(() => {
  const b = before.value
  const p = props.payload
  const rows: [string, string, string][] = [
    ['Kode Budget', show(b.budget_code), show(p.budget_code)],
    ['Kelompok Item', show(b.item_group), show(p.item_group)],
    ['Nama Item', show(b.item_name), show(p.item_name)],
    ['Jumlah', b.amount != null ? fmtRp(b.amount) : '—', p.amount != null ? fmtRp(p.amount) : '—'],
  ]
  return rows.map(([label, bf, af]) => ({ label, before: bf, after: af, changed: bf !== af }))
})
const payloadSnapshotDiffers = computed(
  () => kind.value === 'budget_delete' && hasBefore.value
    && (String(props.payload.budget_code ?? '') !== String(before.value.budget_code ?? '')
      || Number(props.payload.amount) !== Number(before.value.amount)),
)
</script>

<template>
  <div class="max-lg:min-w-0 max-lg:break-words px-4 lg:px-6 py-4 space-y-3 text-sm">
    <p v-if="kind === 'budget_delete'" class="text-xs text-red-600 dark:text-red-400">
      Anggaran berikut akan dihapus bila disetujui:
    </p>

    <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
      <div><dt class="text-xs text-muted">Pemilik Anggaran</dt><dd>{{ codeWithLabel(payload, 'budget_owner', ownerId) }}</dd></div>
      <div><dt class="text-xs text-muted">Tahun Anggaran</dt><dd>{{ codeWithLabel(payload, 'budget_period', periodId) }}</dd></div>
      <div v-if="current.branch_code"><dt class="text-xs text-muted">Cabang Anggaran</dt><dd>{{ codeWithLabel(payload, 'branch', current.branch_code) }}</dd></div>
      <div v-if="kind !== 'budget'"><dt class="text-xs text-muted">ID Anggaran</dt><dd class="tabular-nums">{{ show(payload.budget_id) }}</dd></div>
      <template v-if="kind !== 'budget_update'">
        <div><dt class="text-xs text-muted">Kode Budget</dt><dd class="font-semibold">{{ show(current.budget_code) }}</dd></div>
        <div><dt class="text-xs text-muted">Jumlah</dt><dd class="font-semibold tabular-nums">{{ current.amount != null ? fmtRp(current.amount) : '—' }}</dd></div>
        <div><dt class="text-xs text-muted">Kelompok Item</dt><dd>{{ show(current.item_group) }}</dd></div>
        <div><dt class="text-xs text-muted">Nama Item</dt><dd>{{ show(current.item_name) }}</dd></div>
      </template>
    </dl>

    <p v-if="payloadSnapshotDiffers" class="inline-flex max-lg:min-w-0 items-center gap-1 text-2xs text-amber-700 dark:text-amber-300">
      <AlertTriangle class="w-3 h-3" aria-hidden="true" />Data pada pengajuan berbeda dari data saat ini di sistem; yang ditampilkan adalah data sistem.
    </p>

    <!-- Ubah: Sebelum → Sesudah -->
    <template v-if="kind === 'budget_update'">
      <p v-if="!hasBefore" class="text-xs text-muted">Data sebelum perubahan tidak tersedia (pengajuan lama).</p>
      <div class="overflow-x-auto rounded-lg border border-border">
        <table class="data-table">
          <thead><tr><th>Field</th><th>Sebelum</th><th>Sesudah</th></tr></thead>
          <tbody>
            <tr v-for="r in diffRows" :key="r.label">
              <td class="text-muted">{{ r.label }}</td>
              <td class="text-secondary" :class="hasBefore && r.changed ? 'line-through' : ''">{{ hasBefore ? r.before : '—' }}</td>
              <td :class="r.changed ? 'font-semibold text-foreground' : 'text-secondary'">{{ r.after }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </div>
</template>
