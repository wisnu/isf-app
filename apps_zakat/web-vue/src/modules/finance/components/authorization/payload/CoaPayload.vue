<script setup lang="ts">
import { computed } from 'vue'

import {
  ACTION_BADGE_CLASS, ACTION_LABEL, codeWithLabel, getBefore, show,
} from '@/modules/finance/components/authorization/payload/display'
import { COA_TYPE_LABEL } from '@/modules/finance/views/master/coa/coa-types'
import type { SubmissionRow } from '@/types/authorization'

// Master COA (`coa`): create / edit (nama saja) / delete. Nama induk/CPA di-resolve server;
// edit/delete menampilkan data akun saat ini (`_display.before`) dari DB.
const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

type Rec = Record<string, any>
const action = computed(() => String(props.payload.action ?? ''))
const before = computed<Rec>(() => (getBefore(props.payload) as Rec | null) ?? {})
const hasBefore = computed(() => Object.keys(before.value).length > 0)

const yesNo = (v: unknown) => (v === true ? 'Ya' : v === false ? 'Tidak' : '—')
const typeLabel = (v: unknown) => (v ? `${COA_TYPE_LABEL[String(v)] ?? String(v)} (${String(v)})` : '—')

// Satu definisi field → dipakai untuk "sesudah" (payload) dan "sebelum" (snapshot).
function view(src: Rec): [string, string][] {
  const p = props.payload
  return [
    ['Kode Rekening', show(src.account_code)],
    ['Nama Rekening', show(src.account_name)],
    ['Tipe', typeLabel(src.account_type)],
    ['Rekening Induk', src.parent_account_code ? codeWithLabel(p, 'account', src.parent_account_code) : '—'],
    ['Sifat', src.is_detail === undefined ? '—' : src.is_detail ? 'Detail' : 'Grup'],
    ['Keterhubungan CPA', src.cpa_account_code ? codeWithLabel(p, 'account', src.cpa_account_code) : '—'],
  ]
}
const after = computed(() => view(props.payload))
const current = computed(() => view(before.value))
// Edit hanya mengubah nama; field lain di payload edit tidak ada → bandingkan dengan snapshot
const editRows = computed(() => {
  const merged: Rec = { ...before.value, account_name: props.payload.account_name }
  return view(merged).map(([label, a], i) => {
    const b = current.value[i][1]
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
      <span v-if="payload.account_code" class="max-lg:min-w-0 text-xs text-muted">Kode rekening <span class="font-mono text-foreground">{{ payload.account_code }}</span></span>
    </div>

    <template v-if="action === 'create'">
      <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
        <div v-for="[label, value] in after" :key="label"><dt class="text-xs text-muted">{{ label }}</dt><dd class="break-words">{{ value }}</dd></div>
      </dl>
      <p v-if="payload.is_detail" class="text-xs text-muted">Instance rekening dibuat untuk seluruh cabang saat disetujui.</p>
    </template>

    <template v-else-if="action === 'edit'">
      <p v-if="!hasBefore" class="text-xs text-muted">Data saat ini tidak tersedia (pengajuan lama); hanya nama baru yang ditampilkan: <span class="font-semibold">{{ show(payload.account_name) }}</span>.</p>
      <div v-else class="overflow-x-auto rounded-lg border border-border">
        <table class="data-table">
          <thead><tr><th>Field</th><th>Sebelum</th><th>Sesudah</th></tr></thead>
          <tbody>
            <tr v-for="r in editRows" :key="r.label">
              <td class="text-muted">{{ r.label }}</td>
              <td class="text-secondary" :class="r.changed ? 'line-through' : ''">{{ r.before }}</td>
              <td :class="r.changed ? 'font-semibold text-foreground' : 'text-secondary'">{{ r.after }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>

    <template v-else-if="action === 'delete'">
      <p class="text-xs text-red-600 dark:text-red-400">Rekening berikut (beserta instance di seluruh cabang) akan dihapus bila disetujui:</p>
      <p v-if="!hasBefore" class="text-xs text-muted">Data rekening tidak ditemukan / tidak tersedia (kode: {{ show(payload.account_code) }}).</p>
      <dl v-else class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
        <div v-for="[label, value] in current" :key="label"><dt class="text-xs text-muted">{{ label }}</dt><dd class="break-words">{{ value }}</dd></div>
        <div><dt class="text-xs text-muted">Rekening Sistem</dt><dd>{{ yesNo(before.is_system) }}</dd></div>
      </dl>
    </template>

    <p v-else class="text-xs text-muted">Aksi tidak dikenal.</p>
  </div>
</template>
