<script setup lang="ts">
import { shallowRef } from 'vue'
import Dialog from 'primevue/dialog'

import Button from '@/shared/components/Button.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'

import { API_PREFIX, type MonitoringVisitDetail } from './types'

defineProps<{ data: MonitoringVisitDetail | null }>()

const visible = defineModel<boolean>('visible', { required: true })

const emit = defineEmits<{ deleted: [] }>()

const toast = useToast()
const loading = shallowRef(false)

async function deleteVisit(visitId: number) {
  if (loading.value) return
  loading.value = true
  try {
    await api.delete(`${API_PREFIX}/${visitId}`)
    toast.add({
      severity: 'success',
      summary: 'Berhasil',
      detail: 'Monitoring kunjungan berhasil dihapus',
      life: 3000,
    })
    visible.value = false
    emit('deleted')
  } catch (e) {
    toast.add({
      severity: 'error',
      summary: 'Gagal',
      detail: e instanceof ApiError ? e.message : 'Gagal menghapus data',
      life: 5000,
    })
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <Dialog
    v-model:visible="visible"
    header="Hapus Monitoring Kunjungan"
    :modal="true"
    class="w-full max-w-sm"
  >
    <template #default>
      <div v-if="data" class="space-y-3">
        <p class="text-sm text-foreground">Apakah Anda yakin ingin menghapus monitoring kunjungan berikut?</p>
        <div class="bg-muted rounded-lg p-3 space-y-2">
          <div class="flex justify-between">
            <span class="text-xs text-muted-foreground">Tanggal:</span>
            <span class="text-xs font-medium text-foreground">{{ dmy(data.visit_date) }}</span>
          </div>
          <div class="flex justify-between">
            <span class="text-xs text-muted-foreground">Mustahiq:</span>
            <span class="text-xs font-medium text-foreground">{{ data.mustahiq_name }}</span>
          </div>
          <div class="flex justify-between">
            <span class="text-xs text-muted-foreground">Lokasi:</span>
            <span class="text-xs font-medium text-foreground">{{ data.visit_location }}</span>
          </div>
        </div>
        <p class="text-xs text-red-600 dark:text-red-400">Data yang dihapus tidak dapat dipulihkan.</p>
      </div>
    </template>

    <template #footer>
      <div class="flex items-center justify-end gap-2">
        <Button variant="outline" @click="visible = false">Batal</Button>
        <Button
          variant="destructive"
          :loading="loading"
          @click="data && deleteVisit(data.visit_id)"
        >
          Hapus
        </Button>
      </div>
    </template>
  </Dialog>
</template>
