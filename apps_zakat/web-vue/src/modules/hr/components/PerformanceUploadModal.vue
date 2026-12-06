<script setup lang="ts">
import { Download } from 'lucide-vue-next'
import { computed, onMounted, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import Select from '@/shared/components/Select.vue'
import { useToast } from '@/shared/composables/useToast'

import { useEmployeeLookups } from '../composables/useEmployeeLookups'
import type { FileSlot } from '../types/performance'

// Unggah file Sasaran Kerja / Pencapaian / Program Pengembangan (+ file legal PDF).
// Validasi ekstensi/ukuran di sini hanya UX; server memvalidasi ekstensi, magic bytes, dan ukuran.
const props = defineProps<{
  title: string
  /** Prefix BFF, mis. `/api/hr/performance/targets` atau `/api/hr/development/plans` */
  basePath: string
  slots: FileSlot[]
  employeeId?: string
  periodYear?: string
  slot?: string
}>()
const emit = defineEmits<{ close: []; saved: [] }>()

const MAX_BYTES = 10 * 1024 * 1024

const toast = useToast()
const lookups = useEmployeeLookups()
const loading = shallowRef(false)
const error = shallowRef<string | null>(null)

const employeeId = shallowRef(props.employeeId ?? '')
const year = shallowRef(props.periodYear ?? String(new Date().getFullYear()))
const slotKey = shallowRef(props.slot ?? props.slots[0]?.slot ?? '')
const documentDate = shallowRef('')
const file = shallowRef<File | null>(null)

const currentSlot = computed(() => props.slots.find((s) => s.slot === slotKey.value) ?? props.slots[0])
const accept = computed(() => (currentSlot.value?.accept ?? []).map((e) => `.${e}`).join(','))
const lockedTarget = computed(() => !!props.employeeId)

onMounted(() => {
  if (!lockedTarget.value) void lookups.searchEmployees('')
})

function onFile(e: Event) {
  const input = e.target as HTMLInputElement
  file.value = input.files?.[0] ?? null
}

async function downloadTemplate() {
  if (!employeeId.value || !/^\d{4}$/.test(year.value)) {
    error.value = 'Pilih karyawan dan isi tahun 4 digit untuk mengunduh template'
    return
  }
  try {
    await api.downloadBlob(
      `${props.basePath}/template`,
      'template.xlsx',
      new URLSearchParams({ employee_id: employeeId.value, period_year: year.value }),
    )
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengunduh template')
  }
}

async function save() {
  error.value = null
  if (!employeeId.value) return void (error.value = 'Karyawan wajib dipilih')
  if (!/^\d{4}$/.test(year.value)) return void (error.value = 'Tahun periode harus 4 digit')
  if (!documentDate.value) return void (error.value = 'Tanggal dokumen wajib diisi')
  const f = file.value
  if (!f) return void (error.value = 'File wajib dipilih')
  const ext = f.name.includes('.') ? f.name.split('.').pop()!.toLowerCase() : ''
  if (!currentSlot.value?.accept.includes(ext)) {
    return void (error.value = `Format file harus ${currentSlot.value?.accept.map((e) => `.${e}`).join(', ')}`)
  }
  if (f.size > MAX_BYTES) return void (error.value = 'Ukuran file maksimal 10 MB')

  loading.value = true
  try {
    const fd = new FormData()
    fd.append('file', f)
    fd.append('document_date', documentDate.value)
    await api.uploadPut(
      `${props.basePath}/${encodeURIComponent(employeeId.value)}/${encodeURIComponent(year.value)}/files/${slotKey.value}`,
      fd,
    )
    toast.success('File berhasil diunggah')
    emit('saved')
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : 'Gagal mengunggah file'
    toast.error(error.value)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <Modal :title="title" size="md" @close="emit('close')">
    <div class="space-y-4">
      <div v-if="error" role="alert" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ error }}</div>
      <div v-if="!lockedTarget" class="flex flex-col gap-1">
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
          <label for="pu-year" class="text-xs font-semibold text-muted uppercase tracking-wide">Tahun Periode <span class="text-red-500">*</span></label>
          <Input id="pu-year" v-model="year" maxlength="4" :disabled="lockedTarget" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="pu-slot" class="text-xs font-semibold text-muted uppercase tracking-wide">Jenis File <span class="text-red-500">*</span></label>
          <Select id="pu-slot" v-model="slotKey" :disabled="!!props.slot">
            <option v-for="s in slots" :key="s.slot" :value="s.slot">{{ s.label }}</option>
          </Select>
        </div>
      </div>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div class="flex flex-col gap-1">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Tanggal Dokumen <span class="text-red-500">*</span></span>
          <DateField v-model="documentDate" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="pu-file" class="text-xs font-semibold text-muted uppercase tracking-wide">File <span class="text-red-500">*</span></label>
          <input
            id="pu-file"
            type="file"
            :accept="accept"
            class="block w-full text-xs text-foreground file:mr-2 file:rounded file:border file:border-border-strong file:bg-surface file:px-2 file:py-1.5 file:text-xs"
            @change="onFile"
          />
          <span class="text-2xs text-muted">Format: {{ accept.replaceAll(',', ' ') }} (maks 10 MB)</span>
        </div>
      </div>
      <Button v-if="slotKey === 'target' || slotKey === 'edp'" variant="outline" size="sm" @click="downloadTemplate">
        <Download aria-hidden="true" class="w-3.5 h-3.5" />
        Unduh Template (.xlsx)
      </Button>
    </div>
    <template #footer>
      <div class="flex justify-end gap-2">
        <Button variant="outline" size="sm" :disabled="loading" @click="emit('close')">Batal</Button>
        <Button size="sm" :disabled="loading" @click="save">{{ loading ? 'Mengunggah...' : 'Unggah' }}</Button>
      </div>
    </template>
  </Modal>
</template>
