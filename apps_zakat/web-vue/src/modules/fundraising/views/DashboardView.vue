<script setup lang="ts">
import { useAuthStore } from '@/app/stores/auth.store'
import CollectionDashboard from '@/shared/components/collection-dashboard/CollectionDashboard.vue'
import ModuleDashboard from '@/shared/components/module-dashboard/ModuleDashboard.vue'

import { fundraisingDashboardKpis } from '../dashboard'

const auth = useAuthStore()
</script>

<template>
  <div class="space-y-6">
    <ModuleDashboard domain="fundraising" :kpis="fundraisingDashboardKpis" />
    <!-- UX saja; BFF tetap menegakkan require_menu('dashboard.collection') -->
    <CollectionDashboard v-if="auth.hasMenu('dashboard.collection')" />
  </div>
</template>
