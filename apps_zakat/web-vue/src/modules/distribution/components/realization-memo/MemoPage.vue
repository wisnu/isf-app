<script setup lang="ts">
import { FileText, Plus, Search } from 'lucide-vue-next'
import { onMounted, useTemplateRef } from 'vue'

import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import TablePagination from '@/shared/components/TablePagination.vue'

import MemoDeleteModal from './MemoDeleteModal.vue'
import MemoFormModal from './MemoFormModal.vue'
import MemoTable from './MemoTable.vue'
import { useMemoList } from './useMemoList'

const props = defineProps<{
  apiPrefix: string
  /** Mis. "Memo Penyaluran Rutin" — dipakai untuk judul halaman & judul modal. */
  pageTitle: string
  /** Judul kotak pemilih program di form. */
  pickerHeading: string
  /** Label pencarian program di form. */
  searchLabel: string
  /** Kalimat peringatan di modal hapus. */
  deleteWarning: string
}>()

const {
  rows, loading, errorMsg, hasLoaded, page, pageSize, totalPages, totalRec,
  filterSearch, filterDateFrom, filterDateTo, from, to, load, goto, search,
} = useMemoList(props.apiPrefix)

const formModal = useTemplateRef('formModal')
const deleteModal = useTemplateRef('deleteModal')

onMounted(load)
</script>

<template>
  <div class="p-4 sm:p-6 space-y-4">
    <!-- Page Header -->
    <div class="flex items-center justify-between">
      <div class="flex items-center gap-2">
        <FileText class="w-5 h-5 text-primary" />
        <h1 class="text-2xl font-bold tracking-tight">{{ pageTitle }}</h1>
      </div>
      <Button size="sm" class="gap-1.5" @click="formModal?.openCreate()">
        <Plus class="w-4 h-4" />
        Tambah Memo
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
        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Cari</label>
          <Input size="sm"
            v-model="filterSearch"
            placeholder="Nomor / perihal / dari..."
            @keyup.enter="search"
          />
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

      <MemoTable
        :rows="rows"
        :has-loaded="hasLoaded"
        @edit="formModal?.openEdit($event)"
        @delete="deleteModal?.open($event)"
      />
    </div>

    <MemoFormModal
      ref="formModal"
      :api-prefix="apiPrefix"
      :page-title="pageTitle"
      :picker-heading="pickerHeading"
      :search-label="searchLabel"
      @saved="load"
    />
    <MemoDeleteModal ref="deleteModal" :api-prefix="apiPrefix" :delete-warning="deleteWarning" @deleted="load" />
  </div>
</template>
