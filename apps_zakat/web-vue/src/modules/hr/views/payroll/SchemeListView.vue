<script setup lang="ts">
import { Ban, CheckCircle2, Pencil, Plus, Search, Trash2 } from 'lucide-vue-next'
import { onMounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import type { MenuKey } from '@/shared/constants/menu-keys'

import ConfirmDeleteModal from '../../components/ConfirmDeleteModal.vue'
import { usePagedList } from '../../composables/usePagedList'
import { usePayrollSubmit } from '../../composables/usePayrollSubmit'
import type { SchemeRow } from '../../types/payroll'

const MENU_KEY: MenuKey = 'hr.payroll.schemes'
const API_BASE = '/api/hr/payroll/schemes'

const router = useRouter()
const { canAdd, canEdit, canDelete } = usePermission(MENU_KEY)
const activeFilter = shallowRef('')
const list = usePagedList<SchemeRow>(API_BASE, () => ({ is_active: activeFilter.value || undefined }), 'rencana gaji')
watch(activeFilter, () => list.reset())
const submit = usePayrollSubmit()

const statusBusy = shallowRef<number | null>(null)
async function toggleStatus(row: SchemeRow) {
  statusBusy.value = row.scheme_id
  await submit.run(
    () => api.patch(`${API_BASE}/${row.scheme_id}/status`, { is_active: row.is_active === 'T' ? 'F' : 'T' }),
    'Gagal mengajukan perubahan status',
  )
  statusBusy.value = null
}

const deleteTarget = ref<SchemeRow | null>(null)
const deleteOpen = shallowRef(false)
function openDelete(row: SchemeRow) {
  deleteTarget.value = row
  deleteOpen.value = true
}

onMounted(() => void list.load())
</script>

<template>
  <div class="space-y-4">
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-2">
        <div class="relative flex-1 min-w-[180px] max-w-xs">
          <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input v-model="list.search.value" size="sm" class="w-full pl-8" placeholder="Cari nama rencana..." aria-label="Cari rencana gaji" />
        </div>
        <Select v-model="activeFilter" size="sm" aria-label="Keaktifan">
          <option value="">Aktif &amp; Nonaktif</option>
          <option value="T">Aktif</option>
          <option value="F">Nonaktif</option>
        </Select>
        <Button v-if="canAdd" size="sm" class="ml-auto" @click="router.push({ name: 'hr-payroll-schemes-new' })">
          <Plus aria-hidden="true" class="w-3.5 h-3.5" />
          Tambah Rencana
        </Button>
      </div>

      <div class="px-4 py-2 border-b border-border flex items-center justify-between gap-2">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="list.loading.value">Memuat...</template>
          <template v-else-if="list.total.value > 0">
            {{ (list.page.value - 1) * list.pageSize.value + 1 }}–{{ Math.min(list.page.value * list.pageSize.value, list.total.value) }} dari {{ list.total.value }} data
          </template>
          <template v-else>Tidak ada data</template>
        </span>
        <TablePagination
          :page="list.page.value"
          :total-pages="list.totalPages.value"
          :total="list.total.value"
          :page-size="list.pageSize.value"
          :loading="list.loading.value"
          @prev="list.prev"
          @next="list.next"
          @update:page-size="list.changePageSize"
        />
      </div>

      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border">
            <tr>
              <th class="px-4 py-2 text-left font-medium">Nama Rencana</th>
              <th class="px-4 py-2 text-left font-medium">Level Jabatan</th>
              <th class="px-4 py-2 text-right font-medium w-24">Komponen</th>
              <th class="px-4 py-2 text-left font-medium w-24">Status</th>
              <th class="px-4 py-2 text-right font-medium w-32">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="list.loading.value">
              <td colspan="5" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!list.rows.value.length">
              <td colspan="5" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada data yang ditemukan.</td>
            </tr>
            <tr v-for="row in list.rows.value" :key="row.scheme_id" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs font-medium text-foreground">{{ row.scheme_name }}</td>
              <td class="px-4 py-1 text-xs text-secondary">{{ row.position_name ?? row.position_id ?? '—' }}</td>
              <td class="px-4 py-1 text-xs text-right tabular-nums">{{ row.item_count ?? '—' }}</td>
              <td class="px-4 py-1">
                <span
                  :class="row.is_active === 'T'
                    ? 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'
                    : 'bg-surface-muted text-muted'"
                  class="inline-flex items-center rounded-full px-1.5 py-px text-2xs font-semibold"
                >{{ row.is_active === 'T' ? 'Aktif' : 'Nonaktif' }}</span>
              </td>
              <td class="px-4 py-1 text-right">
                <div class="flex items-center justify-end gap-1">
                  <button
                    v-if="canEdit"
                    type="button"
                    aria-label="Edit rencana gaji"
                    title="Edit"
                    class="rounded p-1.5 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                    @click="router.push({ name: 'hr-payroll-schemes-edit', params: { id: row.scheme_id } })"
                  >
                    <Pencil aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button
                    v-if="canEdit"
                    type="button"
                    :aria-label="row.is_active === 'T' ? 'Ajukan nonaktifkan rencana' : 'Ajukan aktifkan rencana'"
                    :title="row.is_active === 'T' ? 'Nonaktifkan' : 'Aktifkan'"
                    :disabled="statusBusy === row.scheme_id"
                    class="rounded p-1.5 hover:bg-surface-muted transition-colors disabled:opacity-50"
                    :class="row.is_active === 'T' ? 'text-amber-600 dark:text-amber-400' : 'text-emerald-600 dark:text-emerald-400'"
                    @click="toggleStatus(row)"
                  >
                    <Ban v-if="row.is_active === 'T'" aria-hidden="true" class="w-4 h-4" />
                    <CheckCircle2 v-else aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button
                    v-if="canDelete"
                    type="button"
                    aria-label="Hapus rencana gaji"
                    title="Hapus"
                    class="rounded p-1.5 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 transition-colors"
                    @click="openDelete(row)"
                  >
                    <Trash2 aria-hidden="true" class="w-4 h-4" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <ConfirmDeleteModal
      v-if="deleteOpen && deleteTarget"
      title="Ajukan Penghapusan Rencana"
      :description="`Ajukan penghapusan rencana &quot;${deleteTarget.scheme_name}&quot;? Berlaku setelah diotorisasi SPVGA; ditolak bila sudah dipakai slip gaji.`"
      :path="`${API_BASE}/${deleteTarget.scheme_id}`"
      success-message="Diajukan, menunggu otorisasi SPVGA"
      @close="deleteOpen = false"
      @deleted="deleteOpen = false"
    />
  </div>
</template>
