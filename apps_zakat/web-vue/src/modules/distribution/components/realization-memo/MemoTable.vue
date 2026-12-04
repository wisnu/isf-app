<script setup lang="ts">
import { Pencil, Trash2 } from 'lucide-vue-next'

import { dmy } from '@/shared/utils/date'
import { formatIdr } from '@/shared/utils/format'

import type { MemoRow } from './types'

defineProps<{
  rows: MemoRow[]
  hasLoaded: boolean
}>()

defineEmits<{
  edit: [row: MemoRow]
  delete: [row: MemoRow]
}>()
</script>

<template>
  <div class="overflow-x-auto rounded-b border border-surface-200">
    <table class="w-full text-xs">
      <thead class="text-2xs uppercase tracking-widest border-b border-surface-200 bg-surface-muted text-muted">
        <tr>
          <th class="px-4 py-2 text-left">Nomor Memo</th>
          <th class="px-4 py-2 text-left">Tanggal</th>
          <th class="px-4 py-2 text-left">Perihal</th>
          <th class="px-4 py-2 text-left">Dari</th>
          <th class="px-4 py-2 text-left">Kepada</th>
          <th class="px-4 py-2 text-right">Total Pencairan</th>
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
            Tidak ada memo dalam periode ini.
          </td>
        </tr>
        <tr
          v-for="row in rows"
          :key="row.memo_id"
          class="border-b border-surface-200 last:border-0 hover:bg-surface-muted"
        >
          <td class="px-4 py-2 font-mono">{{ row.memo_number ?? '-' }}</td>
          <td class="px-4 py-2">{{ dmy(row.memo_date) }}</td>
          <td class="px-4 py-2 max-w-[200px] truncate" :title="row.memo_subject ?? ''">
            {{ row.memo_subject ?? '-' }}
          </td>
          <td class="px-4 py-2 max-w-[140px] truncate" :title="row.memo_from ?? ''">
            {{ row.memo_from ?? '-' }}
          </td>
          <td class="px-4 py-2 max-w-[140px] truncate" :title="row.memo_to ?? ''">
            {{ row.memo_to ?? '-' }}
          </td>
          <td class="px-4 py-2 text-right font-mono">
            {{ formatIdr(row.memo_amount ?? 0) }}
          </td>
          <td class="px-4 py-2 text-center">
            <div class="flex items-center justify-center gap-1">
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
