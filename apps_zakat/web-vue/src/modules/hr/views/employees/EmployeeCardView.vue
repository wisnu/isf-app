<script setup lang="ts">
import { ChevronLeft, Printer } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import { useToast } from '@/shared/composables/useToast'

import EmployeePhoto from '../../components/EmployeePhoto.vue'
import { employmentStatusLabel, type EmployeeProfile } from '../../types/employee'

// Kartu Karyawan (D6): halaman print-ready. Hanya data non-sensitif (tanpa gaji/NIK/rekening).
const route = useRoute()
const router = useRouter()
const toast = useToast()

const employeeId = computed(() => String(route.params.id ?? ''))
const profile = ref<EmployeeProfile | null>(null)
const loading = shallowRef(false)
const error = shallowRef<string | null>(null)

async function load() {
  loading.value = true
  error.value = null
  try {
    profile.value = await api.get<EmployeeProfile>(`/api/hr/employees/${encodeURIComponent(employeeId.value)}`)
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : 'Gagal memuat data karyawan'
    toast.error(error.value)
  } finally {
    loading.value = false
  }
}

function print() {
  window.print()
}

onMounted(() => void load())
</script>

<template>
  <div class="space-y-4">
    <div class="flex items-center justify-between print:hidden">
      <button
        type="button"
        class="inline-flex items-center gap-1 text-xs text-muted hover:text-foreground"
        @click="router.push({ name: 'hr-employees-detail', params: { id: employeeId } })"
      >
        <ChevronLeft aria-hidden="true" class="w-3.5 h-3.5" /> Kembali ke detail
      </button>
      <Button size="sm" data-guide="employee-card.print" :disabled="!profile" @click="print">
        <Printer aria-hidden="true" class="w-3.5 h-3.5 mr-1" /> Cetak
      </Button>
    </div>

    <div v-if="loading" class="py-12 text-center text-xs text-muted print:hidden">Memuat...</div>
    <div v-else-if="error" role="alert" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300 print:hidden">{{ error }}</div>

    <div v-else-if="profile" data-guide="employee-card.card" class="mx-auto w-full max-w-md rounded-xl border border-border bg-surface p-6 print:border-black print:bg-surface print:text-black">
      <p class="text-center text-xs font-semibold uppercase tracking-widest text-muted print:text-black">Kartu Karyawan</p>
      <div class="mt-4 flex items-start gap-4">
        <EmployeePhoto :employee-id="profile.employee_id" type="profile" class="h-36 w-28 shrink-0" />
        <dl class="min-w-0 flex-1 space-y-2 text-sm">
          <div>
            <dt class="text-2xs uppercase tracking-wide text-muted print:text-black">NIP</dt>
            <dd class="font-mono font-semibold">{{ profile.employee_id }}</dd>
          </div>
          <div>
            <dt class="text-2xs uppercase tracking-wide text-muted print:text-black">Nama</dt>
            <dd class="font-semibold break-words">{{ profile.full_name }}</dd>
          </div>
          <div>
            <dt class="text-2xs uppercase tracking-wide text-muted print:text-black">Bidang Kerja</dt>
            <dd class="break-words">{{ profile.work_unit_name ?? '—' }}</dd>
          </div>
          <div>
            <dt class="text-2xs uppercase tracking-wide text-muted print:text-black">Jabatan</dt>
            <dd class="break-words">{{ profile.position_name ?? '—' }}</dd>
          </div>
          <div>
            <dt class="text-2xs uppercase tracking-wide text-muted print:text-black">Status</dt>
            <dd>{{ employmentStatusLabel(profile.employment_status) }}</dd>
          </div>
        </dl>
      </div>
    </div>
  </div>
</template>
