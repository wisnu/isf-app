<script setup lang="ts">
import { Building2 } from 'lucide-vue-next'
import { onMounted, reactive, ref, shallowRef } from 'vue'

import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import Select from '@/shared/components/Select.vue'
import { api } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

import { BRANCH_TYPE_OPTIONS } from './types'
import type { BranchDetail, ParentBranchItem } from './types'

const props = defineProps<{
  mode: 'create' | 'edit'
  /** Detail cabang (mode edit); null pada mode create. */
  detail: BranchDetail | null
}>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'saved'): void }>()

const toast = useToast()
const formLoading = shallowRef(false)
const loadingParents = shallowRef(false)
const parentBranches = ref<ParentBranchItem[]>([])

const d = props.detail
const formData = reactive<Partial<BranchDetail>>(
  props.mode === 'edit' && d
    ? {
        branch_code: d.branch_code,
        branch_name: d.branch_name,
        branch_type: d.branch_type,
        parent_branch_code: d.parent_branch_code,
        office_name: d.office_name,
        office_npwp: d.office_npwp,
        office_address: d.office_address,
        office_postal_code: d.office_postal_code,
        office_phone1: d.office_phone1,
        office_phone2: d.office_phone2,
        office_phone3: d.office_phone3,
      }
    : {
        branch_code: '',
        branch_name: '',
        branch_type: 'CU',
        parent_branch_code: null,
        office_name: '',
        office_npwp: '',
        office_address: '',
        office_postal_code: '',
        office_phone1: '',
        office_phone2: '',
        office_phone3: '',
      },
)

const requiresParentBranch = () => {
  return ['CP', 'GM', 'KS'].includes(formData.branch_type || '')
}

async function loadParentBranches() {
  loadingParents.value = true
  try {
    const res = await api.get<{ rows: ParentBranchItem[] }>('/api/appadmin/branches/parents')
    parentBranches.value = res.rows
  } catch (e) {
    toast.add({
      severity: 'error',
      summary: 'Error',
      detail: 'Gagal memuat daftar cabang induk',
      life: 3000,
    })
  } finally {
    loadingParents.value = false
  }
}

onMounted(loadParentBranches)

async function submitForm() {
  if (formLoading.value) return
  if (!formData.branch_code || !formData.branch_name || !formData.branch_type) {
    toast.add({
      severity: 'warning',
      summary: 'Validasi',
      detail: 'Kode cabang, nama cabang, dan tipe cabang harus diisi',
      life: 3000,
    })
    return
  }

  if (requiresParentBranch() && !formData.parent_branch_code) {
    toast.add({
      severity: 'warning',
      summary: 'Validasi',
      detail: 'Cabang induk harus diisi untuk tipe cabang ini',
      life: 3000,
    })
    return
  }

  formLoading.value = true
  try {
    if (props.mode === 'create') {
      await api.post('/api/appadmin/branches', {
        branch_code: formData.branch_code,
        branch_name: formData.branch_name,
        branch_type: formData.branch_type,
        parent_branch_code: requiresParentBranch() ? formData.parent_branch_code : null,
        office_name: formData.office_name,
        office_npwp: formData.office_npwp,
        office_address: formData.office_address,
        office_postal_code: formData.office_postal_code,
        office_phone1: formData.office_phone1,
        office_phone2: formData.office_phone2,
        office_phone3: formData.office_phone3,
      })
      toast.add({
        severity: 'success',
        summary: 'Berhasil',
        detail: 'Cabang baru berhasil ditambahkan',
        life: 3000,
      })
    } else {
      await api.put(`/api/appadmin/branches/${formData.branch_code}`, {
        branch_name: formData.branch_name,
        branch_type: formData.branch_type,
        parent_branch_code: requiresParentBranch() ? formData.parent_branch_code : null,
        office_name: formData.office_name,
        office_npwp: formData.office_npwp,
        office_address: formData.office_address,
        office_postal_code: formData.office_postal_code,
        office_phone1: formData.office_phone1,
        office_phone2: formData.office_phone2,
        office_phone3: formData.office_phone3,
      })
      toast.add({
        severity: 'success',
        summary: 'Berhasil',
        detail: 'Cabang berhasil diubah',
        life: 3000,
      })
    }
    emit('saved')
  } catch (e) {
    toast.add({
      severity: 'error',
      summary: 'Error',
      detail: e instanceof Error ? e.message : 'Gagal menyimpan cabang',
      life: 3000,
    })
  } finally {
    formLoading.value = false
  }
}
</script>

<template>
  <Modal class="max-w-2xl" @close="emit('close')">
    <template #header>
      <div class="flex items-center gap-2">
        <Building2 class="w-5 h-5" />
        <span>{{ mode === 'create' ? 'Tambah Cabang Baru' : 'Edit Cabang' }}</span>
      </div>
    </template>

    <template #content>
      <div class="space-y-5">
        <!-- Section: Data Cabang -->
        <div class="space-y-3">
          <h4 class="text-sm font-semibold text-foreground">Data Cabang</h4>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div class="flex flex-col gap-1">
              <label class="text-xs font-medium text-muted">Kode Cabang *</label>
              <Input size="sm"
                v-model="formData.branch_code"
                :disabled="mode === 'edit'"
                type="text"
                placeholder="Contoh: 001"
              />
            </div>
            <div class="flex flex-col gap-1">
              <label class="text-xs font-medium text-muted">Nama Cabang *</label>
              <Input size="sm"
                v-model="formData.branch_name"
                type="text"
                placeholder="Contoh: Cabang Jakarta Pusat"
              />
            </div>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div class="flex flex-col gap-1">
              <label class="text-xs font-medium text-muted">Tipe Cabang *</label>
              <Select size="sm" v-model="formData.branch_type">
                <option value="">-- Pilih Tipe Cabang --</option>
                <option v-for="opt in BRANCH_TYPE_OPTIONS" :key="opt.value" :value="opt.value">
                  {{ opt.label }}
                </option>
              </Select>
            </div>
            <div v-if="requiresParentBranch()" class="flex flex-col gap-1">
              <label class="text-xs font-medium text-muted">Cabang Induk *</label>
              <Select size="sm"
                v-model="formData.parent_branch_code"
                :disabled="loadingParents"
              >
                <option value="">-- Pilih Cabang Induk --</option>
                <option v-for="pb in parentBranches" :key="pb.branch_code" :value="pb.branch_code">
                  {{ pb.branch_name }}
                </option>
              </Select>
            </div>
          </div>
        </div>

        <!-- Section: Data Kantor -->
        <div class="space-y-3">
          <h4 class="text-sm font-semibold text-foreground">Data Kantor</h4>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div class="flex flex-col gap-1">
              <label class="text-xs font-medium text-muted">Nama Kantor</label>
              <Input size="sm" v-model="formData.office_name" type="text" placeholder="Nama kantor" />
            </div>
            <div class="flex flex-col gap-1">
              <label class="text-xs font-medium text-muted">NPWP</label>
              <Input size="sm" v-model="formData.office_npwp" type="text" placeholder="Nomor NPWP" />
            </div>
          </div>

          <div class="flex flex-col gap-1">
            <label class="text-xs font-medium text-muted">Alamat</label>
            <Input size="sm" v-model="formData.office_address" type="text" placeholder="Alamat lengkap" />
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div class="flex flex-col gap-1">
              <label class="text-xs font-medium text-muted">Kode Pos</label>
              <Input size="sm" v-model="formData.office_postal_code" type="text" placeholder="Kode pos" />
            </div>
            <div class="flex flex-col gap-1">
              <label class="text-xs font-medium text-muted">Telepon 1</label>
              <Input size="sm" v-model="formData.office_phone1" type="text" placeholder="Nomor telepon" />
            </div>
            <div class="flex flex-col gap-1">
              <label class="text-xs font-medium text-muted">Telepon 2</label>
              <Input size="sm" v-model="formData.office_phone2" type="text" placeholder="Nomor telepon" />
            </div>
          </div>

          <div class="flex flex-col gap-1">
            <label class="text-xs font-medium text-muted">Telepon 3</label>
            <Input size="sm" v-model="formData.office_phone3" type="text" placeholder="Nomor telepon" />
          </div>
        </div>
      </div>
    </template>

    <template #footer>
      <div class="flex items-center justify-end gap-2">
        <Button variant="outline" @click="emit('close')">Batal</Button>
        <Button :loading="formLoading" @click="submitForm">
          {{ mode === 'create' ? 'Tambah' : 'Simpan' }}
        </Button>
      </div>
    </template>
  </Modal>
</template>
