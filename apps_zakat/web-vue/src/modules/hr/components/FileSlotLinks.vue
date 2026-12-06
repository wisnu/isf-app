<script setup lang="ts">
import { Download } from 'lucide-vue-next'
import { shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

// Daftar tombol unduh per slot file. `basePath` = prefix BFF; path unduh `<basePath>/<id>/files/<slot>`.
defineProps<{
  basePath: string
  id: number
  items: { slot: string; label: string; has: boolean }[]
}>()

const toast = useToast()
const busy = shallowRef<string | null>(null)

async function download(path: string, slot: string, name: string) {
  busy.value = slot
  try {
    await api.downloadBlob(path, name)
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengunduh file')
  } finally {
    busy.value = null
  }
}
</script>

<template>
  <div class="flex flex-wrap items-center gap-1">
    <template v-for="it in items" :key="it.slot">
      <button
        v-if="it.has"
        type="button"
        :disabled="busy === it.slot"
        class="inline-flex items-center gap-1 rounded border border-border-strong px-1.5 py-px text-2xs font-medium text-secondary hover:bg-surface-muted transition-colors disabled:opacity-50"
        :aria-label="`Unduh ${it.label}`"
        @click="download(`${basePath}/${id}/files/${it.slot}`, `${it.slot}-${id}`, it.label)"
      >
        <Download aria-hidden="true" class="w-3 h-3" />
        {{ it.label }}
      </button>
    </template>
    <span v-if="!items.some((i) => i.has)" class="text-xs text-muted italic">Belum ada file</span>
  </div>
</template>
