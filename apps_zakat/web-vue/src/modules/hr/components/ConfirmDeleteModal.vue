<script setup lang="ts">
import { shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import Modal from '@/shared/components/Modal.vue'
import { useToast } from '@/shared/composables/useToast'

// Konfirmasi hapus: memanggil DELETE `path` (tanpa body). Error 409 dll → pesan server ditampilkan.
const props = defineProps<{ title: string; description: string; path: string; successMessage: string }>()
const emit = defineEmits<{ close: []; deleted: [] }>()

const toast = useToast()
const loading = shallowRef(false)
const error = shallowRef<string | null>(null)

async function confirm() {
  loading.value = true
  error.value = null
  try {
    await api.delete(props.path)
    toast.success(props.successMessage)
    emit('deleted')
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : 'Gagal menghapus data'
    toast.error(error.value)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <Modal :title="title" size="sm" @close="emit('close')">
    <div class="space-y-3">
      <div v-if="error" role="alert" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ error }}</div>
      <p class="text-sm text-foreground">{{ description }}</p>
    </div>
    <template #footer>
      <div class="flex justify-end gap-2">
        <Button variant="outline" size="sm" :disabled="loading" @click="emit('close')">Batal</Button>
        <Button variant="destructive" size="sm" :disabled="loading" @click="confirm">{{ loading ? 'Menghapus...' : 'Hapus' }}</Button>
      </div>
    </template>
  </Modal>
</template>
