<script setup lang="ts">
import { Eye, Plus, Search } from 'lucide-vue-next'
import { computed, onMounted, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { dmy } from '@/shared/utils/date'

import OpinionBadge from '../../components/OpinionBadge.vue'
import { usePagedList } from '../../composables/usePagedList'
import type { AppraisalRow } from '../../types/performance'

// Dipakai dua route: Penilaian Kinerja (penilai/HR) dan Tinjauan PA (karyawan menanggapi).
const route = useRoute()
const router = useRouter()
const isReview = computed(() => route.meta.menu_key === 'hr.performance.appraisal-reviews')
const perm = usePermission(isReview.value ? 'hr.performance.appraisal-reviews' : 'hr.performance.appraisals')
const canCreate = computed(() => !isReview.value && perm.canAdd.value)

const year = shallowRef('')
const list = usePagedList<AppraisalRow>(
  '/api/hr/performance/appraisals',
  () => ({ year_period: /^\d{4}$/.test(year.value) ? year.value : undefined }),
  'penilaian kinerja',
)
watch(year, (v) => {
  if (v === '' || /^\d{4}$/.test(v)) list.reset()
})

function openDetail(row: AppraisalRow) {
  void router.push({
    name: isReview.value ? 'hr-performance-appraisal-review-detail' : 'hr-performance-appraisal-detail',
    params: { id: row.appraisal_id },
  })
}

onMounted(() => void list.load())
</script>

<template>
  <div class="space-y-4">
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-2">
        <div class="relative flex-1 min-w-[180px] max-w-xs">
          <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input v-model="list.search.value" class="w-full pl-8" placeholder="Cari NIP atau nama..." />
        </div>
        <Input v-model="year" class="w-28" maxlength="4" placeholder="Tahun" aria-label="Filter tahun" />
        <Button v-if="canCreate" size="sm" class="ml-auto" @click="router.push({ name: 'hr-performance-appraisal-new' })">
          <Plus aria-hidden="true" class="w-3.5 h-3.5" />
          Buat Penilaian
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
              <th class="px-4 py-2 text-left font-medium w-20">Tahun</th>
              <th class="px-4 py-2 text-left font-medium w-28">Tgl Penilaian</th>
              <th class="px-4 py-2 text-right font-medium w-20">Nilai</th>
              <th class="px-4 py-2 text-left font-medium w-28">Skala</th>
              <th class="px-4 py-2 text-left font-medium w-44">Tanggapan Karyawan</th>
              <th class="px-4 py-2 text-right font-medium w-16">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="list.loading.value">
              <td colspan="8" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!list.rows.value.length">
              <td colspan="8" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada data yang ditemukan.</td>
            </tr>
            <tr v-for="row in list.rows.value" :key="row.appraisal_id" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs font-mono text-secondary">{{ row.employee_id }}</td>
              <td class="px-4 py-1 text-xs font-medium text-foreground">{{ row.full_name ?? '—' }}</td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ row.year_period }}</td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ dmy(row.appraisal_date) }}</td>
              <td class="px-4 py-1 text-xs text-right tabular-nums">{{ row.total_value ?? '—' }}</td>
              <td class="px-4 py-1 text-xs">{{ row.general_value_scale ?? '—' }}</td>
              <td class="px-4 py-1"><OpinionBadge :opinion="row.employee_opinion" /></td>
              <td class="px-4 py-1 text-right">
                <button
                  v-if="perm.canDetail.value || perm.canView.value"
                  type="button"
                  aria-label="Lihat detail penilaian"
                  title="Detail"
                  class="rounded p-1.5 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                  @click="openDetail(row)"
                >
                  <Eye aria-hidden="true" class="w-4 h-4" />
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
