<script setup lang="ts">
import { shallowRef } from 'vue'
import { AlertTriangle, X } from 'lucide-vue-next'

import Button from '@/shared/components/Button.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import type { OwnerRow, RevisionContext } from '@/types/budget-owner'

const props = defineProps<{
  row: Pick<OwnerRow, 'owner_id' | 'owner_code' | 'owner_name' | 'is_detail'>
  /** Bila diisi: kirim ulang submission hapus yang ditolak (PUT save-and-submit/{id}). */
  revision?: RevisionContext | null
}>()
const emit = defineEmits<{ close: []; deleted: [] }>()

const SUBMIT = '/api/finance/monitoring/authorization/save-and-submit'

const toast      = useToast()
const submitting = shallowRef(false)
const errorMsg   = shallowRef<string | null>(null)

async function confirmDelete() {
  submitting.value = true
  errorMsg.value   = null
  try {
    const payload = { action: 'delete', owner_id: props.row.owner_id }
    if (props.revision) {
      await api.put(`${SUBMIT}/${props.revision.submissionId}`, { payload })
    } else {
      await api.post(`${SUBMIT}/`, { entity_type: 'budget_owner', module: 'keuangan', payload })
    }
    toast.success('Permintaan penghapusan pemilik anggaran dikirim untuk otorisasi')
    emit('deleted')
  } catch (e) {
    // 409 = masih ada perubahan tertunda untuk owner yang sama → pesan server.
    const msg = e instanceof ApiError ? e.message : 'Gagal mengirim permintaan penghapusan'
    errorMsg.value = msg
    toast.error(msg)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
    <div class="w-full max-w-sm bg-background rounded-xl shadow-xl border border-border">
      <div class="flex items-center justify-between px-6 py-4 border-b border-border">
        <h2 class="text-sm font-semibold text-red-600 dark:text-red-400 flex items-center gap-1.5">
          <AlertTriangle class="w-4 h-4" /> Hapus Pemilik Anggaran
        </h2>
        <button type="button" class="text-muted-foreground hover:text-foreground" @click="emit('close')"><X class="w-4 h-4" /></button>
      </div>

      <div class="px-6 py-5 space-y-3">
        <p class="text-xs text-muted-foreground">Permintaan penghapusan data berikut akan dikirim untuk otorisasi:</p>
        <dl class="space-y-1.5">
          <div class="flex gap-3">
            <dt class="w-28 text-xs text-muted-foreground shrink-0">Kode</dt>
            <dd class="font-mono text-xs">{{ row.owner_code }}</dd>
          </div>
          <div class="flex gap-3">
            <dt class="w-28 text-xs text-muted-foreground shrink-0">Nama</dt>
            <dd class="text-xs">{{ row.owner_name }}</dd>
          </div>
          <div class="flex gap-3">
            <dt class="w-28 text-xs text-muted-foreground shrink-0">Tipe</dt>
            <dd class="text-xs">{{ row.is_detail === 'T' ? 'Detail (Leaf)' : 'Induk (Grup)' }}</dd>
          </div>
        </dl>

        <div class="rounded-md border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2">
          <p class="text-xs text-red-700 dark:text-red-300">Data tidak dapat dihapus jika masih memiliki child atau direferensi oleh anggaran.</p>
        </div>

        <div v-if="errorMsg" class="rounded-md border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ errorMsg }}</div>
      </div>

      <div class="flex justify-end gap-2 px-6 py-3 border-t border-border">
        <Button variant="outline" size="sm" :disabled="submitting" @click="emit('close')">Batal</Button>
        <Button variant="destructive" size="sm" :disabled="submitting" @click="confirmDelete">
          {{ submitting ? 'Mengirim...' : revision ? 'Kirim Ulang' : 'Ajukan Penghapusan' }}
        </Button>
      </div>
    </div>
  </div>
</template>
