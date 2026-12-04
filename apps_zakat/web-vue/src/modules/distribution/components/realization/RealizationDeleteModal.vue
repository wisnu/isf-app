<script setup lang="ts">
import { ref, shallowRef } from 'vue'

import Button from '@/shared/components/Button.vue'
import Modal from '@/shared/components/Modal.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'
import { formatIdr } from '@/shared/utils/format'

import type { RealizationRow } from './types'

const props = defineProps<{
  apiPrefix: string
  pageTitle: string
}>()

const emit = defineEmits<{ deleted: [] }>()

const toast = useToast()

const showDeleteModal = shallowRef(false)
const deleteTarget = ref<RealizationRow | null>(null)
const deleteLoading = shallowRef(false)

function open(row: RealizationRow) {
  deleteTarget.value = row
  showDeleteModal.value = true
}

async function confirmDelete() {
  if (!deleteTarget.value) return
  deleteLoading.value = true
  try {
    await api.delete(`${props.apiPrefix}/${deleteTarget.value.realization_id}`)
    toast.success('Realisasi berhasil dihapus')
    showDeleteModal.value = false
    deleteTarget.value = null
    emit('deleted')
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal menghapus realisasi')
  } finally {
    deleteLoading.value = false
  }
}

defineExpose({ open })
</script>

<template>
  <Modal v-model:open="showDeleteModal" :title="`Hapus ${pageTitle}`" size="sm">
    <div class="space-y-3 text-sm">
      <p>Anda akan menghapus realisasi berikut:</p>
      <div class="rounded border bg-surface-muted px-4 py-3 space-y-1 text-xs">
        <div><span class="text-muted">Tanggal:</span> <strong>{{ dmy(deleteTarget?.realization_date) }}</strong></div>
        <div><span class="text-muted">Nomor Memo:</span> <strong>{{ deleteTarget?.memo_number }}</strong></div>
        <div><span class="text-muted">Deskripsi:</span> {{ deleteTarget?.realization_description }}</div>
        <div><span class="text-muted">Lokasi:</span> {{ deleteTarget?.realization_location }}</div>
        <div><span class="text-muted">Total Realisasi:</span> <strong class="font-mono">{{ formatIdr(deleteTarget?.realization_amount ?? 0) }}</strong></div>
        <div><span class="text-muted">Status Piutang:</span> {{ deleteTarget?.status_receivables === 'Y' ? 'Piutang' : 'Non Piutang' }}</div>
      </div>
      <p class="text-red-600 dark:text-red-400 text-xs">Tindakan ini tidak dapat dibatalkan. Semua detail realisasi akan ikut terhapus.</p>
    </div>
    <template #footer>
      <Button variant="outline" @click="showDeleteModal = false">Batal</Button>
      <Button variant="destructive" :disabled="deleteLoading" @click="confirmDelete">
        {{ deleteLoading ? 'Menghapus...' : 'Hapus' }}
      </Button>
    </template>
  </Modal>
</template>
