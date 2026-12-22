<script setup lang="ts">
import { computed } from 'vue'

import { fmtRp, show } from '@/modules/finance/components/authorization/payload/display'
import { dmy } from '@/shared/utils/date'

// Tampilan bawaan bila entity belum punya renderer khusus: key snake_case → Title Case,
// tanggal ISO → dmy(), angka pada key nominal → Rp, array of object → tabel, object → daftar bersarang.
// Key berawalan `_` (mis. `_display`) tidak ditampilkan. Komponen ini memanggil dirinya sendiri untuk object bersarang.
const props = withDefaults(defineProps<{
  payload: Record<string, unknown>
  exclude?: readonly string[]
  nested?: boolean
}>(), { exclude: () => [], nested: false })

type Rec = Record<string, unknown>

const MONEY_KEY = /(amount|nominal|total|saldo|balance|price|harga|jumlah_rp)/i
const ISO_DATE = /^\d{4}-\d{2}-\d{2}(?:[T ][\d:.+\-Z]*)?$/

function labelOfKey(key: string): string {
  return key.replace(/_/g, ' ').trim().replace(/\b\w/g, (c) => c.toUpperCase())
}

function isRec(v: unknown): v is Rec {
  return v !== null && typeof v === 'object' && !Array.isArray(v)
}
function isRecArray(v: unknown): v is Rec[] {
  return Array.isArray(v) && v.length > 0 && v.every(isRec)
}

/** Format nilai primitif berdasarkan key-nya. */
function fmt(key: string, v: unknown): string {
  if (v === null || v === undefined || v === '') return '—'
  if (typeof v === 'boolean') return v ? 'Ya' : 'Tidak'
  if (typeof v === 'string' && ISO_DATE.test(v)) return dmy(v.slice(0, 10))
  if ((typeof v === 'number' || (typeof v === 'string' && v.trim() !== '' && !Number.isNaN(Number(v)))) && MONEY_KEY.test(key)) {
    return fmtRp(v)
  }
  if (Array.isArray(v)) return v.map((x) => (isRec(x) ? summarize(x) : show(x))).join(', ') || '—'
  if (isRec(v)) return summarize(v)
  return String(v)
}
function summarize(o: Rec): string {
  return Object.entries(o)
    .filter(([k, x]) => !k.startsWith('_') && x !== null && x !== undefined && x !== '')
    .map(([k, x]) => `${labelOfKey(k)}: ${fmt(k, x)}`)
    .join('; ')
}

const entries = computed(() =>
  Object.entries(props.payload)
    .filter(([k, v]) => !k.startsWith('_') && !props.exclude.includes(k) && v !== null && v !== undefined && v !== ''),
)
const scalars = computed(() => entries.value.filter(([, v]) => !isRec(v) && !isRecArray(v)))
const objects = computed(() => entries.value.filter(([, v]) => isRec(v)) as [string, Rec][])
const tables = computed(() => entries.value.filter(([, v]) => isRecArray(v)) as [string, Rec[]][])

function columns(rows: Rec[]): string[] {
  const seen = new Set<string>()
  for (const r of rows) for (const k of Object.keys(r)) if (!k.startsWith('_')) seen.add(k)
  return [...seen]
}
</script>

<template>
  <div class="max-lg:min-w-0 max-lg:break-words" :class="nested ? 'space-y-2' : 'px-4 lg:px-6 py-5 space-y-4'">
    <p v-if="!nested" class="text-2xs font-semibold uppercase tracking-wider text-subtle">Data Input</p>

    <dl v-if="scalars.length" class="grid grid-cols-1 sm:grid-cols-2 gap-x-8 gap-y-3">
      <div v-for="[k, v] in scalars" :key="k">
        <dt class="text-xs text-subtle mb-0.5">{{ labelOfKey(k) }}</dt>
        <dd class="text-sm font-medium text-foreground break-words">{{ fmt(k, v) }}</dd>
      </div>
    </dl>

    <div v-for="[k, o] in objects" :key="k" class="space-y-1">
      <p class="text-xs font-semibold text-muted">{{ labelOfKey(k) }}</p>
      <div class="border-l-2 border-border pl-3">
        <GenericPayload :payload="o" nested />
      </div>
    </div>

    <div v-for="[k, rows] in tables" :key="k" class="space-y-1">
      <p class="text-xs font-semibold text-muted">{{ labelOfKey(k) }} ({{ rows.length }})</p>
      <div class="overflow-x-auto rounded-lg border border-border">
        <table class="data-table">
          <thead><tr><th v-for="c in columns(rows)" :key="c">{{ labelOfKey(c) }}</th></tr></thead>
          <tbody>
            <tr v-for="(r, i) in rows" :key="i">
              <td v-for="c in columns(rows)" :key="c" :class="MONEY_KEY.test(c) ? 'text-right tabular-nums' : ''">{{ fmt(c, r[c]) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <p v-if="!entries.length" class="text-xs text-muted italic">Tidak ada data input.</p>
  </div>
</template>
