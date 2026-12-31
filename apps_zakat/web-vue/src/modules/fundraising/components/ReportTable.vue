<script setup lang="ts">
import type { FundraisingReport } from '@/modules/fundraising/composables/useFundraisingReport'
import TablePagination from '@/shared/components/TablePagination.vue'
import { dmy } from '@/shared/utils/date'
import { formatNumber } from '@/shared/utils/format'

export interface ReportColumn {
  key: string
  label: string
  type?: 'text' | 'number' | 'date'
}

defineProps<{
  report: FundraisingReport
  columns: ReportColumn[]
}>()

function cell(row: Record<string, unknown>, col: ReportColumn): string {
  const v = row[col.key]
  if (v === null || v === undefined || v === '') return '-'
  if (col.type === 'date') return dmy(String(v))
  if (col.type === 'number') return formatNumber(Number(v))
  return String(v)
}
</script>

<template>
  <div data-guide="report.table">
    <!-- Pagination di atas tabel -->
    <div class="flex items-center justify-between rounded-t-xl border border-border bg-surface px-4 py-2 flex-wrap gap-x-3 gap-y-2">
      <span class="text-xs text-muted tabular-nums">
        Menampilkan {{ report.rangeFrom.value }}–{{ report.rangeTo.value }} dari
        {{ report.total.value.toLocaleString('id-ID') }} data
      </span>
      <TablePagination
        :page="report.page.value"
        :total-pages="report.totalPages.value"
        :page-size="report.pageSize.value"
        :loading="report.loading.value"
        @prev="report.goto(report.page.value - 1)"
        @next="report.goto(report.page.value + 1)"
        @update:page-size="report.setPageSize"
      />
    </div>
    <div class="overflow-x-auto rounded-b-xl border border-t-0 border-border bg-surface">
      <table class="data-table">
        <thead>
          <tr>
            <th
              v-for="c in columns"
              :key="c.key"
              :class="c.type === 'number' ? 'text-right' : 'text-left'"
            >
              {{ c.label }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="report.rows.value.length === 0">
            <td :colspan="columns.length" class="py-10 text-center italic text-muted">
              Tidak ada data untuk filter ini
            </td>
          </tr>
          <tr
            v-for="(row, i) in report.rows.value"
            :key="i"
          >
            <td
              v-for="c in columns"
              :key="c.key"
              class="whitespace-nowrap"
              :class="c.type === 'number' ? 'text-right tabular-nums' : ''"
            >
              {{ cell(row, c) }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
