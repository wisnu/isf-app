<script setup lang="ts">
import { computed, onMounted, ref, shallowRef, watch } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Modal from '@/shared/components/Modal.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import { useToast } from '@/shared/composables/useToast'

import { useEmployeeLookups } from '../composables/useEmployeeLookups'

// Tambah penempatan (karyawan + bidang kerja + jabatan + tanggal efektif) atau ubah tanggal efektif saja.
const props = defineProps<{
  mode: 'create' | 'edit'
  employeeId?: string
  careerHistoryId?: number
  initialDate?: string | null
}>()
const emit = defineEmits<{ close: []; saved: [] }>()

const toast = useToast()
const lookups = useEmployeeLookups()
const loading = shallowRef(false)
const error = shallowRef<string | null>(null)
const employeeId = shallowRef(props.employeeId ?? '')
const workUnitId = shallowRef('')
const positionId = shallowRef('')
const effectiveDate = shallowRef(props.initialDate ?? '')

const needsEmployee = computed(() => props.mode === 'create' && !props.employeeId)

watch(workUnitId, (v) => {
  positionId.value = ''
  void lookups.loadPositions(v)
})

onMounted(() => {
  if (props.mode === 'create') void lookups.loadWorkUnits()
  if (needsEmployee.value) void lookups.searchEmployees('')
})

async function save() {
  error.value = null
  if (!effectiveDate.value) return void (error.value = 'Tanggal efektif wajib diisi')
  if (props.mode === 'create' && (!employeeId.value || !workUnitId.value || !positionId.value)) {
    return void (error.value = 'Karyawan, bidang kerja, dan jabatan wajib dipilih')
  }
  loading.value = true
  try {
    if (props.mode === 'create') {
      await api.post(`/api/hr/employees/${encodeURIComponent(employeeId.value)}/placements`, {
        work_unit_id: workUnitId.value,
        position_id: positionId.value,
        effective_date: effectiveDate.value,
      })
      toast.success('Penempatan berhasil ditambahkan')
    } else {
      await api.put(`/api/hr/placements/${props.careerHistoryId}`, { effective_date: effectiveDate.value })
      toast.success('Tanggal efektif penempatan diperbarui')
    }
    emit('saved')
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : 'Gagal menyimpan penempatan'
    toast.error(error.value)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <Modal :title="mode === 'create' ? 'Tambah Penempatan' : 'Ubah Tanggal Efektif Penempatan'" size="md" @close="emit('close')">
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
      <template v-if="mode === 'create'">
        <div class="flex flex-col gap-1">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Bidang Kerja <span class="text-red-500">*</span></span>
          <SearchSelect v-model="workUnitId" :options="lookups.workUnits.value" placeholder="Pilih bidang kerja" />
        </div>
        <div class="flex flex-col gap-1">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Jabatan <span class="text-red-500">*</span></span>
          <SearchSelect v-model="positionId" :options="lookups.positions.value" placeholder="Pilih jabatan" />
        </div>
      </template>
      <div class="flex flex-col gap-1">
        <span class="text-xs font-semibold text-muted uppercase tracking-wide">Tanggal Efektif <span class="text-red-500">*</span></span>
        <DateField v-model="effectiveDate" />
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
