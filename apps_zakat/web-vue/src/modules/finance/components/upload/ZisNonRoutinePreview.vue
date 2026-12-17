<script setup lang="ts">
import { Search } from 'lucide-vue-next'
import { computed, ref, shallowRef, watch } from 'vue'

import Alert from '@/shared/components/Alert.vue'
import Input from '@/shared/components/Input.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { dmy } from '@/shared/utils/date'

import { computeZnrSummary, znrAmount, znrDonorKind, type ZnrDonorKind, type ZnrRow } from './zis-non-routine'

/**
 * Preview Upload ZIS Non Rutin — dipakai halaman input DAN drawer otorisasi agar inputer &
 * otorisator melihat informasi yang sama. Semua angka dihitung dari `rows`.
 */
const props = defineProps<{
  rows: ZnrRow[]
  filename: string
  /** Keterangan batch; ditampilkan bila diisi (drawer otorisasi). */
  description?: string
  /** Rekening bank + produk default; ditampilkan bila diisi. */
  bankLabel?: string
  productLabel?: string
}>()

type RowFilter = 'all' | 'valid' | 'invalid'
const ROW_FILTERS: { value: RowFilter; label: string }[] = [
  { value: 'all', label: 'Semua' },
  { value: 'valid', label: 'Valid' },
  { value: 'invalid', label: 'Invalid' },
]

const DONOR_BADGE: Record<ZnrDonorKind, { label: string; cls: string }> = {
  registered: { label: 'Terdaftar', cls: 'bg-primary/10 text-primary' },
  new: { label: 'Baru (Auto)', cls: 'bg-warning/10 text-warning' },
  default: { label: 'Default', cls: 'bg-surface-muted text-secondary' },
}

const search = ref('')
const page = shallowRef(1)
const pageSize = shallowRef(25)

const idr = new Intl.NumberFormat('id-ID', { maximumFractionDigits: 2 })
const fmt = (n: number) => idr.format(n)
const fmtCount = (n: number) => n.toLocaleString('id-ID')

const summary = computed(() => computeZnrSummary(props.rows))
const rowFilter = shallowRef<RowFilter>('all')
watch(
  () => props.rows,
  () => {
    // Ada baris invalid → langsung tampilkan yang invalid.
    rowFilter.value = summary.value.total_invalid > 0 ? 'invalid' : 'all'
    search.value = ''
    page.value = 1
  },
  { immediate: true },
)

const dateRange = computed(() => {
  const dates = props.rows.map((r) => r.transaction_date).filter(Boolean).sort()
  if (!dates.length) return '—'
  const first = dates[0]
  const last = dates[dates.length - 1]
  return first === last ? dmy(first) : `${dmy(first)} s.d. ${dmy(last)}`
})
const donorCounts = computed(() => {
  const c: Record<ZnrDonorKind, number> = { registered: 0, new: 0, default: 0 }
  for (const r of props.rows) c[znrDonorKind(r)] += 1
  return c
})

const filteredRows = computed(() => {
  const q = search.value.trim().toLowerCase()
  return props.rows.filter((r) => {
    if (rowFilter.value === 'valid' && !r.is_valid) return false
    if (rowFilter.value === 'invalid' && r.is_valid) return false
    if (!q) return true
    return (
      (r.description ?? '').toLowerCase().includes(q) ||
      (r.donor_name_from_desc ?? '').toLowerCase().includes(q) ||
      (r.process_message ?? '').toLowerCase().includes(q)
    )
  })
})
const totalPages = computed(() => Math.max(1, Math.ceil(filteredRows.value.length / pageSize.value)))
const pagedRows = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return filteredRows.value.slice(start, start + pageSize.value)
})
const rangeFrom = computed(() => (filteredRows.value.length ? (page.value - 1) * pageSize.value + 1 : 0))
const rangeTo = computed(() => Math.min(page.value * pageSize.value, filteredRows.value.length))

watch([search, rowFilter, pageSize], () => {
  page.value = 1
})
</script>

<template>
  <div class="space-y-4">
    <Alert
      v-if="summary.total_invalid > 0"
      variant="destructive"
      :message="`${fmtCount(summary.total_invalid)} dari ${fmtCount(summary.total_record)} baris tidak valid. Data hanya bisa disimpan bila semua baris valid.`"
    />
    <Alert v-if="summary.total_record === 0" variant="warning" message="Tidak ada data transaksi yang dapat diproses." />

    <!-- Info batch -->
    <section class="grid gap-3 rounded-xl border border-border bg-surface p-4 sm:grid-cols-2 lg:grid-cols-4">
      <div v-if="description" class="sm:col-span-2 lg:col-span-4">
        <div class="text-2xs uppercase tracking-wide text-muted">Keterangan Batch</div>
        <div class="text-sm font-semibold uppercase">{{ description }}</div>
      </div>
      <div v-if="bankLabel" class="sm:col-span-2">
        <div class="text-2xs uppercase tracking-wide text-muted">Rekening Bank</div>
        <div class="truncate text-sm font-semibold" :title="bankLabel">{{ bankLabel }}</div>
      </div>
      <div v-if="productLabel" class="sm:col-span-2">
        <div class="text-2xs uppercase tracking-wide text-muted">Produk Default</div>
        <div class="truncate text-sm font-semibold" :title="productLabel">{{ productLabel }}</div>
      </div>
      <div>
        <div class="text-2xs uppercase tracking-wide text-muted">Nama File</div>
        <div class="truncate text-sm font-semibold" :title="filename">{{ filename || '—' }}</div>
      </div>
      <div>
        <div class="text-2xs uppercase tracking-wide text-muted">Tanggal Mutasi</div>
        <div class="text-sm font-semibold">{{ dateRange }}</div>
      </div>
      <div>
        <div class="text-2xs uppercase tracking-wide text-muted">Baris Data</div>
        <div class="text-sm font-semibold tabular-nums">{{ fmtCount(summary.total_record) }} transaksi</div>
        <div class="text-xs tabular-nums">
          <span class="text-positive">{{ fmtCount(summary.total_valid) }} valid</span>
          <span v-if="summary.total_invalid" class="text-destructive"> · {{ fmtCount(summary.total_invalid) }} invalid</span>
        </div>
      </div>
      <div>
        <div class="text-2xs uppercase tracking-wide text-muted">Donatur</div>
        <div class="text-sm font-semibold tabular-nums">
          {{ fmtCount(donorCounts.registered) }} terdaftar · {{ fmtCount(donorCounts.new) }} baru
        </div>
        <div class="text-xs text-muted tabular-nums">{{ fmtCount(donorCounts.default) }} ke donatur default</div>
      </div>
    </section>

    <!-- Grand Total -->
    <section class="grid grid-cols-2 gap-3 md:grid-cols-4">
      <div class="rounded-lg border border-border bg-surface px-3 py-2">
        <div class="text-2xs font-semibold uppercase tracking-wide text-primary">Valid</div>
        <div class="mt-1 text-sm font-semibold tabular-nums">{{ fmtCount(summary.total_valid) }} baris</div>
      </div>
      <div class="rounded-lg border border-border bg-surface px-3 py-2">
        <div class="text-2xs font-semibold uppercase tracking-wide text-primary">Invalid</div>
        <div
          class="mt-1 text-sm font-semibold tabular-nums"
          :class="summary.total_invalid > 0 ? 'text-destructive' : 'text-positive'"
        >
          {{ fmtCount(summary.total_invalid) }} baris
        </div>
      </div>
      <div class="col-span-2 rounded-lg border border-primary bg-primary/5 px-3 py-2">
        <div class="text-2xs font-semibold uppercase tracking-wide text-primary">Grand Total</div>
        <div class="mt-1 whitespace-nowrap text-base font-bold tabular-nums text-primary">Rp {{ fmt(summary.total_amount) }}</div>
        <div class="text-xs text-muted tabular-nums">{{ fmtCount(summary.total_record) }} transaksi</div>
      </div>
    </section>

    <!-- Tabel rincian: toolbar → pagination → tabel -->
    <section>
      <div class="flex flex-wrap items-center gap-3 rounded-t-xl border border-border bg-surface px-3 py-2">
        <div class="relative w-full max-w-xs">
          <Search class="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" aria-hidden="true" />
          <Input v-model.trim="search" placeholder="Cari keterangan, donatur, pesan…" class="pl-8" />
        </div>
        <div class="flex overflow-hidden rounded-lg border border-border text-xs" role="group" aria-label="Filter baris">
          <button
            v-for="opt in ROW_FILTERS"
            :key="opt.value"
            type="button"
            :aria-pressed="rowFilter === opt.value"
            :class="[
              'border-r border-border px-3 py-1.5 last:border-r-0 transition-colors',
              rowFilter === opt.value ? 'bg-primary text-primary-foreground' : 'hover:bg-background',
            ]"
            @click="rowFilter = opt.value"
          >
            {{ opt.label }}
            <span v-if="opt.value === 'invalid' && summary.total_invalid" class="tabular-nums">
              ({{ fmtCount(summary.total_invalid) }})
            </span>
          </button>
        </div>
      </div>

      <div class="flex flex-wrap items-center justify-between gap-2 border-x border-border bg-surface px-3 py-2">
        <span class="text-xs text-muted tabular-nums">
          Menampilkan {{ fmtCount(rangeFrom) }}–{{ fmtCount(rangeTo) }} dari {{ fmtCount(filteredRows.length) }} baris
        </span>
        <TablePagination
          :page="page"
          :total-pages="totalPages"
          :page-size="pageSize"
          :page-size-options="[25, 50, 100]"
          @prev="page = Math.max(1, page - 1)"
          @next="page = Math.min(totalPages, page + 1)"
          @update:page-size="pageSize = $event"
        />
      </div>

      <div class="overflow-x-auto rounded-b-xl border border-border">
        <table class="data-table whitespace-nowrap">
          <thead>
            <tr>
              <th class="text-right">No</th>
              <th>Status</th>
              <th>Tanggal</th>
              <th>Keterangan</th>
              <th>Donatur</th>
              <th class="text-right">Nominal</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="pagedRows.length === 0">
              <td colspan="6" class="py-8 text-center text-sm text-muted">
                Tidak ada baris yang cocok dengan pencarian / filter.
              </td>
            </tr>
            <tr v-for="r in pagedRows" :key="r.row_no" :class="r.is_valid ? '' : 'bg-destructive/5'">
              <td class="text-right tabular-nums">{{ r.row_no }}</td>
              <td>
                <span
                  :class="[
                    'inline-flex items-center rounded px-1.5 py-px text-2xs font-semibold',
                    r.is_valid ? 'bg-positive/10 text-positive' : 'bg-destructive/10 text-destructive',
                  ]"
                >
                  {{ r.is_valid ? 'Valid' : 'Invalid' }}
                </span>
                <div v-if="!r.is_valid" class="mt-0.5 max-w-[260px] whitespace-normal text-xs text-destructive">
                  {{ r.process_message }}
                </div>
              </td>
              <td class="tabular-nums">{{ r.transaction_date ? dmy(r.transaction_date) : '—' }}</td>
              <td class="max-w-[300px] truncate" :title="r.description">{{ r.description }}</td>
              <td>
                <div class="flex items-center gap-1.5">
                  <span :class="['inline-flex rounded px-1.5 py-px text-2xs font-semibold', DONOR_BADGE[znrDonorKind(r)].cls]">
                    {{ DONOR_BADGE[znrDonorKind(r)].label }}
                  </span>
                  <span v-if="r.donor_name_from_desc" class="text-xs">{{ r.donor_name_from_desc }}</span>
                </div>
              </td>
              <td class="text-right font-medium tabular-nums">{{ fmt(znrAmount(r)) }}</td>
            </tr>
          </tbody>
          <tfoot>
            <tr class="border-t-2 border-border bg-background font-semibold">
              <td colspan="5" class="text-right text-xs uppercase tracking-wide text-muted">Total file</td>
              <td class="text-right tabular-nums text-primary">{{ fmt(summary.total_amount) }}</td>
            </tr>
          </tfoot>
        </table>
      </div>
    </section>
  </div>
</template>
