<script setup lang="ts">
import { Plus, Search } from 'lucide-vue-next'
import { useTemplateRef } from 'vue'

import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import TablePagination from '@/shared/components/TablePagination.vue'

import RealizationDeleteModal from './RealizationDeleteModal.vue'
import RealizationFormModal from './RealizationFormModal.vue'
import RealizationTable from './RealizationTable.vue'
import { useRealizationList } from './useRealizationList'

const props = defineProps<{
  apiPrefix: string
  pageTitle: string
  /** 'R' (rutin) | 'N' (non rutin) — kode tipe realisasi; backend menentukan tipe dari path. */
  realizationType: 'R' | 'N'
}>()

const {
  rows, loading, errorMsg, hasLoaded, page, pageSize, totalPages, totalRec,
  filterDateFrom, filterDateTo, from, to, load, goto, search,
} = useRealizationList(props.apiPrefix)

const formModal = useTemplateRef('formModal')
const deleteModal = useTemplateRef('deleteModal')

function onSaved() {
  page.value = 1
  load()
}
</script>

<template>
  <div class="p-4 sm:p-6 space-y-4">
    <!-- Page Header -->
    <div class="flex items-center justify-between">
      <div class="flex items-center gap-2">
        <h1 class="text-2xl font-bold tracking-tight">{{ pageTitle }}</h1>
      </div>
      <Button size="sm" class="gap-1.5" @click="formModal?.openCreate()">
        <Plus class="w-4 h-4" />
        Tambah
      </Button>
    </div>

    <!-- Error -->
    <div v-if="errorMsg" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-4 py-2 text-sm text-red-700 dark:text-red-300">
      {{ errorMsg }}
    </div>

    <!-- Table Container -->
    <div class="space-y-0">

      <!-- Toolbar -->
      <div class="flex flex-wrap items-end gap-3 rounded-t border bg-surface px-4 py-3">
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
      <div class="flex items-center justify-between border-x bg-surface px-4 py-2">
        <span class="text-xs text-muted">
          <template v-if="!hasLoaded">Klik Tampilkan untuk memuat data</template>
          <template v-else-if="totalRec === 0">Tidak ada data</template>
          <template v-else>Showing {{ from }}–{{ to }} of <strong>{{ totalRec }}</strong> records</template>
        </span>
        <TablePagination
          v-if="hasLoaded && totalPages > 1"
          :page="page" :total-pages="totalPages" :total="totalRec" :page-size="pageSize"
          @goto="goto"
        />
      </div>

      <RealizationTable
        :rows="rows"
        :has-loaded="hasLoaded"
        @view="formModal?.openView($event)"
        @edit="formModal?.openEdit($event)"
        @delete="deleteModal?.open($event)"
      />
    </div>

    <RealizationFormModal ref="formModal" :api-prefix="apiPrefix" :page-title="pageTitle" @saved="onSaved" />
    <RealizationDeleteModal ref="deleteModal" :api-prefix="apiPrefix" :page-title="pageTitle" @deleted="load" />
  </div>
</template>
