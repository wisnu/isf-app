<script setup lang="ts">
import { Check, Eye, Search, X } from 'lucide-vue-next'
import { onMounted, ref, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { useToast } from '@/shared/composables/useToast'
import { usePermission } from '@/shared/composables/usePermission'
import type { MenuKey } from '@/shared/constants/menu-keys'
import { dmy } from '@/shared/utils/date'

import LeaveRequestDetailModal from '@/modules/hr/components/leave/LeaveRequestDetailModal.vue'
import {
  LEAVE_TYPE_LABEL,
  type LeaveType,
  type ReviewResponse,
  type RequestListResponse,
  type RequestRow,
} from '@/modules/hr/types/leave'

// Tinjauan tahap 1 (Review): setujui atau tolak pengajuan. Penolakan WAJIB beralasan.
// Maker ≠ reviewer dijamin di API (SELF_* / 404 di luar wewenang). Hasil tolak = status 'T'.
const MENU_KEY: MenuKey = 'hr.leave.review'
const STAGE = 'pending_review'

const toast = useToast()
const { canDetail, canEdit } = usePermission(MENU_KEY)

const search = shallowRef('')
const leaveType = shallowRef<'' | LeaveType>('')

const rows = ref<RequestRow[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const total = shallowRef(0)
const totalPages = shallowRef(0)
const busyId = shallowRef<number | null>(null)

async function loadList() {
  loading.value = true
  errorMsg.value = null
  try {
    const res = await api.get<RequestListResponse>('/api/hr/leave/requests', {
      stage: STAGE,
      search: search.value.trim() || undefined,
      leave_type: leaveType.value || undefined,
      page: page.value,
      page_size: pageSize.value,
    })
    rows.value = res.rows
    total.value = res.pagination.total
    totalPages.value = res.pagination.total_pages
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat pengajuan cuti'
    toast.error(errorMsg.value)
  } finally {
    loading.value = false
  }
}

function applyFilter() {
  page.value = 1
  loadList()
}

// Detail
const detailOpen = shallowRef(false)
const detailId = shallowRef<number | null>(null)

function openDetail(row: RequestRow) {
  detailId.value = row.offwork_id
  detailOpen.value = true
}

// Tolak (alasan wajib)
const rejectOpen = shallowRef(false)
const rejectId = shallowRef<number | null>(null)
const rejectName = shallowRef('')
const rejectReason = shallowRef('')

function openReject(id: number) {
  rejectId.value = id
  rejectName.value = rows.value.find((r) => r.offwork_id === id)?.full_name ?? ''
  rejectReason.value = ''
  rejectOpen.value = true
}

async function decide(id: number, decision: 'S' | 'T', reason: string | null) {
  busyId.value = id
  try {
    const res = await api.post<ReviewResponse>(`/api/hr/leave/requests/${id}/review`, {
      decision,
      rejection_reason: reason,
    })
    if (decision === 'S') {
      toast.success(`Pengajuan #${res.offwork_id} disetujui. Lanjutkan ke Aktivasi Cuti.`, 4000)
    } else {
      toast.success(`Pengajuan #${res.offwork_id} ditolak`, 3000)
    }
    rejectOpen.value = false
    detailOpen.value = false
    loadList()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memproses pengajuan', 4000)
  } finally {
    busyId.value = null
  }
}

function approve(id: number) {
  decide(id, 'S', null)
}

function confirmReject() {
  const reason = rejectReason.value.trim()
  if (!reason) {
    toast.error('Alasan penolakan wajib diisi')
    return
  }
  if (rejectId.value === null) return
  decide(rejectId.value, 'T', reason)
}

onMounted(loadList)
</script>

<template>
  <div class="p-3 sm:p-4 space-y-3">
    <Alert v-if="errorMsg" variant="destructive">{{ errorMsg }}</Alert>

    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center justify-between gap-3">
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 flex-1 min-w-0 max-w-xl">
          <div class="relative">
            <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" aria-hidden="true" />
            <Input v-model="search" size="sm" class="w-full pl-8" placeholder="Cari NIP atau nama..." aria-label="Cari pengajuan" />
          </div>
          <Select v-model="leaveType" size="sm" aria-label="Filter jenis cuti">
            <option value="">Semua jenis</option>
            <option value="R">Cuti Tahunan</option>
            <option value="M">Cuti Melahirkan</option>
            <option value="P">Izin</option>
          </Select>
        </div>
        <Button size="sm" :disabled="loading" @click="applyFilter">Tampilkan</Button>
      </div>

      <div class="px-4 py-2 border-b border-border flex items-center justify-between gap-2">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="total > 0">
            {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, total) }} dari {{ total }} pengajuan menunggu tinjauan
          </template>
          <template v-else>Tidak ada pengajuan menunggu tinjauan</template>
        </span>
        <TablePagination
          :page="page"
          :total-pages="totalPages || 1"
          :total="total"
          :page-size="pageSize"
          :loading="loading"
          @prev="page > 1 && (page--, loadList())"
          @next="page < totalPages && (page++, loadList())"
          @update:page-size="(s) => { pageSize = s; page = 1; loadList() }"
        />
      </div>

      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border bg-surface-muted">
            <tr>
              <th class="px-4 py-2 text-left font-medium">No.</th>
              <th class="px-4 py-2 text-left font-medium">NIP</th>
              <th class="px-4 py-2 text-left font-medium">Nama</th>
              <th class="px-4 py-2 text-left font-medium">Cabang</th>
              <th class="px-4 py-2 text-left font-medium">Jenis</th>
              <th class="px-4 py-2 text-left font-medium">Tgl Pengajuan</th>
              <th class="px-4 py-2 text-left font-medium">Periode</th>
              <th class="px-4 py-2 text-right font-medium">Hari</th>
              <th class="px-4 py-2 text-right font-medium w-28">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading">
              <td colspan="9" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td colspan="9" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada pengajuan menunggu tinjauan.</td>
            </tr>
            <template v-else>
              <tr v-for="r in rows" :key="r.offwork_id" class="hover:bg-surface-muted transition-colors">
                <td class="px-4 py-1 text-xs tabular-nums">#{{ r.offwork_id }}</td>
                <td class="px-4 py-1 text-xs font-mono text-secondary">{{ r.employee_id }}</td>
                <td class="px-4 py-1 text-xs font-medium text-foreground">{{ r.full_name }}</td>
                <td class="px-4 py-1 text-xs text-secondary">{{ r.branch_code || '—' }}</td>
                <td class="px-4 py-1 text-xs">{{ LEAVE_TYPE_LABEL[r.leave_type] }}</td>
                <td class="px-4 py-1 text-xs whitespace-nowrap">{{ dmy(r.application_date) }}</td>
                <td class="px-4 py-1 text-xs whitespace-nowrap">{{ dmy(r.offwork_begin) }} – {{ dmy(r.offwork_end) }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ r.interval_day }}</td>
                <td class="px-4 py-1 text-right">
                  <div class="flex items-center justify-end gap-1">
                    <button
                      v-if="canDetail"
                      aria-label="Lihat detail pengajuan"
                      title="Detail"
                      class="p-1.5 rounded text-indigo-500 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                      @click="openDetail(r)"
                    >
                      <Eye class="w-3.5 h-3.5" aria-hidden="true" />
                    </button>
                    <button
                      v-if="canEdit"
                      aria-label="Setujui pengajuan"
                      title="Setujui"
                      :disabled="busyId === r.offwork_id"
                      class="p-1.5 rounded text-emerald-600 dark:text-emerald-400 hover:bg-emerald-50 dark:hover:bg-emerald-500/15 transition-colors disabled:opacity-50"
                      @click="approve(r.offwork_id)"
                    >
                      <Check class="w-3.5 h-3.5" aria-hidden="true" />
                    </button>
                    <button
                      v-if="canEdit"
                      aria-label="Tolak pengajuan"
                      title="Tolak"
                      :disabled="busyId === r.offwork_id"
                      class="p-1.5 rounded text-red-500 hover:bg-red-50 dark:hover:bg-red-500/15 transition-colors disabled:opacity-50"
                      @click="openReject(r.offwork_id)"
                    >
                      <X class="w-3.5 h-3.5" aria-hidden="true" />
                    </button>
                  </div>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Detail, dengan aksi tinjauan -->
    <LeaveRequestDetailModal v-model:open="detailOpen" :request-id="detailId">
      <template #footer>
        <div v-if="canEdit && detailId !== null" class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="openReject(detailId)">Tolak</Button>
          <Button size="sm" :disabled="busyId === detailId" @click="approve(detailId)">Setujui</Button>
        </div>
      </template>
    </LeaveRequestDetailModal>

    <!-- Alasan penolakan -->
    <Modal v-model:open="rejectOpen" title="Tolak Pengajuan Cuti" size="sm">
      <div class="space-y-2">
        <p v-if="rejectId !== null" class="text-xs text-muted">Pengajuan #{{ rejectId }}<span v-if="rejectName"> — {{ rejectName }}</span></p>
        <label for="reject-reason" class="block text-xs font-semibold text-muted uppercase tracking-wide">Alasan penolakan (wajib)</label>
        <textarea
          id="reject-reason"
          v-model="rejectReason"
          rows="3"
          maxlength="300"
          class="w-full rounded border border-border-strong bg-surface px-3 py-2 text-xs text-foreground focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
        />
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="rejectOpen = false">Batal</Button>
          <Button variant="destructive" size="sm" :disabled="busyId !== null" @click="confirmReject">Tolak Pengajuan</Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
