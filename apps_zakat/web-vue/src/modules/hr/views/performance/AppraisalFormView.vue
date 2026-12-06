<script setup lang="ts">
import { ArrowLeft } from 'lucide-vue-next'
import { computed, reactive, shallowRef } from 'vue'
import { useRouter } from 'vue-router'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import { useToast } from '@/shared/composables/useToast'

import { useEmployeeLookups } from '../../composables/useEmployeeLookups'
import type { FormItem, FormItemsResponse } from '../../types/performance'

const router = useRouter()
const toast = useToast()
const lookups = useEmployeeLookups()

const employeeId = shallowRef('')
const info = shallowRef<FormItemsResponse['employee'] | null>(null)
const items = shallowRef<FormItem[]>([])
const values = reactive<Record<string, string>>({})
const loadingItems = shallowRef(false)
const saving = shallowRef(false)
const error = shallowRef<string | null>(null)

const initialPeriod = shallowRef('')
const endingPeriod = shallowRef('')
const appraisalDate = shallowRef('')
const annotation = shallowRef('')

void lookups.searchEmployees('')

const groups = computed(() => {
  const map = new Map<string, FormItem[]>()
  for (const it of items.value) {
    const key = it.group_name ?? it.parent_id ?? 'Lainnya'
    map.set(key, [...(map.get(key) ?? []), it])
  }
  return [...map.entries()]
})

async function onEmployee(id: string) {
  employeeId.value = id
  info.value = null
  items.value = []
  for (const k of Object.keys(values)) delete values[k]
  error.value = null
  if (!id) return
  loadingItems.value = true
  try {
    const res = await api.get<FormItemsResponse>('/api/hr/performance/appraisals/form-items', { employee_id: id })
    info.value = res.employee
    items.value = res.items
    for (const it of res.items) values[it.parameter_id] = ''
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : 'Gagal memuat indikator penilaian'
    toast.error(error.value)
  } finally {
    loadingItems.value = false
  }
}

async function save() {
  error.value = null
  if (!employeeId.value) return void (error.value = 'Karyawan wajib dipilih')
  if (!initialPeriod.value || !endingPeriod.value || !appraisalDate.value) {
    return void (error.value = 'Periode awal, periode akhir, dan tanggal penilaian wajib diisi')
  }
  if (!items.value.length) return void (error.value = 'Tidak ada indikator penilaian untuk karyawan ini')
  const payloadItems: { parameter_id: string; value: number }[] = []
  for (const it of items.value) {
    const raw = String(values[it.parameter_id] ?? '').trim().replace(',', '.')
    const n = Number(raw)
    if (raw === '' || Number.isNaN(n) || n < 0 || n > 5) {
      return void (error.value = `Nilai "${it.name}" harus angka 0–5`)
    }
    payloadItems.push({ parameter_id: it.parameter_id, value: n })
  }
  saving.value = true
  try {
    const res = await api.post<{ appraisal_id: number }>('/api/hr/performance/appraisals', {
      employee_id: employeeId.value,
      initial_period: initialPeriod.value,
      ending_period: endingPeriod.value,
      appraisal_date: appraisalDate.value,
      appraisal_annotation: annotation.value.trim() || null,
      items: payloadItems,
    })
    toast.success('Penilaian berhasil disimpan')
    await router.push({ name: 'hr-performance-appraisal-detail', params: { id: res.appraisal_id } })
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : 'Gagal menyimpan penilaian'
    toast.error(error.value)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="space-y-4">
    <button type="button" class="inline-flex items-center gap-1 text-xs text-muted hover:text-foreground" @click="router.push({ name: 'hr-performance-appraisals' })">
      <ArrowLeft aria-hidden="true" class="w-3.5 h-3.5" /> Kembali
    </button>

    <div class="rounded-xl border border-border bg-surface p-4 space-y-4">
      <div v-if="error" role="alert" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ error }}</div>

      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div class="flex flex-col gap-1">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Karyawan yang Dinilai <span class="text-red-500">*</span></span>
          <SearchSelect
            :model-value="employeeId"
            :options="lookups.employees.value"
            remote
            :loading="lookups.loadingEmployees.value"
            placeholder="Cari NIP / nama karyawan"
            @update:model-value="onEmployee"
            @search="(q: string) => lookups.searchEmployees(q, undefined, null)"
          />
        </div>
        <div v-if="info" class="text-xs text-secondary self-end pb-2">
          {{ info.full_name }} · Bidang kerja {{ info.work_unit_id ?? '—' }} · Jabatan {{ info.position_id ?? '—' }} · Gol. {{ info.rank ?? '—' }}
        </div>
      </div>

      <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div class="flex flex-col gap-1">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Periode Awal <span class="text-red-500">*</span></span>
          <DateField v-model="initialPeriod" />
        </div>
        <div class="flex flex-col gap-1">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Periode Akhir <span class="text-red-500">*</span></span>
          <DateField v-model="endingPeriod" />
        </div>
        <div class="flex flex-col gap-1">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Tanggal Penilaian <span class="text-red-500">*</span></span>
          <DateField v-model="appraisalDate" />
        </div>
      </div>

      <div class="flex flex-col gap-1">
        <label for="pa-note" class="text-xs font-semibold text-muted uppercase tracking-wide">Catatan Penilai</label>
        <Input id="pa-note" v-model="annotation" maxlength="500" />
      </div>
    </div>

    <div v-if="loadingItems" class="text-xs text-muted">Memuat indikator...</div>
    <div v-else-if="employeeId && !items.length && !error" class="text-xs text-muted italic">Unit kerja karyawan belum memiliki indikator kinerja.</div>

    <div v-if="items.length" class="rounded-xl border border-border bg-surface overflow-hidden">
      <table class="w-full text-sm">
        <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border">
          <tr>
            <th class="px-4 py-2 text-left font-medium">Faktor Penilaian</th>
            <th class="px-4 py-2 text-left font-medium w-32">Nilai (0–5)</th>
          </tr>
        </thead>
        <tbody v-for="[group, rows] in groups" :key="group" class="divide-y divide-border">
          <tr class="bg-surface-muted/60">
            <td colspan="2" class="px-4 py-1 text-xs font-semibold text-foreground">{{ group }}</td>
          </tr>
          <tr v-for="it in rows" :key="it.parameter_id">
            <td class="px-4 py-1 text-xs">{{ it.name }}</td>
            <td class="px-4 py-1">
              <Input v-model="values[it.parameter_id]" type="number" :aria-label="`Nilai ${it.name}`" />
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="flex justify-end gap-2">
      <Button variant="outline" :disabled="saving" @click="router.push({ name: 'hr-performance-appraisals' })">Batal</Button>
      <Button variant="success" :disabled="saving || !items.length" @click="save">{{ saving ? 'Menyimpan...' : 'Simpan Penilaian' }}</Button>
    </div>
  </div>
</template>
