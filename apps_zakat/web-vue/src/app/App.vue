<script setup lang="ts">
import { computed } from 'vue'

import AppHeader from '@/layouts/AppHeader.vue'
import AppDomainRail from '@/layouts/AppDomainRail.vue'
import AppSidebar from '@/layouts/AppSidebar.vue'
import PwaUpdatePrompt from '@/shared/components/PwaUpdatePrompt.vue'
import Toast from '@/shared/components/Toast.vue'
import { useOnline } from '@/shared/composables/useOnline'
import { useAuthStore } from '@/app/stores/auth.store'

const auth = useAuthStore()
const { isOnline } = useOnline()
const showShell = computed(() => Boolean(auth.user) && Boolean(auth.activeTenantId))
</script>

<template>
  <div class="h-screen flex overflow-hidden">
    <!-- Navigation shell: domain rail + sidebar (always side by side) -->
    <template v-if="showShell">
      <AppDomainRail />
      <AppSidebar />
    </template>

    <!-- Main content column -->
    <div class="flex flex-col flex-1 min-w-0 overflow-hidden">
      <AppHeader v-if="auth.user" />
      <div
        v-if="!isOnline"
        role="status"
        class="px-4 py-1.5 text-center text-xs font-medium bg-amber-100 dark:bg-amber-500/20 text-amber-800 dark:text-amber-200"
      >
        Tidak ada koneksi — data dan aksi memerlukan internet.
      </div>
      <main class="flex-1 overflow-y-auto px-4 sm:px-6 lg:px-8 py-6 bg-background">
        <div>
          <router-view />
        </div>
      </main>
    </div>
  </div>
  <Toast />
  <PwaUpdatePrompt />
</template>
