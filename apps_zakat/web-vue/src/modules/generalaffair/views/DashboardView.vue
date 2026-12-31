<script setup lang="ts">
import ModuleDashboard from '@/shared/components/module-dashboard/ModuleDashboard.vue'

import { generalaffairDashboardKpis } from '../dashboard'
</script>

<template>
  <ModuleDashboard data-guide="generalaffair-dashboard.kpis" domain="generalaffair" :kpis="generalaffairDashboardKpis" />
</template>
