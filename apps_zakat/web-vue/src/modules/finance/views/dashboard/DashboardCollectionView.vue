<script setup lang="ts">
import { provide } from 'vue'

import DashboardUpdatedLabel from '@/shared/components/DashboardUpdatedLabel.vue'
import { collectionDashboardKey, useCollectionDashboard } from '@/shared/components/collection-dashboard/useCollectionDashboard'
import CollectionDashboard from '@/shared/components/collection-dashboard/CollectionDashboard.vue'
const dashboard = useCollectionDashboard()
provide(collectionDashboardKey, dashboard)
const { updatedAt, busy } = dashboard
</script>

<template>
  <div class="space-y-6">
    <div data-guide="dashboard-collection.header">
      <h1 class="text-xl font-bold tracking-tight">Dashboard Penghimpunan ZIS</h1>
      <p class="text-sm text-muted">Realisasi, target, komposisi dana, donatur, dan antrean kerja penghimpunan</p>
      <DashboardUpdatedLabel :updated-at="updatedAt" :busy="busy" />
    </div>
    <CollectionDashboard data-guide="dashboard-collection.panels" />
  </div>
</template>
