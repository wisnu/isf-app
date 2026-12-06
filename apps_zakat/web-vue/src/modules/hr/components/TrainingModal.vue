<script setup lang="ts">
import { computed, onMounted, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import AmountInput from '@/shared/components/AmountInput.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import { useToast } from '@/shared/composables/useToast'

import { useEmployeeLookups } from '../composables/useEmployeeLookups'

export interface TrainingFormData {
  training_id?: number
  employee_id?: string
  start_date?: string | null
  end_date?: string | null
  location?: string | null
  topic?: string | null
  cost_amount?: number | string | null
  certificate?: string | null
  institution?: string | null
}

const props = defineProps<{ mode: 'create' | 'edit'; employeeId?: string; data?: TrainingFormData | null }>()
const emit = defineEmits<{ close: []; saved: [] }>()

const toast = useToast()
const lookups = useEmployeeLookups()
const loading = shallowRef(false)
const error = shallowRef<string | null>(null)
const needsEmployee = computed(() => props.mode === 'create' && !props.employeeId)

const employeeId = shallowRef(props.employeeId ?? props.data?.employee_id ?? '')
const startDate = shallowRef(props.data?.start_date ?? '')
const endDate = shallowRef(props.data?.end_date ?? '')
const location = shallowRef(props.data?.location ?? '')
const topic = shallowRef(props.data?.topic ?? '')
const institution = shallowRef(props.data?.institution ?? '')
const certificate = shallowRef(props.data?.certificate ?? '')
const cost = shallowRef<number | null>(props.data?.cost_amount != null ? Number(props.data.cost_amount) || 0 : null)

onMounted(() => {
  if (needsEmployee.value) void lookups.searchEmployees('')
})

async function save() {
  error.value = null
  if (needsEmployee.value && !employeeId.value) return void (error.value = 'Karyawan wajib dipilih')
  if (!startDate.value || !endDate.value || !topic.value.trim() || !location.value.trim() || !institution.value.trim()) {
    return void (error.value = 'Tanggal, materi, lokasi, dan penyelenggara wajib diisi')
  }
  if (endDate.value < startDate.value) return void (error.value = 'Tanggal selesai tidak boleh sebelum tanggal mulai')
  loading.value = true
  const body = {
    start_date: startDate.value,
    end_date: endDate.value,
    location: location.value.trim(),
    topic: topic.value.trim(),
    institution: institution.value.trim(),
    certificate: certificate.value.trim() || null,
    cost_amount: cost.value ?? 0,
  }
  try {
    if (props.mode === 'create') {
      await api.post('/api/hr/trainings', { employee_id: employeeId.value, ...body })
      toast.success('Pelatihan berhasil ditambahkan')
    } else {
      await api.put(`/api/hr/trainings/${props.data?.training_id}`, body)
      toast.success('Pelatihan berhasil diperbarui')
    }
    emit('saved')
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : 'Gagal menyimpan pelatihan'
    toast.error(error.value)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <Modal :title="mode === 'create' ? 'Tambah Pelatihan' : 'Edit Pelatihan'" size="lg" @close="emit('close')">
    <div class="space-y-4">
      <div v-if="error" role="alert" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ error }}</div>
      <div v-if="needsEmployee" class="flex flex-col gap-1">
        <span class="text-xs font-semibold text-muted uppercase tracking-wide">Karyawan <span class="text-red-500">*</span></span>
        <SearchSelect
          v-model="employeeId"
          :options="lookups.employees.value"
          remote
          :loading="lookups.loadingEmployees.value"
          placeholder="Cari NIP / nama karyawan"
          @search="(q: string) => lookups.searchEmployees(q)"
        />
      </div>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div class="flex flex-col gap-1">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Tanggal Mulai <span class="text-red-500">*</span></span>
          <DateField v-model="startDate" />
        </div>
        <div class="flex flex-col gap-1">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Tanggal Selesai <span class="text-red-500">*</span></span>
          <DateField v-model="endDate" :min="startDate || undefined" />
        </div>
      </div>
      <div class="flex flex-col gap-1">
        <label for="tr-topic" class="text-xs font-semibold text-muted uppercase tracking-wide">Materi <span class="text-red-500">*</span></label>
        <Input id="tr-topic" v-model="topic" maxlength="100" />
      </div>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div class="flex flex-col gap-1">
          <label for="tr-inst" class="text-xs font-semibold text-muted uppercase tracking-wide">Penyelenggara <span class="text-red-500">*</span></label>
          <Input id="tr-inst" v-model="institution" maxlength="100" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="tr-loc" class="text-xs font-semibold text-muted uppercase tracking-wide">Lokasi <span class="text-red-500">*</span></label>
          <Input id="tr-loc" v-model="location" maxlength="100" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="tr-cert" class="text-xs font-semibold text-muted uppercase tracking-wide">No. Sertifikat</label>
          <Input id="tr-cert" v-model="certificate" maxlength="30" />
        </div>
        <div class="flex flex-col gap-1">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Biaya (Rp)</span>
          <AmountInput v-model="cost" placeholder="0" />
        </div>
      </div>
    </div>
    <template #footer>
      <div class="flex justify-end gap-2">
        <Button variant="outline" size="sm" :disabled="loading" @click="emit('close')">Batal</Button>
        <Button size="sm" :disabled="loading" @click="save">{{ loading ? 'Menyimpan...' : 'Simpan' }}</Button>
      </div>
    </template>
  </Modal>
</template>
