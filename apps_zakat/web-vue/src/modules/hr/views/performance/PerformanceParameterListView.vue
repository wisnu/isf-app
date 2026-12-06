<script setup lang="ts">
import { Pencil, Plus, Power, Search, Trash2 } from 'lucide-vue-next'
import { onMounted, ref, shallowRef, watch } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'

import ConfirmDeleteModal from '../../components/ConfirmDeleteModal.vue'
import ParameterModal from '../../components/ParameterModal.vue'
import { usePagedList } from '../../composables/usePagedList'
import type { ParameterRow } from '../../types/performance'

const { canAdd, canEdit, canDelete } = usePermission('hr.performance.parameters')
const toast = useToast()

const statusFilter = shallowRef('')
const list = usePagedList<ParameterRow>(
  '/api/hr/performance/parameters',
  () => ({ is_active: statusFilter.value || undefined }),
  'parameter kinerja',
)
watch(statusFilter, () => list.reset())

const formMode = shallowRef<'create' | 'edit' | null>(null)
const selected = ref<ParameterRow | null>(null)
const deleting = ref<ParameterRow | null>(null)
const toggling = shallowRef<string | null>(null)

function openAdd() {
  selected.value = null
  formMode.value = 'create'
}
function openEdit(row: ParameterRow) {
  selected.value = row
  formMode.value = 'edit'
}
function onSaved() {
  formMode.value = null
  void list.load()
}
function onDeleted() {
  deleting.value = null
  void list.load()
}

async function toggleStatus(row: ParameterRow) {
  toggling.value = row.parameter_id
  try {
    await api.patch(`/api/hr/performance/parameters/${encodeURIComponent(row.parameter_id)}/status`, {
      is_active: row.is_active === 'T' ? 'F' : 'T',
    })
    toast.success('Status parameter diperbarui')
    await list.load()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengubah status')
  } finally {
    toggling.value = null
  }
}

onMounted(() => void list.load())
</script>

<template>
  <div class="space-y-4">
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-2">
        <div class="relative flex-1 min-w-[180px] max-w-xs">
          <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input v-model="list.search.value" class="w-full pl-8" placeholder="Cari kode atau nama..." />
        </div>
        <Select v-model="statusFilter" class="w-36" aria-label="Filter status">
          <option value="">Semua status</option>
          <option value="T">Aktif</option>
          <option value="F">Non-Aktif</option>
        </Select>
        <Button v-if="canAdd" size="sm" class="ml-auto" @click="openAdd">
          <Plus aria-hidden="true" class="w-3.5 h-3.5" />
          Tambah Parameter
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
              <th class="px-4 py-2 text-left font-medium w-28">Kode</th>
              <th class="px-4 py-2 text-left font-medium">Nama</th>
              <th class="px-4 py-2 text-left font-medium">Induk</th>
              <th class="px-4 py-2 text-center font-medium w-16">Level</th>
              <th class="px-4 py-2 text-center font-medium w-24">Indikator</th>
              <th class="px-4 py-2 text-center font-medium w-24">Status</th>
              <th class="px-4 py-2 text-right font-medium w-32">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="list.loading.value">
              <td colspan="7" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!list.rows.value.length">
              <td colspan="7" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada data yang ditemukan.</td>
            </tr>
            <tr v-for="row in list.rows.value" :key="row.parameter_id" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs font-mono text-secondary">{{ row.parameter_id }}</td>
              <td class="px-4 py-1 text-xs font-medium text-foreground">
                {{ row.parameter_name }}
                <span v-if="row.description" class="block text-2xs text-muted font-normal">{{ row.description }}</span>
              </td>
              <td class="px-4 py-1 text-xs text-secondary">{{ row.parent_name ?? row.parent_id ?? '—' }}</td>
              <td class="px-4 py-1 text-xs text-center tabular-nums">{{ row.level ?? '—' }}</td>
              <td class="px-4 py-1 text-xs text-center">{{ row.is_detail_level === 'T' ? 'Ya' : 'Tidak' }}</td>
              <td class="px-4 py-1 text-center">
                <span
                  class="inline-flex rounded-full px-1.5 py-px text-2xs font-semibold"
                  :class="row.is_active === 'T'
                    ? 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'
                    : 'bg-surface-muted text-muted'"
                >{{ row.is_active === 'T' ? 'Aktif' : 'Non-Aktif' }}</span>
              </td>
              <td class="px-4 py-1 text-right">
                <div class="flex items-center justify-end gap-1">
                  <button
                    v-if="canEdit"
                    type="button"
                    :aria-label="row.is_active === 'T' ? 'Nonaktifkan parameter' : 'Aktifkan parameter'"
                    :title="row.is_active === 'T' ? 'Nonaktifkan' : 'Aktifkan'"
                    :disabled="toggling === row.parameter_id"
                    class="rounded p-1.5 text-amber-600 dark:text-amber-400 hover:bg-amber-50 dark:hover:bg-amber-500/15 transition-colors disabled:opacity-50"
                    @click="toggleStatus(row)"
                  >
                    <Power aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button
                    v-if="canEdit"
                    type="button"
                    aria-label="Edit parameter"
                    title="Edit"
                    class="rounded p-1.5 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                    @click="openEdit(row)"
                  >
                    <Pencil aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button
                    v-if="canDelete"
                    type="button"
                    aria-label="Hapus parameter"
                    title="Hapus"
                    class="rounded p-1.5 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 transition-colors"
                    @click="deleting = row"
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

    <ParameterModal v-if="formMode" :mode="formMode" :data="selected" @close="formMode = null" @saved="onSaved" />
    <ConfirmDeleteModal
      v-if="deleting"
      title="Hapus Parameter"
      :description="`Hapus parameter ${deleting.parameter_id} — ${deleting.parameter_name}?`"
      :path="`/api/hr/performance/parameters/${encodeURIComponent(deleting.parameter_id)}`"
      success-message="Parameter berhasil dihapus"
      @close="deleting = null"
      @deleted="onDeleted"
    />
  </div>
</template>
