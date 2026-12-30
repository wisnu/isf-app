<script setup lang="ts">
import type { MenuKey } from '@/shared/constants/menu-keys'
import { CalendarDays, Plus, Search, X } from 'lucide-vue-next'
import { onMounted } from 'vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import Input from '@/shared/components/Input.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useProgramList } from '../../composables/useProgramList'
import { useProgramForm } from '../../composables/useProgramForm'
import ProgramTable from './ProgramTable.vue'
import ProgramFormModal from './ProgramFormModal.vue'
import ProgramDetailModal from './ProgramDetailModal.vue'
import ProgramDeleteModal from './ProgramDeleteModal.vue'
import type { ProgramMode } from './types'

const props = defineProps<{ apiPrefix: string; menuKey: MenuKey; title: string; mode: ProgramMode }>()
const { canAdd, canEdit, canDelete, canDetail } = usePermission(props.menuKey)
const {
  rows, loading, errorMsg, page, totalPages, totalRec, pageSize,
  filterDateFrom, filterDateTo, filterProductId, filterSearch,
  loadData, prevPage, nextPage, changePageSize, clearFilters,
} = useProgramList(props.apiPrefix)
const {
  productOptions, mustahiqOptions, loadProductLookup, loadMustahiqLookup,
  modalMode, modalOpen, modalLoading, modalError, selectedRow, detailData, form,
  openCreate, openEdit, openDetail, openDelete, closeModal, saveForm, confirmDelete,
} = useProgramForm(props.apiPrefix, props.mode, props.title, loadData)

onMounted(() => {
  void Promise.all([loadData(), loadProductLookup(), loadMustahiqLookup()])
})
</script>

<template>
  <div class="space-y-4">
    <PageHeader :title="title" :subtitle="`Data program penyaluran ${mode === 'R' ? 'rutin' : 'non rutin'} per mustahiq`">
      <template #actions>
        <Button
          v-if="canAdd"
          size="sm"
          class="gap-1.5 h-8 text-xs"
          data-guide="program.add"
          @click="openCreate"
        >
          <Plus class="w-3.5 h-3.5" />
          Tambah
        </Button>
      </template>
    </PageHeader>

    <div v-if="errorMsg" class="rounded-lg border border-red-200 bg-red-50 dark:bg-red-900/10 dark:border-red-800 px-4 py-3 text-sm text-red-700 dark:text-red-400">
      {{ errorMsg }}
    </div>

    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <!-- Toolbar -->
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-2" data-guide="program.filters">
        <!-- Search -->
        <div class="relative flex-1 min-w-48 max-w-xs">
          <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted-foreground" />
          <Input size="sm" class="w-full pl-8"
            v-model="filterSearch"
            type="text"
            placeholder="Cari mustahiq / nama program..."
          />
          <button aria-label="Hapus pencarian" v-if="filterSearch" class="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground" @click="filterSearch = ''">
            <X aria-hidden="true" class="w-3 h-3" />
          </button>
        </div>

        <!-- Filter Program -->
        <div class="w-56">
          <SearchSelect
            v-model="filterProductId"
            :options="productOptions"
            all-label="Semua Program"
            placeholder="Filter program..."
          />
        </div>

        <!-- Filter tanggal mulai -->
        <div class="flex items-center gap-1.5">
          <CalendarDays class="w-3.5 h-3.5 text-muted-foreground flex-shrink-0" />
          <DateField v-model="filterDateFrom" class="w-32" />
          <span class="text-xs text-muted-foreground">s/d</span>
          <DateField v-model="filterDateTo" class="w-32" />
        </div>

        <!-- Clear -->
        <button
          class="h-8 px-2 text-xs text-muted-foreground hover:text-foreground border border-border rounded bg-background"
          @click="clearFilters"
        >
          Reset
        </button>
      </div>

      <!-- Pagination (atas) -->
      <div class="px-4 py-2 border-b border-border flex items-center justify-between flex-wrap gap-x-3 gap-y-2" data-guide="program.pagination">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="totalRec > 0">
            {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, totalRec) }} dari {{ totalRec }} data
          </template>
          <template v-else>0 data</template>
        </span>
        <TablePagination
          :page="page" :total-pages="totalPages" :loading="loading" :page-size="pageSize"
          @prev="prevPage" @next="nextPage" @update:page-size="changePageSize"
        />
      </div>


      <ProgramTable :rows="rows" :loading="loading" :mode="mode"
        :can-edit="canEdit" :can-delete="canDelete" :can-detail="canDetail"
        @detail="openDetail" @edit="openEdit" @delete="openDelete" />
    </div>
    <ProgramFormModal v-if="modalOpen && (modalMode === 'create' || modalMode === 'edit')"
      :title="title" :mode="mode" :modal-mode="modalMode" :modal-loading="modalLoading"
      :modal-error="modalError" :form="form" :product-options="productOptions"
      :mustahiq-options="mustahiqOptions" @search="loadMustahiqLookup" @close="closeModal" @save="saveForm" />
    <ProgramDetailModal v-if="modalOpen && modalMode === 'detail'"
      :title="title" :mode="mode" :modal-loading="modalLoading" :modal-error="modalError"
      :detail-data="detailData" @close="closeModal" />
    <ProgramDeleteModal v-if="modalOpen && modalMode === 'delete'"
      :title="title" :mode="mode" :modal-loading="modalLoading" :modal-error="modalError"
      :detail-data="detailData" :selected-row="selectedRow" @close="closeModal" @confirm="confirmDelete" />
  </div>
</template>
