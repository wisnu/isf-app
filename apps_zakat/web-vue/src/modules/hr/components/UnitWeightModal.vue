<script setup lang="ts">
import { onMounted, ref, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import { useToast } from '@/shared/composables/useToast'

import { useEmployeeLookups } from '../composables/useEmployeeLookups'
import { lookupRows, type ParameterLookup, type UnitWeightRow } from '../types/performance'

const props = defineProps<{ mode: 'create' | 'edit'; data?: UnitWeightRow | null; workUnitId?: string }>()
const emit = defineEmits<{ close: []; saved: [] }>()

const toast = useToast()
const lookups = useEmployeeLookups()
const loading = shallowRef(false)
const error = shallowRef<string | null>(null)
const parameters = ref<{ value: string; label: string }[]>([])

const workUnitId = shallowRef(props.data?.work_unit_id ?? props.workUnitId ?? '')
const parameterId = shallowRef(props.data?.parameter_id ?? '')
const weight = shallowRef<number | null>(props.data?.weight_percentage ?? null)

onMounted(async () => {
  if (props.mode === 'create') void lookups.loadWorkUnits()
  try {
    const res = await api.get<ParameterLookup[] | { rows: ParameterLookup[] }>('/api/hr/performance/parameters/lookup')
    parameters.value = lookupRows(res).map((p) => ({ value: p.parameter_id, label: `${p.parameter_id} — ${p.parameter_name}` }))
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat parameter')
  }
})

async function save() {
  error.value = null
  if (!workUnitId.value || !parameterId.value) return void (error.value = 'Bidang kerja dan parameter wajib dipilih')
  if (weight.value === null || !Number.isInteger(weight.value) || weight.value < 1 || weight.value > 100) {
    return void (error.value = 'Bobot harus bilangan bulat 1–100')
  }
  loading.value = true
  try {
    if (props.mode === 'create') {
      await api.post('/api/hr/performance/unit-weights', {
        work_unit_id: workUnitId.value,
        parameter_id: parameterId.value,
        weight_percentage: weight.value,
      })
      toast.success('Bobot berhasil ditambahkan')
    } else {
      await api.put(
        `/api/hr/performance/unit-weights/${encodeURIComponent(workUnitId.value)}/${encodeURIComponent(parameterId.value)}`,
        { weight_percentage: weight.value },
      )
      toast.success('Bobot berhasil diperbarui')
    }
    emit('saved')
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : 'Gagal menyimpan bobot'
    toast.error(error.value)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <Modal :title="mode === 'create' ? 'Tambah Bobot Bidang Kerja' : 'Edit Bobot Bidang Kerja'" size="md" @close="emit('close')">
    <div class="space-y-4">
      <div v-if="error" role="alert" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ error }}</div>
      <div class="flex flex-col gap-1">
        <span class="text-xs font-semibold text-muted uppercase tracking-wide">Bidang Kerja <span class="text-red-500">*</span></span>
        <SearchSelect v-if="mode === 'create'" v-model="workUnitId" :options="lookups.workUnits.value" placeholder="Pilih bidang kerja" />
        <Input v-else v-model="workUnitId" disabled />
      </div>
      <div class="flex flex-col gap-1">
        <span class="text-xs font-semibold text-muted uppercase tracking-wide">Parameter <span class="text-red-500">*</span></span>
        <SearchSelect v-if="mode === 'create'" v-model="parameterId" :options="parameters" placeholder="Pilih parameter" />
        <Input v-else v-model="parameterId" disabled />
      </div>
      <div class="flex flex-col gap-1">
        <label for="uw-weight" class="text-xs font-semibold text-muted uppercase tracking-wide">Bobot (%) <span class="text-red-500">*</span></label>
        <Input id="uw-weight" v-model.number="weight" type="number" />
        <span class="text-2xs text-muted">Total bobot per induk dalam satu bidang kerja maksimal 100%.</span>
      </div>
    </div>
    <template #footer>
      <div class="flex justify-end gap-2">
        <Button variant="outline" size="sm" :disabled="loading" @click="emit('close')">Batal</Button>
        <Button variant="success" size="sm" :disabled="loading" @click="save">{{ loading ? 'Menyimpan...' : 'Simpan' }}</Button>
      </div>
    </template>
  </Modal>
</template>
