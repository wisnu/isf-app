<script setup lang="ts">
import { Pencil, Trash2 } from 'lucide-vue-next'
import { dmy } from '@/shared/utils/date'
import { formatIdr } from '@/shared/utils/format'
import type { ProgramMode, ProgramRow } from './types'

defineProps<{ rows: ProgramRow[]; loading: boolean; mode: ProgramMode; canEdit: boolean; canDelete: boolean; canDetail: boolean }>()
defineEmits<{ edit: [row: ProgramRow]; delete: [row: ProgramRow]; detail: [row: ProgramRow] }>()
</script>

<template>
  <div class="overflow-x-auto" data-guide="program.table">
    <table v-stack-mobile class="data-table">
      <thead>
        <tr>
          <th class="w-24">{{ mode === 'R' ? 'Tgl Mulai' : 'Tgl Program' }}</th>
          <th v-if="mode === 'R'" class="w-24">Tgl Selesai</th>
          <th>Nama Program</th>
          <th class="max-w-xs">Detail Program</th>
          <th>Mustahiq</th>
          <th class="text-right w-36">Nominal</th>
          <th class="text-right w-28 col-actions">Aksi</th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="loading">
          <td :colspan="mode === 'R' ? 7 : 6" class="py-8 text-center text-muted-foreground">Memuat...</td>
        </tr>
        <tr v-else-if="rows.length === 0">
          <td :colspan="mode === 'R' ? 7 : 6" class="py-8 text-center text-muted-foreground italic">Tidak ada program pada periode ini — ubah filter tanggal</td>
        </tr>
        <tr v-for="row in rows" :key="row.program_id">
          <td class="tabular-nums">{{ row.date_start ? dmy(row.date_start) : '—' }}</td>
          <td v-if="mode === 'R'" class="tabular-nums">{{ row.date_end ? dmy(row.date_end) : '—' }}</td>
          <td>{{ row.product_name || '—' }}</td>
          <td class="max-w-xs truncate" :title="row.program_detail_name ?? ''">{{ row.program_detail_name || '—' }}</td>
          <td class="font-medium">{{ row.mustahiq_name || '—' }}</td>
          <td class="text-right tabular-nums font-medium">
            {{ row.distribution_amount != null ? formatIdr(row.distribution_amount) : '—' }}
          </td>
          <td>
            <div class="flex items-center justify-end gap-0.5">
              <button v-if="canDetail"
                class="p-1.5 rounded hover:bg-muted text-muted-foreground hover:text-foreground transition-colors text-2xs"
                title="Detail"
                @click="$emit('detail', row)"
              >Detail</button>
              <button v-if="canEdit" aria-label="Ubah"
                class="p-1.5 rounded hover:bg-muted text-muted-foreground hover:text-blue-600 dark:hover:text-blue-400 transition-colors"
                title="Ubah"
                @click="$emit('edit', row)"
              ><Pencil aria-hidden="true" class="w-3.5 h-3.5" /></button>
              <button v-if="canDelete" aria-label="Hapus"
                class="p-1.5 rounded hover:bg-red-50 dark:hover:bg-red-500/15 text-muted-foreground hover:text-red-600 dark:hover:text-red-400 transition-colors"
                title="Hapus"
                @click="$emit('delete', row)"
              ><Trash2 aria-hidden="true" class="w-3.5 h-3.5" /></button>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
