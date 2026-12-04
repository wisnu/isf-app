<script setup lang="ts">
import { Eye, Pencil, Trash2 } from 'lucide-vue-next'

import { dmy } from '@/shared/utils/date'
import { formatIdr } from '@/shared/utils/format'

import type { RealizationRow } from './types'

defineProps<{
  rows: RealizationRow[]
  hasLoaded: boolean
}>()

defineEmits<{
  view: [row: RealizationRow]
  edit: [row: RealizationRow]
  delete: [row: RealizationRow]
}>()

function getStatusBadgeClass(status: string | null) {
  if (status === 'Y') return 'bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300'
  return 'bg-surface-muted text-muted'
}

function getStatusBadgeText(status: string | null) {
  if (status === 'Y') return 'Piutang'
  return 'Non Piutang'
}

function getLpjBadgeClass(status: string | null) {
  if (status === 'Y') return 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'
  return 'bg-surface-muted text-muted'
}

function getLpjBadgeText(status: string | null) {
  if (status === 'Y') return 'Ada LPJ'
  return '-'
}
</script>

<template>
  <div class="overflow-x-auto rounded-b border border-surface-200">
    <table class="w-full text-xs">
      <thead class="text-2xs uppercase tracking-widest border-b border-surface-200 bg-surface-muted text-muted">
        <tr>
          <th class="px-4 py-2 text-left">Tanggal</th>
          <th class="px-4 py-2 text-left">Deskripsi</th>
          <th class="px-4 py-2 text-left">Nomor Memo</th>
          <th class="px-4 py-2 text-right">Total Realisasi</th>
          <th class="px-4 py-2 text-center">Status Piutang</th>
          <th class="px-4 py-2 text-center">Status LPJ</th>
          <th class="px-4 py-2 text-center">Aksi</th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="!hasLoaded">
          <td colspan="7" class="px-4 py-8 text-center text-subtle">
            Pilih filter lalu klik Tampilkan untuk melihat data.
          </td>
        </tr>
        <tr v-else-if="rows.length === 0">
          <td colspan="7" class="px-4 py-8 text-center text-subtle">
            Tidak ada realisasi dalam periode ini.
          </td>
        </tr>
        <tr
          v-for="row in rows"
          :key="row.realization_id"
          class="border-b border-surface-200 last:border-0 hover:bg-surface-muted"
        >
          <td class="px-4 py-2">{{ dmy(row.realization_date) }}</td>
          <td class="px-4 py-2 max-w-[200px] truncate" :title="row.realization_description ?? ''">
            {{ row.realization_description ?? '-' }}
          </td>
          <td class="px-4 py-2 font-mono">{{ row.memo_number ?? '-' }}</td>
          <td class="px-4 py-2 text-right font-mono">
            {{ formatIdr(row.realization_amount ?? 0) }}
          </td>
          <td class="px-4 py-2 text-center">
            <span :class="['px-1.5 py-px rounded text-2xs font-semibold', getStatusBadgeClass(row.status_receivables)]">
              {{ getStatusBadgeText(row.status_receivables) }}
            </span>
          </td>
          <td class="px-4 py-2 text-center">
            <span :class="['px-1.5 py-px rounded text-2xs font-semibold', getLpjBadgeClass(row.status_reclpj)]">
              {{ getLpjBadgeText(row.status_reclpj) }}
            </span>
          </td>
          <td class="px-4 py-2 text-center">
            <div class="flex items-center justify-center gap-1">
              <button aria-label="Lihat"
                class="rounded border border-border-strong p-1 hover:bg-surface-muted transition"
                title="Lihat"
                @click="$emit('view', row)"
              >
                <Eye aria-hidden="true" class="w-3 h-3 text-secondary" />
              </button>
              <button aria-label="Edit"
                class="rounded border border-border-strong p-1 hover:bg-surface-muted transition"
                title="Edit"
                @click="$emit('edit', row)"
              >
                <Pencil aria-hidden="true" class="w-3 h-3 text-secondary" />
              </button>
              <button aria-label="Hapus"
                class="rounded border border-red-300 dark:border-red-500/30 p-1 hover:bg-red-50 dark:hover:bg-red-500/15 transition"
                title="Hapus"
                @click="$emit('delete', row)"
              >
                <Trash2 aria-hidden="true" class="w-3 h-3 text-red-500" />
              </button>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
