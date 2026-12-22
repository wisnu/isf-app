<script setup lang="ts">
import Button from '@/shared/components/Button.vue'
import Modal from '@/shared/components/Modal.vue'
import { dmy } from '@/shared/utils/date'
import { formatIdr } from '@/shared/utils/format'
import type { ProgramDetail, ProgramMode } from './types'

defineProps<{ title: string; mode: ProgramMode; modalLoading: boolean; modalError: string | null; detailData: ProgramDetail | null }>()
defineEmits<{ close: [] }>()
</script>

<template>
  <Modal max-width="max-w-xl" @close="$emit('close')">
    <template #header>
      <h2 class="text-base font-semibold">Detail {{ title }}</h2>
    </template>
    <div v-if="modalLoading" class="py-8 text-center text-muted-foreground text-sm">Memuat...</div>
    <div v-else-if="modalError" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ modalError }}</div>
    <div v-else-if="detailData" class="space-y-3 text-sm">
      <div class="grid grid-cols-2 gap-x-6 gap-y-2">
        <div class="col-span-2">
          <span class="text-xs text-muted-foreground">Mustahiq</span>
          <p class="font-medium">{{ detailData.mustahiq_name || '—' }}</p>
        </div>
        <div class="col-span-2">
          <span class="text-xs text-muted-foreground">Nama Program</span>
          <p>{{ detailData.product_name || '—' }}</p>
        </div>
        <div class="col-span-2">
          <span class="text-xs text-muted-foreground">Detail / Keterangan</span>
          <p>{{ detailData.program_detail_name || '—' }}</p>
        </div>
        <div>
          <span class="text-xs text-muted-foreground">Nominal</span>
          <p class="font-semibold tabular-nums">
            {{ detailData.distribution_amount != null ? formatIdr(detailData.distribution_amount) : '—' }}
          </p>
        </div>
        <div>
          <span class="text-xs text-muted-foreground">Ashnaf</span>
          <p>{{ detailData.ashnaf || '—' }}</p>
        </div>
        <div>
          <span class="text-xs text-muted-foreground">{{ mode === 'R' ? 'Tanggal Mulai' : 'Tanggal Program' }}</span>
          <p>{{ detailData.date_start ? dmy(detailData.date_start) : '—' }}</p>
        </div>
        <div>
          <span class="text-xs text-muted-foreground">Tanggal Selesai</span>
          <p>{{ detailData.date_end ? dmy(detailData.date_end) : '—' }}</p>
        </div>
        <div>
          <span class="text-xs text-muted-foreground">Cabang</span>
          <p>{{ detailData.branch_code || '—' }}</p>
        </div>
        <div>
          <span class="text-xs text-muted-foreground">{{ mode === 'R' ? 'ID Proposal' : 'Proposal' }}</span>
          <p>{{ detailData.proposal_no || (detailData.proposal_id ? String(detailData.proposal_id) : '—') }}</p>
        </div>
      </div>
    </div>
    <template #footer>
      <div class="flex justify-end"><Button variant="outline" size="sm" @click="$emit('close')">Tutup</Button></div>
    </template>
  </Modal>
</template>
