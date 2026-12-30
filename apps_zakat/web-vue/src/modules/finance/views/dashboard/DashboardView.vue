<script setup lang="ts">
import { ArrowDownToLine, ArrowUpFromLine, Info, ShieldCheck, Wallet } from 'lucide-vue-next'
import { computed, onMounted, shallowRef, watch } from 'vue'

import AsnafDonut from '@/modules/finance/components/widgets/AsnafDonutWidget.vue'
import BudgetProgress from '@/modules/finance/components/widgets/BudgetProgressWidget.vue'
import KpiCard from '@/modules/finance/components/widgets/KpiCardWidget.vue'
import TrendChart from '@/modules/finance/components/widgets/TrendChartWidget.vue'
import PeriodFilter from '@/shared/components/PeriodFilter.vue'
import DashboardBranchFilter from '@/modules/finance/components/widgets/DashboardBranchFilter.vue'
import { useDashboardBranch } from '@/modules/finance/composables/useDashboardBranch'
import { api } from '@/shared/api/client'
import DashboardUpdatedLabel from '@/shared/components/DashboardUpdatedLabel.vue'
import { useDashboardFreshness } from '@/shared/composables/useDashboardFreshness'
import { useFetch } from '@/shared/composables/useFetch'
import CollectionHcStatus from '@/shared/components/collection-dashboard/CollectionHcStatus.vue'
import type { HcStatusData } from '@/shared/components/collection-dashboard/types'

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

interface AnggaranItem {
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
const { branch, branchQuery } = useDashboardBranch()

// Per-chart fetchers — masing-masing independen. Kegagalan/lambatnya satu
// widget tidak menggagalkan widget lain.
const kpisUrl = () => `/api/finance/dashboard/finance/kpis?month=${bulan.value}&year=${tahun.value}${branchQuery()}`
const kpisQ = useFetch<{ period: string; branch?: string; kpis: Record<string, KpiCardData> }>(() => api.get(kpisUrl()), { cacheKey: kpisUrl })
const trendUrl = () => `/api/finance/dashboard/finance/trend?month=${bulan.value}&year=${tahun.value}${branchQuery()}`
const trendQ = useFetch<{ trend: TrendPoint[] }>(() => api.get(trendUrl()), { cacheKey: trendUrl })
const asnafUrl = () => `/api/finance/dashboard/finance/asnaf?month=${bulan.value}&year=${tahun.value}${branchQuery()}`
const asnafQ = useFetch<{ asnaf: AsnafItem[] }>(() => api.get(asnafUrl()), { cacheKey: asnafUrl })
const budgetUrl = () => `/api/finance/dashboard/finance/budget?year=${tahun.value}${branchQuery()}`
const budgetQ = useFetch<{ budget: AnggaranItem[] }>(() => api.get(budgetUrl()), { cacheKey: budgetUrl })

// Status upload HC (payroll ZIS rutin) — total lembaga, hanya bergantung pada tahun.
const hcUrl = () => `/api/fundraising/dashboard/hc-status?year=${tahun.value}`
const hcQ = useFetch<HcStatusData>(() => api.get(hcUrl()), { cacheKey: hcUrl })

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
}

function reloadDashboard() {
  loadAll()
  void hcQ.load()
}

const { updatedAt, busy } = useDashboardFreshness([kpisQ, trendQ, asnafQ, budgetQ, hcQ], reloadDashboard)

onMounted(reloadDashboard)
watch([bulan, tahun, branch], loadAll)
watch(tahun, () => void hcQ.load())
</script>

<template>
  <div class="space-y-6">
    <!-- Header + Period Filter -->
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 class="text-xl font-bold tracking-tight">Dashboard</h1>
        <p class="text-sm text-muted">
          {{
            kpisQ.data.value?.period
              ? `Periode ${kpisQ.data.value.period}`
              : `Periode ${tahun}-${String(bulan).padStart(2, '0')}`
          }}
          <template v-if="kpisQ.data.value?.branch"> · Cabang {{ kpisQ.data.value.branch }}</template>
        </p>
        <DashboardUpdatedLabel :updated-at="updatedAt" :busy="busy" />
      </div>
      <div data-guide="dashboard.filters" class="flex flex-wrap items-center gap-4 max-lg:w-full max-lg:min-w-0 max-lg:gap-2">
        <DashboardBranchFilter v-model="branch" class="max-lg:order-2 max-lg:w-full" />
        <PeriodFilter v-model:bulan="bulan" v-model:tahun="tahun" class="max-lg:order-1 max-lg:w-full max-lg:[&>select]:min-w-0 max-lg:[&>select]:flex-1 max-lg:[&>select]:px-2" />
      </div>
    </div>

    <!-- Info Banner saat periode dipilih belum memiliki transaksi -->
    <div
      v-if="isPeriodEmpty"
      class="flex items-start gap-2.5 rounded-lg border border-blue-200 dark:border-blue-500/30 bg-blue-50 dark:bg-blue-500/15 px-4 py-3 text-xs text-blue-800 dark:text-blue-300"
    >
      <Info class="w-4 h-4 mt-0.5 shrink-0 text-blue-600 dark:text-blue-400" />
      <span>
        Belum ada transaksi penerimaan maupun penyaluran pada periode
        <strong>{{ kpisQ.data.value?.period ?? `${tahun}-${String(bulan).padStart(2, '0')}` }}</strong>.
        Silakan pilih bulan atau tahun lain di kanan atas untuk melihat data historis.
      </span>
    </div>

    <!-- KPI row: 4 cards (1 fetch untuk 4 card) -->
    <div data-guide="dashboard.kpi" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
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
        subtitle="Total saldo rekening aktif cabang"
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

    <!-- Trend chart full width -->
    <TrendChart
      :labels="trendQ.data.value?.trend?.map((t) => t.label) ?? []"
      :collection="trendQ.data.value?.trend?.map((t) => t.collection) ?? []"
      :distribution="trendQ.data.value?.trend?.map((t) => t.distribution) ?? []"
      :loading="trendQ.loading.value"
      :error="!!trendQ.error.value"
      :error-message="trendQ.error.value ?? undefined"
    />

    <!-- Status upload HC -->
    <CollectionHcStatus
      :data="hcQ.data.value"
      :loading="hcQ.loading.value"
      :error="hcQ.error.value"
      @retry="hcQ.load()"
    />

    <!-- Bottom row: Asnaf donut + Budget progress -->
    <div data-guide="dashboard.widgets" class="grid grid-cols-1 lg:grid-cols-2 gap-4">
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
