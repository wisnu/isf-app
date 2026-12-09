<script setup lang="ts">
import { AlertTriangle, Loader2, Send } from 'lucide-vue-next'
import { computed, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Modal from '@/shared/components/Modal.vue'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'

const props = defineProps<{ activeDate: string; lastClosedDate: string }>()
const emit = defineEmits<{ close: []; saved: [] }>()

const REASON_MIN = 10
const REASON_MAX = 200

const toast = useToast()
const processDate = shallowRef(props.lastClosedDate)
const reason = shallowRef('')
const saving = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)

const reasonLen = computed(() => reason.value.trim().length)
const reasonValid = computed(() => reasonLen.value >= REASON_MIN && reasonLen.value <= REASON_MAX)
const dateValid = computed(() => !!processDate.value && processDate.value <= props.lastClosedDate)
const canSubmit = computed(() => !saving.value && dateValid.value && reasonValid.value)

async function submit() {
  saving.value = true
  errorMsg.value = null
  try {
    await api.post('/api/finance/closing/backdate', {
      process_date: processDate.value,
      expected_active_date: props.activeDate,
      reason: reason.value.trim(),
    })
    toast.success('Pengajuan BackDate dikirim, menunggu otorisasi')
    emit('saved')
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal mengajukan BackDate'
    toast.error(errorMsg.value)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Modal title="Ajukan BackDate" size="md" @close="emit('close')">
    <div class="space-y-4">
      <Alert v-if="errorMsg" variant="destructive">{{ errorMsg }}</Alert>

      <Alert variant="warning">
        <AlertTriangle aria-hidden="true" class="w-4 h-4 shrink-0 mt-0.5" />
        <span>
          Daily balance mulai <strong class="tabular-nums">{{ dmy(processDate) }}</strong> akan dihapus dan buku
          dibuka kembali. Hari aktif saat ini: <strong class="tabular-nums">{{ dmy(activeDate) }}</strong>.
        </span>
      </Alert>

      <div class="flex flex-col gap-1">
        <label class="text-xs font-medium">Buka ulang ke tanggal</label>
        <DateField v-model="processDate" :max="lastClosedDate" class="h-9" />
        <p v-if="!dateValid" class="text-2xs text-destructive">
          Tanggal tidak boleh melewati tanggal tutup terakhir ({{ dmy(lastClosedDate) }}).
        </p>
      </div>

      <div class="flex flex-col gap-1">
        <label for="bd-reason" class="text-xs font-medium">Alasan <span class="text-destructive">*</span></label>
        <textarea
          id="bd-reason"
          v-model="reason"
          rows="3"
          :maxlength="REASON_MAX * 2"
          class="w-full rounded-md border border-border-strong bg-surface px-3 py-2 text-sm text-foreground placeholder:text-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          placeholder="Jelaskan alasan membuka kembali buku"
        />
        <p class="text-2xs tabular-nums" :class="reasonValid || reasonLen === 0 ? 'text-muted' : 'text-destructive'">
          {{ reasonLen }}/{{ REASON_MAX }} karakter (minimal {{ REASON_MIN }}).
        </p>
      </div>
    </div>
    <template #footer>
      <div class="flex justify-end gap-2">
        <Button variant="outline" size="sm" :disabled="saving" @click="emit('close')">Batal</Button>
        <Button size="sm" :disabled="!canSubmit" @click="submit">
          <Loader2 v-if="saving" aria-hidden="true" class="w-3.5 h-3.5 animate-spin" />
          <Send v-else aria-hidden="true" class="w-3.5 h-3.5" />
          Ajukan
        </Button>
      </div>
    </template>
  </Modal>
</template>
