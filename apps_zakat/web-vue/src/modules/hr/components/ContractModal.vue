<script setup lang="ts">
import { shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import { useToast } from '@/shared/composables/useToast'

// Tambah kontrak kerja (hanya karyawan berstatus Kontrak; server menolak lainnya dengan 409).
const props = defineProps<{ employeeId: string }>()
const emit = defineEmits<{ close: []; saved: [] }>()

const toast = useToast()
const loading = shallowRef(false)
const error = shallowRef<string | null>(null)
const contractNo = shallowRef('')
const startDate = shallowRef('')
const endDate = shallowRef('')
const description = shallowRef('')

async function save() {
  error.value = null
  if (!contractNo.value.trim() || !startDate.value || !endDate.value) {
    return void (error.value = 'Nomor kontrak, tanggal mulai, dan tanggal akhir wajib diisi')
  }
  if (endDate.value < startDate.value) return void (error.value = 'Tanggal akhir tidak boleh sebelum tanggal mulai')
  loading.value = true
  try {
    await api.post(`/api/hr/employees/${encodeURIComponent(props.employeeId)}/contracts`, {
      contract_no: contractNo.value.trim(),
      start_date: startDate.value,
      end_date: endDate.value,
      description: description.value.trim() || null,
    })
    toast.success('Kontrak kerja berhasil ditambahkan')
    emit('saved')
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : 'Gagal menyimpan kontrak'
    toast.error(error.value)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <Modal title="Tambah Kontrak Kerja" size="md" @close="emit('close')">
    <div class="space-y-4">
      <div v-if="error" role="alert" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ error }}</div>
      <div class="flex flex-col gap-1">
        <label for="ct-no" class="text-xs font-semibold text-muted uppercase tracking-wide">No. Kontrak <span class="text-red-500">*</span></label>
        <Input id="ct-no" v-model="contractNo" maxlength="100" placeholder="Contoh: 001/HRD/KTR/2026" />
      </div>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div class="flex flex-col gap-1">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Mulai <span class="text-red-500">*</span></span>
          <DateField v-model="startDate" />
        </div>
        <div class="flex flex-col gap-1">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Akhir <span class="text-red-500">*</span></span>
          <DateField v-model="endDate" :min="startDate || undefined" />
        </div>
      </div>
      <div class="flex flex-col gap-1">
        <label for="ct-desc" class="text-xs font-semibold text-muted uppercase tracking-wide">Keterangan</label>
        <Input id="ct-desc" v-model="description" maxlength="100" />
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
