<script setup lang="ts">
import { shallowRef } from 'vue'

import Button from '@/shared/components/Button.vue'
import Modal from '@/shared/components/Modal.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

import type { UserListItem } from './types'

const props = defineProps<{ target: UserListItem }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'done'): void }>()

const toast = useToast()
const forcingLogout = shallowRef(false)

async function confirmForceLogout() {
  forcingLogout.value = true
  try {
    await api.post(`/api/appadmin/users/${encodeURIComponent(props.target.user_id)}/force-logout`)
    toast.success(`Semua sesi user ${props.target.user_id} berhasil diakhiri`)
    emit('done')
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memaksa logout user')
  } finally {
    forcingLogout.value = false
  }
}
</script>

<template>
  <Modal max-width="max-w-sm" @close="emit('close')">
    <template #header>
      <h2 class="text-base font-semibold">Paksa Logout</h2>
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
      </div>
      <p class="text-sm text-muted">
        Semua sesi aktif user ini akan diakhiri. User harus login kembali di semua perangkat.
      </p>
    </div>

    <template #footer>
      <div class="flex justify-end gap-2">
        <Button variant="outline" @click="emit('close')">Batal</Button>
        <Button variant="destructive" :disabled="forcingLogout" @click="confirmForceLogout">
          {{ forcingLogout ? 'Memproses...' : 'Paksa Logout' }}
        </Button>
      </div>
    </template>
  </Modal>
</template>
