<script setup lang="ts">
import { computed } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import { usePushPromptStore } from '@/app/stores/push-prompt.store'
import Modal from '@/shared/components/Modal.vue'
import PushNotificationsPanel from '@/shared/components/PushNotificationsPanel.vue'
import { dismissPushPrompt } from '@/shared/composables/usePushNotifications'

const prompt = usePushPromptStore()
const auth = useAuthStore()

const title = computed(() => (prompt.mode === 'prompt' ? 'Aktifkan notifikasi otorisasi?' : 'Notifikasi Otorisasi'))

function later() {
  dismissPushPrompt(auth.user?.username)
  prompt.open = false
}

function onClose() {
  // Menutup tawaran setelah login (X) sama dengan "Nanti".
  if (prompt.mode === 'prompt') dismissPushPrompt(auth.user?.username)
}
</script>

<template>
  <Modal v-if="prompt.open" v-model:open="prompt.open" :title="title" size="sm" @close="onClose">
    <PushNotificationsPanel :mode="prompt.mode" @done="prompt.open = false" @later="later" />
  </Modal>
</template>
