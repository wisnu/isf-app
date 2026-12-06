<script setup lang="ts">
import { shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import { useToast } from '@/shared/composables/useToast'

// Tambah grade (rank + tanggal efektif) atau ubah tanggal efektif grade.
const props = defineProps<{
  mode: 'create' | 'edit'
  employeeId: string
  rankHistoryId?: number
  initialDate?: string | null
}>()
const emit = defineEmits<{ close: []; saved: [] }>()

const toast = useToast()
const loading = shallowRef(false)
const error = shallowRef<string | null>(null)
const rank = shallowRef('')
const effectiveDate = shallowRef(props.initialDate ?? '')

async function save() {
  error.value = null
  if (!effectiveDate.value) return void (error.value = 'Tanggal efektif wajib diisi')
  const rankNum = Number(rank.value)
  if (props.mode === 'create' && (rank.value.trim() === '' || !Number.isInteger(rankNum) || rankNum < 0 || rankNum > 99)) {
    return void (error.value = 'Grade harus bilangan bulat 0–99')
  }
  loading.value = true
  try {
    if (props.mode === 'create') {
      await api.post(`/api/hr/employees/${encodeURIComponent(props.employeeId)}/grades`, {
        rank: rankNum,
        effective_date: effectiveDate.value,
      })
      toast.success('Grade berhasil ditambahkan')
    } else {
      await api.put(`/api/hr/grades/${props.rankHistoryId}`, { effective_date: effectiveDate.value })
      toast.success('Tanggal efektif grade diperbarui')
    }
    emit('saved')
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : 'Gagal menyimpan grade'
    toast.error(error.value)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <Modal :title="mode === 'create' ? 'Tambah Grade' : 'Ubah Tanggal Efektif Grade'" size="sm" @close="emit('close')">
    <div class="space-y-4">
      <div v-if="error" role="alert" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ error }}</div>
      <div v-if="mode === 'create'" class="flex flex-col gap-1">
        <label for="grade-rank" class="text-xs font-semibold text-muted uppercase tracking-wide">Grade <span class="text-red-500">*</span></label>
        <Input id="grade-rank" v-model="rank" type="number" placeholder="0–99" />
      </div>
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
