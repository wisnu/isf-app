<script setup lang="ts">
import { computed } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import ModuleDashboard from '@/shared/components/module-dashboard/ModuleDashboard.vue'

import MemoPipelineKanban from '../components/dashboard/MemoPipelineKanban.vue'
import { MEMO_NON_REGULAR_KEY, MEMO_REGULAR_KEY } from '../components/dashboard/types'
import { distributionDashboardKpis } from '../dashboard'

const auth = useAuthStore()
const showPipeline = computed(() => auth.hasMenu(MEMO_REGULAR_KEY) || auth.hasMenu(MEMO_NON_REGULAR_KEY))
</script>

<template>
  <div class="space-y-6" :data-guide="showPipeline ? undefined : 'dist-dashboard.kpis'">
    <ModuleDashboard domain="distribution" :kpis="distributionDashboardKpis">
      <MemoPipelineKanban v-if="showPipeline" />
    </ModuleDashboard>
  </div>
</template>
