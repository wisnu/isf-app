<script setup lang="ts">
import { shallowRef } from 'vue'

import Button from '@/shared/components/Button.vue'
import Modal from '@/shared/components/Modal.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'

import { API_PREFIX, formatAmount } from './helpers'
import type { RealizationReturnDetail } from './types'

const props = defineProps<{ data: RealizationReturnDetail | null }>()

const open = defineModel<boolean>('open', { required: true })

const emit = defineEmits<{ deleted: [] }>()

const toast = useToast()
const loading = shallowRef(false)

async function confirmDelete() {
  if (!props.data || loading.value) return
  loading.value = true
  try {
    await api.delete(`${API_PREFIX}/${props.data.return_id}`)
    toast.add({ severity: 'success', summary: 'Berhasil', detail: 'Pengembalian realisasi berhasil dihapus', life: 3000 })
    open.value = false
    emit('deleted')
  } catch (e) {
    toast.add({
      severity: 'error',
      summary: 'Gagal Hapus',
      detail: e instanceof ApiError ? e.message : 'Terjadi kesalahan',
      life: 5000,
    })
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <Modal v-if="open" v-model:open="open" title="Hapus Pengembalian Realisasi">
    <div v-if="data" class="space-y-3 text-sm">
      <p class="text-secondary dark:text-muted">
        Konfirmasi hapus data pengembalian realisasi berikut:
      </p>
      <div class="rounded-md border bg-surface-muted dark:border-border p-4 space-y-2">
        <div class="grid grid-cols-2 gap-2">
          <div>
            <div class="text-xs text-muted">No Memo</div>
            <div class="font-medium">{{ data.memo_number || '-' }}</div>
          </div>
          <div>
            <div class="text-xs text-muted">Tgl Pengembalian</div>
            <div>{{ dmy(data.return_date) }}</div>
          </div>
          <div class="col-span-2">
            <div class="text-xs text-muted">Keterangan</div>
            <div>{{ data.return_description || '-' }}</div>
          </div>
          <div>
            <div class="text-xs text-muted">Nilai Realisasi</div>
            <div class="font-mono">{{ formatAmount(data.realization_amount) }}</div>
          </div>
          <div>
            <div class="text-xs text-muted">Nilai Pengembalian</div>
            <div class="font-mono font-semibold text-emerald-700 dark:text-emerald-300">{{ formatAmount(data.return_amount) }}</div>
          </div>
        </div>
      </div>
      <p class="text-red-600 dark:text-red-400 text-xs">Tindakan ini tidak dapat dibatalkan.</p>
    </div>
    <template #footer>
      <div class="flex justify-end gap-2">
        <Button variant="outline" @click="open = false">Batal</Button>
        <Button variant="destructive" :loading="loading" @click="confirmDelete">Hapus</Button>
      </div>
    </template>
  </Modal>
</template>
