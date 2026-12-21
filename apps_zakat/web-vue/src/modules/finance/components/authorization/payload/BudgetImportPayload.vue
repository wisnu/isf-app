<script setup lang="ts">
import { computed } from 'vue'

import { codeWithLabel, fmtRp, labelOf, show } from '@/modules/finance/components/authorization/payload/display'
import type { SubmissionRow } from '@/types/authorization'

// Import anggaran dari Excel (`budget_import`): ringkasan + tabel semua baris. Hanya membaca `payload`.
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

interface ImportRow { row_number?: number; owner_code?: string; item_group?: string; item_name?: string; budget_code?: string; amount?: string | number }
const rows = computed<ImportRow[]>(() => (Array.isArray(props.payload.rows) ? props.payload.rows : []))
// Total dihitung ulang dari baris (bukan angka kiriman) agar sesuai yang akan diposting.
const total = computed(() => rows.value.reduce((s, r) => s + (Number(r.amount) || 0), 0))
const unknownOwners = computed(() => [...new Set(rows.value.map((r) => String(r.owner_code ?? '')).filter((c) => c && !labelOf(props.payload, 'budget_owner_code', c)))])
</script>

<template>
  <div class="max-lg:min-w-0 max-lg:break-words px-4 lg:px-6 py-4 space-y-3 text-sm">
    <dl class="grid grid-cols-1 sm:grid-cols-3 gap-x-6 gap-y-2">
      <div><dt class="text-xs text-muted">Tahun Anggaran</dt><dd class="font-semibold">{{ codeWithLabel(payload, 'budget_period', payload.period_id, payload.period_value) }}</dd></div>
      <div><dt class="text-xs text-muted">Jumlah baris</dt><dd class="tabular-nums">{{ rows.length }}</dd></div>
      <div><dt class="text-xs text-muted">Total anggaran</dt><dd class="font-semibold tabular-nums">{{ fmtRp(total) }}</dd></div>
    </dl>
    <p v-if="unknownOwners.length" class="text-2xs text-amber-700 dark:text-amber-300">
      Kode pemilik tidak dikenal di sistem: {{ unknownOwners.join(', ') }}
    </p>
    <div class="overflow-x-auto rounded-lg border border-border">
      <table class="data-table">
        <thead>
          <tr>
            <th class="w-10">Baris</th><th>Pemilik</th><th>Kode Budget</th><th>Kelompok Item</th><th>Nama Item</th><th class="text-right">Jumlah</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(r, i) in rows" :key="i">
            <td class="text-subtle tabular-nums">{{ r.row_number ?? i + 1 }}</td>
            <td>{{ r.owner_code ? (labelOf(payload, 'budget_owner_code', r.owner_code) ? `${r.owner_code} — ${labelOf(payload, 'budget_owner_code', r.owner_code)}` : r.owner_code) : '—' }}</td>
            <td class="font-medium">{{ show(r.budget_code) }}</td>
            <td>{{ show(r.item_group) }}</td>
            <td>{{ show(r.item_name) }}</td>
            <td class="text-right tabular-nums whitespace-nowrap">{{ fmtRp(r.amount) }}</td>
          </tr>
          <tr v-if="rows.length" class="border-t-2 bg-surface-muted">
            <td colspan="5" class="text-right font-semibold text-muted">Total</td>
            <td class="text-right font-bold text-foreground tabular-nums whitespace-nowrap">{{ fmtRp(total) }}</td>
          </tr>
          <tr v-else><td colspan="6" class="text-center text-muted italic">Tidak ada baris.</td></tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
