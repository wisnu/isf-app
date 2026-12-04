<script setup lang="ts">
import { ShieldCheck } from 'lucide-vue-next'
import { computed, reactive, shallowRef } from 'vue'

import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import Select from '@/shared/components/Select.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

import type { BranchOption, RoleOption, UserDetail } from './types'

const props = defineProps<{
  /** null = mode tambah; terisi = mode koreksi. */
  detail: UserDetail | null
  allRoles: RoleOption[]
  allBranches: BranchOption[]
}>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'saved'): void }>()

const toast = useToast()
const isEdit = props.detail !== null
const saving = shallowRef(false)

const form = reactive({
  user_id: props.detail?.user_id ?? '',
  display_name: props.detail?.display_name ?? '',
  password: '',
  confirm_password: '',
  primary_branch: props.detail?.primary_branch ?? '',
  branch_access: props.detail?.branch_access ?? 'single',
  selected_roles: props.detail ? props.detail.roles.map(r => r.role_id) : ([] as string[]),
  selected_branches: props.detail ? [...props.detail.allowed_branches] : ([] as string[]),
})
const formErrors = reactive<Record<string, string>>({})

const branchOptions = computed(() =>
  props.allBranches.map(b => ({ value: b.branch_code, label: `${b.branch_code} — ${b.branch_name}` })),
)

function validateForm(): boolean {
  Object.keys(formErrors).forEach(k => delete formErrors[k])
  if (!form.user_id.trim() && !isEdit) formErrors.user_id = 'ID User wajib diisi'
  if (!form.display_name.trim()) formErrors.display_name = 'Nama wajib diisi'
  if (!isEdit) {
    if (!form.password) formErrors.password = 'Password wajib diisi'
    else if (form.password.length < 8) formErrors.password = 'Password minimal 8 karakter'
    else if (form.password !== form.confirm_password) formErrors.confirm_password = 'Konfirmasi password tidak cocok'
  }
  if (!form.primary_branch) formErrors.primary_branch = 'Cabang utama wajib dipilih'
  return Object.keys(formErrors).length === 0
}

async function saveUser() {
  if (!validateForm()) return
  saving.value = true
  try {
    if (isEdit) {
      await api.put(`/api/appadmin/users/${form.user_id}`, {
        display_name: form.display_name,
        primary_branch: form.primary_branch,
        branch_access: form.branch_access,
      })
      await api.put(`/api/appadmin/users/${form.user_id}/roles`, { roles: form.selected_roles })
      await api.put(`/api/appadmin/users/${form.user_id}/branches`, { branches: Array.from(new Set([form.primary_branch, ...form.selected_branches])) })
      toast.success('Data user berhasil diperbarui')
    } else {
      await api.post('/api/appadmin/users', {
        user_id: form.user_id.trim().toUpperCase(),
        display_name: form.display_name,
        password: form.password,
        primary_branch: form.primary_branch,
        branch_access: form.branch_access,
        roles: form.selected_roles,
        branches: Array.from(new Set([form.primary_branch, ...form.selected_branches])),
      })
      toast.success('User berhasil dibuat')
    }
    emit('saved')
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal menyimpan user')
  } finally {
    saving.value = false
  }
}

function toggleRole(roleId: string) {
  const idx = form.selected_roles.indexOf(roleId)
  if (idx === -1) form.selected_roles.push(roleId)
  else form.selected_roles.splice(idx, 1)
}
</script>

<template>
  <Modal max-width="max-w-2xl" @close="emit('close')">
    <template #header>
      <h2 class="text-base font-semibold">
        {{ isEdit ? 'Koreksi Data User' : 'Input User Baru' }}
      </h2>
    </template>

    <div class="space-y-4">
      <!-- ID User (create only) -->
      <div v-if="!isEdit">
        <label class="mb-1 block text-xs font-medium text-muted">ID User Login <span class="text-red-500">*</span></label>
        <Input size="sm" class="w-full uppercase"
          v-model="form.user_id"
          placeholder="Contoh: HUSAIN"
          :class="formErrors.user_id ? 'border-red-400' : 'border-border'"
        />
        <p v-if="formErrors.user_id" class="mt-0.5 text-xs text-red-500">{{ formErrors.user_id }}</p>
      </div>
      <div v-else class="flex items-center gap-2 rounded bg-surface-50 px-3 py-2 text-sm">
        <span class="text-muted text-xs">ID User:</span>
        <span class="font-mono font-medium">{{ form.user_id }}</span>
      </div>

      <!-- Nama -->
      <div>
        <label class="mb-1 block text-xs font-medium text-muted">Nama Lengkap <span class="text-red-500">*</span></label>
        <Input size="sm" class="w-full"
          v-model="form.display_name"
          placeholder="Nama lengkap user"
          :class="formErrors.display_name ? 'border-red-400' : 'border-border'"
        />
        <p v-if="formErrors.display_name" class="mt-0.5 text-xs text-red-500">{{ formErrors.display_name }}</p>
      </div>

      <!-- Password (create only) -->
      <template v-if="!isEdit">
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="mb-1 block text-xs font-medium text-muted">Password <span class="text-red-500">*</span></label>
            <Input size="sm" class="w-full"
              v-model="form.password"
              type="password"
              placeholder="Min. 8 karakter"
              :class="formErrors.password ? 'border-red-400' : 'border-border'"
            />
            <p v-if="formErrors.password" class="mt-0.5 text-xs text-red-500">{{ formErrors.password }}</p>
          </div>
          <div>
            <label class="mb-1 block text-xs font-medium text-muted">Konfirmasi Password <span class="text-red-500">*</span></label>
            <Input size="sm" class="w-full"
              v-model="form.confirm_password"
              type="password"
              placeholder="Ulangi password"
              :class="formErrors.confirm_password ? 'border-red-400' : 'border-border'"
            />
            <p v-if="formErrors.confirm_password" class="mt-0.5 text-xs text-red-500">{{ formErrors.confirm_password }}</p>
          </div>
        </div>
      </template>

      <!-- Cabang Utama + Tipe Akses -->
      <div class="grid grid-cols-2 gap-3">
        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Cabang Utama <span class="text-red-500">*</span></label>
          <SearchSelect
            v-model="form.primary_branch"
            :options="branchOptions"
            placeholder="Pilih cabang..."
          />
          <p v-if="formErrors.primary_branch" class="mt-0.5 text-xs text-red-500">{{ formErrors.primary_branch }}</p>
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Tipe Akses Cabang</label>
          <Select size="sm" class="w-full" v-model="form.branch_access">
            <option value="single">Tunggal (Cabang Utama saja)</option>
            <option value="all">Seluruh Cabang</option>
          </Select>
        </div>
      </div>

      <!-- Role Selection -->
      <div>
        <label class="mb-1.5 block text-xs font-medium text-muted">
          <ShieldCheck class="inline w-3.5 h-3.5 mr-1" />
          Role Pengguna
        </label>
        <div class="flex flex-wrap gap-2 rounded border border-border p-3">
          <label
            v-for="role in allRoles"
            :key="role.role_id"
            class="flex items-center gap-1.5 cursor-pointer"
          >
            <input
              type="checkbox"
              :checked="form.selected_roles.includes(role.role_id)"
              class="rounded border-border"
              @change="toggleRole(role.role_id)"
            />
            <span class="text-xs">{{ role.role_id }} — {{ role.role_name }}</span>
          </label>
          <span v-if="allRoles.length === 0" class="text-xs text-muted">Tidak ada role tersedia</span>
        </div>
      </div>
    </div>

    <template #footer>
      <div class="flex justify-end gap-2">
        <Button variant="outline" @click="emit('close')">Batal</Button>
        <Button variant="success" :disabled="saving" @click="saveUser">
          {{ saving ? 'Menyimpan...' : 'Simpan' }}
        </Button>
      </div>
    </template>
  </Modal>
</template>
