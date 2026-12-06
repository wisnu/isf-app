<script setup lang="ts">
import { Pencil, Plus, Search, Trash2 } from 'lucide-vue-next'
import { onMounted, ref, shallowRef } from 'vue'

import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { dmy } from '@/shared/utils/date'

import AchievementModal from '../../components/AchievementModal.vue'
import ConfirmDeleteModal from '../../components/ConfirmDeleteModal.vue'
import { usePagedList } from '../../composables/usePagedList'

interface AchievementRow {
  achievement_id: number
  employee_id: string
  full_name: string | null
  achievement_name: string | null
  achievement_date: string | null
  institution: string | null
}

const { canAdd, canEdit, canDelete } = usePermission('hr.achievements')
const list = usePagedList<AchievementRow>('/api/hr/achievements', () => ({}), 'data prestasi')

const formMode = shallowRef<'create' | 'edit' | null>(null)
const selected = ref<AchievementRow | null>(null)
const deleting = ref<AchievementRow | null>(null)

function openAdd() {
  selected.value = null
  formMode.value = 'create'
}
function openEdit(row: AchievementRow) {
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

onMounted(() => void list.load())
</script>

<template>
  <div class="space-y-4">
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-2">
        <div class="relative flex-1 min-w-[180px] max-w-xs">
          <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input v-model="list.search.value" size="sm" class="w-full pl-8" placeholder="Cari NIP, nama, atau prestasi..." />
        </div>
        <Button v-if="canAdd" size="sm" class="ml-auto" @click="openAdd">
          <Plus aria-hidden="true" class="w-3.5 h-3.5" />
          Tambah Prestasi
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
              <th class="px-4 py-2 text-left font-medium w-28">NIP</th>
              <th class="px-4 py-2 text-left font-medium">Nama</th>
              <th class="px-4 py-2 text-left font-medium">Prestasi</th>
              <th class="px-4 py-2 text-left font-medium w-32">Tanggal</th>
              <th class="px-4 py-2 text-left font-medium">Instansi</th>
              <th class="px-4 py-2 text-right font-medium w-24">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="list.loading.value">
              <td colspan="6" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!list.rows.value.length">
              <td colspan="6" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada data yang ditemukan.</td>
            </tr>
            <tr v-for="row in list.rows.value" :key="row.achievement_id" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs font-mono text-secondary">{{ row.employee_id }}</td>
              <td class="px-4 py-1 text-xs font-medium text-foreground">{{ row.full_name ?? '—' }}</td>
              <td class="px-4 py-1 text-xs">{{ row.achievement_name ?? '—' }}</td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ dmy(row.achievement_date) }}</td>
              <td class="px-4 py-1 text-xs text-secondary">{{ row.institution ?? '—' }}</td>
              <td class="px-4 py-1 text-right">
                <div class="flex items-center justify-end gap-1">
                  <button
                    v-if="canEdit"
                    type="button"
                    aria-label="Edit prestasi"
                    title="Edit"
                    class="rounded p-1.5 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                    @click="openEdit(row)"
                  >
                    <Pencil aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button
                    v-if="canDelete"
                    type="button"
                    aria-label="Hapus prestasi"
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

    <AchievementModal v-if="formMode" :mode="formMode" :data="selected" @close="formMode = null" @saved="onSaved" />
    <ConfirmDeleteModal
      v-if="deleting"
      title="Hapus Prestasi"
      :description="`Hapus prestasi ${deleting.achievement_name ?? ''} milik ${deleting.full_name ?? deleting.employee_id}?`"
      :path="`/api/hr/achievements/${deleting.achievement_id}`"
      success-message="Prestasi berhasil dihapus"
      @close="deleting = null"
      @deleted="onDeleted"
    />
  </div>
</template>
