<script setup lang="ts">
import { Save } from 'lucide-vue-next'
import { computed, onMounted, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import type { MenuKey } from '@/shared/constants/menu-keys'

interface WorkHours {
  start_time: string | null
  end_time: string | null
}

const MENU_KEY: MenuKey = 'hr.parameter.work-hours'
const API_BASE = '/api/hr/parameter/work-hours'
const TIME_RE = /^([01]\d|2[0-3]):[0-5]\d$/

const toast = useToast()
const { canEdit } = usePermission(MENU_KEY)

const loading = shallowRef(false)
const saving = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const startTime = shallowRef('')
const endTime = shallowRef('')

const validationError = computed(() => {
  if (!TIME_RE.test(startTime.value) || !TIME_RE.test(endTime.value)) return 'Jam harus berformat HH:MM (00:00–23:59)'
  if (endTime.value <= startTime.value) return 'Jam pulang harus lebih besar dari jam masuk'
  return null
})

async function load() {
  loading.value = true
  errorMsg.value = null
  try {
    const res = await api.get<WorkHours>(API_BASE)
    startTime.value = res.start_time ?? ''
    endTime.value = res.end_time ?? ''
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat jam kerja'
    toast.error(errorMsg.value)
  } finally {
    loading.value = false
  }
}

async function save() {
  if (validationError.value) {
    errorMsg.value = validationError.value
    return
  }
  saving.value = true
  errorMsg.value = null
  try {
    const res = await api.put<WorkHours>(API_BASE, { start_time: startTime.value, end_time: endTime.value })
    startTime.value = res.start_time ?? startTime.value
    endTime.value = res.end_time ?? endTime.value
    toast.success('Jam kerja berhasil disimpan')
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal menyimpan jam kerja'
    toast.error(errorMsg.value)
  } finally {
    saving.value = false
  }
}

onMounted(() => void load())
</script>

<template>
  <div class="max-w-md space-y-4">
    <PageHeader title="Jam Kerja" subtitle="Jam kerja standar untuk modul kehadiran." />
    <div v-if="errorMsg" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ errorMsg }}</div>
    <div data-guide="work-hours.form" class="rounded-xl border border-border bg-surface p-5 space-y-4">
      <p class="text-xs text-muted">Jam kerja standar dipakai modul kehadiran. Isi dengan format 24 jam (HH:MM).</p>
      <div class="flex flex-col gap-1">
        <label for="wh-start" class="text-xs font-medium text-muted">Jam Masuk <span class="text-red-500">*</span></label>
        <Input id="wh-start" v-model="startTime" type="time" :disabled="loading || !canEdit" />
      </div>
      <div class="flex flex-col gap-1">
        <label for="wh-end" class="text-xs font-medium text-muted">Jam Pulang <span class="text-red-500">*</span></label>
        <Input id="wh-end" v-model="endTime" type="time" :disabled="loading || !canEdit" />
      </div>
      <div v-if="canEdit" data-guide="work-hours.save" class="flex justify-end">
        <Button size="sm" :disabled="saving || loading" @click="save">
          <Save aria-hidden="true" class="w-3.5 h-3.5" />
          {{ saving ? 'Menyimpan...' : 'Simpan' }}
        </Button>
      </div>
    </div>
  </div>
</template>
