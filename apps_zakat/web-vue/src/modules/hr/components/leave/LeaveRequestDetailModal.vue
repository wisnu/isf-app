<script setup lang="ts">
import { shallowRef, watch } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Modal from '@/shared/components/Modal.vue'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'

import {
  APPLICATION_STATUS_LABEL,
  LEAVE_TYPE_LABEL,
  PERMIT_LABEL,
  type RequestDetail,
} from '@/modules/hr/types/leave'

// Detail satu pengajuan cuti (read-only). Dipakai Tinjauan, Aktivasi, dan Riwayat.
// Alamat & rincian hanya terisi bila BFF/API mengizinkan (HR, atasan langsung, atau pemohon).
const props = defineProps<{ requestId: number | null }>()
const open = defineModel<boolean>('open', { default: false })

const toast = useToast()
const detail = shallowRef<RequestDetail | null>(null)
const loading = shallowRef(false)

watch(
  () => [open.value, props.requestId] as const,
  async ([isOpen, id]) => {
    if (!isOpen || id === null) return
    loading.value = true
    detail.value = null
    try {
      detail.value = await api.get<RequestDetail>(`/api/hr/leave/requests/${id}`)
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : 'Gagal memuat detail pengajuan cuti')
      open.value = false
    } finally {
      loading.value = false
    }
  },
  { immediate: true },
)

function statusText(d: RequestDetail): string {
  if (d.application_status === 'B') return APPLICATION_STATUS_LABEL.B
  if (d.application_status === 'T') return APPLICATION_STATUS_LABEL.T
  return APPLICATION_STATUS_LABEL[d.offwork_status] ?? APPLICATION_STATUS_LABEL.S
}
</script>

<template>
  <Modal v-model:open="open" title="Detail Pengajuan Cuti" size="lg">
    <div v-if="loading" class="py-6 text-center text-muted text-xs">Memuat...</div>
    <div v-else-if="detail" class="space-y-4">
      <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-3 text-xs">
        <div><dt class="text-muted">No. Pengajuan</dt><dd class="tabular-nums text-foreground">#{{ detail.offwork_id }}</dd></div>
        <div><dt class="text-muted">Status</dt><dd class="text-foreground">{{ statusText(detail) }}</dd></div>
        <div><dt class="text-muted">NIP</dt><dd class="font-mono text-foreground">{{ detail.employee_id }}</dd></div>
        <div><dt class="text-muted">Nama</dt><dd class="text-foreground">{{ detail.full_name }}</dd></div>
        <div><dt class="text-muted">Cabang</dt><dd class="text-foreground">{{ detail.branch_code || '—' }}</dd></div>
        <div><dt class="text-muted">Jenis Cuti</dt><dd class="text-foreground">{{ LEAVE_TYPE_LABEL[detail.leave_type] }}</dd></div>
        <div><dt class="text-muted">Tgl Pengajuan</dt><dd class="text-foreground">{{ dmy(detail.application_date) }}</dd></div>
        <div><dt class="text-muted">Periode</dt><dd class="text-foreground">{{ dmy(detail.offwork_begin) }} s/d {{ dmy(detail.offwork_end) }}</dd></div>
        <div><dt class="text-muted">Hari Kerja</dt><dd class="tabular-nums text-foreground">{{ detail.interval_day }}</dd></div>
        <div class="sm:col-span-2"><dt class="text-muted">Alamat Selama Cuti</dt><dd class="text-foreground">{{ detail.offwork_address || '—' }}</dd></div>

        <template v-if="detail.leave_type === 'R'">
          <div><dt class="text-muted">Tahun Cuti</dt><dd class="text-foreground">{{ detail.subtype.offwork_year || '—' }}</dd></div>
          <div><dt class="text-muted">Catatan</dt><dd class="text-foreground">{{ detail.subtype.note || '—' }}</dd></div>
        </template>
        <template v-else-if="detail.leave_type === 'M'">
          <div><dt class="text-muted">Jenis</dt><dd class="text-foreground">{{ detail.subtype.maternity_type === 'K' ? 'Keguguran' : 'Melahirkan' }}</dd></div>
          <div><dt class="text-muted">Jumlah Anak</dt><dd class="tabular-nums text-foreground">{{ detail.subtype.children ?? 0 }}</dd></div>
          <div><dt class="text-muted">Perkiraan Melahirkan</dt><dd class="text-foreground">{{ dmy(detail.subtype.estimate_date ?? null) }}</dd></div>
        </template>
        <template v-else>
          <div><dt class="text-muted">Alasan Izin</dt><dd class="text-foreground">{{ PERMIT_LABEL[detail.subtype.permit_description ?? -1] || '—' }}</dd></div>
          <div><dt class="text-muted">Keterangan</dt><dd class="text-foreground">{{ detail.subtype.description || '—' }}</dd></div>
        </template>

        <div><dt class="text-muted">Saldo Tahun Lalu</dt><dd class="tabular-nums text-foreground">{{ detail.balance.previous_year_plafond }} hari</dd></div>
        <div><dt class="text-muted">Saldo Tahun Ini</dt><dd class="tabular-nums text-foreground">{{ detail.balance.current_year_plafond }} hari</dd></div>

        <div><dt class="text-muted">Ditinjau oleh</dt><dd class="text-foreground">{{ detail.reviewed_by || '—' }}<span v-if="detail.reviewed_at"> · {{ detail.reviewed_at }}</span></dd></div>
        <div><dt class="text-muted">Diaktivasi oleh</dt><dd class="text-foreground">{{ detail.activated_by || '—' }}<span v-if="detail.activated_at"> · {{ detail.activated_at }}</span></dd></div>
        <div v-if="detail.application_status === 'T'" class="sm:col-span-2">
          <dt class="text-muted">Alasan Penolakan</dt>
          <dd class="text-red-700 dark:text-red-300">{{ detail.rejection_reason || '—' }}</dd>
        </div>
      </dl>
    </div>
    <template v-if="$slots.footer" #footer>
      <slot name="footer" />
    </template>
  </Modal>
</template>
