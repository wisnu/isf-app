<script setup lang="ts">
import { Building2, RefreshCw } from 'lucide-vue-next'
import { computed, onMounted } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import Button from '@/shared/components/Button.vue'
import PeriodFilter from '@/shared/components/PeriodFilter.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'

import CollectionHcStatus from './CollectionHcStatus.vue'
import CollectionFundDonut from './CollectionFundDonut.vue'
import CollectionKpiCards from './CollectionKpiCards.vue'
import CollectionQueueCards from './CollectionQueueCards.vue'
import CollectionTopDonors from './CollectionTopDonors.vue'
import CollectionTrendChart from './CollectionTrendChart.vue'
import { useCollectionDashboard } from './useCollectionDashboard'

const auth = useAuthStore()
const d = useCollectionDashboard()

const branchOptions = computed(() => (auth.user?.branches ?? []).map((b) => ({ value: b, label: b })))
const anyLoading = computed(
  () =>
    d.kpis.loading.value ||
    d.trend.loading.value ||
    d.composition.loading.value ||
    d.topDonors.loading.value ||
    d.queue.loading.value ||
    d.hcStatus.loading.value,
)

// Dashboard: auto-load saat mount (pengecualian eksplisit — bukan halaman laporan).
onMounted(() => {
  void d.loadAll()
})
</script>

<template>
  <div class="space-y-6">
    <!-- Filter -->
    <div class="flex flex-wrap items-center justify-between gap-4 max-lg:grid max-lg:grid-cols-[minmax(0,1fr)_auto] max-lg:gap-2">
      <div class="flex flex-wrap items-center gap-4 max-lg:contents">
        <PeriodFilter v-model:bulan="d.month.value" v-model:tahun="d.year.value" class="max-lg:col-span-2 max-lg:[&>select]:min-w-0 max-lg:[&>select]:flex-1 max-lg:[&>select]:px-2" />
        <div v-if="d.isAllBranch.value" class="flex items-center gap-2 max-lg:min-w-0">
          <span class="text-sm text-muted">Cabang:</span>
          <div class="w-48 max-lg:min-w-0 max-lg:flex-1">
            <SearchSelect
              v-model="d.branch.value"
              :options="branchOptions"
              all-label="Semua cabang"
              placeholder="Semua cabang"
            />
          </div>
        </div>
        <span
          v-else
          class="inline-flex h-10 items-center gap-1.5 rounded-md border border-border bg-surface px-3 text-sm text-foreground"
        >
          <Building2 class="h-4 w-4 text-muted" aria-hidden="true" />
          {{ auth.user?.primary_branch ?? '–' }}
        </span>
      </div>
      <Button variant="outline" size="sm" class="max-lg:px-2" :disabled="anyLoading" aria-label="Muat ulang dashboard" @click="d.loadAll()">
        <RefreshCw class="w-3.5 h-3.5 lg:mr-1" :class="anyLoading ? 'animate-spin' : ''" aria-hidden="true" />
        <span class="max-lg:sr-only">Refresh</span>
      </Button>
    </div>

    <CollectionKpiCards
      :data="d.kpis.data.value"
      :loading="d.kpis.loading.value"
      :error="d.kpis.error.value"
      @retry="d.reloadOne(d.kpis)"
    />

    <CollectionQueueCards
      :data="d.queue.data.value"
      :loading="d.queue.loading.value"
      :error="d.queue.error.value"
      @retry="d.reloadOne(d.queue)"
    />

    <CollectionHcStatus
      :data="d.hcStatus.data.value"
      :loading="d.hcStatus.loading.value"
      :error="d.hcStatus.error.value"
      @retry="d.reloadOne(d.hcStatus)"
    />

    <div class="grid grid-cols-1 lg:grid-cols-3 gap-4">
      <div class="lg:col-span-2 max-lg:min-w-0">
        <CollectionTrendChart
          :data="d.trend.data.value"
          :loading="d.trend.loading.value"
          :error="d.trend.error.value"
          @retry="d.reloadOne(d.trend)"
        />
      </div>
      <CollectionFundDonut
        :data="d.composition.data.value"
        :loading="d.composition.loading.value"
        :error="d.composition.error.value"
        @retry="d.reloadOne(d.composition)"
      />
    </div>

    <!-- D7: tanpa menu top-donor (403 MENU_DENIED) → widget disembunyikan -->
    <CollectionTopDonors
      v-if="!d.topDonorsDenied.value"
      :data="d.topDonors.data.value"
      :loading="d.topDonors.loading.value"
      :error="d.topDonors.error.value"
      @retry="d.loadTopDonors()"
    />
  </div>
</template>
