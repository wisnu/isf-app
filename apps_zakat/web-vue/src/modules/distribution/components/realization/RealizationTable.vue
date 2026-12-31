<script setup lang="ts">
import { Eye, Pencil, Trash2 } from 'lucide-vue-next'

import { dmy } from '@/shared/utils/date'
import { formatIdr } from '@/shared/utils/format'

import type { RealizationRow } from './types'

defineProps<{
  rows: RealizationRow[]
  loading: boolean
  errorMsg: string | null
  canEdit: boolean
  canDelete: boolean
  canDetail: boolean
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
  <div class="overflow-x-auto rounded-b border border-surface-200" data-guide="realization.table">
    <table v-stack-mobile class="data-table">
      <thead>
        <tr>
          <th>Tanggal</th>
          <th>Deskripsi</th>
          <th>Nomor Memo</th>
          <th class="text-right">Total Realisasi</th>
          <th class="text-center">Status Piutang</th>
          <th class="text-center">Status LPJ</th>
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
          :key="row.realization_id"
        >
          <td>{{ dmy(row.realization_date) }}</td>
          <td class="max-w-[200px] truncate" :title="row.realization_description ?? ''">
            {{ row.realization_description ?? '-' }}
          </td>
          <td class="font-mono">{{ row.memo_number ?? '-' }}</td>
          <td class="text-right font-mono">
            {{ formatIdr(row.realization_amount ?? 0) }}
          </td>
          <td class="text-center">
            <span :class="['px-1.5 py-px rounded text-2xs font-semibold', getStatusBadgeClass(row.status_receivables)]">
              {{ getStatusBadgeText(row.status_receivables) }}
            </span>
          </td>
          <td class="text-center">
            <span :class="['px-1.5 py-px rounded text-2xs font-semibold', getLpjBadgeClass(row.status_reclpj)]">
              {{ getLpjBadgeText(row.status_reclpj) }}
            </span>
          </td>
          <td class="text-center">
            <div class="flex items-center justify-center gap-1">
              <button v-if="canDetail" aria-label="Detail"
                class="rounded border border-border-strong p-1 hover:bg-surface-muted transition"
                title="Detail"
                @click="$emit('view', row)"
              >
                <Eye aria-hidden="true" class="w-3 h-3 text-secondary" />
              </button>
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
