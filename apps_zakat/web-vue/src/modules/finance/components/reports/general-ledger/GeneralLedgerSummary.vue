<script setup lang="ts">
import { ChevronDown, ChevronRight, ChevronUp, Search } from 'lucide-vue-next'
import { computed, shallowRef } from 'vue'

import { dmy } from '@/shared/utils/date'

import { fmtAmount, fmtCount, type GLAccountSummary, type GLSummaryPayload } from './gl'

// Level 1: ringkasan per akun. Jumlah baris kecil (±200) → cari & sort di klien.
const props = defineProps<{ data: GLSummaryPayload | null; loading: boolean }>()
const emit = defineEmits<{ open: [accountCode: string] }>()

type SortKey = 'account_code' | 'account_name' | 'opening_balance' | 'total_debit' | 'total_credit' | 'closing_balance' | 'row_count'

const search = shallowRef('')
const sortKey = shallowRef<SortKey>('account_code')
const sortDir = shallowRef<1 | -1>(1)

const COLUMNS: { key: SortKey; label: string; numeric: boolean }[] = [
  { key: 'account_code', label: 'Kode', numeric: false },
  { key: 'account_name', label: 'Nama Akun', numeric: false },
  { key: 'opening_balance', label: 'Saldo Awal', numeric: true },
  { key: 'total_debit', label: 'Debet', numeric: true },
  { key: 'total_credit', label: 'Kredit', numeric: true },
  { key: 'closing_balance', label: 'Saldo Akhir', numeric: true },
  { key: 'row_count', label: 'Jml Trx', numeric: true },
]

function toggleSort(key: SortKey) {
  if (sortKey.value === key) sortDir.value = sortDir.value === 1 ? -1 : 1
  else { sortKey.value = key; sortDir.value = 1 }
}

const rows = computed<GLAccountSummary[]>(() => {
  const all = props.data?.accounts ?? []
  const q = search.value.trim().toLowerCase()
  const filtered = q
    ? all.filter((a) => a.account_code.toLowerCase().includes(q) || (a.account_name ?? '').toLowerCase().includes(q))
    : all.slice()
  const k = sortKey.value
  const dir = sortDir.value
  return filtered.sort((a, b) => {
    const av = a[k] ?? ''
    const bv = b[k] ?? ''
    const c = typeof av === 'number' && typeof bv === 'number' ? av - bv : String(av).localeCompare(String(bv), 'id', { numeric: true })
    return c * dir
  })
})

const COLSPAN = COLUMNS.length + 1
</script>

<template>
  <div class="rounded-xl border border-border bg-surface overflow-hidden">
    <!-- Info + cari akun -->
    <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center justify-between gap-3">
      <span class="text-xs text-muted tabular-nums">
        <template v-if="loading && !data">Memuat…</template>
        <template v-else-if="data">
          {{ fmtCount(data.totals.account_count) }} akun · {{ fmtCount(data.totals.row_count) }} transaksi ·
          Periode {{ dmy(data.begin) }} s/d {{ dmy(data.end) }}
          <template v-if="search.trim()"> · menampilkan {{ rows.length }} akun</template>
        </template>
      </span>
      <div class="relative w-full max-w-xs">
        <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" aria-hidden="true" />
        <input
          v-model="search"
          placeholder="Cari kode / nama akun…"
          aria-label="Cari akun"
          class="h-9 w-full rounded pl-8 pr-3 text-xs border border-border-strong bg-surface text-foreground
                 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        />
      </div>
    </div>

    <div class="overflow-x-auto">
      <table class="w-full text-sm">
        <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border">
          <tr>
            <th
              v-for="c in COLUMNS"
              :key="c.key"
              scope="col"
              :class="['px-4 py-2 font-medium whitespace-nowrap', c.numeric ? 'text-right' : 'text-left']"
              :aria-sort="sortKey === c.key ? (sortDir === 1 ? 'ascending' : 'descending') : 'none'"
            >
              <button
                type="button"
                class="inline-flex items-center gap-1 uppercase tracking-widest hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                @click="toggleSort(c.key)"
              >
                {{ c.label }}
                <ChevronUp v-if="sortKey === c.key && sortDir === 1" class="w-3 h-3" aria-hidden="true" />
                <ChevronDown v-else-if="sortKey === c.key" class="w-3 h-3" aria-hidden="true" />
              </button>
            </th>
            <th scope="col" class="px-2 py-2 w-8"><span class="sr-only">Buka detail</span></th>
          </tr>
        </thead>
        <tbody class="divide-y divide-border">
          <template v-if="loading && !data">
            <tr v-for="i in 8" :key="i" aria-hidden="true">
              <td v-for="j in COLSPAN" :key="j" class="px-4 py-2"><div class="h-3 rounded bg-surface-muted animate-pulse" /></td>
            </tr>
          </template>
          <tr v-else-if="!rows.length">
            <td :colspan="COLSPAN" class="px-4 py-8 text-center text-muted text-xs italic">
              {{ search.trim() ? 'Tidak ada akun yang cocok dengan pencarian.' : 'Tidak ada akun untuk filter ini.' }}
            </td>
          </tr>
          <tr
            v-for="a in rows"
            v-else
            :key="a.account_code"
            class="hover:bg-surface-muted transition-colors cursor-pointer"
            :class="{ 'opacity-60': loading }"
            @click="emit('open', a.account_code)"
          >
            <td class="px-4 py-1 text-xs font-mono whitespace-nowrap">{{ a.account_code }}</td>
            <td class="px-4 py-1 text-xs">{{ a.account_name }}</td>
            <td class="px-4 py-1 text-xs text-right tabular-nums">{{ fmtAmount(a.opening_balance) }}</td>
            <td class="px-4 py-1 text-xs text-right tabular-nums">{{ fmtAmount(a.total_debit) }}</td>
            <td class="px-4 py-1 text-xs text-right tabular-nums">{{ fmtAmount(a.total_credit) }}</td>
            <td class="px-4 py-1 text-xs text-right tabular-nums font-medium">{{ fmtAmount(a.closing_balance) }}</td>
            <td class="px-4 py-1 text-xs text-right tabular-nums">{{ fmtCount(a.row_count) }}</td>
            <td class="px-2 py-1 text-right">
              <button
                type="button"
                :aria-label="`Buka detail akun ${a.account_code} ${a.account_name ?? ''}`"
                class="p-1 rounded text-primary hover:bg-surface-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                @click.stop="emit('open', a.account_code)"
              >
                <ChevronRight class="w-3.5 h-3.5" aria-hidden="true" />
              </button>
            </td>
          </tr>
        </tbody>
        <tfoot v-if="data && rows.length" class="border-t-2 border-border bg-surface-muted font-semibold text-xs">
          <tr>
            <td colspan="2" class="px-4 py-2">TOTAL</td>
            <td class="px-4 py-2" />
            <td class="px-4 py-2 text-right tabular-nums">{{ fmtAmount(data.totals.total_debit) }}</td>
            <td class="px-4 py-2 text-right tabular-nums">{{ fmtAmount(data.totals.total_credit) }}</td>
            <td class="px-4 py-2" />
            <td class="px-4 py-2 text-right tabular-nums">{{ fmtCount(data.totals.row_count) }}</td>
            <td class="px-2 py-2" />
          </tr>
        </tfoot>
      </table>
    </div>
  </div>
</template>
