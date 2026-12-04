<script setup lang="ts">
import { ref, shallowRef } from 'vue'

import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

import type { UserListItem } from './types'

const props = defineProps<{ target: UserListItem }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'saved'): void }>()

const toast = useToast()
const newPassword = ref('')
const confirmNewPassword = ref('')
const savingPassword = shallowRef(false)

async function savePassword() {
  if (!newPassword.value || newPassword.value.length < 8) {
    toast.error('Password minimal 8 karakter')
    return
  }
  if (newPassword.value !== confirmNewPassword.value) {
    toast.error('Konfirmasi password tidak cocok')
    return
  }
  savingPassword.value = true
  try {
    await api.put(`/api/appadmin/users/${props.target.user_id}/password`, {
      new_password: newPassword.value,
    })
    toast.success('Password berhasil direset')
    emit('saved')
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal reset password')
  } finally {
    savingPassword.value = false
  }
}
</script>

<template>
  <Modal max-width="max-w-sm" @close="emit('close')">
    <template #header>
      <h2 class="text-base font-semibold">Reset Password</h2>
    </template>

    <div class="space-y-3">
      <div class="rounded bg-surface-50 px-3 py-2 text-sm">
        <span class="text-muted text-xs">User:</span>
        <span class="ml-2 font-mono font-medium">{{ target.user_id }}</span>
        <span class="ml-2 text-xs text-muted">{{ target.display_name }}</span>
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium text-muted">Password Baru</label>
        <Input size="sm" class="w-full" v-model="newPassword" type="password" placeholder="Min. 8 karakter" />
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium text-muted">Konfirmasi Password</label>
        <Input size="sm" class="w-full" v-model="confirmNewPassword" type="password" placeholder="Ulangi password" />
      </div>
    </div>

    <template #footer>
      <div class="flex justify-end gap-2">
        <Button variant="outline" @click="emit('close')">Batal</Button>
        <Button variant="success" :disabled="savingPassword" @click="savePassword">
          {{ savingPassword ? 'Menyimpan...' : 'Reset Password' }}
        </Button>
      </div>
    </template>
  </Modal>
</template>
