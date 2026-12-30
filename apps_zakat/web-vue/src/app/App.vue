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
import { useAnnouncementStore } from '@/app/stores/announcement.store'
import AnnouncementModal from '@/shared/components/AnnouncementModal.vue'
import GuideLayer from '@/shared/components/guide/GuideLayer.vue'

const auth = useAuthStore()
const sidebar = useSidebarStore()
const route = useRoute()
const { isDesktop } = useBreakpoint()
const { isOnline } = useOnline()
const showShell = computed(() => Boolean(auth.user) && Boolean(auth.activeTenantId))

// Drawer HP tertutup otomatis saat route berubah atau layar melebar ke desktop.
watch(() => route.fullPath, () => sidebar.closeMobile())
watch(isDesktop, (v) => { if (v) sidebar.closeMobile() })
// Tawarkan passkey terlebih dahulu, lalu notifikasi otorisasi, lalu pengumuman.
const pushPrompt = usePushPromptStore()
const announcements = useAnnouncementStore()
const passkey = usePasskey()
const passkeyOffer = ref(false)
// Alur dialog pasca-login selesai (pengumuman sudah diambil) → tawaran panduan boleh tampil.
const loginFlowDone = ref(false)
const guideReady = computed(() =>
  showShell.value && loginFlowDone.value && !passkeyOffer.value && !pushPrompt.open && !announcements.current,
)

// Pengumuman baru diambil setelah alur dialog login (passkey → push) selesai. Dibatasi 8 dtk agar
// service worker yang tak kunjung siap tidak menahan pengumuman selamanya; kalau dialog push
// terbuka belakangan, modal pengumuman tetap ditahan lewat gate di template (tidak pernah bersamaan).
const PUSH_STEP_TIMEOUT_MS = 8000
async function pushStepThenAnnouncements(username: string, isCurrent: () => boolean) {
  await Promise.race([
    checkPushOnLogin(username, isCurrent),
    new Promise<void>((resolve) => setTimeout(resolve, PUSH_STEP_TIMEOUT_MS)),
  ])
  if (isCurrent()) await announcements.fetchActive()
  if (isCurrent()) loginFlowDone.value = true
}

watch(() => auth.user?.username, async (username, _, onCleanup) => {
  let cancelled = false
  onCleanup(() => { cancelled = true })
  passkeyOffer.value = false
  loginFlowDone.value = false
  pushPrompt.reset()
  announcements.reset()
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
  if (!cancelled) {
    await pushStepThenAnnouncements(username, () => !cancelled)
  }
}, { immediate: true })

function finishPasskeyOffer() {
  passkeyOffer.value = false
  const username = auth.user?.username
  if (username) void pushStepThenAnnouncements(username, () => auth.user?.username === username)
}
</script>

<template>
  <!-- print:* — halaman cetak (kwitansi) hanya mencetak konten; chrome & batas tinggi layar dilepas -->
  <div class="h-screen flex overflow-hidden print:block print:h-auto print:overflow-visible">
    <!-- Desktop: domain rail + sidebar berdampingan -->
    <template v-if="showShell && isDesktop">
      <AppDomainRail class="print:hidden" />
      <AppSidebar class="print:hidden" />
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
    <div class="flex flex-col flex-1 min-w-0 overflow-hidden print:block print:overflow-visible">
      <AppHeader v-if="auth.user" class="print:hidden" />
      <div
        v-if="!isOnline"
        role="status"
        class="px-4 py-1.5 text-center text-xs font-medium bg-amber-100 dark:bg-amber-500/20 text-amber-800 dark:text-amber-200 print:hidden"
      >
        Tidak ada koneksi — data dan aksi memerlukan internet.
      </div>
      <main
        :class="[
          'flex-1 overflow-y-auto px-4 sm:px-6 lg:px-8 py-6 bg-background print:overflow-visible print:p-0 print:bg-white',
          showShell && !isDesktop ? 'pb-[calc(3.5rem+env(safe-area-inset-bottom)+1.5rem)]' : '',
        ]"
      >
        <div>
          <router-view />
        </div>
      </main>
    </div>

    <AppBottomNav v-if="showShell && !isDesktop" class="print:hidden" />
  </div>
  <Toast />
  <PwaUpdatePrompt />
  <PasskeyRegistrationDialog v-if="showShell && passkeyOffer" offer @close="finishPasskeyOffer" />
  <PushNotificationsDialog v-if="showShell && !passkeyOffer" />
  <!-- Gate: tidak tampil selama penawaran passkey atau dialog push terbuka. -->
  <AnnouncementModal v-if="showShell && !passkeyOffer && !pushPrompt.open" />
  <!-- Panduan: tawaran hanya setelah semua dialog di atas selesai; tur dibuka juga dari tombol "?" header. -->
  <GuideLayer v-if="showShell" :ready="guideReady" />
</template>
