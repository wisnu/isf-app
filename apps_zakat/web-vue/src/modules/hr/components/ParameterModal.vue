<script setup lang="ts">
import { onMounted, ref, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import Select from '@/shared/components/Select.vue'
import { useToast } from '@/shared/composables/useToast'

import { lookupRows, type ParameterLookup, type ParameterRow } from '../types/performance'

const props = defineProps<{ mode: 'create' | 'edit'; data?: ParameterRow | null }>()
const emit = defineEmits<{ close: []; saved: [] }>()

const toast = useToast()
const loading = shallowRef(false)
const error = shallowRef<string | null>(null)
const parents = ref<{ value: string; label: string }[]>([])

const parameterId = shallowRef(props.data?.parameter_id ?? '')
const name = shallowRef(props.data?.parameter_name ?? '')
const description = shallowRef(props.data?.description ?? '')
const parentId = shallowRef(props.data?.parent_id ?? '')
const isActive = shallowRef<'T' | 'F'>(props.data?.is_active ?? 'T')
const isDetail = shallowRef<'T' | 'F'>(props.data?.is_detail_level ?? 'F')

onMounted(async () => {
  try {
    const res = await api.get<ParameterLookup[] | { rows: ParameterLookup[] }>('/api/hr/performance/parameters/lookup')
    parents.value = lookupRows(res)
      .filter((p) => p.parameter_id !== props.data?.parameter_id)
      .map((p) => ({ value: p.parameter_id, label: `${p.parameter_id} — ${p.parameter_name}` }))
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat induk parameter')
  }
})

async function save() {
  error.value = null
  if (props.mode === 'create' && !parameterId.value.trim()) return void (error.value = 'Kode parameter wajib diisi')
  if (!name.value.trim()) return void (error.value = 'Nama parameter wajib diisi')
  loading.value = true
  const body = {
    parameter_name: name.value.trim(),
    description: description.value.trim() || null,
    parent_id: parentId.value || null,
    is_active: isActive.value,
    is_detail_level: isDetail.value,
  }
  try {
    if (props.mode === 'create') {
      await api.post('/api/hr/performance/parameters', { parameter_id: parameterId.value.trim(), ...body })
      toast.success('Parameter berhasil ditambahkan')
    } else {
      await api.put(`/api/hr/performance/parameters/${encodeURIComponent(props.data!.parameter_id)}`, body)
      toast.success('Parameter berhasil diperbarui')
    }
    emit('saved')
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : 'Gagal menyimpan parameter'
    toast.error(error.value)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <Modal :title="mode === 'create' ? 'Tambah Parameter Kinerja' : 'Edit Parameter Kinerja'" size="md" @close="emit('close')">
    <div class="space-y-4">
      <div v-if="error" role="alert" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ error }}</div>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div class="flex flex-col gap-1">
          <label for="pm-id" class="text-xs font-semibold text-muted uppercase tracking-wide">Kode <span class="text-red-500">*</span></label>
          <Input id="pm-id" v-model="parameterId" maxlength="20" :disabled="mode === 'edit'" />
        </div>
        <div class="flex flex-col gap-1">
          <span class="text-xs font-semibold text-muted uppercase tracking-wide">Induk</span>
          <SearchSelect v-model="parentId" :options="parents" all-label="(Tanpa induk)" placeholder="Pilih induk" />
        </div>
      </div>
      <div class="flex flex-col gap-1">
        <label for="pm-name" class="text-xs font-semibold text-muted uppercase tracking-wide">Nama <span class="text-red-500">*</span></label>
        <Input id="pm-name" v-model="name" maxlength="100" />
      </div>
      <div class="flex flex-col gap-1">
        <label for="pm-desc" class="text-xs font-semibold text-muted uppercase tracking-wide">Deskripsi</label>
        <Input id="pm-desc" v-model="description" maxlength="500" />
      </div>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div class="flex flex-col gap-1">
          <label for="pm-active" class="text-xs font-semibold text-muted uppercase tracking-wide">Status</label>
          <Select id="pm-active" v-model="isActive">
            <option value="T">Aktif</option>
            <option value="F">Non-Aktif</option>
          </Select>
        </div>
        <div class="flex flex-col gap-1">
          <label for="pm-detail" class="text-xs font-semibold text-muted uppercase tracking-wide">Indikator (level detail)</label>
          <Select id="pm-detail" v-model="isDetail">
            <option value="F">Bukan (kelompok)</option>
            <option value="T">Ya (dinilai)</option>
          </Select>
        </div>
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
