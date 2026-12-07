<script setup lang="ts">
import { ArrowDown, ArrowUp, ChevronRight, Download, Loader2, Search, WalletCards, X } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'
import { useRouter } from 'vue-router'

import Button from '@/shared/components/Button.vue'
import Card from '@/shared/components/Card.vue'
import CardContent from '@/shared/components/CardContent.vue'
import Input from '@/shared/components/Input.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import Select from '@/shared/components/Select.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { downloadBlob } from '@/shared/utils/download'
import { formatIdr } from '@/shared/utils/format'

const CACHE_KEY = 'budget-inquiry-state'

// ── Types ─────────────────────────────────────────────────────────────────────

interface Period { period_id: number; period_value: number }

interface OwnerSummaryRow {
  owner_id: number
  owner_name: string
  total_budget: number
  total_realization: number
  remaining: number
}

interface SummaryResponse {
  period_id: number
  period_value: number
  rows: OwnerSummaryRow[]
}

type SortKey = 'owner_name' | 'total_budget' | 'total_realization' | 'remaining' | 'pct'

// ── State ─────────────────────────────────────────────────────────────────────

const router = useRouter()
const toast = useToast()

const periods = ref<Period[]>([])
const periodsLoading = shallowRef(false)
const selectedPeriodId = shallowRef<number | ''>('')
const loadedPeriodValue = shallowRef(0)

const rows = ref<OwnerSummaryRow[]>([])
const loading = shallowRef(false)
const hasData = shallowRef(false)

const search = shallowRef('')
const sortKey = shallowRef<SortKey>('total_budget')
const sortDesc = shallowRef(true)

// ── Derived ───────────────────────────────────────────────────────────────────

function pctOf(realization: number, budget: number): number | null {
  return budget > 0 ? (realization / budget) * 100 : null
}

const summary = computed(() => {
  const total_budget = rows.value.reduce((s, r) => s + (r.total_budget || 0), 0)
  const total_realization = rows.value.reduce((s, r) => s + (r.total_realization || 0), 0)
  return {
    total_budget,
    total_realization,
    total_remaining: total_budget - total_realization,
    pct: pctOf(total_realization, total_budget),
    over_count: rows.value.filter((r) => r.remaining < 0).length,
  }
})

const visibleRows = computed(() => {
  const q = search.value.trim().toLowerCase()
  const list = q ? rows.value.filter((r) => r.owner_name.toLowerCase().includes(q)) : [...rows.value]
  const dir = sortDesc.value ? -1 : 1
  return list.sort((a, b) => {
    if (sortKey.value === 'owner_name') return a.owner_name.localeCompare(b.owner_name) * dir
    const va = sortKey.value === 'pct' ? (pctOf(a.total_realization, a.total_budget) ?? -1) : a[sortKey.value]
    const vb = sortKey.value === 'pct' ? (pctOf(b.total_realization, b.total_budget) ?? -1) : b[sortKey.value]
    return (va - vb) * dir
  })
})

/** Warna bar penyerapan: > 100% lewat anggaran, ≥ 80% mendekati batas. */
function pctTone(pct: number | null): string {
  if (pct === null) return 'bg-border'
  if (pct > 100) return 'bg-destructive'
  if (pct >= 80) return 'bg-warning'
  return 'bg-primary'
}

function pctLabel(pct: number | null): string {
  return pct === null ? '—' : `${pct.toLocaleString('id-ID', { maximumFractionDigits: 1 })}%`
}

function toggleSort(key: SortKey) {
  if (sortKey.value === key) sortDesc.value = !sortDesc.value
  else {
    sortKey.value = key
    sortDesc.value = key !== 'owner_name'
  }
}

// ── Load ──────────────────────────────────────────────────────────────────────

async function loadPeriods() {
  periodsLoading.value = true
  try {
    const res = await api.get<{ data: Period[] }>('/api/finance/budget/periods')
    periods.value = [...(res.data ?? [])].sort((a, b) => b.period_value - a.period_value)
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat daftar tahun')
  } finally {
    periodsLoading.value = false
  }
}

/** Tahun default: tahun berjalan, atau tahun terdekat sebelumnya bila belum ada. */
function defaultPeriodId(): number | '' {
  const year = new Date().getFullYear()
  const match = periods.value.find((p) => p.period_value === year)
    ?? periods.value.find((p) => p.period_value < year)
    ?? periods.value[0]
  return match?.period_id ?? ''
}

async function load() {
  if (!selectedPeriodId.value) return
  loading.value = true
  try {
    const res = await api.get<SummaryResponse>(`/api/finance/budget/summary?period_id=${selectedPeriodId.value}`)
    rows.value = (res.rows ?? []).map((r) => ({ ...r, owner_name: r.owner_name.trim() }))
    loadedPeriodValue.value = res.period_value
    hasData.value = true
    sessionStorage.setItem(CACHE_KEY, JSON.stringify({ periodId: selectedPeriodId.value }))
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat inquiry anggaran')
    rows.value = []
    hasData.value = false
  } finally {
    loading.value = false
  }
}

function onPeriodChange() {
  search.value = ''
  load()
}

// ── Actions ───────────────────────────────────────────────────────────────────

function goToDetail(row: OwnerSummaryRow) {
  router.push({
    name: 'finance-budget-inquiry-owner',
    params: { owner_id: row.owner_id },
    query: {
      period_id: selectedPeriodId.value,
      owner_name: row.owner_name,
      period_value: loadedPeriodValue.value,
    },
  })
}

function exportCsv() {
  const esc = (v: string | number) => {
    const s = String(v)
    return /[";\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
  }
  const num = (n: number) => (Math.round(n * 100) / 100).toFixed(2).replace('.', ',')
  const lines = [
    ['No', 'Pemilik Anggaran', 'Anggaran', 'Realisasi', 'Sisa', '% Realisasi'].join(';'),
    ...visibleRows.value.map((r, i) => {
      const pct = pctOf(r.total_realization, r.total_budget)
      return [i + 1, esc(r.owner_name), num(r.total_budget), num(r.total_realization), num(r.remaining), pct === null ? '' : num(pct)].join(';')
    }),
    ['', 'Total', num(summary.value.total_budget), num(summary.value.total_realization), num(summary.value.total_remaining), summary.value.pct === null ? '' : num(summary.value.pct)].join(';'),
  ]
  // BOM agar Excel membaca UTF-8; pemisah ';' sesuai locale Indonesia.
  downloadBlob(new Blob(['﻿' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' }), `inquiry-anggaran-${loadedPeriodValue.value}.csv`)
  toast.success('File CSV diunduh')
}

onMounted(async () => {
  await loadPeriods()
  let initial: number | '' = ''
  try {
    const cached = JSON.parse(sessionStorage.getItem(CACHE_KEY) ?? 'null') as { periodId?: number } | null
    if (cached?.periodId && periods.value.some((p) => p.period_id === cached.periodId)) initial = cached.periodId
  } catch {
    sessionStorage.removeItem(CACHE_KEY)
  }
  selectedPeriodId.value = initial || defaultPeriodId()
  await load()
})

const columns: { key: SortKey; label: string; align: 'left' | 'right' }[] = [
  { key: 'owner_name', label: 'Pemilik Anggaran', align: 'left' },
  { key: 'total_budget', label: 'Anggaran', align: 'right' },
  { key: 'total_realization', label: 'Realisasi', align: 'right' },
  { key: 'remaining', label: 'Sisa', align: 'right' },
  { key: 'pct', label: 'Penyerapan', align: 'left' },
]
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Inquiry Anggaran" subtitle="Penyerapan anggaran per pemilik anggaran dalam satu tahun">
      <template #actions>
        <Button size="sm" variant="outline" :disabled="!hasData || rows.length === 0 || loading" @click="exportCsv">
          <Download aria-hidden="true" class="w-3.5 h-3.5" /> Export CSV
        </Button>
      </template>
    </PageHeader>

    <!-- Ringkasan + pemilih tahun -->
    <Card>
      <CardContent class="p-0">
        <div class="flex flex-wrap items-center gap-x-6 gap-y-4 px-5 py-4">
          <div class="w-36">
            <label for="budget-year" class="mb-1 block text-xs font-medium text-muted">Tahun anggaran</label>
            <Select
              id="budget-year"
              v-model="selectedPeriodId"
              size="sm"
              :disabled="periodsLoading || loading"
              @change="onPeriodChange"
            >
              <option v-if="periodsLoading" value="">Memuat…</option>
              <option v-for="p in periods" :key="p.period_id" :value="p.period_id">{{ p.period_value }}</option>
            </Select>
          </div>

          <template v-if="hasData && rows.length">
            <div class="h-10 w-px bg-border max-sm:hidden" />
            <div>
              <p class="text-xs text-muted">Total anggaran</p>
              <p class="text-lg font-semibold tabular-nums">{{ formatIdr(summary.total_budget) }}</p>
            </div>
            <div>
              <p class="text-xs text-muted">Realisasi</p>
              <p class="text-lg font-semibold tabular-nums">{{ formatIdr(summary.total_realization) }}</p>
            </div>
            <div>
              <p class="text-xs text-muted">Sisa anggaran</p>
              <p class="text-lg font-semibold tabular-nums" :class="summary.total_remaining < 0 ? 'text-destructive' : 'text-positive'">
                {{ formatIdr(summary.total_remaining) }}
              </p>
            </div>
            <div class="min-w-[12rem] flex-1">
              <div class="flex items-baseline justify-between">
                <p class="text-xs text-muted">Penyerapan</p>
                <p class="text-sm font-semibold tabular-nums">{{ pctLabel(summary.pct) }}</p>
              </div>
              <div class="mt-1.5 h-2 rounded-full bg-surface-muted overflow-hidden">
                <div class="h-full rounded-full" :class="pctTone(summary.pct)" :style="{ width: `${Math.min(summary.pct ?? 0, 100)}%` }" />
              </div>
              <p v-if="summary.over_count" class="mt-1 text-2xs text-destructive">
                {{ summary.over_count }} pemilik anggaran melebihi anggaran
              </p>
            </div>
          </template>
        </div>
      </CardContent>
    </Card>

    <!-- Memuat (pertama kali) -->
    <div v-if="loading && !hasData" class="flex items-center justify-center gap-2 py-16 text-sm text-muted">
      <Loader2 aria-hidden="true" class="w-4 h-4 animate-spin" /> Memuat anggaran…
    </div>

    <!-- Tahun tanpa anggaran -->
    <Card v-else-if="hasData && rows.length === 0">
      <CardContent class="flex flex-col items-center gap-2 py-14 text-center">
        <WalletCards aria-hidden="true" class="w-8 h-8 text-subtle" />
        <p class="text-sm font-medium">Belum ada anggaran untuk tahun {{ loadedPeriodValue }}</p>
        <p class="text-xs text-muted">Pilih tahun lain, atau buat anggaran lewat menu Anggaran → Buat Anggaran Baru.</p>
      </CardContent>
    </Card>

    <!-- Tabel per pemilik anggaran -->
    <div v-else-if="hasData" class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 border-b border-border">
        <div class="relative w-full max-w-xs">
          <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input v-model="search" size="sm" class="w-full pl-8 pr-8" placeholder="Cari pemilik anggaran…" aria-label="Cari pemilik anggaran" />
          <button
            v-if="search"
            aria-label="Hapus pencarian"
            class="absolute right-2 top-1/2 -translate-y-1/2 text-muted hover:text-foreground"
            @click="search = ''"
          >
            <X aria-hidden="true" class="w-3 h-3" />
          </button>
        </div>
        <span class="flex items-center gap-1.5 text-xs text-muted tabular-nums">
          <Loader2 v-if="loading" aria-hidden="true" class="w-3 h-3 animate-spin" />
          {{ visibleRows.length }} dari {{ rows.length }} pemilik anggaran · klik baris untuk rincian
        </span>
      </div>

      <div class="overflow-x-auto">
        <table class="data-table" :class="loading ? 'opacity-60' : ''">
          <thead>
            <tr>
              <th class="text-center w-10">No</th>
              <th
                v-for="c in columns"
                :key="c.key"
                :class="[c.align === 'right' ? 'text-right' : '', c.key === 'pct' ? 'w-56' : '']"
                :aria-sort="sortKey === c.key ? (sortDesc ? 'descending' : 'ascending') : 'none'"
              >
                <button
                  type="button"
                  class="inline-flex items-center gap-1 uppercase hover:text-foreground"
                  :class="sortKey === c.key ? 'text-foreground' : ''"
                  @click="toggleSort(c.key)"
                >
                  {{ c.label }}
                  <ArrowDown v-if="sortKey === c.key && sortDesc" aria-hidden="true" class="w-3 h-3" />
                  <ArrowUp v-else-if="sortKey === c.key" aria-hidden="true" class="w-3 h-3" />
                </button>
              </th>
              <th class="w-8"><span class="sr-only">Rincian</span></th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="visibleRows.length === 0">
              <td colspan="8" class="py-8 text-center text-muted">Tidak ada pemilik anggaran yang cocok dengan “{{ search }}”.</td>
            </tr>
            <tr
              v-for="(row, idx) in visibleRows"
              :key="row.owner_id"
              class="group cursor-pointer"
              tabindex="0"
              @click="goToDetail(row)"
              @keydown.enter="goToDetail(row)"
            >
              <td class="text-center text-muted">{{ idx + 1 }}</td>
              <td class="font-medium group-hover:text-primary">{{ row.owner_name }}</td>
              <td class="text-right tabular-nums">{{ formatIdr(row.total_budget) }}</td>
              <td class="text-right tabular-nums">{{ formatIdr(row.total_realization) }}</td>
              <td class="text-right tabular-nums font-medium" :class="row.remaining < 0 ? 'text-destructive' : ''">
                {{ formatIdr(row.remaining) }}
              </td>
              <td>
                <div class="flex items-center gap-2">
                  <div class="h-1.5 flex-1 rounded-full bg-surface-muted overflow-hidden">
                    <div
                      class="h-full rounded-full"
                      :class="pctTone(pctOf(row.total_realization, row.total_budget))"
                      :style="{ width: `${Math.min(pctOf(row.total_realization, row.total_budget) ?? 0, 100)}%` }"
                    />
                  </div>
                  <span
                    class="w-14 text-right tabular-nums"
                    :class="row.remaining < 0 ? 'text-destructive font-medium' : 'text-secondary'"
                  >
                    {{ pctLabel(pctOf(row.total_realization, row.total_budget)) }}
                  </span>
                </div>
              </td>
              <td class="text-subtle group-hover:text-primary">
                <ChevronRight aria-hidden="true" class="w-4 h-4" />
              </td>
            </tr>
          </tbody>
          <tfoot v-if="visibleRows.length > 0 && !search">
            <tr>
              <td colspan="2">Total</td>
              <td class="text-right tabular-nums">{{ formatIdr(summary.total_budget) }}</td>
              <td class="text-right tabular-nums">{{ formatIdr(summary.total_realization) }}</td>
              <td class="text-right tabular-nums" :class="summary.total_remaining < 0 ? 'text-destructive' : ''">
                {{ formatIdr(summary.total_remaining) }}
              </td>
              <td>
                <span class="block text-right pr-0 tabular-nums">{{ pctLabel(summary.pct) }}</span>
              </td>
              <td />
            </tr>
          </tfoot>
        </table>
      </div>
    </div>
  </div>
</template>
