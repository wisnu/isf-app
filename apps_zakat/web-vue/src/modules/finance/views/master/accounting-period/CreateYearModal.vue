<script setup lang="ts">
import { Loader2, Plus, X } from 'lucide-vue-next'
import { computed, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'

export interface NextYearInfo {
  year: number
  max_year: number
  end_of_month: number
  end_of_year: number
  day_count: number
  budget_period_exists: boolean
  pending_submission_id: number | null
}

const props = defineProps<{ info: NextYearInfo }>()
const emit = defineEmits<{ close: []; saved: [] }>()

const toast = useToast()
const description = shallowRef(`Tahun Akuntansi ${props.info.year}`)
const holidays = shallowRef<string[]>([])
const pickDate = shallowRef('')
const saving = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)

const minDate = computed(() => `${props.info.year}-01-01`)
const maxDate = computed(() => `${props.info.year}-12-31`)

function addHoliday(v: string) {
  pickDate.value = v
  if (!v) return
  if (v >= minDate.value && v <= maxDate.value && !holidays.value.includes(v)) {
    holidays.value = [...holidays.value, v].sort()
  }
  pickDate.value = ''
}
function removeHoliday(d: string) {
  holidays.value = holidays.value.filter((x) => x !== d)
}

async function submit() {
  saving.value = true
  errorMsg.value = null
  try {
    await api.post('/api/finance/master/accounting-period/years', {
      year: props.info.year,
      description: description.value.trim() || undefined,
      holiday_dates: holidays.value,
    })
    toast.success('Pengajuan pembuatan tahun akuntansi dikirim, menunggu otorisasi')
    emit('saved')
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal mengajukan pembuatan tahun akuntansi'
    toast.error(errorMsg.value)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Modal :title="`Buat Tahun Akuntansi ${info.year}`" size="md" @close="emit('close')">
    <div class="space-y-4">
      <Alert v-if="errorMsg" variant="destructive">{{ errorMsg }}</Alert>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
        <div>
          <div class="text-xs text-muted">Tahun</div>
          <div class="font-semibold tabular-nums">{{ info.year }}</div>
        </div>
        <div>
          <div class="text-xs text-muted">Jumlah hari</div>
          <div class="font-semibold tabular-nums">{{ info.day_count }}</div>
        </div>
      </div>
      <div class="flex flex-col gap-1">
        <label for="ay-desc" class="text-xs font-medium">Keterangan</label>
        <Input id="ay-desc" v-model="description" class="h-9" placeholder="Keterangan tahun" />
      </div>
      <div class="flex flex-col gap-1">
        <label class="text-xs font-medium">Tambah tanggal libur (opsional)</label>
        <DateField :model-value="pickDate" :min="minDate" :max="maxDate" @update:model-value="addHoliday" />
        <div v-if="holidays.length" class="flex flex-wrap gap-1 pt-1">
          <span
            v-for="d in holidays"
            :key="d"
            class="inline-flex items-center gap-1 px-1.5 py-px text-2xs font-semibold rounded bg-surface-muted text-foreground tabular-nums"
          >
            {{ dmy(d) }}
            <button type="button" :aria-label="`Hapus ${dmy(d)}`" @click="removeHoliday(d)">
              <X aria-hidden="true" class="w-3 h-3" />
            </button>
          </span>
        </div>
        <p v-else class="text-2xs text-muted">Semua hari default hari kerja.</p>
      </div>
      <p class="text-2xs text-muted">
        Ringkasan: 12 bulan, {{ info.day_count }} hari, {{ holidays.length }} hari libur; akhir bulan
        {{ info.end_of_month }}, akhir tahun bulan {{ info.end_of_year }}. Periode anggaran
        {{ info.budget_period_exists ? 'sudah ada (dilewati)' : 'akan dibuat' }}. Pengajuan menunggu otorisasi supervisor.
      </p>
    </div>
    <template #footer>
      <div class="flex justify-end gap-2">
        <Button variant="outline" size="sm" :disabled="saving" @click="emit('close')">Batal</Button>
        <Button size="sm" :disabled="saving" @click="submit">
          <Loader2 v-if="saving" aria-hidden="true" class="w-3.5 h-3.5 animate-spin" />
          <Plus v-else aria-hidden="true" class="w-3.5 h-3.5" />
          Ajukan
        </Button>
      </div>
    </template>
  </Modal>
</template>
