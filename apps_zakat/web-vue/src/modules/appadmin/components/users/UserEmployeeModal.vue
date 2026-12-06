<script setup lang="ts">
import { computed, onMounted, ref, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import Modal from '@/shared/components/Modal.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import { useToast } from '@/shared/composables/useToast'

import type { UserListItem } from './types'

// Pemetaan login ↔ karyawan (K7): hanya ADM; satu karyawan aktif untuk satu login.
interface Mapping {
  user_id: string
  employee_id: string | null
  employee_name: string | null
  is_employee_active: boolean | null
}
interface EmployeeOption {
  employee_id: string
  employee_name: string
  work_unit_name: string | null
  position_name: string | null
  mapped_login: string | null
}

const props = defineProps<{ target: UserListItem }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'saved'): void }>()

const toast = useToast()
const base = computed(() => `/api/appadmin/users/${encodeURIComponent(props.target.user_id)}/employee`)

const loading = shallowRef(true)
const saving = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const current = ref<Mapping | null>(null)
const selected = shallowRef('')
const employees = ref<EmployeeOption[]>([])
const lookupLoading = shallowRef(false)

const options = computed(() => {
  const list = employees.value
    .filter((e) => !e.mapped_login || e.mapped_login.toUpperCase() === props.target.user_id.toUpperCase())
    .map((e) => ({
      value: e.employee_id,
      label: `${e.employee_id} — ${e.employee_name}${e.work_unit_name ? ` (${e.work_unit_name})` : ''}`,
    }))
  const cur = current.value
  if (cur?.employee_id && !list.some((o) => o.value === cur.employee_id)) {
    list.unshift({ value: cur.employee_id, label: `${cur.employee_id} — ${cur.employee_name ?? ''}` })
  }
  return list
})

async function searchEmployees(q: string) {
  lookupLoading.value = true
  try {
    employees.value = await api.get<EmployeeOption[]>('/api/appadmin/users/lookup/employees', { search: q || undefined })
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat daftar karyawan')
  } finally {
    lookupLoading.value = false
  }
}

async function loadCurrent() {
  loading.value = true
  try {
    current.value = await api.get<Mapping>(base.value)
    selected.value = current.value.employee_id ?? ''
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat pemetaan karyawan'
    toast.error(errorMsg.value)
  } finally {
    loading.value = false
  }
}

async function submit(employeeId: string | null) {
  saving.value = true
  errorMsg.value = null
  try {
    if (employeeId) await api.put(base.value, { employee_id: employeeId })
    else await api.delete(base.value)
    toast.success(employeeId ? 'Pemetaan karyawan disimpan' : 'Pemetaan karyawan dihapus')
    emit('saved')
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal menyimpan pemetaan karyawan'
    toast.error(errorMsg.value)
  } finally {
    saving.value = false
  }
}

function save() {
  if (!selected.value) {
    errorMsg.value = 'Pilih karyawan terlebih dahulu (atau gunakan Hapus Pemetaan)'
    return
  }
  void submit(selected.value)
}

onMounted(() => {
  void loadCurrent()
  void searchEmployees('')
})
</script>

<template>
  <Modal max-width="max-w-md" @close="emit('close')">
    <template #header>
      <h2 class="text-base font-semibold">Pemetaan Karyawan</h2>
    </template>

    <div class="space-y-3">
      <div class="rounded border border-border p-3 text-sm space-y-1.5">
        <div class="flex gap-3">
          <span class="text-muted text-xs w-24 shrink-0">ID User</span>
          <span class="font-mono text-xs font-medium">{{ target.user_id }}</span>
        </div>
        <div class="flex gap-3">
          <span class="text-muted text-xs w-24 shrink-0">Nama</span>
          <span class="text-xs">{{ target.display_name }}</span>
        </div>
        <div class="flex gap-3">
          <span class="text-muted text-xs w-24 shrink-0">Karyawan saat ini</span>
          <span class="text-xs">
            <template v-if="loading">Memuat...</template>
            <template v-else-if="current?.employee_id">
              {{ current.employee_id }} — {{ current.employee_name }}
              <span v-if="current.is_employee_active === false" class="text-red-600 dark:text-red-400">(nonaktif)</span>
            </template>
            <template v-else>Belum dipetakan</template>
          </span>
        </div>
      </div>

      <div v-if="errorMsg" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ errorMsg }}</div>

      <div class="flex flex-col gap-1">
        <span class="text-xs font-semibold text-muted uppercase tracking-wide">Karyawan aktif</span>
        <SearchSelect
          v-model="selected"
          :options="options"
          :loading="lookupLoading"
          remote
          placeholder="Cari ID atau nama karyawan"
          @search="searchEmployees"
        />
      </div>
      <p class="text-xs text-muted">Satu karyawan hanya dapat dipetakan ke satu login. Hanya karyawan aktif dan user aktif yang dapat dipetakan.</p>
    </div>

    <template #footer>
      <div class="flex justify-between gap-2">
        <Button v-if="current?.employee_id" variant="destructive" :disabled="saving || loading" @click="submit(null)">Hapus Pemetaan</Button>
        <span v-else />
        <div class="flex gap-2">
          <Button variant="outline" @click="emit('close')">Batal</Button>
          <Button :disabled="saving || loading" @click="save">{{ saving ? 'Menyimpan...' : 'Simpan' }}</Button>
        </div>
      </div>
    </template>
  </Modal>
</template>
