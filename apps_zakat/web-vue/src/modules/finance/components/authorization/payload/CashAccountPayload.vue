<script setup lang="ts">
import { computed } from 'vue'

import {
  ACTION_BADGE_CLASS, ACTION_LABEL, FUND_CATEGORY, codeWithLabel, getBefore, show,
} from '@/modules/finance/components/authorization/payload/display'
import { dmy } from '@/shared/utils/date'
import { formatIdr } from '@/shared/utils/format'
import type { SubmissionRow } from '@/types/authorization'

// Master Kas: `cash_branch` (Kas Besar/Cabang) & `petty_cash` (Kas Kecil): create / edit / delete.
// Nama cabang & GL Interface di-resolve server; edit/delete menampilkan data saat ini (`_display.before`).
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

type Rec = Record<string, any>
const isPetty = computed(() => props.submission.entity_type === 'petty_cash')
const action = computed(() => String(props.payload.action ?? ''))
const before = computed<Rec>(() => (getBefore(props.payload) as Rec | null) ?? {})
const hasBefore = computed(() => Object.keys(before.value).length > 0)

const date = (v: unknown) => (v ? dmy(String(v).slice(0, 10)) : '—')
const fund = (v: unknown) => (v ? `${v} — ${FUND_CATEGORY[String(v)] ?? ''}`.replace(/ — $/, '') : '—')

// Satu definisi field → dipakai untuk "sesudah" (payload) dan "sebelum" (snapshot).
// Edit memuat cabang/valuta dari snapshot (dikunci); payload edit tidak mengubahnya.
function view(src: Rec, isAfter: boolean): [string, string][] {
  const p = props.payload
  const rows: [string, string][] = [
    ['Nama Rekening', show(src.account_name)],
    ['Cabang', codeWithLabel(p, 'branch', src.branch_code)],
    ['Valuta', show(src.currency_code)],
    ['GL Interface', codeWithLabel(p, 'account', src.account_interface)],
    ['Kode Kas', show(src.cash_code)],
  ]
  if (isPetty.value) {
    rows.push(['Pemegang', show(src.holder_username)], ['Jenis Dana Default', fund(src.fund_category)])
  }
  if (!isAfter) rows.push(['Saldo', src.balance != null ? formatIdr(Number(src.balance)) : '—'])
  if (action.value === 'create' || !isAfter) rows.push(['Tgl Buka', date(src.opening_date)])
  return rows
}

// Edit: payload tidak membawa field terkunci (valuta/tgl buka) → ambil dari snapshot agar tabel sebanding.
const afterEdit = computed<Rec>(() => ({
  ...props.payload,
  branch_code: before.value.branch_code ?? props.payload.branch_code,
  currency_code: before.value.currency_code ?? props.payload.currency_code,
}))
const afterCreate = computed(() => view(props.payload, true))
const current = computed(() => view(before.value, false))
const diffRows = computed(() => {
  const after = view(afterEdit.value, true)
  const cur = Object.fromEntries(current.value)
  return after.map(([label, a]) => {
    const b = cur[label] ?? '—'
    return { label, before: b, after: a, changed: b !== a }
  })
})
</script>

<template>
  <div class="max-lg:min-w-0 max-lg:break-words px-4 lg:px-6 py-4 space-y-3 text-sm">
    <div class="flex flex-wrap items-center gap-3">
      <span class="text-xs text-subtle">Aksi</span>
      <span
        class="inline-block rounded px-1.5 py-px text-2xs font-semibold uppercase tracking-wide"
        :class="ACTION_BADGE_CLASS[action] ?? 'bg-surface-muted text-muted'"
      >{{ ACTION_LABEL[action] ?? show(action) }}</span>
      <span class="text-xs text-muted">{{ isPetty ? 'Kas Kecil' : 'Kas Besar (Cabang)' }}</span>
      <span v-if="payload.account_no" class="max-lg:min-w-0 text-xs text-muted">No. rekening <span class="font-mono text-foreground">{{ payload.account_no }}</span></span>
    </div>

    <dl v-if="action === 'create'" class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
      <div v-for="[label, value] in afterCreate" :key="label"><dt class="text-xs text-muted">{{ label }}</dt><dd class="break-words">{{ value }}</dd></div>
    </dl>

    <template v-else-if="action === 'edit'">
      <p v-if="!hasBefore" class="text-xs text-muted">Data saat ini tidak tersedia; hanya data baru yang ditampilkan.</p>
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
