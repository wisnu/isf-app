<script setup lang="ts">
import { ArrowUpFromLine, ShieldCheck, Users } from 'lucide-vue-next'
import { onMounted, shallowRef, watch } from 'vue'

import BudgetProgress from '@/modules/finance/components/widgets/BudgetProgressWidget.vue'
import KpiCard from '@/modules/finance/components/widgets/KpiCardWidget.vue'
import MemoList from '@/modules/finance/components/widgets/MemoListWidget.vue'
import PeriodFilter from '@/shared/components/PeriodFilter.vue'
import DashboardBranchFilter from '@/modules/finance/components/widgets/DashboardBranchFilter.vue'
import { useDashboardBranch } from '@/modules/finance/composables/useDashboardBranch'
import { api } from '@/shared/api/client'
import DashboardUpdatedLabel from '@/shared/components/DashboardUpdatedLabel.vue'
import { useDashboardFreshness } from '@/shared/composables/useDashboardFreshness'
import { useFetch } from '@/shared/composables/useFetch'

interface KpiCardData {
  total: number
  delta_pct: number | null
  format: string
}

interface AnggaranItem {
  owner_id: number
  owner_name: string
  budget: number
  realization: number
  pct: number
}

interface MemoItem {
  memo_id: number
  memo_number: string | null
  subject: string | null
  amount: number | null
  memo_type: string
  memo_date: string | null
}

const bulan = shallowRef(new Date().getMonth() + 1)
const tahun = shallowRef(new Date().getFullYear())
const { branch, branchQuery } = useDashboardBranch()

const kpisUrl = () => `/api/finance/dashboard/fund-distribution/kpis?month=${bulan.value}&year=${tahun.value}${branchQuery()}`
const kpisQ = useFetch<{ period: string; branch?: string; kpis: Record<string, KpiCardData> }>(() => api.get(kpisUrl()), { cacheKey: kpisUrl })
const budgetUrl = () => `/api/finance/dashboard/fund-distribution/budget?year=${tahun.value}${branchQuery()}`
const budgetQ = useFetch<{ budget: AnggaranItem[] }>(() => api.get(budgetUrl()), { cacheKey: budgetUrl })
const memoUrl = () => `/api/finance/dashboard/fund-distribution/memo?${branchQuery().slice(1)}`
const memoQ = useFetch<{ recent_memo: MemoItem[] }>(() => api.get(memoUrl()), { cacheKey: memoUrl })

function loadAll() {
  void kpisQ.load()
  void budgetQ.load()
  void memoQ.load()
}

const { updatedAt, busy } = useDashboardFreshness([kpisQ, budgetQ, memoQ], loadAll)

onMounted(loadAll)
watch([bulan, tahun, branch], loadAll)
</script>

<template>
  <div class="space-y-6">
    <!-- Header row: title + period filter -->
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 class="text-xl font-bold tracking-tight">Dashboard Penyaluran</h1>
        <p v-if="kpisQ.data.value" class="text-sm text-muted">
          Periode {{ kpisQ.data.value.period }}
          <template v-if="kpisQ.data.value.branch"> · Cabang {{ kpisQ.data.value.branch }}</template>
        </p>
        <DashboardUpdatedLabel :updated-at="updatedAt" :busy="busy" />
      </div>
      <div data-guide="dashboard-distribution.filters" class="flex flex-wrap items-center gap-4 max-lg:w-full max-lg:min-w-0 max-lg:gap-2">
        <DashboardBranchFilter v-model="branch" class="max-lg:order-2 max-lg:w-full" />
        <PeriodFilter v-model:bulan="bulan" v-model:tahun="tahun" class="max-lg:order-1 max-lg:w-full max-lg:[&>select]:min-w-0 max-lg:[&>select]:flex-1 max-lg:[&>select]:px-2" />
      </div>
    </div>

    <!-- Row 1: 3 KPI cards -->
    <div data-guide="dashboard-distribution.kpi" class="grid grid-cols-1 sm:grid-cols-3 gap-4">
      <KpiCard
        label="Total Penyaluran"
        :icon="ArrowUpFromLine"
        :amount="kpisQ.data.value?.kpis?.distribution?.total ?? 0"
        :delta-pct="kpisQ.data.value?.kpis?.distribution?.delta_pct ?? 0"
        :loading="kpisQ.loading.value"
        :error="!!kpisQ.error.value"
        :error-message="kpisQ.error.value ?? undefined"
      />
      <KpiCard
        label="Mustahiq"
        :icon="Users"
        :amount="kpisQ.data.value?.kpis?.mustahiq?.total ?? 0"
        :delta-pct="0"
        format="count"
        :loading="kpisQ.loading.value"
        :error="!!kpisQ.error.value"
        :error-message="kpisQ.error.value ?? undefined"
      />
      <KpiCard
        label="Pending Otorisasi"
        :icon="ShieldCheck"
        tone="warning"
        :amount="kpisQ.data.value?.kpis?.authorization_pending?.total ?? 0"
        :delta-pct="0"
        format="count"
        :loading="kpisQ.loading.value"
        :error="!!kpisQ.error.value"
        :error-message="kpisQ.error.value ?? undefined"
      />
    </div>

    <!-- Row 2: Budget progress + Memo list side by side -->
    <div data-guide="dashboard-distribution.widgets" class="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <BudgetProgress
        :items="budgetQ.data.value?.budget ?? []"
        :loading="budgetQ.loading.value"
        :error="!!budgetQ.error.value"
        :error-message="budgetQ.error.value ?? undefined"
      />
      <MemoList
        :items="memoQ.data.value?.recent_memo ?? []"
        :loading="memoQ.loading.value"
        :error="!!memoQ.error.value"
        :error-message="memoQ.error.value ?? undefined"
      />
    </div>
  </div>
</template>
