<script setup lang="ts">
import ModuleDashboard from '@/shared/components/module-dashboard/ModuleDashboard.vue'

import { distributionDashboardKpis } from '../dashboard'
</script>

<template>
  <ModuleDashboard domain="distribution" :kpis="distributionDashboardKpis" />
</template>
