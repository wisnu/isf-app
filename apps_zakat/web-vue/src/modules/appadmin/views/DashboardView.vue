<script setup lang="ts">
import ModuleDashboard from '@/shared/components/module-dashboard/ModuleDashboard.vue'

import { appadminDashboardKpis } from '../dashboard'
</script>

<template>
  <ModuleDashboard data-guide="appadmin-dashboard.kpis" domain="appadmin" :kpis="appadminDashboardKpis" />
</template>
