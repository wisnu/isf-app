<script setup lang="ts">
import { Download, Loader2, Trash2 } from 'lucide-vue-next'
import { onBeforeUnmount, onMounted, shallowRef } from 'vue'

import { useExportsStore } from '@/app/stores/exports.store'
import { dmyt } from '@/shared/utils/date'
import { expiresIn, formatBytes, isActiveJob, type ExportJob } from '@/types/export-job'

// Daftar export milik user; dipakai di panel header (compact) dan halaman /exports.
defineProps<{ compact?: boolean }>()

const store = useExportsStore()

// Menyegarkan teks "kedaluwarsa dalam …" tanpa memanggil API.
const now = shallowRef(Date.now())
let tick: ReturnType<typeof setInterval> | null = null
onMounted(() => { tick = setInterval(() => { now.value = Date.now() }, 30000) })
onBeforeUnmount(() => { if (tick) clearInterval(tick) })

function statusLabel(j: ExportJob): string {
  switch (j.status) {
    case 'QUEUED': return 'Menunggu'
    case 'RUNNING': return j.bytes_written > 0 ? `Diproses · ${formatBytes(j.bytes_written)}` : 'Diproses'
    case 'DONE': return `Siap · ${formatBytes(j.file_size)}`
    case 'FAILED': return 'Gagal'
    default: return 'Kedaluwarsa'
  }
}

function badgeClass(j: ExportJob): string {
  switch (j.status) {
    case 'DONE': return 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'
    case 'FAILED': return 'bg-red-100 dark:bg-red-500/20 text-red-700 dark:text-red-300'
    case 'RUNNING': return 'bg-sky-100 dark:bg-sky-500/20 text-sky-700 dark:text-sky-300'
    default: return 'bg-surface-muted text-muted'
  }
}

const busy = (id: string) => store.busyIds.includes(id)
</script>

<template>
  <div>
    <ul v-if="store.jobs.length" class="divide-y divide-border" aria-label="Daftar export">
      <li v-for="j in store.jobs" :key="j.id" :class="compact ? 'px-3 py-2.5' : 'px-4 py-3'">
        <div class="flex items-start gap-3">
          <div class="min-w-0 flex-1 space-y-1">
            <p class="text-sm font-medium text-foreground break-words">{{ j.title }}</p>
            <div class="flex flex-wrap items-center gap-x-2 gap-y-1 text-2xs text-muted">
              <span class="inline-flex items-center gap-1 rounded px-1.5 py-px font-semibold" :class="badgeClass(j)">
                <Loader2 v-if="isActiveJob(j)" class="w-3 h-3 animate-spin" aria-hidden="true" />
                {{ statusLabel(j) }}
              </span>
              <span class="uppercase font-semibold">{{ j.format }}</span>
              <span class="tabular-nums">Dibuat {{ dmyt(j.created_at) }}</span>
              <span v-if="j.status === 'DONE' && expiresIn(j.expires_at, now)" class="tabular-nums">
                · {{ expiresIn(j.expires_at, now) }}
              </span>
            </div>
            <p v-if="j.status === 'FAILED' && j.error" class="text-xs text-destructive break-words">{{ j.error }}</p>
          </div>
          <div class="flex items-center gap-1 shrink-0">
            <button
              v-if="j.status === 'DONE'"
              type="button"
              aria-label="Unduh"
              title="Unduh"
              :disabled="busy(j.id)"
              class="p-1.5 rounded text-indigo-500 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors disabled:opacity-50"
              @click="store.download(j)"
            >
              <Loader2 v-if="busy(j.id)" class="w-3.5 h-3.5 animate-spin" aria-hidden="true" />
              <Download v-else class="w-3.5 h-3.5" aria-hidden="true" />
            </button>
            <button
              type="button"
              :aria-label="isActiveJob(j) ? 'Batalkan' : 'Hapus'"
              :title="isActiveJob(j) ? 'Batalkan' : 'Hapus'"
              :disabled="busy(j.id)"
              class="p-1.5 rounded text-red-500 hover:bg-red-50 dark:hover:bg-red-500/15 transition-colors disabled:opacity-50"
              @click="store.remove(j)"
            >
              <Trash2 class="w-3.5 h-3.5" aria-hidden="true" />
            </button>
          </div>
        </div>
      </li>
    </ul>
    <p v-else class="px-4 py-8 text-center text-xs text-muted italic">
      {{ store.loaded ? 'Belum ada export' : 'Memuat...' }}
    </p>
    <p class="px-4 py-2 border-t border-border text-2xs text-muted">
      File tersimpan {{ store.config.retention_hours }} jam
    </p>
  </div>
</template>
