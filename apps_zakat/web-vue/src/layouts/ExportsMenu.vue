<script setup lang="ts">
import { Download } from 'lucide-vue-next'
import { onBeforeUnmount, onMounted } from 'vue'
import { RouterLink } from 'vue-router'

import { useExportsStore } from '@/app/stores/exports.store'
import DropdownMenu from '@/shared/components/DropdownMenu.vue'
import ExportJobList from '@/shared/components/ExportJobList.vue'

// Tombol "Unduhan" di header: badge = export aktif + siap yang belum diunduh.
// Header hanya dirender saat login, jadi mount = mulai polling, unmount (logout) = berhenti.
const store = useExportsStore()
onMounted(() => store.sync())
onBeforeUnmount(() => store.stop())
</script>

<template>
  <DropdownMenu content-class="w-[24rem] max-w-[calc(100vw-1rem)] p-0">
    <template #trigger>
      <button
        type="button"
        data-guide="shell.exports"
        class="relative h-8 w-8 grid place-items-center rounded-[9px] border border-border bg-surface text-muted
               hover:bg-surface-muted hover:border-border-strong transition-all"
        title="Unduhan"
        :aria-label="store.badgeCount > 0 ? `Unduhan, ${store.badgeCount} item` : 'Unduhan'"
        @click="store.refresh()"
      >
        <Download class="w-4 h-4" aria-hidden="true" />
        <span
          v-if="store.badgeCount > 0"
          class="absolute -top-1 -right-1 bg-destructive text-destructive-foreground text-2xs font-semibold rounded-full min-w-[16px] h-4 px-1 grid place-items-center leading-none"
        >{{ store.badgeCount > 9 ? '9+' : store.badgeCount }}</span>
      </button>
    </template>

    <div class="px-3 py-2.5 border-b border-border flex items-center justify-between gap-2">
      <span class="text-sm font-medium text-foreground">Unduhan</span>
      <RouterLink :to="{ name: 'exports' }" class="text-xs text-primary hover:underline">Lihat semua</RouterLink>
    </div>
    <div class="max-h-96 overflow-y-auto">
      <ExportJobList compact />
    </div>
  </DropdownMenu>
</template>
