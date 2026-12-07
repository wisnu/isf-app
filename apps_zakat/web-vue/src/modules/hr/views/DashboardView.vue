<script setup lang="ts">
import ModuleDashboard from '@/shared/components/module-dashboard/ModuleDashboard.vue'

import { hrDashboardKpis } from '../dashboard'
</script>

<template>
  <ModuleDashboard domain="hr" :kpis="hrDashboardKpis" />
</template>
