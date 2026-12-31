<script setup lang="ts">
import { Pencil, Trash2 } from 'lucide-vue-next'

import { dmy } from '@/shared/utils/date'
import { formatIdr } from '@/shared/utils/format'

import type { MemoRow } from './types'

defineProps<{
  rows: MemoRow[]
  loading: boolean
  errorMsg: string | null
  canEdit: boolean
  canDelete: boolean
}>()

defineEmits<{
  edit: [row: MemoRow]
  delete: [row: MemoRow]
}>()
</script>

<template>
  <div class="overflow-x-auto rounded-b border border-surface-200" data-guide="memo.table">
    <table v-stack-mobile class="data-table">
      <thead>
        <tr>
          <th>Nomor Memo</th>
          <th>Tanggal</th>
          <th>Perihal</th>
          <th>Dari</th>
          <th>Kepada</th>
          <th class="text-right">Total Pencairan</th>
          <th class="text-center col-actions">Aksi</th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="loading">
          <td colspan="7" class="py-8 text-center text-subtle">
            Memuat data...
          </td>
        </tr>
        <tr v-else-if="errorMsg">
          <td colspan="7" class="py-8 text-center text-red-700 dark:text-red-300">
            {{ errorMsg }}
          </td>
        </tr>
        <tr v-else-if="rows.length === 0">
          <td colspan="7" class="py-8 text-center text-subtle">
            Tidak ada data pada periode ini — ubah filter tanggal
          </td>
        </tr>
        <tr
          v-for="row in (loading || errorMsg ? [] : rows)"
          :key="row.memo_id"
        >
          <td class="font-mono">{{ row.memo_number ?? '-' }}</td>
          <td>{{ dmy(row.memo_date) }}</td>
          <td class="max-w-[200px] truncate" :title="row.memo_subject ?? ''">
            {{ row.memo_subject ?? '-' }}
          </td>
          <td class="max-w-[140px] truncate" :title="row.memo_from ?? ''">
            {{ row.memo_from ?? '-' }}
          </td>
          <td class="max-w-[140px] truncate" :title="row.memo_to ?? ''">
            {{ row.memo_to ?? '-' }}
          </td>
          <td class="text-right font-mono">
            {{ formatIdr(row.memo_amount ?? 0) }}
          </td>
          <td class="text-center">
            <div class="flex items-center justify-center gap-1">
              <button v-if="canEdit" aria-label="Ubah"
                class="rounded border border-border-strong p-1 hover:bg-surface-muted transition"
                title="Ubah"
                @click="$emit('edit', row)"
              >
                <Pencil aria-hidden="true" class="w-3 h-3 text-secondary" />
              </button>
              <button v-if="canDelete" aria-label="Hapus"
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
