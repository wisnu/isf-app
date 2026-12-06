<script setup lang="ts">
import { computed, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import { useToast } from '@/shared/composables/useToast'

// Aktifkan / nonaktifkan karyawan. Nonaktif wajib keterangan (maks 100 karakter).
const props = defineProps<{ employeeId: string; action: 'activate' | 'deactivate' }>()
const emit = defineEmits<{ close: []; saved: [] }>()

const toast = useToast()
const loading = shallowRef(false)
const error = shallowRef<string | null>(null)
const effectiveDate = shallowRef(new Date().toISOString().slice(0, 10))
const description = shallowRef('')
const isDeactivate = computed(() => props.action === 'deactivate')

async function save() {
  error.value = null
  if (!effectiveDate.value) return void (error.value = 'Tanggal efektif wajib diisi')
  if (isDeactivate.value && !description.value.trim()) return void (error.value = 'Keterangan nonaktif wajib diisi')
  loading.value = true
  try {
    await api.post(`/api/hr/employees/${encodeURIComponent(props.employeeId)}/${props.action}`, {
      effective_date: effectiveDate.value,
      description: description.value.trim() || null,
    })
    toast.success(isDeactivate.value ? 'Karyawan dinonaktifkan' : 'Karyawan diaktifkan')
    emit('saved')
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : 'Gagal memproses perubahan status'
    toast.error(error.value)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <Modal :title="isDeactivate ? 'Nonaktifkan Karyawan' : 'Aktifkan Karyawan'" size="sm" @close="emit('close')">
    <div class="space-y-4">
      <div v-if="error" role="alert" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ error }}</div>
      <div class="flex flex-col gap-1">
        <span class="text-xs font-semibold text-muted uppercase tracking-wide">Tanggal Efektif <span class="text-red-500">*</span></span>
        <DateField v-model="effectiveDate" />
      </div>
      <div class="flex flex-col gap-1">
        <label for="act-desc" class="text-xs font-semibold text-muted uppercase tracking-wide">
          Keterangan <span v-if="isDeactivate" class="text-red-500">*</span>
        </label>
        <Input id="act-desc" v-model="description" :maxlength="isDeactivate ? 100 : 200" />
      </div>
    </div>
    <template #footer>
      <div class="flex justify-end gap-2">
        <Button variant="outline" size="sm" :disabled="loading" @click="emit('close')">Batal</Button>
        <Button :variant="isDeactivate ? 'destructive' : 'default'" size="sm" :disabled="loading" @click="save">
          {{ loading ? 'Memproses...' : isDeactivate ? 'Nonaktifkan' : 'Aktifkan' }}
        </Button>
      </div>
    </template>
  </Modal>
</template>
