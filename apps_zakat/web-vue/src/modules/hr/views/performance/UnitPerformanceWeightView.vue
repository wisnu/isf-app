<script setup lang="ts">
import { Pencil, Plus, Trash2 } from 'lucide-vue-next'
import { onMounted, ref, shallowRef, watch } from 'vue'

import Button from '@/shared/components/Button.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'

import ConfirmDeleteModal from '../../components/ConfirmDeleteModal.vue'
import UnitWeightModal from '../../components/UnitWeightModal.vue'
import { useEmployeeLookups } from '../../composables/useEmployeeLookups'
import { usePagedList } from '../../composables/usePagedList'
import type { UnitWeightRow } from '../../types/performance'

const { canAdd, canEdit, canDelete } = usePermission('hr.performance.unit-weights')
const lookups = useEmployeeLookups()

const workUnit = shallowRef('')
const list = usePagedList<UnitWeightRow>(
  '/api/hr/performance/unit-weights',
  () => ({ work_unit_id: workUnit.value || undefined }),
  'bobot kinerja',
)
watch(workUnit, () => list.reset())

const formMode = shallowRef<'create' | 'edit' | null>(null)
const selected = ref<UnitWeightRow | null>(null)
const deleting = ref<UnitWeightRow | null>(null)

function openAdd() {
  selected.value = null
  formMode.value = 'create'
}
function openEdit(row: UnitWeightRow) {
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

onMounted(() => {
  void lookups.loadWorkUnits()
  void list.load()
})
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Bobot Bidang Kerja" subtitle="Bobot parameter kinerja pada tiap bidang kerja.">
      <template #actions>
        <Button v-if="canAdd" size="sm" data-guide="unit-weight.add" @click="openAdd">
          <Plus aria-hidden="true" class="w-3.5 h-3.5" />
          Tambah Bobot
        </Button>
      </template>
    </PageHeader>
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div data-guide="unit-weight.filters" class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-2">
        <div class="flex-1 min-w-[220px] max-w-sm">
          <SearchSelect v-model="workUnit" :options="lookups.workUnits.value" all-label="Semua bidang kerja" placeholder="Filter bidang kerja" />
        </div>
      </div>

      <div data-guide="unit-weight.pagination" class="px-4 py-2 border-b border-border flex flex-wrap items-center justify-between gap-2 gap-y-2">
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
        <table data-guide="unit-weight.table" v-stack-mobile class="data-table">
          <thead>
            <tr>
              <th class="w-32">Bidang Kerja</th>
              <th>Parameter</th>
              <th>Induk</th>
              <th class="text-right w-24">Bobot (%)</th>
              <th class="text-right w-24 col-actions">Aksi</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="list.loading.value">
              <td colspan="5" class="py-8 text-center text-muted">Memuat...</td>
            </tr>
            <tr v-else-if="!list.rows.value.length">
              <td colspan="5" class="py-8 text-center text-muted italic">Tidak ada data yang ditemukan.</td>
            </tr>
            <tr v-for="(row, idx) in list.rows.value" :key="`${row.work_unit_id}|${row.parameter_id}`">
              <td class="font-mono text-secondary">{{ row.work_unit_id }}</td>
              <td class="font-medium text-foreground">{{ row.parameter_id }} — {{ row.parameter_name ?? '—' }}</td>
              <td class="text-secondary">{{ row.parent_name ?? row.parent_id ?? '—' }}</td>
              <td class="text-right tabular-nums">{{ row.weight_percentage }}</td>
              <td class="text-right">
                <div class="flex items-center justify-end gap-1" :data-guide="idx === 0 ? 'unit-weight.actions' : undefined">
                  <button
                    v-if="canEdit"
                    type="button"
                    aria-label="Edit bobot"
                    title="Edit"
                    class="rounded p-1.5 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                    @click="openEdit(row)"
                  >
                    <Pencil aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button
                    v-if="canDelete"
                    type="button"
                    aria-label="Hapus bobot"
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

    <UnitWeightModal v-if="formMode" :mode="formMode" :data="selected" :work-unit-id="workUnit" @close="formMode = null" @saved="onSaved" />
    <ConfirmDeleteModal
      v-if="deleting"
      title="Hapus Bobot"
      :description="`Hapus bobot ${deleting.parameter_id} pada bidang kerja ${deleting.work_unit_id}?`"
      :path="`/api/hr/performance/unit-weights/${encodeURIComponent(deleting.work_unit_id)}/${encodeURIComponent(deleting.parameter_id)}`"
      success-message="Bobot berhasil dihapus"
      @close="deleting = null"
      @deleted="onDeleted"
    />
  </div>
</template>
