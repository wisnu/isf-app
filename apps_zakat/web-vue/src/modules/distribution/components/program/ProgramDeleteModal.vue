<script setup lang="ts">
import Button from '@/shared/components/Button.vue'
import Modal from '@/shared/components/Modal.vue'
import { dmy } from '@/shared/utils/date'
import { formatIdr } from '@/shared/utils/format'
import type { ProgramDetail, ProgramMode, ProgramRow } from './types'

defineProps<{ title: string; mode: ProgramMode; modalLoading: boolean; modalError: string | null; detailData: ProgramDetail | null; selectedRow: ProgramRow | null }>()
defineEmits<{ close: []; confirm: [] }>()
</script>

<template>
  <Modal max-width="max-w-md" @close="$emit('close')">
    <template #header>
      <h2 class="text-base font-semibold text-red-600 dark:text-red-400">Hapus {{ title }}</h2>
    </template>
    <div class="space-y-3">
      <div v-if="modalError" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ modalError }}</div>
      <p class="text-sm text-muted-foreground">Data {{ title.toLowerCase() }} berikut akan dihapus permanen:</p>
      <div v-if="modalLoading" class="py-4 text-center text-muted-foreground text-xs">Memuat...</div>
      <div v-else class="rounded border border-border bg-muted/30 px-4 py-3 text-sm space-y-1">
        <div class="font-semibold">{{ detailData?.mustahiq_name || selectedRow?.mustahiq_name || '—' }}</div>
        <div class="text-xs text-muted-foreground">Program: {{ detailData?.product_name || selectedRow?.product_name || '—' }}</div>
        <div class="text-xs text-muted-foreground">Detail: {{ detailData?.program_detail_name || selectedRow?.program_detail_name || '—' }}</div>
        <div v-if="detailData?.distribution_amount != null" class="text-xs font-medium tabular-nums">
          Nominal: {{ formatIdr(detailData.distribution_amount) }}
        </div>
        <div class="text-xs text-muted-foreground">
          {{ mode === 'R' ? 'Periode' : 'Tanggal' }}: {{ detailData?.date_start ? dmy(detailData.date_start) : '—' }}
              <template v-if="mode === 'R' || detailData?.date_end"> s/d {{ detailData?.date_end ? dmy(detailData.date_end) : '—' }}</template>
        </div>
      </div>
      <p class="text-xs text-red-600 dark:text-red-400 font-medium">Tindakan ini tidak dapat dibatalkan.</p>
    </div>
    <template #footer>
      <div class="flex justify-end gap-2">
        <Button variant="outline" size="sm" @click="$emit('close')">Batal</Button>
        <Button variant="destructive" size="sm" :disabled="modalLoading" @click="$emit('confirm')">
          {{ modalLoading ? 'Menghapus...' : 'Hapus' }}
        </Button>
      </div>
    </template>
  </Modal>
</template>
