<script setup lang="ts">
import { computed, shallowRef } from 'vue'

import Button from '@/shared/components/Button.vue'
import Modal from '@/shared/components/Modal.vue'
import { api } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

import type { BranchListItem } from './types'

const props = defineProps<{ action: 'activate' | 'deactivate'; target: BranchListItem }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'saved'): void }>()

const toast = useToast()
const formLoading = shallowRef(false)
const isDeactivate = computed(() => props.action === 'deactivate')

async function confirm() {
  if (formLoading.value) return
  formLoading.value = true
  try {
    await api.patch(`/api/appadmin/branches/${props.target.branch_code}/${props.action}`, {})
    toast.add({
      severity: 'success',
      summary: 'Berhasil',
      detail: isDeactivate.value ? 'Cabang berhasil dinonaktifkan' : 'Cabang berhasil diaktifkan',
      life: 3000,
    })
    emit('saved')
  } catch (e) {
    toast.add({
      severity: 'error',
      summary: 'Error',
      detail: e instanceof Error
        ? e.message
        : (isDeactivate.value ? 'Gagal menonaktifkan cabang' : 'Gagal mengaktifkan cabang'),
      life: 3000,
    })
  } finally {
    formLoading.value = false
  }
}
</script>

<template>
  <Modal class="max-w-sm" @close="emit('close')">
    <template #header>
      <span>{{ isDeactivate ? 'Konfirmasi Nonaktifkan Cabang' : 'Konfirmasi Aktifkan Cabang' }}</span>
    </template>

    <template #content>
      <div class="space-y-3">
        <p class="text-sm">
          Apakah Anda yakin ingin {{ isDeactivate ? 'menonaktifkan' : 'mengaktifkan' }} cabang <span class="font-semibold">{{ target.branch_name }}</span> ({{ target.branch_code }})?
        </p>
        <p class="text-xs text-muted-foreground">
          {{ isDeactivate
            ? 'Cabang yang tidak aktif tidak akan muncul di menu pilihan cabang.'
            : 'Cabang yang aktif akan tersedia di menu pilihan cabang.' }}
        </p>
      </div>
    </template>

    <template #footer>
      <div class="flex items-center justify-end gap-2">
        <Button variant="outline" @click="emit('close')">Batal</Button>
        <Button
          :variant="isDeactivate ? 'destructive' : undefined"
          :loading="formLoading"
          @click="confirm"
        >
          {{ isDeactivate ? 'Nonaktifkan' : 'Aktifkan' }}
        </Button>
      </div>
    </template>
  </Modal>
</template>
