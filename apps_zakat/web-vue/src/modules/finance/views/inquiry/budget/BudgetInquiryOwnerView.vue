<script setup lang="ts">
import { ArrowLeft, ChevronRight, Search, X } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import BudgetSummaryCards from '@/modules/finance/components/budget/BudgetSummaryCards.vue'
import Input from '@/shared/components/Input.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import { api, ApiError } from '@/shared/api/client'
import { formatIdr } from '@/shared/utils/format'
import { useToast } from '@/shared/composables/useToast'

// ── Types ─────────────────────────────────────────────────────────────────────

interface BudgetDetailRow {
  budget_id: number
  budget_code: string
  item_group: string
  item_name: string
  amount: number
  realization: number
  owner_name: string
  period_value: number
}

interface BudgetListResponse {
  rows: BudgetDetailRow[]
  pagination: { page: number; total: number; total_pages: number }
}

// ── Route params ──────────────────────────────────────────────────────────────

const route = useRoute()
const router = useRouter()
const toast = useToast()

const ownerId = Number(route.params.owner_id)
const periodId = Number(route.query.period_id)
const ownerName = String(route.query.owner_name ?? '').trim()
const periodLabel = String(route.query.period_value ?? '')

// ── State ─────────────────────────────────────────────────────────────────────

const rows = ref<BudgetDetailRow[]>([])
const loading = shallowRef(false)
const search = shallowRef('')

const summary = computed(() => {
  const total_budget = rows.value.reduce((s, r) => s + (r.amount || 0), 0)
  const total_realization = rows.value.reduce((s, r) => s + (r.realization || 0), 0)
  return {
    total_budget,
    total_realization,
    total_remaining: total_budget - total_realization,
    over_count: rows.value.filter((r) => r.realization > r.amount).length,
  }
})

const visibleRows = computed(() => {
  const q = search.value.trim().toLowerCase()
  if (!q) return rows.value
  return rows.value.filter((r) =>
    [r.budget_code, r.item_group, r.item_name].some((v) => (v ?? '').toLowerCase().includes(q)),
  )
})

// ── Load data ─────────────────────────────────────────────────────────────────

async function loadData() {
  loading.value = true
  try {
    // API membatasi 100 baris per halaman — ambil semua halaman (item per pemilik biasanya < 100).
    const all: BudgetDetailRow[] = []
    let page = 1
    let totalPages = 1
    do {
      const params = new URLSearchParams({
        owner_id: String(ownerId),
        period_id: String(periodId),
        page: String(page),
        limit: '100',
      })
      const res = await api.get<BudgetListResponse>(`/api/finance/budget/?${params}`)
      all.push(...(res.rows ?? []))
      totalPages = res.pagination?.total_pages ?? 1
      page += 1
    } while (page <= totalPages)
    rows.value = all.sort((a, b) => a.budget_code.localeCompare(b.budget_code))
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat detail anggaran')
  } finally {
    loading.value = false
  }
}

function goToTransaksi(row: BudgetDetailRow) {
  router.push({
    name: 'finance-budget-inquiry-transactions',
    params: { budget_id: row.budget_id },
    query: {
      budget_code: row.budget_code,
      owner_name: ownerName,
      period_value: periodLabel,
      item_group: row.item_group,
      item_name: row.item_name,
    },
  })
}

onMounted(loadData)
</script>

<template>
  <div class="space-y-4">
    <div>
      <button
        type="button"
        data-guide="budget-owner.back"
        class="mb-1 inline-flex items-center gap-1 text-xs text-muted hover:text-primary"
        @click="router.push({ name: 'finance-budget-inquiry' })"
      >
        <ArrowLeft aria-hidden="true" class="w-3.5 h-3.5" /> Inquiry Anggaran
      </button>
      <PageHeader
        :title="ownerName || 'Detail Anggaran'"
        :subtitle="`Rincian anggaran per item · tahun ${periodLabel}`"
      />
    </div>

    <BudgetSummaryCards
      data-guide="budget-owner.summary"
      :budget="summary.total_budget"
      :realization="summary.total_realization"
      :over-count="summary.over_count"
      over-unit="item"
      :loading="loading"
    />

    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 border-b border-border">
        <div data-guide="budget-owner.search" class="relative w-full max-w-xs">
          <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input v-model="search" size="sm" class="w-full pl-8 pr-8" placeholder="Cari kode / kegiatan / kebutuhan…" aria-label="Cari item anggaran" />
          <button
            v-if="search"
            aria-label="Hapus pencarian"
            class="absolute right-2 top-1/2 -translate-y-1/2 text-muted hover:text-foreground"
            @click="search = ''"
          >
            <X aria-hidden="true" class="w-3 h-3" />
          </button>
        </div>
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat…</template>
          <template v-else>{{ visibleRows.length }} dari {{ rows.length }} item anggaran · klik baris untuk transaksi</template>
        </span>
      </div>

      <div class="overflow-x-auto">
        <table data-guide="budget-owner.table" class="data-table">
          <thead>
            <tr>
              <th class="text-center w-10">No</th>
              <th>Kode</th>
              <th>Kelompok Kegiatan</th>
              <th>Rincian Kebutuhan</th>
              <th class="text-right">Anggaran</th>
              <th class="text-right">Realisasi</th>
              <th class="text-right">Sisa</th>
              <th class="text-right w-20">Serap</th>
              <th class="w-8"><span class="sr-only">Transaksi</span></th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td colspan="9" class="py-8 text-center text-muted">Memuat…</td>
            </tr>
            <tr v-else-if="rows.length === 0">
              <td colspan="9" class="py-8 text-center text-muted">Tidak ada item anggaran untuk pemilik ini.</td>
            </tr>
            <tr v-else-if="visibleRows.length === 0">
              <td colspan="9" class="py-8 text-center text-muted">Tidak ada item yang cocok dengan “{{ search }}”.</td>
            </tr>
            <tr
              v-for="(row, idx) in visibleRows"
              :key="row.budget_id"
              class="group cursor-pointer"
              tabindex="0"
              @click="goToTransaksi(row)"
              @keydown.enter="goToTransaksi(row)"
            >
              <td class="text-center text-muted">{{ idx + 1 }}</td>
              <td class="font-mono">{{ row.budget_code }}</td>
              <td class="cell-text">{{ row.item_group }}</td>
              <td class="cell-text group-hover:text-primary">{{ row.item_name }}</td>
              <td class="text-right tabular-nums">{{ formatIdr(row.amount) }}</td>
              <td class="text-right tabular-nums">{{ row.realization ? formatIdr(row.realization) : '—' }}</td>
              <td
                class="text-right tabular-nums font-medium"
                :class="row.amount - row.realization < 0 ? 'text-destructive' : ''"
              >
                {{ formatIdr(row.amount - row.realization) }}
              </td>
              <td class="text-right tabular-nums text-secondary">
                {{ row.amount > 0 ? `${((row.realization / row.amount) * 100).toLocaleString('id-ID', { maximumFractionDigits: 1 })}%` : '—' }}
              </td>
              <td class="text-subtle group-hover:text-primary">
                <ChevronRight aria-hidden="true" class="w-4 h-4" />
              </td>
            </tr>
          </tbody>
          <tfoot v-if="rows.length > 0 && !search">
            <tr>
              <td colspan="4">Total</td>
              <td class="text-right tabular-nums">{{ formatIdr(summary.total_budget) }}</td>
              <td class="text-right tabular-nums">{{ formatIdr(summary.total_realization) }}</td>
              <td class="text-right tabular-nums" :class="summary.total_remaining < 0 ? 'text-destructive' : ''">
                {{ formatIdr(summary.total_remaining) }}
              </td>
              <td class="text-right tabular-nums">
                {{ summary.total_budget > 0 ? `${((summary.total_realization / summary.total_budget) * 100).toLocaleString('id-ID', { maximumFractionDigits: 1 })}%` : '—' }}
              </td>
              <td />
            </tr>
          </tfoot>
        </table>
      </div>
    </div>
  </div>
</template>
