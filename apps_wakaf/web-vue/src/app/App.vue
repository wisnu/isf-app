<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { DialogContent, DialogOverlay, DialogPortal, DialogRoot, DialogTitle } from 'reka-ui'

import AppBottomNav from '@/layouts/AppBottomNav.vue'
import AppHeader from '@/layouts/AppHeader.vue'
import AppDomainRail from '@/layouts/AppDomainRail.vue'
import AppSidebar from '@/layouts/AppSidebar.vue'
import PwaUpdatePrompt from '@/shared/components/PwaUpdatePrompt.vue'
import Toast from '@/shared/components/Toast.vue'
import { useOnline } from '@/shared/composables/useOnline'
import { useAuthStore } from '@/app/stores/auth.store'
import { useSidebarStore } from '@/app/stores/sidebar.store'
import { useBreakpoint } from '@/shared/composables/useBreakpoint'
import PasskeyRegistrationDialog from '@/shared/components/PasskeyRegistrationDialog.vue'
import { shouldOfferPasskey, usePasskey } from '@/shared/composables/usePasskey'
import PushNotificationsDialog from '@/shared/components/PushNotificationsDialog.vue'
import { checkPushOnLogin } from '@/shared/composables/usePushNotifications'
import { usePushPromptStore } from '@/app/stores/push-prompt.store'

const auth = useAuthStore()
const sidebar = useSidebarStore()
const route = useRoute()
const { isDesktop } = useBreakpoint()
const { isOnline } = useOnline()
const showShell = computed(() => Boolean(auth.user) && Boolean(auth.activeTenantId))

// Drawer HP tertutup otomatis saat route berubah atau layar melebar ke desktop.
watch(() => route.fullPath, () => sidebar.closeMobile())
watch(isDesktop, (v) => { if (v) sidebar.closeMobile() })
watch(showShell, (v) => { if (!v) sidebar.closeMobile() })
// Tawarkan passkey terlebih dahulu, lalu notifikasi otorisasi.
const pushPrompt = usePushPromptStore()
const passkey = usePasskey()
const passkeyOffer = ref(false)

watch(() => showShell.value ? auth.user?.username : undefined, async (username, _, onCleanup) => {
  let cancelled = false
  onCleanup(() => { cancelled = true })
  passkeyOffer.value = false
  pushPrompt.reset()
  if (!username) return

  try {
    if (shouldOfferPasskey(username)) {
      await passkey.loadConfig()
      if (cancelled) return
      if (passkey.supported.value && passkey.config.value.enabled && showShell.value) {
        passkeyOffer.value = true
        return
      }
    }
  } catch {
    // Tawaran opsional; kegagalan konfigurasi tidak menghalangi login.
  }
  if (!cancelled) await checkPushOnLogin(username, () => !cancelled)
}, { immediate: true })

function finishPasskeyOffer() {
  passkeyOffer.value = false
  const username = auth.user?.username
  if (username) void checkPushOnLogin(username, () => auth.user?.username === username)
}
</script>

<template>
  <div class="h-dvh flex overflow-hidden">
    <!-- Desktop: domain rail + sidebar berdampingan -->
    <template v-if="showShell && isDesktop">
      <AppDomainRail />
      <AppSidebar />
    </template>

    <!-- HP: rail + sidebar di dalam drawer kiri -->
    <DialogRoot v-if="showShell && !isDesktop" v-model:open="sidebar.mobileOpen">
      <DialogPortal>
        <DialogOverlay class="fixed inset-0 z-40 bg-black/40" />
        <DialogContent
          aria-label="Menu navigasi"
          :aria-describedby="undefined"
          class="fixed inset-y-0 left-0 z-50 flex max-w-[calc(100vw-48px)] shadow-xl focus:outline-none"
        >
          <DialogTitle class="sr-only">Menu navigasi</DialogTitle>
          <AppDomainRail />
          <AppSidebar drawer />
        </DialogContent>
      </DialogPortal>
    </DialogRoot>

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
      <main
        :class="[
          'flex-1 overflow-y-auto px-4 sm:px-6 lg:px-8 py-6 bg-background',
          showShell && !isDesktop ? 'pb-[calc(3.5rem+env(safe-area-inset-bottom)+1.5rem)]' : '',
        ]"
      >
        <div>
          <router-view />
        </div>
      </main>
    </div>

    <AppBottomNav v-if="showShell && !isDesktop" />
  </div>
  <Toast />
  <PwaUpdatePrompt />
  <PasskeyRegistrationDialog v-if="showShell && passkeyOffer" offer @close="finishPasskeyOffer" />
  <PushNotificationsDialog v-if="showShell && !passkeyOffer" />
</template>
