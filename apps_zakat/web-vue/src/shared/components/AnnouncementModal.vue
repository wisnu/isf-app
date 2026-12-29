<script setup lang="ts">
import { AlertOctagon, AlertTriangle, Info } from 'lucide-vue-next'
import { computed, shallowRef } from 'vue'

import { useAnnouncementStore } from '@/app/stores/announcement.store'
import type { AnnouncementLevel } from '@/modules/appadmin/types/announcement'
import { LEVEL_LABEL } from '@/modules/appadmin/types/announcement'
import { ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import Modal from '@/shared/components/Modal.vue'
import { useToast } from '@/shared/composables/useToast'

const store = useAnnouncementStore()
const toast = useToast()
const loading = shallowRef(false)

const item = computed(() => store.current)
// Id item yang gagal dicatat baca (error selain 404). Jalan keluar agar user tidak terkunci:
// tombol X muncul walau `critical`; pengumuman tetap belum dibaca → muncul lagi di login berikutnya.
const failedId = shallowRef<number | null>(null)
// `critical` hanya bisa ditutup lewat "Mengerti" (tanpa tombol X), kecuali pencatatan gagal.
const closable = computed(() => item.value?.level !== 'critical' || failedId.value === item.value?.id)

const ICONS = { info: Info, warning: AlertTriangle, critical: AlertOctagon } as const
const TONE: Record<AnnouncementLevel, string> = {
  info: 'text-primary',
  warning: 'text-amber-600 dark:text-amber-400',
  critical: 'text-red-600 dark:text-red-400',
}

async function acknowledge() {
  if (!item.value || loading.value) return
  loading.value = true
  const id = item.value.id
  try {
    const result = await store.markRead(id)
    if (result === 'gone') toast.info('Pengumuman ini sudah tidak berlaku')
  } catch (e) {
    failedId.value = id
    toast.error(e instanceof ApiError ? e.message : 'Gagal menandai pengumuman sebagai dibaca')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <!-- :key → modal dibangun ulang per item agar scroll/fokus kembali ke awal. -->
  <Modal v-if="item" :key="item.id" size="md" :closable="closable" @close="store.dismiss()">
    <template #header>
      <div class="flex items-start gap-3">
        <component :is="ICONS[item.level]" aria-hidden="true" :class="['mt-0.5 h-5 w-5 shrink-0', TONE[item.level]]" />
        <div class="min-w-0">
          <p class="text-xs font-medium text-muted">
            {{ LEVEL_LABEL[item.level] }}
            <template v-if="store.total > 1"> · {{ store.position }} dari {{ store.total }}</template>
          </p>
          <h2 class="break-words text-base font-semibold text-foreground">{{ item.title }}</h2>
        </div>
      </div>
    </template>

    <!-- Plain text: interpolasi (escape otomatis) + whitespace-pre-line. Dilarang v-html. -->
    <p class="whitespace-pre-line break-words text-sm text-foreground">{{ item.body }}</p>

    <template #footer>
      <div class="flex justify-end">
        <Button :disabled="loading" @click="acknowledge">
          {{ loading ? 'Menyimpan...' : 'Mengerti' }}
        </Button>
      </div>
    </template>
  </Modal>
</template>
