<script setup lang="ts">
import ModuleDashboard from '@/shared/components/module-dashboard/ModuleDashboard.vue'

import { appadminDashboardKpis } from '../dashboard'
</script>

<template>
  <ModuleDashboard domain="appadmin" :kpis="appadminDashboardKpis" />
</template>
