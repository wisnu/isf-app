<script setup lang="ts">
import ModuleDashboard from '@/shared/components/module-dashboard/ModuleDashboard.vue'

import { generalaffairDashboardKpis } from '../dashboard'
</script>

<template>
  <ModuleDashboard domain="generalaffair" :kpis="generalaffairDashboardKpis" />
</template>
