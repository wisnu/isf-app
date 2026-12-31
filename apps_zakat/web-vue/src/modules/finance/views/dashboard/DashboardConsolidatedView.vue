<script setup lang="ts">
import { ArrowDownToLine, ArrowUpFromLine, Building2, Info, ShieldCheck, Wallet } from 'lucide-vue-next'
import { computed, onMounted, shallowRef, watch } from 'vue'

import AsnafDonut from '@/modules/finance/components/widgets/AsnafDonutWidget.vue'
import BranchSummary from '@/modules/finance/components/widgets/BranchSummaryWidget.vue'
import type { BranchSummaryItem } from '@/modules/finance/components/widgets/BranchSummaryWidget.vue'
import BudgetProgress from '@/modules/finance/components/widgets/BudgetProgressWidget.vue'
import KpiCard from '@/modules/finance/components/widgets/KpiCardWidget.vue'
import TrendChart from '@/modules/finance/components/widgets/TrendChartWidget.vue'
import PeriodFilter from '@/shared/components/PeriodFilter.vue'
import { api } from '@/shared/api/client'
import DashboardUpdatedLabel from '@/shared/components/DashboardUpdatedLabel.vue'
import { useDashboardFreshness } from '@/shared/composables/useDashboardFreshness'
import { useFetch } from '@/shared/composables/useFetch'

// Dashboard Konsolidasi — agregat SELURUH cabang (menu dashboard.consolidated).
// BFF hanya melayani user branch_access='all' (403 BRANCH_DENIED untuk single).
// Tiap widget di-fetch independen (lihat CLAUDE.md "Dashboard — Independent Widget Load").

interface KpiCardData {
  total: number
  delta_pct: number | null
  format: string
}

interface TrendPoint {
  label: string
  collection: number
  distribution: number
}

interface BudgetItem {
  owner_id: number
  owner_name: string
  budget: number
  realization: number
  pct: number
}

interface AsnafItem {
  label: string
  count: number
}

const bulan = shallowRef(new Date().getMonth() + 1)
const tahun = shallowRef(new Date().getFullYear())

const BASE = '/api/finance/dashboard/consolidated'

const kpisUrl = () => `${BASE}/kpis?month=${bulan.value}&year=${tahun.value}`
const kpisQ = useFetch<{ period: string; kpis: Record<string, KpiCardData> }>(() => api.get(kpisUrl()), { cacheKey: kpisUrl })
const trendUrl = () => `${BASE}/trend?month=${bulan.value}&year=${tahun.value}`
const trendQ = useFetch<{ trend: TrendPoint[] }>(() => api.get(trendUrl()), { cacheKey: trendUrl })
const asnafUrl = () => `${BASE}/asnaf?month=${bulan.value}&year=${tahun.value}`
const asnafQ = useFetch<{ asnaf: AsnafItem[] }>(() => api.get(asnafUrl()), { cacheKey: asnafUrl })
const budgetUrl = () => `${BASE}/budget?year=${tahun.value}`
const budgetQ = useFetch<{ budget: BudgetItem[] }>(() => api.get(budgetUrl()), { cacheKey: budgetUrl })
const byBranchUrl = () => `${BASE}/by-branch?month=${bulan.value}&year=${tahun.value}`
const byBranchQ = useFetch<{ period: string; branches: BranchSummaryItem[] }>(() => api.get(byBranchUrl()), { cacheKey: byBranchUrl })

const periodLabel = computed(
  () => kpisQ.data.value?.period ?? `${tahun.value}-${String(bulan.value).padStart(2, '0')}`,
)

const isPeriodEmpty = computed(
  () =>
    !kpisQ.loading.value &&
    !kpisQ.error.value &&
    !!kpisQ.data.value &&
    (kpisQ.data.value.kpis?.collection?.total ?? 0) === 0 &&
    (kpisQ.data.value.kpis?.distribution?.total ?? 0) === 0,
)

function loadAll() {
  void kpisQ.load()
  void trendQ.load()
  void asnafQ.load()
  void budgetQ.load()
  void byBranchQ.load()
}

const { updatedAt, busy } = useDashboardFreshness([kpisQ, trendQ, asnafQ, budgetQ, byBranchQ], loadAll)

onMounted(loadAll)
watch([bulan, tahun], loadAll)
</script>

<template>
  <div class="space-y-6">
    <!-- Header + Period Filter -->
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 class="text-xl font-bold tracking-tight">Dashboard Konsolidasi</h1>
        <p class="flex items-center gap-1.5 text-sm text-muted">
          <Building2 class="h-4 w-4" />
          Seluruh cabang · Periode {{ periodLabel }}
        </p>
        <DashboardUpdatedLabel :updated-at="updatedAt" :busy="busy" />
      </div>
      <PeriodFilter data-guide="dashboard-consolidated.filters" v-model:bulan="bulan" v-model:tahun="tahun" class="max-lg:w-full max-lg:[&>select]:min-w-0 max-lg:[&>select]:flex-1 max-lg:[&>select]:px-2" />
    </div>

    <div
      v-if="isPeriodEmpty"
      class="flex items-start gap-2.5 rounded-lg border border-blue-200 dark:border-blue-500/30 bg-blue-50 dark:bg-blue-500/15 px-4 py-3 text-xs text-blue-800 dark:text-blue-300"
    >
      <Info class="mt-0.5 h-4 w-4 shrink-0 text-blue-600 dark:text-blue-400" />
      <span>
        Belum ada transaksi penerimaan maupun penyaluran di seluruh cabang pada periode
        <strong>{{ periodLabel }}</strong>. Silakan pilih bulan atau tahun lain.
      </span>
    </div>

    <!-- KPI row -->
    <div data-guide="dashboard-consolidated.kpi" class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <KpiCard
        label="Penerimaan"
        :icon="ArrowDownToLine"
        :amount="kpisQ.data.value?.kpis?.collection?.total ?? 0"
        :delta-pct="kpisQ.data.value?.kpis?.collection?.delta_pct ?? null"
        :loading="kpisQ.loading.value"
        :error="!!kpisQ.error.value"
        :error-message="kpisQ.error.value ?? undefined"
      />
      <KpiCard
        label="Penyaluran"
        :icon="ArrowUpFromLine"
        :amount="kpisQ.data.value?.kpis?.distribution?.total ?? 0"
        :delta-pct="kpisQ.data.value?.kpis?.distribution?.delta_pct ?? null"
        :loading="kpisQ.loading.value"
        :error="!!kpisQ.error.value"
        :error-message="kpisQ.error.value ?? undefined"
      />
      <KpiCard
        label="Saldo Kas/Bank"
        :icon="Wallet"
        :amount="kpisQ.data.value?.kpis?.balance?.total ?? 0"
        :show-delta="false"
        subtitle="Total saldo rekening aktif seluruh cabang"
        :loading="kpisQ.loading.value"
        :error="!!kpisQ.error.value"
        :error-message="kpisQ.error.value ?? undefined"
      />
      <KpiCard
        label="Pending Otorisasi"
        :icon="ShieldCheck"
        tone="warning"
        :amount="kpisQ.data.value?.kpis?.authorization_pending?.total ?? 0"
        :show-delta="false"
        subtitle="Menunggu persetujuan"
        format="count"
        :loading="kpisQ.loading.value"
        :error="!!kpisQ.error.value"
        :error-message="kpisQ.error.value ?? undefined"
      />
    </div>

    <!-- Per-branch summary -->
    <BranchSummary
      :items="byBranchQ.data.value?.branches ?? []"
      :loading="byBranchQ.loading.value"
      :error="!!byBranchQ.error.value"
      :error-message="byBranchQ.error.value ?? undefined"
    />

    <!-- Trend -->
    <TrendChart
      :labels="trendQ.data.value?.trend?.map((t) => t.label) ?? []"
      :collection="trendQ.data.value?.trend?.map((t) => t.collection) ?? []"
      :distribution="trendQ.data.value?.trend?.map((t) => t.distribution) ?? []"
      :loading="trendQ.loading.value"
      :error="!!trendQ.error.value"
      :error-message="trendQ.error.value ?? undefined"
    />

    <!-- Asnaf + Budget -->
    <div data-guide="dashboard-consolidated.widgets" class="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <AsnafDonut
        :items="(asnafQ.data.value?.asnaf ?? []).map((a) => ({ label: a.label, value: a.count }))"
        value-format="count"
        :loading="asnafQ.loading.value"
        :error="!!asnafQ.error.value"
        :error-message="asnafQ.error.value ?? undefined"
      />
      <BudgetProgress
        :items="budgetQ.data.value?.budget ?? []"
        :loading="budgetQ.loading.value"
        :error="!!budgetQ.error.value"
        :error-message="budgetQ.error.value ?? undefined"
      />
    </div>
  </div>
</template>
