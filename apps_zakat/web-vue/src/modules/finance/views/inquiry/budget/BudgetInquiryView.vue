<script setup lang="ts">
import { ArrowDown, ArrowUp, ChevronRight, Download, Loader2, Search, WalletCards, X } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'
import { useRouter } from 'vue-router'

import Button from '@/shared/components/Button.vue'
import BudgetSummaryCards from '@/modules/finance/components/budget/BudgetSummaryCards.vue'
import Card from '@/shared/components/Card.vue'
import CardContent from '@/shared/components/CardContent.vue'
import Input from '@/shared/components/Input.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import Select from '@/shared/components/Select.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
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

const exporting = shallowRef(false)

async function exportXlsx() {
  if (!selectedPeriodId.value) return
  exporting.value = true
  try {
    await api.downloadBlob(
      `/api/finance/budget/summary/export.xlsx?period_id=${selectedPeriodId.value}`,
      `inquiry-anggaran-${loadedPeriodValue.value}.xlsx`,
    )
    toast.success('File Excel diunduh')
  } catch (e) {
    toast.error(e instanceof ApiError ? `Export gagal: ${e.message}` : 'Export gagal')
  } finally {
    exporting.value = false
  }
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
        <div data-guide="budget-inquiry.year" class="flex items-center gap-2">
          <label for="budget-year" class="text-xs font-medium text-muted">Tahun</label>
          <Select
            id="budget-year"
            v-model="selectedPeriodId"
            size="sm"
            class="w-28"
            :disabled="periodsLoading || loading"
            @change="onPeriodChange"
          >
            <option v-if="periodsLoading" value="">Memuat…</option>
            <option v-for="p in periods" :key="p.period_id" :value="p.period_id">{{ p.period_value }}</option>
          </Select>
        </div>
        <Button size="sm" variant="outline" data-guide="budget-inquiry.export" :disabled="exporting || !hasData || rows.length === 0 || loading" @click="exportXlsx">
          <Loader2 v-if="exporting" aria-hidden="true" class="w-3.5 h-3.5 animate-spin" />
          <Download v-else aria-hidden="true" class="w-3.5 h-3.5" />
          Export Excel
        </Button>
      </template>
    </PageHeader>

    <!-- Kartu ringkasan -->
    <BudgetSummaryCards
      data-guide="budget-inquiry.summary"
      v-if="loading && !hasData || hasData && rows.length"
      :budget="summary.total_budget"
      :realization="summary.total_realization"
      :over-count="summary.over_count"
      :budget-label="`Total Anggaran ${loadedPeriodValue || ''}`"
      :loading="loading && !hasData"
    />

    <!-- Tahun tanpa anggaran -->
    <Card v-if="hasData && rows.length === 0">
      <CardContent class="flex flex-col items-center gap-2 py-14 text-center">
        <WalletCards aria-hidden="true" class="w-8 h-8 text-subtle" />
        <p class="text-sm font-medium">Belum ada anggaran untuk tahun {{ loadedPeriodValue }}</p>
        <p class="text-xs text-muted">Pilih tahun lain, atau buat anggaran lewat menu Anggaran → Buat Anggaran Baru.</p>
      </CardContent>
    </Card>

    <!-- Tabel per pemilik anggaran -->
    <div v-else-if="hasData" data-guide="budget-inquiry.table" class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 border-b border-border">
        <div data-guide="budget-inquiry.search" class="relative w-full max-w-xs">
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
        <table v-stack-mobile class="data-table" :class="loading ? 'opacity-60' : ''">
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
