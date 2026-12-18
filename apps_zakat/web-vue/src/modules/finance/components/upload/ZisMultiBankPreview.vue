<script setup lang="ts">
import { Search } from 'lucide-vue-next'
import { computed, ref, shallowRef, watch } from 'vue'

import Alert from '@/shared/components/Alert.vue'
import Input from '@/shared/components/Input.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { dmy } from '@/shared/utils/date'

import {
  computeZmbSummary,
  ZMB_PRODUCTS,
  zmbProduct,
  zmbRowProductsTotal,
  type ZmbRow,
} from './zis-multi-bank'

/**
 * Preview Upload ZIS Multi Bank — dipakai halaman input DAN drawer otorisasi agar inputer &
 * otorisator melihat informasi yang sama. Semua angka dihitung dari `rows`.
 */
const props = defineProps<{
  rows: ZmbRow[]
  filename: string
  /** Keterangan batch; ditampilkan bila diisi (drawer otorisasi). */
  description?: string
}>()

type RowFilter = 'all' | 'valid' | 'invalid'
const ROW_FILTERS: { value: RowFilter; label: string }[] = [
  { value: 'all', label: 'Semua' },
  { value: 'valid', label: 'Valid' },
  { value: 'invalid', label: 'Invalid' },
]

const search = ref('')
const page = shallowRef(1)
const pageSize = shallowRef(25)
const showAllProducts = shallowRef(false)

const idr = new Intl.NumberFormat('id-ID', { maximumFractionDigits: 2 })
const fmt = (n: number) => idr.format(n)
const fmtCount = (n: number) => n.toLocaleString('id-ID')

const summary = computed(() => computeZmbSummary(props.rows))
// Ada baris invalid → langsung tampilkan yang invalid.
const rowFilter = shallowRef<RowFilter>('all')
watch(
  () => props.rows,
  () => {
    rowFilter.value = summary.value.total_invalid > 0 ? 'invalid' : 'all'
    search.value = ''
    showAllProducts.value = false
    page.value = 1
  },
  { immediate: true },
)

const productTotals = computed(() =>
  ZMB_PRODUCTS.map((p) => {
    let amount = 0
    let count = 0
    for (const r of props.rows) {
      const v = zmbProduct(r, p.key)
      if (v) {
        amount += v
        count += 1
      }
    }
    return { ...p, amount, count }
  }),
)
const usedProducts = computed(() => productTotals.value.filter((p) => p.count > 0))
const unusedProducts = computed(() => productTotals.value.filter((p) => p.count === 0))
const tableProducts = computed(() => (showAllProducts.value ? productTotals.value : usedProducts.value))

const bankAccounts = computed(() => new Set(props.rows.map((r) => r.bank_account_no).filter(Boolean)).size)
const dateRange = computed(() => {
  const dates = props.rows.map((r) => r.transaction_date).filter(Boolean).sort()
  if (!dates.length) return '—'
  const first = dates[0]
  const last = dates[dates.length - 1]
  return first === last ? dmy(first) : `${dmy(first)} s.d. ${dmy(last)}`
})
const registeredDonors = computed(() => props.rows.filter((r) => r.is_donor_registered === 'T').length)
const newDonors = computed(
  () => props.rows.filter((r) => r.is_donor_registered !== 'T' && r.donor_name_from_desc).length,
)
const defaultDonors = computed(() => props.rows.length - registeredDonors.value - newDonors.value)
// TotalKredit ≠ Σ produk (seharusnya sudah ditolak validasi) — tetap ditandai bila ada.
const mismatchCount = computed(
  () => props.rows.filter((r) => Math.abs((Number(r.amount) || 0) - zmbRowProductsTotal(r)) > 0.005).length,
)

const filteredRows = computed(() => {
  const q = search.value.trim().toLowerCase()
  return props.rows.filter((r) => {
    if (rowFilter.value === 'valid' && !r.is_valid) return false
    if (rowFilter.value === 'invalid' && r.is_valid) return false
    if (!q) return true
    return (
      (r.bank_account_no ?? '').toLowerCase().includes(q) ||
      (r.description ?? '').toLowerCase().includes(q) ||
      (r.reference_no ?? '').toLowerCase().includes(q) ||
      (r.donor_name_from_desc ?? '').toLowerCase().includes(q)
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

function donorBadge(r: ZmbRow): { label: string; cls: string } {
  if (r.is_donor_registered === 'T') return { label: 'Terdaftar', cls: 'bg-primary/10 text-primary' }
  if (r.donor_name_from_desc) return { label: 'Baru (Auto)', cls: 'bg-warning/10 text-warning' }
  return { label: 'Default', cls: 'bg-surface-muted text-secondary' }
}
</script>

<template>
  <div class="space-y-4">
    <Alert
      v-if="summary.total_invalid > 0"
      variant="destructive"
      :message="`${fmtCount(summary.total_invalid)} dari ${fmtCount(summary.total_record)} baris tidak valid. Data hanya bisa disimpan bila semua baris valid.`"
    />
    <Alert
      v-if="mismatchCount > 0"
      variant="warning"
      :message="`${fmtCount(mismatchCount)} baris: nominal (TotalKredit) tidak sama dengan jumlah kolom produk.`"
    />

    <!-- Info batch -->
    <section data-testid="upload-preview-info" class="grid gap-3 rounded-xl border border-border bg-surface p-4 sm:grid-cols-2 lg:grid-cols-4">
      <div v-if="description" class="sm:col-span-2 lg:col-span-4">
        <div class="text-2xs uppercase tracking-wide text-muted">Keterangan Batch</div>
        <div class="text-sm font-semibold uppercase">{{ description }}</div>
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
        <div class="text-sm font-semibold tabular-nums">
          {{ fmtCount(summary.total_record) }} transaksi · {{ fmtCount(bankAccounts) }} rekening
        </div>
        <div class="text-xs tabular-nums">
          <span class="text-positive">{{ fmtCount(summary.total_valid) }} valid</span>
          <span v-if="summary.total_invalid" class="text-destructive"> · {{ fmtCount(summary.total_invalid) }} invalid</span>
        </div>
      </div>
      <div>
        <div class="text-2xs uppercase tracking-wide text-muted">Donatur</div>
        <div class="text-sm font-semibold tabular-nums">
          {{ fmtCount(registeredDonors) }} terdaftar · {{ fmtCount(newDonors) }} baru
        </div>
        <div class="text-xs text-muted tabular-nums">{{ fmtCount(defaultDonors) }} ke donatur default</div>
      </div>
    </section>

    <!-- Rekap per produk: Nominal + Jumlah Transaksi -->
    <section data-testid="upload-preview-totals" class="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
      <div v-for="p in usedProducts" :key="p.key" class="rounded-lg border border-border bg-surface px-3 py-2">
        <div class="text-2xs font-semibold uppercase tracking-wide text-primary">{{ p.label }}</div>
        <div class="mt-1 whitespace-nowrap text-sm font-semibold tabular-nums">Rp {{ fmt(p.amount) }}</div>
        <div class="text-xs text-muted tabular-nums">{{ fmtCount(p.count) }} transaksi</div>
      </div>
      <div class="col-span-2 rounded-lg border border-primary bg-primary/5 px-3 py-2 md:col-span-1">
        <div class="text-2xs font-semibold uppercase tracking-wide text-primary">Grand Total</div>
        <div class="mt-1 whitespace-nowrap text-base font-bold tabular-nums text-primary">Rp {{ fmt(summary.total_amount) }}</div>
        <div class="text-xs text-muted tabular-nums">{{ fmtCount(summary.total_record) }} transaksi</div>
      </div>
    </section>
    <p v-if="unusedProducts.length" class="-mt-2 text-xs text-muted">
      Produk tanpa nominal di file ini: {{ unusedProducts.map((p) => p.label).join(', ') }}.
    </p>

    <!-- Tabel rincian: toolbar → pagination → tabel -->
    <section>
      <div class="flex flex-wrap items-center gap-3 rounded-t-xl border border-border bg-surface px-3 py-2">
        <div class="relative w-full max-w-xs">
          <Search class="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" aria-hidden="true" />
          <Input v-model.trim="search" placeholder="Cari rekening, keterangan, ref, donatur…" class="pl-8" />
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
        <label v-if="unusedProducts.length" class="ml-auto flex items-center gap-1.5 text-xs text-muted">
          <input v-model="showAllProducts" type="checkbox" class="accent-primary" />
          Tampilkan semua kolom produk
        </label>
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
              <th>No. Rekening</th>
              <th>Tanggal</th>
              <th>Keterangan</th>
              <th>Ref</th>
              <th>Donatur</th>
              <th v-for="p in tableProducts" :key="p.key" class="text-right">{{ p.label }}</th>
              <th class="text-right">Nominal</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="pagedRows.length === 0">
              <td :colspan="8 + tableProducts.length" class="py-8 text-center text-sm text-muted">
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
              <td class="font-mono">{{ r.bank_account_no || '—' }}</td>
              <td class="tabular-nums">{{ r.transaction_date ? dmy(r.transaction_date) : '—' }}</td>
              <td class="max-w-[240px] truncate" :title="r.description">{{ r.description }}</td>
              <td class="font-mono text-xs">{{ r.reference_no || '—' }}</td>
              <td>
                <div class="flex items-center gap-1.5">
                  <span :class="['inline-flex rounded px-1.5 py-px text-2xs font-semibold', donorBadge(r).cls]">
                    {{ donorBadge(r).label }}
                  </span>
                  <span v-if="r.donor_name_from_desc" class="text-xs">{{ r.donor_name_from_desc }}</span>
                </div>
              </td>
              <td v-for="p in tableProducts" :key="p.key" class="text-right tabular-nums">
                <span v-if="zmbProduct(r, p.key)">{{ fmt(zmbProduct(r, p.key)) }}</span>
                <span v-else class="text-muted/60">–</span>
              </td>
              <td class="text-right font-medium tabular-nums">{{ fmt(Number(r.amount) || 0) }}</td>
            </tr>
          </tbody>
          <tfoot>
            <tr class="border-t-2 border-border bg-background font-semibold">
              <td colspan="7" class="text-right text-xs uppercase tracking-wide text-muted">Total file</td>
              <td v-for="p in tableProducts" :key="p.key" class="text-right tabular-nums">{{ fmt(p.amount) }}</td>
              <td class="text-right tabular-nums text-primary">{{ fmt(summary.total_amount) }}</td>
            </tr>
          </tfoot>
        </table>
      </div>
    </section>
  </div>
</template>
