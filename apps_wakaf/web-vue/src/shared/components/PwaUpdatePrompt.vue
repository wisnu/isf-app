<script setup lang="ts">
import { onScopeDispose } from 'vue'
import { useRegisterSW } from 'virtual:pwa-register/vue'

import Button from '@/shared/components/Button.vue'

const UPDATE_CHECK_MS = 60 * 60 * 1000

let updateTimer: ReturnType<typeof setInterval> | undefined

const { needRefresh, updateServiceWorker } = useRegisterSW({
  onRegisteredSW(_swUrl, registration) {
    if (!registration) return
    // Tab yang lama terbuka tetap mendeteksi versi baru.
    updateTimer = setInterval(() => { void registration.update() }, UPDATE_CHECK_MS)
  },
})

onScopeDispose(() => {
  if (updateTimer !== undefined) clearInterval(updateTimer)
})

function reload() {
  void updateServiceWorker(true)
}

function dismiss() {
  needRefresh.value = false
}
</script>

<template>
  <div
    v-if="needRefresh"
    role="alert"
    class="fixed right-4 bottom-20 lg:bottom-4 z-50 w-72 rounded-xl border border-border bg-surface p-4 shadow-lg"
  >
    <p class="text-sm font-medium text-foreground">Versi baru tersedia</p>
    <p class="mt-1 text-xs text-muted">Muat ulang untuk memakai versi terbaru.</p>
    <div class="mt-3 flex justify-end gap-2">
      <Button variant="ghost" size="sm" @click="dismiss">Nanti</Button>
      <Button size="sm" @click="reload">Muat ulang</Button>
    </div>
  </div>
</template>
