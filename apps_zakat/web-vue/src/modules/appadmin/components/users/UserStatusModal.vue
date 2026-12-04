<script setup lang="ts">
import { shallowRef } from 'vue'

import Button from '@/shared/components/Button.vue'
import Modal from '@/shared/components/Modal.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

import type { UserListItem } from './types'

const props = defineProps<{ target: UserListItem }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'saved'): void }>()

const toast = useToast()
const savingStatus = shallowRef(false)

async function confirmStatusToggle() {
  savingStatus.value = true
  const newStatus = props.target.status === 'active' ? 'inactive' : 'active'
  try {
    await api.patch(`/api/appadmin/users/${props.target.user_id}/status`, { status: newStatus })
    toast.success(newStatus === 'active' ? 'User berhasil diaktifkan' : 'User berhasil dinonaktifkan')
    emit('saved')
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengubah status user')
  } finally {
    savingStatus.value = false
  }
}
</script>

<template>
  <Modal max-width="max-w-sm" @close="emit('close')">
    <template #header>
      <h2 class="text-base font-semibold">
        {{ target.status === 'active' ? 'Nonaktifkan User' : 'Aktifkan User' }}
      </h2>
    </template>

    <div class="space-y-3">
      <div class="rounded border border-border p-3 text-sm space-y-1.5">
        <div class="flex gap-3">
          <span class="text-muted text-xs w-24 shrink-0">ID User</span>
          <span class="font-mono text-xs font-medium">{{ target.user_id }}</span>
        </div>
        <div class="flex gap-3">
          <span class="text-muted text-xs w-24 shrink-0">Nama</span>
          <span class="text-xs">{{ target.display_name }}</span>
        </div>
        <div class="flex gap-3">
          <span class="text-muted text-xs w-24 shrink-0">Status saat ini</span>
          <span class="text-xs">{{ target.status === 'active' ? 'Aktif' : 'Tidak Aktif' }}</span>
        </div>
        <div class="flex gap-3">
          <span class="text-muted text-xs w-24 shrink-0">Cabang Utama</span>
          <span class="font-mono text-xs">{{ target.primary_branch ?? '—' }}</span>
        </div>
      </div>
      <p class="text-sm text-muted">
        {{ target.status === 'active'
          ? 'User tidak akan dapat login setelah dinonaktifkan.'
          : 'User akan dapat login kembali setelah diaktifkan.' }}
      </p>
    </div>

    <template #footer>
      <div class="flex justify-end gap-2">
        <Button variant="outline" @click="emit('close')">Batal</Button>
        <Button
          :variant="target.status === 'active' ? 'destructive' : 'success'"
          :disabled="savingStatus"
          @click="confirmStatusToggle"
        >
          {{ savingStatus ? 'Memproses...' : (target.status === 'active' ? 'Nonaktifkan' : 'Aktifkan') }}
        </Button>
      </div>
    </template>
  </Modal>
</template>
