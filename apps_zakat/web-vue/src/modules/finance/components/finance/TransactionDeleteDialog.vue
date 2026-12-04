<script setup lang="ts">
import { useId } from 'vue'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'

const dialogTitleId1 = useId()

const props = defineProps<{
  transactionId: number
  message: string | null
  deleting: boolean
}>()

const emit = defineEmits<{
  cancel: []
  confirm: []
}>()
</script>

<template>
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
    <div role="dialog" aria-modal="true" :aria-labelledby="dialogTitleId1" class="mx-4 w-full max-w-sm rounded-xl bg-surface p-6 shadow-xl">
      <h2 :id="dialogTitleId1" class="mb-2 font-semibold">Konfirmasi Hapus Transaksi</h2>
      <p class="mb-4 text-sm text-muted">
        Transaksi #{{ transactionId }} akan dihapus. Jika sudah terotorisasi, akan masuk
        antrean approval supervisor. Lanjutkan?
      </p>
      <Alert v-if="message" variant="destructive" :message="message" class="mb-3" />
      <div class="flex justify-end gap-3">
        <Button variant="outline" :disabled="deleting" @click="emit('cancel')">
          Batal
        </Button>
        <Button
          class="bg-red-600 text-white hover:bg-red-700"
          :disabled="deleting"
          @click="emit('confirm')"
        >
          {{ deleting ? 'Memproses...' : 'Ya, Hapus' }}
        </Button>
      </div>
    </div>
  </div>
</template>
