<script setup lang="ts">
import { Loader2, Search, Send } from 'lucide-vue-next'
import { computed, shallowRef, watch } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Modal from '@/shared/components/Modal.vue'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'

export interface PrecheckIssue {
  code: string
  severity: 'error' | 'warning'
  count: number
  message: string
  samples?: Array<Record<string, string | number | null>>
}

export interface PrecheckResult {
  ok: boolean
  from_date: string
  process_date: string
  day_count: number
  chunk_count: number
  next_active_date: string
  issues: PrecheckIssue[]
}

const props = defineProps<{ activeDate: string; maxProcessDate: string }>()
const emit = defineEmits<{ close: []; saved: [] }>()

const toast = useToast()
const processDate = shallowRef(props.activeDate)
const notes = shallowRef('')
const checking = shallowRef(false)
const saving = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const precheck = shallowRef<PrecheckResult | null>(null)

// Hasil periksa hanya berlaku untuk tanggal yang diperiksa — ganti tanggal = periksa ulang.
watch(processDate, () => {
  precheck.value = null
  errorMsg.value = null
})

const notesTooLong = computed(() => notes.value.trim().length > 200)
const dateValid = computed(
  () => !!processDate.value && processDate.value >= props.activeDate && processDate.value <= props.maxProcessDate,
)
const canSubmit = computed(
  () => !saving.value && !checking.value && dateValid.value && precheck.value?.ok === true && !notesTooLong.value,
)
const blockingIssues = computed(() => (precheck.value?.issues ?? []).filter((i) => i.severity === 'error'))
const warnings = computed(() => (precheck.value?.issues ?? []).filter((i) => i.severity !== 'error'))

const sampleText = (s: Record<string, string | number | null>) =>
  Object.entries(s)
    .map(([k, v]) => (k === 'date' && typeof v === 'string' ? dmy(v) : String(v ?? '—')))
    .join(' · ')

async function runPrecheck() {
  checking.value = true
  errorMsg.value = null
  precheck.value = null
  try {
    precheck.value = await api.get<PrecheckResult>('/api/finance/closing/precheck', {
      process_date: processDate.value,
    })
    if (precheck.value.ok) toast.success('Pemeriksaan selesai: tidak ada masalah')
    else toast.warning('Pemeriksaan menemukan masalah yang harus diselesaikan')
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memeriksa kesiapan tutup buku'
    toast.error(errorMsg.value)
  } finally {
    checking.value = false
  }
}

async function submit() {
  saving.value = true
  errorMsg.value = null
  try {
    const body: { process_date: string; expected_active_date: string; notes?: string } = {
      process_date: processDate.value,
      expected_active_date: props.activeDate,
    }
    if (notes.value.trim()) body.notes = notes.value.trim()
    await api.post('/api/finance/closing/close-day', body)
    toast.success('Pengajuan Tutup Buku dikirim, menunggu otorisasi')
    emit('saved')
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal mengajukan Tutup Buku'
    toast.error(errorMsg.value)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Modal title="Ajukan Tutup Buku" size="lg" @close="emit('close')">
    <div class="space-y-4">
      <Alert v-if="errorMsg" variant="destructive">{{ errorMsg }}</Alert>

      <p class="text-xs text-muted">
        Buku ditutup mulai hari aktif <strong class="text-foreground tabular-nums">{{ dmy(activeDate) }}</strong>
        sampai tanggal yang dipilih. Pengajuan baru berjalan setelah disetujui.
      </p>

      <div class="flex flex-wrap items-end gap-3">
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium">Tutup sampai tanggal</label>
          <DateField v-model="processDate" :min="activeDate" :max="maxProcessDate" class="h-9" />
        </div>
        <Button size="sm" variant="outline" :disabled="checking || !dateValid" @click="runPrecheck">
          <Loader2 v-if="checking" aria-hidden="true" class="w-3.5 h-3.5 animate-spin" />
          <Search v-else aria-hidden="true" class="w-3.5 h-3.5" />
          Periksa
        </Button>
      </div>
      <p v-if="!dateValid" class="text-2xs text-destructive">
        Tanggal harus antara {{ dmy(activeDate) }} dan {{ dmy(maxProcessDate) }}.
      </p>

      <Alert v-if="!precheck && !checking" variant="default">
        Klik "Periksa" untuk memastikan seluruh rentang siap ditutup. Tombol "Ajukan" aktif setelah pemeriksaan lolos.
      </Alert>

      <template v-if="precheck">
        <Alert v-if="precheck.ok" variant="default">
          <span>
            Siap ditutup: <strong class="tabular-nums">{{ precheck.day_count }}</strong> hari dalam
            <strong class="tabular-nums">{{ precheck.chunk_count }}</strong> tahap. Hari aktif berikutnya
            <strong class="tabular-nums">{{ dmy(precheck.next_active_date) }}</strong>.
          </span>
        </Alert>
        <div v-for="i in blockingIssues" :key="i.code" class="space-y-1">
          <Alert variant="destructive">
            <span>{{ i.message }}</span>
          </Alert>
          <ul v-if="i.samples?.length" class="ml-4 list-disc text-2xs text-muted tabular-nums">
            <li v-for="(s, idx) in i.samples" :key="idx">{{ sampleText(s) }}</li>
          </ul>
        </div>
        <Alert v-for="i in warnings" :key="i.code" variant="warning">
          <span>{{ i.message }}</span>
        </Alert>
      </template>

      <div class="flex flex-col gap-1">
        <label for="cd-notes" class="text-xs font-medium">Catatan (opsional)</label>
        <textarea
          id="cd-notes"
          v-model="notes"
          rows="2"
          maxlength="400"
          class="w-full rounded-md border border-border-strong bg-surface px-3 py-2 text-sm text-foreground placeholder:text-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          placeholder="Contoh: Tutup buku Januari"
        />
        <p v-if="notesTooLong" class="text-2xs text-destructive">Maksimal 200 karakter.</p>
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
