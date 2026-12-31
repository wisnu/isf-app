<script setup lang="ts">
import type { MenuKey } from '@/shared/constants/menu-keys'
import { Plus, Search } from 'lucide-vue-next'
import { onMounted, useTemplateRef } from 'vue'

import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'

import RealizationDeleteModal from './RealizationDeleteModal.vue'
import RealizationFormModal from './RealizationFormModal.vue'
import RealizationTable from './RealizationTable.vue'
import { useRealizationList } from './useRealizationList'

const props = defineProps<{
  apiPrefix: string
  menuKey: MenuKey
  pageTitle: string
  /** 'R' (rutin) | 'N' (non rutin) — kode tipe realisasi; backend menentukan tipe dari path. */
  realizationType: 'R' | 'N'
}>()

const { canAdd, canEdit, canDelete, canDetail } = usePermission(props.menuKey)

const {
  rows, loading, errorMsg, page, pageSize, totalPages, totalRec,
  filterDateFrom, filterDateTo, from, to, load, goto, search, changePageSize,
} = useRealizationList(props.apiPrefix)

const formModal = useTemplateRef('formModal')
const deleteModal = useTemplateRef('deleteModal')

onMounted(() => load())
</script>

<template>
  <div class="space-y-4">
    <PageHeader :title="pageTitle" subtitle="Kelola realisasi program penyaluran.">
      <template #actions>
        <Button v-if="canAdd" size="sm" data-guide="realization.add" @click="formModal?.openCreate()">
          <Plus aria-hidden="true" class="w-3.5 h-3.5" />
          Tambah
        </Button>
      </template>
    </PageHeader>

    <!-- Error -->
    <div v-if="errorMsg" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-4 py-2 text-sm text-red-700 dark:text-red-300">
      {{ errorMsg }}
    </div>

    <!-- Table Container -->
    <div class="space-y-0">

      <!-- Toolbar -->
      <div class="flex flex-wrap items-end gap-3 rounded-t border bg-surface px-4 py-3" data-guide="realization.filters">
        <div class="flex items-end gap-2">
          <div>
            <label class="mb-1 block text-xs font-medium text-muted">Dari</label>
            <DateField v-model="filterDateFrom" />
          </div>
          <div>
            <label class="mb-1 block text-xs font-medium text-muted">Sampai</label>
            <DateField v-model="filterDateTo" />
          </div>
        </div>
        <Button size="sm" class="gap-1.5 h-9 text-xs" :disabled="loading" @click="search">
          <Search class="w-3.5 h-3.5" />
          {{ loading ? 'Memuat...' : 'Tampilkan' }}
        </Button>
      </div>

      <!-- Count + Pagination -->
      <div class="flex items-center justify-between border-x bg-surface px-4 py-2 flex-wrap gap-x-3 gap-y-2" data-guide="realization.pagination">
        <span class="text-xs text-muted">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="errorMsg">Gagal memuat data</template>
          <template v-else-if="totalRec === 0">0 data</template>
          <template v-else>{{ from }}–{{ to }} dari {{ totalRec }} data</template>
        </span>
        <TablePagination
          :page="page" :total-pages="totalPages" :page-size="pageSize"
          :loading="loading"
          @prev="goto(page - 1)" @next="goto(page + 1)" @update:page-size="changePageSize"
        />
      </div>

      <RealizationTable
        :rows="rows"
        :loading="loading"
        :error-msg="errorMsg"
        :can-edit="canEdit"
        :can-delete="canDelete"
        :can-detail="canDetail"
        @view="formModal?.openView($event)"
        @edit="formModal?.openEdit($event)"
        @delete="deleteModal?.open($event)"
      />
    </div>

    <RealizationFormModal ref="formModal" :api-prefix="apiPrefix" :page-title="pageTitle" @saved="search" />
    <RealizationDeleteModal ref="deleteModal" :api-prefix="apiPrefix" :page-title="pageTitle" @deleted="load" />
  </div>
</template>
