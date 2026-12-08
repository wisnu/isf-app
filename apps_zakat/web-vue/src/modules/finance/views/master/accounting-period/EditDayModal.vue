<script setup lang="ts">
import { Loader2, Save } from 'lucide-vue-next'
import { computed, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'

export interface EditableDay {
  date: string
  description: string
  is_workday: boolean
}

const props = defineProps<{ day: EditableDay }>()
const emit = defineEmits<{ close: []; saved: [] }>()

const toast = useToast()
const isWorkday = shallowRef(props.day.is_workday)
const description = shallowRef(props.day.description ?? '')
const saving = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)

const descChanged = computed(() => description.value.trim() !== (props.day.description ?? '').trim())
const changed = computed(() => isWorkday.value !== props.day.is_workday || descChanged.value)
const descTooLong = computed(() => description.value.trim().length > 100)
const descEmptied = computed(() => descChanged.value && description.value.trim() === '')

async function submit() {
  saving.value = true
  errorMsg.value = null
  try {
    const body: { is_workday: boolean; description?: string } = { is_workday: isWorkday.value }
    if (descChanged.value) body.description = description.value.trim()
    await api.patch(`/api/finance/master/accounting-period/days/${props.day.date}`, body)
    toast.success('Pengajuan perubahan hari dikirim, menunggu otorisasi')
    emit('saved')
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal mengajukan perubahan hari'
    toast.error(errorMsg.value)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Modal :title="`Ubah Hari ${dmy(day.date)}`" size="sm" @close="emit('close')">
    <div class="space-y-4">
      <Alert v-if="errorMsg" variant="destructive">{{ errorMsg }}</Alert>
      <fieldset class="space-y-1.5">
        <legend class="text-xs font-medium">Jenis hari</legend>
        <label class="flex items-center gap-2 text-sm">
          <input v-model="isWorkday" type="radio" :value="true" /> Hari kerja
        </label>
        <label class="flex items-center gap-2 text-sm">
          <input v-model="isWorkday" type="radio" :value="false" /> Libur
        </label>
      </fieldset>
      <Alert v-if="day.is_workday && !isWorkday" variant="warning">
        Hari tidak dapat dijadikan libur bila sudah ada jurnal pada tanggal ini; sistem akan menolak pengajuan tersebut.
      </Alert>
      <div class="flex flex-col gap-1">
        <label for="ed-desc" class="text-xs font-medium">Keterangan</label>
        <Input id="ed-desc" v-model="description" class="h-9" placeholder="Keterangan hari" />
        <p v-if="descTooLong" class="text-2xs text-destructive">Maksimal 100 karakter.</p>
        <p v-else-if="descEmptied" class="text-2xs text-destructive">Keterangan tidak boleh dikosongkan.</p>
      </div>
      <p class="text-2xs text-muted">Perubahan baru berlaku setelah disetujui supervisor.</p>
    </div>
    <template #footer>
      <div class="flex justify-end gap-2">
        <Button variant="outline" size="sm" :disabled="saving" @click="emit('close')">Batal</Button>
        <Button size="sm" :disabled="saving || !changed || descTooLong || descEmptied" @click="submit">
          <Loader2 v-if="saving" aria-hidden="true" class="w-3.5 h-3.5 animate-spin" />
          <Save v-else aria-hidden="true" class="w-3.5 h-3.5" />
          Ajukan
        </Button>
      </div>
    </template>
  </Modal>
</template>
