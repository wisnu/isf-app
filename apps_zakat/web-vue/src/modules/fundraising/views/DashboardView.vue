<script setup lang="ts">
import ModuleDashboard from '@/shared/components/module-dashboard/ModuleDashboard.vue'

import { fundraisingDashboardKpis } from '../dashboard'
</script>

<template>
  <ModuleDashboard domain="fundraising" :kpis="fundraisingDashboardKpis" />
</template>
