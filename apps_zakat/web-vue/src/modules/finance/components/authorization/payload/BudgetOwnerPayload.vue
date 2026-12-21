<script setup lang="ts">
import { computed } from 'vue'

import {
  ACTION_BADGE_CLASS, ACTION_LABEL, codeWithLabel, getBefore, show,
} from '@/modules/finance/components/authorization/payload/display'
import type { SubmissionRow } from '@/types/authorization'

// Pemilik Anggaran (`budget_owner`): create / edit / delete. Snapshot "sebelum" dari server (`_display.before`).
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

type Rec = Record<string, any>
const action = computed(() => String(props.payload.action ?? ''))
const before = computed<Rec>(() => (getBefore(props.payload) as Rec | null) ?? {})
const hasBefore = computed(() => Object.keys(before.value).length > 0)

const statusLabel = (s: unknown) => (s === 'A' ? 'Aktif' : s === 'N' ? 'Nonaktif' : show(s))
const typeLabel = (t: unknown) => (t === 'T' ? 'Detail' : t === 'F' ? 'Induk' : show(t))
const parent = (id: unknown) => (id ? codeWithLabel(props.payload, 'budget_owner', id) : '—')

const createFields = computed(() => [
  ['Kode Pemilik', show(props.payload.owner_code)],
  ['Nama Pemilik', show(props.payload.owner_name)],
  ['Tipe', typeLabel(props.payload.is_detail)],
  ['Pemilik Induk', parent(props.payload.parent_owner_id)],
  ['Status', statusLabel(props.payload.status)],
])
const targetFields = computed(() => [
  ['Kode Pemilik', show(before.value.owner_code)],
  ['Nama Pemilik', show(before.value.owner_name)],
  ['Tipe', typeLabel(before.value.is_detail)],
  ['Pemilik Induk', parent(before.value.parent_owner_id)],
  ['Level', show(before.value.level)],
  ['Status', statusLabel(before.value.status)],
])
const diffRows = computed(() => {
  const rows: [string, string, string][] = [
    ['Nama Pemilik', show(before.value.owner_name), show(props.payload.owner_name)],
    ['Status', statusLabel(before.value.status), statusLabel(props.payload.status)],
  ]
  return rows.map(([label, b, a]) => ({ label, before: b, after: a, changed: b !== a }))
})
</script>

<template>
  <div class="max-lg:min-w-0 max-lg:break-words px-4 lg:px-6 py-4 space-y-3 text-sm">
    <div class="flex items-center gap-2">
      <span class="text-xs text-subtle">Aksi</span>
      <span
        class="inline-block rounded px-1.5 py-px text-2xs font-semibold uppercase tracking-wide"
        :class="ACTION_BADGE_CLASS[action] ?? 'bg-surface-muted text-muted'"
      >{{ ACTION_LABEL[action] ?? show(action) }}</span>
    </div>

    <dl v-if="action === 'create'" class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
      <div v-for="[label, value] in createFields" :key="label"><dt class="text-xs text-muted">{{ label }}</dt><dd>{{ value }}</dd></div>
    </dl>

    <template v-else-if="action === 'edit'">
      <p v-if="!hasBefore" class="text-xs text-muted">Data saat ini tidak tersedia (pengajuan lama). ID pemilik: {{ show(payload.owner_id) }}</p>
      <template v-else>
        <div><p class="text-xs text-muted">Kode Pemilik</p><p class="font-mono">{{ show(before.owner_code) }}</p></div>
        <div class="overflow-x-auto rounded-lg border border-border">
          <table class="data-table">
            <thead><tr><th>Field</th><th>Sebelum</th><th>Sesudah</th></tr></thead>
            <tbody>
              <tr v-for="r in diffRows" :key="r.label">
                <td class="text-muted">{{ r.label }}</td>
                <td class="text-secondary" :class="r.changed ? 'line-through' : ''">{{ r.before }}</td>
                <td :class="r.changed ? 'font-semibold text-foreground' : 'text-secondary'">{{ r.after }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
    </template>

    <template v-else-if="action === 'delete'">
      <p class="text-xs text-red-600 dark:text-red-400">Data berikut akan dihapus bila disetujui:</p>
      <p v-if="!hasBefore" class="text-xs text-muted">Data saat ini tidak tersedia (pengajuan lama). ID pemilik: {{ show(payload.owner_id) }}</p>
      <dl v-else class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
        <div v-for="[label, value] in targetFields" :key="label"><dt class="text-xs text-muted">{{ label }}</dt><dd>{{ value }}</dd></div>
      </dl>
    </template>

    <p v-else class="text-xs text-muted">Aksi tidak dikenal.</p>
  </div>
</template>
