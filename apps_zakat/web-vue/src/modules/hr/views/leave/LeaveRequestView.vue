<script setup lang="ts">
import { Send } from 'lucide-vue-next'
import { onMounted, reactive, ref, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import Select from '@/shared/components/Select.vue'
import { useToast } from '@/shared/composables/useToast'
import { usePermission } from '@/shared/composables/usePermission'
import type { MenuKey } from '@/shared/constants/menu-keys'
import { dmy, todayIso } from '@/shared/utils/date'

import {
  LEAVE_TYPE_LABEL,
  PERMIT_LABEL,
  type LeaveType,
  type MyQuotaResponse,
} from '@/modules/hr/types/leave'

// Pengajuan cuti oleh karyawan sendiri (ESS). Tidak ada field karyawan di form: BFF/API
// memakai karyawan hasil mapping session (personalia.logincorporate).
const MENU_KEY: MenuKey = 'hr.leave.request'

const toast = useToast()
const { canAdd } = usePermission(MENU_KEY)

const quota = ref<MyQuotaResponse | null>(null)
const quotaLoading = shallowRef(false)
const quotaError = shallowRef<string | null>(null)
const submitting = shallowRef(false)

const tab = shallowRef<LeaveType>('R')
const TABS: LeaveType[] = ['R', 'M', 'P']

const currentYear = new Date().getFullYear()

interface RequestForm {
  application_date: string
  offwork_address: string
  begin: string
  end: string
  // R
  regular_year: string
  regular_note: string
  // M
  maternity_type: 'M' | 'K'
  children: number | null
  estimate_date: string | null
  // P
  permit_description: number
  permit_note: string
}

const form = reactive<RequestForm>(blankForm())

function blankForm(): RequestForm {
  return {
    application_date: todayIso(),
    offwork_address: '',
    begin: '',
    end: '',
    regular_year: String(currentYear),
    regular_note: '',
    maternity_type: 'M',
    children: 0,
    estimate_date: null,
    permit_description: 0,
    permit_note: '',
  }
}

async function loadQuota() {
  quotaLoading.value = true
  quotaError.value = null
  try {
    quota.value = await api.get<MyQuotaResponse>('/api/hr/leave/quotas/my')
  } catch (e) {
    quota.value = null
    quotaError.value = e instanceof ApiError ? e.message : 'Gagal memuat saldo cuti'
  } finally {
    quotaLoading.value = false
  }
}

function selectTab(t: LeaveType) {
  tab.value = t
  // Bagian detail berbeda per jenis; tanggal & alamat tetap dipertahankan.
  const { application_date, offwork_address, begin, end } = form
  Object.assign(form, blankForm(), { application_date, offwork_address, begin, end })
}

function buildPayload(): Record<string, unknown> | null {
  if (!form.application_date) return fail('Tanggal pengajuan wajib diisi')
  if (!form.offwork_address.trim()) return fail('Alamat selama cuti wajib diisi')
  if (!form.begin || !form.end) return fail('Tanggal mulai dan selesai wajib diisi')
  if (form.end < form.begin) return fail('Tanggal selesai tidak boleh sebelum tanggal mulai')

  const base = {
    application_date: form.application_date,
    offwork_address: form.offwork_address.trim(),
    leave_type: tab.value,
  }
  if (tab.value === 'R') {
    return {
      ...base,
      regular: {
        offwork_begin: form.begin,
        offwork_end: form.end,
        offwork_year: form.regular_year,
        note: form.regular_note.trim() || null,
      },
    }
  }
  if (tab.value === 'M') {
    const children = form.children ?? 0
    if (!Number.isInteger(children) || children < 0 || children > 20) return fail('Jumlah anak harus 0–20')
    return {
      ...base,
      maternity: {
        offwork_begin: form.begin,
        offwork_end: form.end,
        maternity_type: form.maternity_type,
        children,
        estimate_date: form.estimate_date || null,
      },
    }
  }
  return {
    ...base,
    permit: {
      offwork_begin: form.begin,
      offwork_end: form.end,
      permit_description: form.permit_description,
      description: form.permit_note.trim() || null,
    },
  }
}

function fail(message: string): null {
  toast.error(message)
  return null
}

async function submit() {
  const payload = buildPayload()
  if (!payload) return
  submitting.value = true
  try {
    const res = await api.post<{ offwork_id: number; interval_day: number }>('/api/hr/leave/requests', payload)
    toast.success(`Pengajuan #${res.offwork_id} berhasil dikirim (${res.interval_day} hari kerja)`, 4000)
    Object.assign(form, blankForm())
    await loadQuota()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengirim pengajuan cuti', 4000)
  } finally {
    submitting.value = false
  }
}

onMounted(loadQuota)
</script>

<template>
  <div class="p-3 sm:p-4 space-y-3 max-w-4xl">
    <Alert v-if="quotaError" variant="destructive">{{ quotaError }}</Alert>

    <!-- Panel saldo (diri sendiri) -->
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border">
        <h2 class="text-sm font-semibold text-foreground">Saldo Cuti Saya</h2>
      </div>
      <div v-if="quotaLoading" class="px-4 py-6 text-center text-muted text-xs">Memuat...</div>
      <dl v-else-if="quota && quota.has_quota" class="grid grid-cols-2 sm:grid-cols-4 gap-x-4 gap-y-3 px-4 py-4">
        <div>
          <dt class="text-2xs text-muted uppercase tracking-widest">Tahun Berjalan</dt>
          <dd class="mt-1 text-xs text-foreground tabular-nums">{{ quota.current_year ?? '—' }}</dd>
        </div>
        <div>
          <dt class="text-2xs text-muted uppercase tracking-widest">Sisa Tahun Lalu</dt>
          <dd class="mt-1 text-xs text-foreground tabular-nums">{{ quota.previous_year_plafond }} hari</dd>
        </div>
        <div>
          <dt class="text-2xs text-muted uppercase tracking-widest">Sisa Tahun Ini</dt>
          <dd class="mt-1 text-xs text-foreground tabular-nums">{{ quota.current_year_plafond }} hari</dd>
        </div>
        <div>
          <dt class="text-2xs text-muted uppercase tracking-widest">Total Saldo</dt>
          <dd class="mt-1 text-xs font-semibold text-foreground tabular-nums">{{ quota.balance }} hari</dd>
        </div>
      </dl>
      <div v-else-if="!quotaError" class="px-4 py-6 text-center text-muted text-xs italic">
        Plafond cuti Anda belum tersedia. Hubungi HRD.
      </div>
    </div>

    <!-- Form pengajuan dengan tab jenis cuti -->
    <div v-if="canAdd" class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border">
        <div role="tablist" aria-label="Jenis cuti" class="flex gap-1">
          <button
            v-for="t in TABS"
            :key="t"
            role="tab"
            :aria-selected="tab === t"
            class="px-3 py-1.5 text-xs rounded transition-colors"
            :class="tab === t ? 'bg-indigo-50 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300 font-semibold' : 'text-muted hover:bg-surface-muted'"
            @click="selectTab(t)"
          >
            {{ LEAVE_TYPE_LABEL[t] }}
          </button>
        </div>
      </div>

      <form class="p-4 grid grid-cols-1 sm:grid-cols-2 gap-4" @submit.prevent="submit">
        <div>
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tanggal Pengajuan</label>
          <DateField v-model="form.application_date" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Alamat Selama Cuti</label>
          <Input v-model="form.offwork_address" placeholder="Alamat tujuan / domisili" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tanggal Mulai</label>
          <DateField v-model="form.begin" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tanggal Selesai</label>
          <DateField v-model="form.end" :min="form.begin || undefined" />
        </div>

        <!-- Bagian khusus cuti tahunan -->
        <template v-if="tab === 'R'">
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tahun Cuti</label>
            <Select v-model="form.regular_year">
              <option :value="String(currentYear)">{{ currentYear }}</option>
              <option :value="String(currentYear - 1)">{{ currentYear - 1 }}</option>
            </Select>
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Catatan</label>
            <Input v-model="form.regular_note" placeholder="Opsional" />
          </div>
        </template>

        <!-- Bagian khusus cuti melahirkan / keguguran -->
        <template v-else-if="tab === 'M'">
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Jenis</label>
            <Select v-model="form.maternity_type">
              <option value="M">Melahirkan</option>
              <option value="K">Keguguran</option>
            </Select>
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Jumlah Anak</label>
            <Input v-model.number="form.children" type="number" />
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Perkiraan Melahirkan</label>
            <DateField v-model="form.estimate_date" />
          </div>
        </template>

        <!-- Bagian khusus izin -->
        <template v-else>
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Alasan Izin</label>
            <Select v-model="form.permit_description">
              <option v-for="(label, code) in PERMIT_LABEL" :key="code" :value="Number(code)">{{ label }}</option>
            </Select>
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Keterangan</label>
            <Input v-model="form.permit_note" placeholder="Opsional" />
          </div>
        </template>

        <div class="sm:col-span-2 flex items-center justify-between gap-3">
          <p class="text-2xs text-muted">Hanya hari kerja (Senin–Jumat) yang dihitung sebagai pemakaian cuti.</p>
          <Button type="submit" size="sm" :disabled="submitting">
            <Send class="w-3.5 h-3.5 mr-1.5" aria-hidden="true" />
            {{ submitting ? 'Mengirim...' : 'Ajukan Cuti' }}
          </Button>
        </div>
      </form>
    </div>
  </div>
</template>
