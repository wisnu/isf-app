<script setup lang="ts">
import { computed } from 'vue'

import { ACTION_BADGE_CLASS, ACTION_LABEL } from '@/types/authorization'

const props = defineProps<{ payload: Record<string, unknown> }>()

type Rec = Record<string, unknown>

const action = computed(() => String(props.payload.action ?? ''))
const before = computed<Rec>(() => {
  const b = props.payload.before
  return b && typeof b === 'object' ? (b as Rec) : {}
})

function v(val: unknown): string {
  return val === null || val === undefined || val === '' ? '—' : String(val)
}
function statusLabel(s: unknown): string {
  return s === 'A' ? 'Aktif' : s === 'N' ? 'Nonaktif' : v(s)
}
function typeLabel(t: unknown): string {
  return t === 'T' ? 'Detail' : t === 'F' ? 'Induk' : v(t)
}

const parentText = computed(() => {
  const code = props.payload.parent_owner_code
  const name = props.payload.parent_owner_name
  if (!code && !name) return '—'
  return [code, name].filter(Boolean).join(' — ')
})

interface FieldRow { label: string; value: string }

const createFields = computed<FieldRow[]>(() => [
  { label: 'Kode Pemilik', value: v(props.payload.owner_code) },
  { label: 'Nama Pemilik', value: v(props.payload.owner_name) },
  { label: 'Tipe', value: typeLabel(props.payload.is_detail) },
  { label: 'Pemilik Induk', value: parentText.value },
  { label: 'Level', value: v(props.payload.level) },
  { label: 'Status', value: statusLabel(props.payload.status) },
])

const deleteFields = computed<FieldRow[]>(() => [
  { label: 'Kode Pemilik', value: v(before.value.owner_code) },
  { label: 'Nama Pemilik', value: v(before.value.owner_name) },
  { label: 'Tipe', value: typeLabel(before.value.is_detail) },
  { label: 'Level', value: v(before.value.level) },
  { label: 'Status', value: statusLabel(before.value.status) },
])

interface DiffRow { label: string; before: string; after: string; changed: boolean }

const diffRows = computed<DiffRow[]>(() => {
  const nameBefore = v(before.value.owner_name)
  const nameAfter = v(props.payload.owner_name)
  const statusBefore = statusLabel(before.value.status)
  const statusAfter = statusLabel(props.payload.status)
  return [
    { label: 'Nama Pemilik', before: nameBefore, after: nameAfter, changed: nameBefore !== nameAfter },
    { label: 'Status', before: statusBefore, after: statusAfter, changed: statusBefore !== statusAfter },
  ]
})
</script>

<template>
  <div class="space-y-3">
    <div class="flex items-center gap-2">
      <span class="text-[11px] text-zinc-400">Aksi</span>
      <span
        class="inline-block rounded px-1.5 py-px text-[10px] font-bold uppercase tracking-wide"
        :class="ACTION_BADGE_CLASS[action] ?? 'bg-zinc-100 text-zinc-600'"
      >{{ ACTION_LABEL[action] ?? v(action) }}</span>
    </div>

    <!-- Tambah -->
    <dl v-if="action === 'create'" class="grid grid-cols-1 sm:grid-cols-2 gap-x-8 gap-y-3">
      <div v-for="f in createFields" :key="f.label">
        <dt class="text-[11px] text-zinc-400 mb-0.5">{{ f.label }}</dt>
        <dd class="text-sm font-medium text-zinc-800 break-words">{{ f.value }}</dd>
      </div>
    </dl>

    <!-- Ubah: Sebelum → Sesudah -->
    <template v-else-if="action === 'edit'">
      <div>
        <p class="text-[11px] text-zinc-400 mb-0.5">Kode Pemilik</p>
        <p class="text-sm font-medium text-zinc-800 font-mono">{{ v(before.owner_code) }}</p>
      </div>
      <div class="overflow-x-auto rounded-lg border border-zinc-100">
        <table class="w-full text-xs">
          <thead class="bg-zinc-50 text-[10px] uppercase tracking-widest text-zinc-400">
            <tr>
              <th class="px-3 py-2 text-left font-medium">Field</th>
              <th class="px-3 py-2 text-left font-medium">Sebelum</th>
              <th class="px-3 py-2 text-left font-medium">Sesudah</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-zinc-100">
            <tr v-for="r in diffRows" :key="r.label">
              <td class="px-3 py-1.5 text-zinc-500">{{ r.label }}</td>
              <td class="px-3 py-1.5 text-zinc-600" :class="r.changed ? 'line-through' : ''">{{ r.before }}</td>
              <td class="px-3 py-1.5" :class="r.changed ? 'font-semibold text-zinc-900' : 'text-zinc-600'">
                {{ r.after }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>

    <!-- Hapus: data yang akan dihapus -->
    <template v-else-if="action === 'delete'">
      <p class="text-xs text-red-600">Data berikut akan dihapus bila disetujui:</p>
      <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-8 gap-y-3">
        <div v-for="f in deleteFields" :key="f.label">
          <dt class="text-[11px] text-zinc-400 mb-0.5">{{ f.label }}</dt>
          <dd class="text-sm font-medium text-zinc-800 break-words">{{ f.value }}</dd>
        </div>
      </dl>
    </template>

    <p v-else class="text-xs text-zinc-500">Aksi tidak dikenal.</p>
  </div>
</template>
