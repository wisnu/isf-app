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
  <div>
    <!-- Pagination di atas tabel -->
    <div class="flex items-center justify-between rounded-t-xl border border-border bg-surface px-4 py-2">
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
      <table class="w-full text-sm">
        <thead class="bg-background/60 text-xs text-muted">
          <tr>
            <th
              v-for="c in columns"
              :key="c.key"
              class="whitespace-nowrap px-3 py-2 font-medium"
              :class="c.type === 'number' ? 'text-right' : 'text-left'"
            >
              {{ c.label }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="report.rows.value.length === 0">
            <td :colspan="columns.length" class="px-3 py-10 text-center text-sm italic text-muted">
              Tidak ada data untuk filter ini
            </td>
          </tr>
          <tr
            v-for="(row, i) in report.rows.value"
            :key="i"
            class="border-t border-border hover:bg-background/40"
          >
            <td
              v-for="c in columns"
              :key="c.key"
              class="whitespace-nowrap px-3 py-1.5"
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
