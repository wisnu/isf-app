<script setup lang="ts">
import { ref, shallowRef } from 'vue'

import Button from '@/shared/components/Button.vue'
import Modal from '@/shared/components/Modal.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'
import { formatIdr } from '@/shared/utils/format'

import type { MemoRow } from './types'

const props = defineProps<{
  apiPrefix: string
  deleteWarning: string
}>()

const emit = defineEmits<{ deleted: [] }>()

const toast = useToast()

const showDeleteModal = shallowRef(false)
const deleteTarget = ref<MemoRow | null>(null)
const deleteLoading = shallowRef(false)

function open(row: MemoRow) {
  deleteTarget.value = row
  showDeleteModal.value = true
}

async function confirmDelete() {
  if (!deleteTarget.value) return
  deleteLoading.value = true
  try {
    await api.delete(`${props.apiPrefix}/${deleteTarget.value.memo_id}`)
    toast.success('Memo berhasil dihapus')
    showDeleteModal.value = false
    deleteTarget.value = null
    emit('deleted')
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal menghapus memo')
  } finally {
    deleteLoading.value = false
  }
}

defineExpose({ open })
</script>

<template>
  <Modal v-model:open="showDeleteModal" title="Hapus Memo Penyaluran" size="sm">
    <div class="space-y-3 text-sm">
      <p>Anda akan menghapus memo berikut:</p>
      <div class="rounded border bg-surface-muted px-4 py-3 space-y-1 text-xs">
        <div><span class="text-muted">Nomor:</span> <strong>{{ deleteTarget?.memo_number }}</strong></div>
        <div><span class="text-muted">Perihal:</span> {{ deleteTarget?.memo_subject }}</div>
        <div><span class="text-muted">Tanggal:</span> {{ dmy(deleteTarget?.memo_date) }}</div>
        <div><span class="text-muted">Total:</span> <strong class="font-mono">{{ formatIdr(deleteTarget?.memo_amount ?? 0) }}</strong></div>
      </div>
      <p class="text-red-600 dark:text-red-400 text-xs">{{ deleteWarning }}</p>
    </div>
    <template #footer>
      <Button variant="outline" @click="showDeleteModal = false">Batal</Button>
      <Button variant="destructive" :disabled="deleteLoading" @click="confirmDelete">
        {{ deleteLoading ? 'Menghapus...' : 'Hapus' }}
      </Button>
    </template>
  </Modal>
</template>
