<script setup lang="ts">
import { LogIn, LogOut } from 'lucide-vue-next'
import { onMounted, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import { useToast } from '@/shared/composables/useToast'
import { usePermission } from '@/shared/composables/usePermission'
import type { MenuKey } from '@/shared/constants/menu-keys'
import { dmy } from '@/shared/utils/date'

import {
  ATTENDANCE_STATUS_LABEL,
  type ClockResponse,
  type TodayResponse,
} from '@/modules/hr/types/attendance'

// Absen mandiri (ESS). Tanggal, jam, dan status ditentukan SERVER (jam DB). Klien hanya
// mengirim jenis (IN/OUT) dan catatan opsional.
const MENU_KEY: MenuKey = 'hr.attendance.clock'

const toast = useToast()
const { canAdd } = usePermission(MENU_KEY)

const today = shallowRef<TodayResponse | null>(null)
const notes = shallowRef('')
const loading = shallowRef(false)
const submitting = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)

async function loadToday() {
  loading.value = true
  errorMsg.value = null
  try {
    today.value = await api.get<TodayResponse>('/api/hr/attendance/today')
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat status absensi hari ini'
    toast.error(errorMsg.value)
  } finally {
    loading.value = false
  }
}

async function clock(clockType: 'IN' | 'OUT') {
  submitting.value = true
  try {
    const res = await api.post<ClockResponse>('/api/hr/attendance/clock', {
      clock_type: clockType,
      notes: notes.value.trim() || null,
    })
    const label = clockType === 'IN' ? 'Absen masuk' : 'Absen pulang'
    toast.success(`${label} tercatat pukul ${res.return_time ?? res.arrive_time ?? '-'}`, 3000)
    notes.value = ''
    await loadToday()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mencatat absensi', 3000)
  } finally {
    submitting.value = false
  }
}

onMounted(loadToday)
</script>

<template>
  <div class="space-y-4 max-w-3xl">
    <PageHeader title="Absensi Harian" subtitle="Catat jam masuk dan pulang Anda hari ini." />
    <Alert v-if="errorMsg" variant="destructive">{{ errorMsg }}</Alert>

    <div class="rounded-xl border border-border bg-surface overflow-hidden" data-guide="clock.today">
      <div class="px-4 py-2.5 border-b border-border">
        <h2 class="text-sm font-semibold text-foreground">
          Absensi Hari Ini
          <span v-if="today" class="ml-1 font-normal text-muted tabular-nums">{{ dmy(today.attendance_date) }}</span>
        </h2>
      </div>

      <div v-if="loading" class="px-4 py-8 text-center text-muted text-xs">Memuat...</div>

      <template v-else-if="today">
        <dl class="grid grid-cols-2 sm:grid-cols-4 gap-x-4 gap-y-3 px-4 py-4">
          <div>
            <dt class="text-2xs text-muted uppercase tracking-widest">Status</dt>
            <dd class="mt-1 text-xs text-foreground">
              {{ today.attendance_status ? ATTENDANCE_STATUS_LABEL[today.attendance_status] : 'Belum tercatat' }}
            </dd>
          </div>
          <div>
            <dt class="text-2xs text-muted uppercase tracking-widest">Masuk</dt>
            <dd class="mt-1 text-xs text-foreground tabular-nums">{{ today.arrive_time ?? '—' }}</dd>
          </div>
          <div>
            <dt class="text-2xs text-muted uppercase tracking-widest">Pulang</dt>
            <dd class="mt-1 text-xs text-foreground tabular-nums">{{ today.return_time ?? '—' }}</dd>
          </div>
          <div>
            <dt class="text-2xs text-muted uppercase tracking-widest">Jam Kerja</dt>
            <dd class="mt-1 text-xs text-foreground tabular-nums">
              {{ today.work_hours !== null ? `${today.work_hours} jam` : '—' }}
            </dd>
          </div>
        </dl>

        <div v-if="canAdd" class="px-4 pb-4 space-y-3" data-guide="clock.actions">
          <div>
            <label for="clock-notes" class="mb-1 block text-xs font-medium text-muted">
              Catatan (opsional)
            </label>
            <Input id="clock-notes" v-model="notes" placeholder="Mis. kerja dari luar kantor" />
          </div>
          <div class="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              :disabled="!today.can_clock_in || submitting"
              @click="clock('IN')"
            >
              <LogIn class="w-3.5 h-3.5 mr-1.5" aria-hidden="true" />
              Absen Masuk
            </Button>
            <Button
              variant="outline"
              size="sm"
              :disabled="!today.can_clock_out || submitting"
              @click="clock('OUT')"
            >
              <LogOut class="w-3.5 h-3.5 mr-1.5" aria-hidden="true" />
              Absen Pulang
            </Button>
          </div>
          <p class="text-2xs text-muted">Waktu dicatat otomatis oleh server. Absen masuk hanya sekali per hari.</p>
        </div>
      </template>
    </div>
  </div>
</template>
