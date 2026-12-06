<script setup lang="ts">
import { computed, onMounted, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import { useToast } from '@/shared/composables/useToast'

import { useEmployeeLookups } from '../composables/useEmployeeLookups'

export interface AchievementFormData {
  achievement_id?: number
  employee_id?: string
  achievement_name?: string | null
  achievement_date?: string | null
  institution?: string | null
}

const props = defineProps<{ mode: 'create' | 'edit'; employeeId?: string; data?: AchievementFormData | null }>()
const emit = defineEmits<{ close: []; saved: [] }>()

const toast = useToast()
const lookups = useEmployeeLookups()
const loading = shallowRef(false)
const error = shallowRef<string | null>(null)
const needsEmployee = computed(() => props.mode === 'create' && !props.employeeId)

const employeeId = shallowRef(props.employeeId ?? props.data?.employee_id ?? '')
const name = shallowRef(props.data?.achievement_name ?? '')
const date = shallowRef(props.data?.achievement_date ?? '')
const institution = shallowRef(props.data?.institution ?? '')

onMounted(() => {
  if (needsEmployee.value) void lookups.searchEmployees('')
})

async function save() {
  error.value = null
  if (needsEmployee.value && !employeeId.value) return void (error.value = 'Karyawan wajib dipilih')
  if (!name.value.trim() || !date.value || !institution.value.trim()) {
    return void (error.value = 'Nama prestasi, tanggal, dan instansi wajib diisi')
  }
  loading.value = true
  const body = {
    achievement_name: name.value.trim(),
    achievement_date: date.value,
    institution: institution.value.trim(),
  }
  try {
    if (props.mode === 'create') {
      await api.post('/api/hr/achievements', { employee_id: employeeId.value, ...body })
      toast.success('Prestasi berhasil ditambahkan')
    } else {
      await api.put(`/api/hr/achievements/${props.data?.achievement_id}`, body)
      toast.success('Prestasi berhasil diperbarui')
    }
    emit('saved')
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : 'Gagal menyimpan prestasi'
    toast.error(error.value)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <Modal :title="mode === 'create' ? 'Tambah Prestasi' : 'Edit Prestasi'" size="md" @close="emit('close')">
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
      <div class="flex flex-col gap-1">
        <label for="ac-name" class="text-xs font-semibold text-muted uppercase tracking-wide">Nama Prestasi <span class="text-red-500">*</span></label>
        <Input id="ac-name" v-model="name" maxlength="100" />
      </div>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div class="flex flex-col gap-1">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Tanggal <span class="text-red-500">*</span></span>
          <DateField v-model="date" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="ac-inst" class="text-xs font-semibold text-muted uppercase tracking-wide">Instansi <span class="text-red-500">*</span></label>
          <Input id="ac-inst" v-model="institution" maxlength="100" />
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
