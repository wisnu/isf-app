<script setup lang="ts">
import { computed, onMounted, shallowRef } from 'vue'

import SearchSelect from '@/shared/components/SearchSelect.vue'
import { api } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

// Pemilih cabang untuk form transaksi user all-access (`branch_access === 'all'`).
// Parent yang menentukan tampil/tidak (v-if); single-branch dikunci di BFF (`resolve_branch`).
// `endpoint` = lookup cabang milik modul (respons `{ data: [{ branch_code, branch_name }] }`
// atau langsung daftarnya, mis. SDM),
// agar tidak bergantung pada menu modul lain.
interface BranchItem { branch_code: string; branch_name: string | null }

const props = defineProps<{ endpoint: string; placeholder?: string }>()
const model = defineModel<string>({ required: true })

const toast = useToast()
const branches = shallowRef<BranchItem[]>([])
const loading = shallowRef(false)

const options = computed(() =>
  branches.value.map(b => ({
    value: b.branch_code,
    label: b.branch_name ? `${b.branch_code}  ${b.branch_name}` : b.branch_code,
  }))
)

async function loadBranches() {
  loading.value = true
  try {
    const res = await api.get<BranchItem[] | { data: BranchItem[] }>(props.endpoint)
    branches.value = (Array.isArray(res) ? res : res?.data) ?? []
  } catch {
    toast.error('Gagal memuat daftar cabang')
  } finally {
    loading.value = false
  }
}

onMounted(loadBranches)
</script>

<template>
  <SearchSelect
    v-model="model"
    :options="options"
    :loading="loading"
    :placeholder="placeholder ?? 'Pilih cabang...'"
  />
</template>
