<script setup lang="ts">
import { computed } from 'vue'

import type { SubmissionRow } from '@/types/authorization'

import { directionLabel, itemTypeLabel, periodLabel, rupiah } from '@/modules/hr/types/payroll'

// Renderer payload `hr_payroll_param` (kind group|item|scheme|variable; action create|edit|delete|set_status).
// Semua nilai ditampilkan sebagai teks ter-escape (tanpa v-html). Detail sudah di-gate server.
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

const KIND_LABEL: Record<string, string> = {
  group: 'Grup Parameter Gaji',
  item: 'Komponen Gaji & Tunjangan',
  scheme: 'Rencana Gaji & Tunjangan',
  variable: 'Variabel Penggajian',
}
const ACTION_LABEL: Record<string, string> = {
  create: 'Tambah',
  edit: 'Ubah',
  delete: 'Hapus',
  set_status: 'Ubah Status',
}

const kind = computed(() => String(props.payload.kind ?? ''))
const action = computed(() => String(props.payload.action ?? ''))
const data = computed<Record<string, any>>(() => (props.payload.data ?? {}) as Record<string, any>)
const targetId = computed(() => props.payload.target_id)

const present = (v: unknown) => v !== null && v !== undefined && v !== ''
const activeLabel = (v: unknown) => (v === 'T' ? 'Aktif' : v === 'F' ? 'Nonaktif' : String(v))

interface Row { label: string; value: string }
const rows = computed<Row[]>(() => {
  const d = data.value
  const out: (Row | null)[] = []
  const add = (label: string, v: unknown, fmt: (x: any) => string = String) => out.push(present(v) ? { label, value: fmt(v) } : null)
  if (kind.value === 'group') {
    add('Kode Grup', d.parameter_group_id)
    add('Keterangan', d.description)
  } else if (kind.value === 'item') {
    add('Grup', d.parameter_group_id)
    add('Nama Komponen', d.parameter_name)
    add('Jenis', d.description, directionLabel)
    add('Tipe', d.item_type, itemTypeLabel)
    add('Nilai Default', d.default_value, rupiah)
    add('Periode', d.period, periodLabel)
    add('Rumus', d.default_formula)
    add('Status', d.is_active, activeLabel)
  } else if (kind.value === 'scheme') {
    add('Nama Rencana', d.scheme_name)
    add('Level Jabatan', d.position_id)
    add('Status', d.is_active, activeLabel)
  } else if (kind.value === 'variable') {
    add('Kode', d.code)
    add('Nilai', d.value)
    add('Keterangan', d.description)
  }
  if (action.value === 'set_status') add('Status Baru', d.is_active, activeLabel)
  return out.filter((r): r is Row => r !== null)
})

const schemeItems = computed<Record<string, any>[]>(() => (Array.isArray(data.value.items) ? data.value.items : []))
</script>

<template>
  <div class="max-lg:min-w-0 max-lg:break-words max-lg:px-4 space-y-3">
    <div class="rounded border border-border bg-surface-muted px-3 py-2 text-xs">
      <span class="font-semibold">{{ ACTION_LABEL[action] ?? action }} · {{ KIND_LABEL[kind] ?? kind }}</span>
      <template v-if="present(targetId)"> · ID <span class="font-mono">{{ targetId }}</span></template>
    </div>

    <dl v-if="rows.length" class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-1.5">
      <div v-for="r in rows" :key="r.label" class="grid grid-cols-1 sm:grid-cols-[9rem_1fr] gap-2">
        <dt class="text-xs text-muted">{{ r.label }}</dt>
        <dd class="text-xs text-foreground break-words">{{ r.value }}</dd>
      </div>
    </dl>
    <p v-else class="text-xs text-muted italic">Tidak ada data tambahan.</p>

    <div v-if="kind === 'scheme' && schemeItems.length" class="rounded border border-border">
      <p class="px-3 py-1.5 border-b border-border text-2xs font-semibold uppercase tracking-wide text-muted">Komponen ({{ schemeItems.length }})</p>
      <ul class="divide-y divide-border">
        <li v-for="(it, i) in schemeItems" :key="i" class="px-3 py-1 text-xs flex justify-between gap-3">
          <span class="max-lg:min-w-0">{{ it.item_name }} <span class="text-muted">· {{ directionLabel(it.description) }}</span></span>
          <span class="tabular-nums font-mono max-lg:min-w-0 break-all text-right">{{ it.formula ? it.formula : rupiah(it.item_value) }}</span>
        </li>
      </ul>
    </div>
  </div>
</template>
