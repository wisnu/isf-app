<script setup lang="ts">
import { computed } from 'vue'

import {
  ACTION_BADGE_CLASS, ACTION_LABEL, codeWithLabel, getBefore, show,
} from '@/modules/finance/components/authorization/payload/display'
import { dmy } from '@/shared/utils/date'
import type { SubmissionRow } from '@/types/authorization'

// Rekening Bank (`bank`): create / edit / delete. Nama bank/cabang/produk di-resolve server;
// edit/delete menampilkan data saat ini (`_display.before`) dari DB.
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

type Rec = Record<string, any>
const action = computed(() => String(props.payload.action ?? ''))
const before = computed<Rec>(() => (getBefore(props.payload) as Rec | null) ?? {})
const hasBefore = computed(() => Object.keys(before.value).length > 0)

const yesNo = (v: unknown) => (v === true ? 'Ya' : v === false ? 'Tidak' : '—')
const date = (v: unknown) => (v ? dmy(String(v).slice(0, 10)) : '—')

// Satu definisi field → dipakai untuk "sesudah" (payload) dan "sebelum" (snapshot).
function view(src: Rec): [string, string][] {
  const p = props.payload
  return [
    ['Nama Rekening', show(src.account_name)],
    ['No. Rekening', show(src.bank_account_no)],
    ['Bank', codeWithLabel(p, 'bank', src.bank_code)],
    ['Cabang', codeWithLabel(p, 'branch', src.branch_code)],
    ['Valuta', show(src.currency_code)],
    ['GL Interface', codeWithLabel(p, 'account', src.account_interface)],
    ['Tgl Buka', date(src.opening_date)],
    ['Rek. Amil', yesNo(src.is_amil_account)],
    ['Produk', Number(src.product_id) > 0 ? codeWithLabel(p, 'product', src.product_id) : '—'],
    ['Kode Kas', show(src.cash_code)],
  ]
}
const after = computed(() => view(props.payload))
const current = computed(() => view(before.value))
const diffRows = computed(() => after.value.map(([label, a], i) => {
  const b = current.value[i][1]
  return { label, before: b, after: a, changed: b !== a }
}))
</script>

<template>
  <div class="max-lg:min-w-0 max-lg:break-words px-4 lg:px-6 py-4 space-y-3 text-sm">
    <div class="flex flex-wrap items-center gap-3">
      <span class="text-xs text-subtle">Aksi</span>
      <span
        class="inline-block rounded px-1.5 py-px text-2xs font-semibold uppercase tracking-wide"
        :class="ACTION_BADGE_CLASS[action] ?? 'bg-surface-muted text-muted'"
      >{{ ACTION_LABEL[action] ?? show(action) }}</span>
      <span v-if="payload.account_no" class="max-lg:min-w-0 text-xs text-muted">Kode rekening <span class="font-mono text-foreground">{{ payload.account_no }}</span></span>
    </div>

    <dl v-if="action === 'create'" class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
      <div v-for="[label, value] in after" :key="label"><dt class="text-xs text-muted">{{ label }}</dt><dd class="break-words">{{ value }}</dd></div>
    </dl>

    <template v-else-if="action === 'edit'">
      <p v-if="!hasBefore" class="text-xs text-muted">Data saat ini tidak tersedia (pengajuan lama); hanya data baru yang ditampilkan.</p>
      <div class="overflow-x-auto rounded-lg border border-border">
        <table class="data-table">
          <thead><tr><th>Field</th><th v-if="hasBefore">Sebelum</th><th>Sesudah</th></tr></thead>
          <tbody>
            <tr v-for="r in diffRows" :key="r.label">
              <td class="text-muted">{{ r.label }}</td>
              <td v-if="hasBefore" class="text-secondary" :class="r.changed ? 'line-through' : ''">{{ r.before }}</td>
              <td :class="r.changed ? 'font-semibold text-foreground' : 'text-secondary'">{{ r.after }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>

    <template v-else-if="action === 'delete'">
      <p class="text-xs text-red-600 dark:text-red-400">Rekening berikut akan dihapus bila disetujui:</p>
      <p v-if="!hasBefore" class="text-xs text-muted">Data rekening tidak ditemukan / tidak tersedia (kode: {{ show(payload.account_no) }}).</p>
      <dl v-else class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
        <div v-for="[label, value] in current" :key="label"><dt class="text-xs text-muted">{{ label }}</dt><dd class="break-words">{{ value }}</dd></div>
      </dl>
    </template>

    <p v-else class="text-xs text-muted">Aksi tidak dikenal.</p>
  </div>
</template>
