<script setup lang="ts">
import ModuleDashboard from '@/shared/components/module-dashboard/ModuleDashboard.vue'

import { hrDashboardKpis } from '../dashboard'
</script>

<template>
  <div data-guide="hr-dashboard.kpis">
    <ModuleDashboard domain="hr" :kpis="hrDashboardKpis" />
  </div>
</template>
