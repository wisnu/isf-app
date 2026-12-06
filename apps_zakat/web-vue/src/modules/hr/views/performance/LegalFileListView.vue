<script setup lang="ts">
import { Download, Search, Upload } from 'lucide-vue-next'
import { onMounted, shallowRef, useTemplateRef, watch } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Input from '@/shared/components/Input.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'

import { usePagedList } from '../../composables/usePagedList'
import type { AppraisalRow } from '../../types/performance'

// File legal PA (PDF, ditandatangani). Unggah hanya untuk HR (aksi `edit`); lainnya hanya unduh.
const BASE = '/api/hr/performance/appraisals'
const MAX_BYTES = 10 * 1024 * 1024
const { canEdit } = usePermission('hr.performance.legal-files')
const toast = useToast()

const year = shallowRef('')
const list = usePagedList<AppraisalRow>(
  BASE,
  () => ({ year_period: /^\d{4}$/.test(year.value) ? year.value : undefined }),
  'penilaian kinerja',
)
watch(year, (v) => {
  if (v === '' || /^\d{4}$/.test(v)) list.reset()
})

const busyId = shallowRef<number | null>(null)
const fileInput = useTemplateRef<HTMLInputElement>('fileInput')
const targetId = shallowRef<number | null>(null)

function pick(row: AppraisalRow) {
  targetId.value = row.appraisal_id
  fileInput.value?.click()
}

async function onFile(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  const id = targetId.value
  if (!file || id === null) return
  if (!file.name.toLowerCase().endsWith('.pdf')) return void toast.error('Format file harus .pdf')
  if (file.size > MAX_BYTES) return void toast.error('Ukuran file maksimal 10 MB')
  busyId.value = id
  try {
    const fd = new FormData()
    fd.append('file', file)
    await api.uploadPut(`${BASE}/${id}/legal-file`, fd)
    toast.success('File legal berhasil diunggah')
    await list.load()
  } catch (err) {
    toast.error(err instanceof ApiError ? err.message : 'Gagal mengunggah file legal')
  } finally {
    busyId.value = null
  }
}

async function download(row: AppraisalRow) {
  busyId.value = row.appraisal_id
  try {
    await api.downloadBlob(`${BASE}/${row.appraisal_id}/legal-file`, `penilaian-${row.appraisal_id}-legal`)
  } catch (err) {
    toast.error(err instanceof ApiError ? err.message : 'Gagal mengunduh file legal')
  } finally {
    busyId.value = null
  }
}

onMounted(() => void list.load())
</script>

<template>
  <div class="space-y-4">
    <input ref="fileInput" type="file" accept=".pdf" class="hidden" @change="onFile" />
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-2">
        <div class="relative flex-1 min-w-[180px] max-w-xs">
          <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input v-model="list.search.value" class="w-full pl-8" placeholder="Cari NIP atau nama..." />
        </div>
        <Input v-model="year" class="w-28" maxlength="4" placeholder="Tahun" aria-label="Filter tahun" />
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
              <th class="px-4 py-2 text-left font-medium w-20">Tahun</th>
              <th class="px-4 py-2 text-left font-medium w-28">Tgl Penilaian</th>
              <th class="px-4 py-2 text-left font-medium w-28">File Legal</th>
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
            <tr v-for="row in list.rows.value" :key="row.appraisal_id" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs font-mono text-secondary">{{ row.employee_id }}</td>
              <td class="px-4 py-1 text-xs font-medium text-foreground">{{ row.full_name ?? '—' }}</td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ row.year_period }}</td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ dmy(row.appraisal_date) }}</td>
              <td class="px-4 py-1 text-xs">{{ row.has_legal_file ? 'Tersedia' : 'Belum ada' }}</td>
              <td class="px-4 py-1 text-right">
                <div class="flex items-center justify-end gap-1">
                  <button
                    v-if="row.has_legal_file"
                    type="button"
                    aria-label="Unduh file legal"
                    title="Unduh"
                    :disabled="busyId === row.appraisal_id"
                    class="rounded p-1.5 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors disabled:opacity-50"
                    @click="download(row)"
                  >
                    <Download aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button
                    v-if="canEdit"
                    type="button"
                    :aria-label="row.has_legal_file ? 'Ganti file legal' : 'Unggah file legal'"
                    :title="row.has_legal_file ? 'Ganti' : 'Unggah'"
                    :disabled="busyId === row.appraisal_id"
                    class="rounded p-1.5 text-emerald-600 dark:text-emerald-400 hover:bg-emerald-50 dark:hover:bg-emerald-500/15 transition-colors disabled:opacity-50"
                    @click="pick(row)"
                  >
                    <Upload aria-hidden="true" class="w-4 h-4" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
