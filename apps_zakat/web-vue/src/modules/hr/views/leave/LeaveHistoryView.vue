<script setup lang="ts">
import { Eye, Search } from 'lucide-vue-next'
import { onMounted, ref, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { useToast } from '@/shared/composables/useToast'
import { usePermission } from '@/shared/composables/usePermission'
import type { MenuKey } from '@/shared/constants/menu-keys'
import { dmy } from '@/shared/utils/date'

import LeaveRequestDetailModal from '@/modules/hr/components/leave/LeaveRequestDetailModal.vue'
import {
  APPLICATION_STATUS_LABEL,
  LEAVE_TYPE_LABEL,
  type LeaveType,
  type RequestListResponse,
  type RequestRow,
} from '@/modules/hr/types/leave'

// Riwayat cuti (read-only): pengajuan yang sudah diaktivasi atau ditolak.
// Cakupan data (diri sendiri / bawahan / cabang) ditentukan BFF/API dari session.
const MENU_KEY: MenuKey = 'hr.leave.history'
const STAGE = 'history'

const toast = useToast()
const { canDetail } = usePermission(MENU_KEY)

const search = shallowRef('')
const leaveType = shallowRef<'' | LeaveType>('')

const rows = ref<RequestRow[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const total = shallowRef(0)
const totalPages = shallowRef(0)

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
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat riwayat cuti'
    toast.error(errorMsg.value)
  } finally {
    loading.value = false
  }
}

function applyFilter() {
  page.value = 1
  loadList()
}

function statusLabel(r: RequestRow): string {
  if (r.application_status === 'T') return APPLICATION_STATUS_LABEL.T
  return APPLICATION_STATUS_LABEL[r.offwork_status] ?? APPLICATION_STATUS_LABEL.A
}

const detailOpen = shallowRef(false)
const detailId = shallowRef<number | null>(null)

function openDetail(id: number) {
  detailId.value = id
  detailOpen.value = true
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
            <Input v-model="search" size="sm" class="w-full pl-8" placeholder="Cari NIP atau nama..." aria-label="Cari riwayat" />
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
            {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, total) }} dari {{ total }} data
          </template>
          <template v-else>Tidak ada riwayat cuti</template>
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
              <th class="px-4 py-2 text-left font-medium">Jenis</th>
              <th class="px-4 py-2 text-left font-medium">Tgl Pengajuan</th>
              <th class="px-4 py-2 text-left font-medium">Periode</th>
              <th class="px-4 py-2 text-right font-medium">Hari</th>
              <th class="px-4 py-2 text-left font-medium">Status</th>
              <th class="px-4 py-2 text-right font-medium w-16">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading">
              <td colspan="9" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td colspan="9" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada riwayat cuti.</td>
            </tr>
            <template v-else>
              <tr v-for="r in rows" :key="r.offwork_id" class="hover:bg-surface-muted transition-colors">
                <td class="px-4 py-1 text-xs tabular-nums">#{{ r.offwork_id }}</td>
                <td class="px-4 py-1 text-xs font-mono text-secondary">{{ r.employee_id }}</td>
                <td class="px-4 py-1 text-xs font-medium text-foreground">{{ r.full_name }}</td>
                <td class="px-4 py-1 text-xs">{{ LEAVE_TYPE_LABEL[r.leave_type] }}</td>
                <td class="px-4 py-1 text-xs whitespace-nowrap">{{ dmy(r.application_date) }}</td>
                <td class="px-4 py-1 text-xs whitespace-nowrap">{{ dmy(r.offwork_begin) }} – {{ dmy(r.offwork_end) }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ r.interval_day }}</td>
                <td class="px-4 py-1 text-xs">
                  <span
                    class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold"
                    :class="r.application_status === 'T'
                      ? 'bg-red-100 text-red-700 dark:bg-red-500/20 dark:text-red-300'
                      : 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300'"
                  >
                    {{ statusLabel(r) }}
                  </span>
                </td>
                <td class="px-4 py-1 text-right">
                  <div class="flex items-center justify-end gap-1">
                    <button
                      v-if="canDetail"
                      aria-label="Lihat detail riwayat"
                      title="Detail"
                      class="p-1.5 rounded text-indigo-500 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                      @click="openDetail(r.offwork_id)"
                    >
                      <Eye class="w-3.5 h-3.5" aria-hidden="true" />
                    </button>
                  </div>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
    </div>

    <LeaveRequestDetailModal v-model:open="detailOpen" :request-id="detailId" />
  </div>
</template>
