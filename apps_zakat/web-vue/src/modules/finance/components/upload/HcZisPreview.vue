<script setup lang="ts">
import { Search } from 'lucide-vue-next'
import { computed, ref, shallowRef, watch } from 'vue'

import Alert from '@/shared/components/Alert.vue'
import Input from '@/shared/components/Input.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { dmy } from '@/shared/utils/date'

import {
  computeHcTotals,
  HC_FUNDS,
  hcAmount,
  hcPostedSummary,
  hcRowTotal,
  type HCZisItem,
} from './hc-zis'

/**
 * Preview Upload ZIS Rutin — dipakai halaman input DAN drawer otorisasi agar inputer &
 * otorisator melihat informasi yang sama. Semua angka dihitung dari `items`.
 */
const props = defineProps<{
  items: HCZisItem[]
  batchPeriodDesc: string
  transactionDate: string
  filename: string
}>()

type RowFilter = 'all' | 'with_amount' | 'zero'
const ROW_FILTERS: { value: RowFilter; label: string }[] = [
  { value: 'all', label: 'Semua' },
  { value: 'with_amount', label: 'Bernominal' },
  { value: 'zero', label: 'Tanpa nominal' },
]

const search = ref('')
const rowFilter = shallowRef<RowFilter>('all')
const page = shallowRef(1)
const pageSize = shallowRef(25)

const idr = new Intl.NumberFormat('id-ID', { maximumFractionDigits: 2 })
const fmt = (n: number) => idr.format(n)
const fmtCount = (n: number) => n.toLocaleString('id-ID')

const totals = computed(() => computeHcTotals(props.items))
const posted = computed(() => hcPostedSummary(props.items))
const donorCount = computed(() => props.items.filter((i) => hcRowTotal(i) !== 0).length)
const skippedCount = computed(() => props.items.length - posted.value.count)
const negativeCount = computed(
  () => props.items.filter((i) => HC_FUNDS.some((f) => hcAmount(i, f.key) < 0)).length,
)
const negativeAmount = computed(() =>
  props.items.reduce((s, i) => s + HC_FUNDS.reduce((a, f) => a + Math.min(0, hcAmount(i, f.key)), 0), 0),
)

const filteredItems = computed(() => {
  const q = search.value.trim().toLowerCase()
  return props.items.filter((i) => {
    const total = hcRowTotal(i)
    if (rowFilter.value === 'with_amount' && total === 0) return false
    if (rowFilter.value === 'zero' && total !== 0) return false
    if (!q) return true
    return (
      (i.employee_number ?? '').toLowerCase().includes(q) ||
      (i.employee_name ?? '').toLowerCase().includes(q) ||
      (i.business_area_code ?? '').toLowerCase().includes(q) ||
      (i.business_area_desc ?? '').toLowerCase().includes(q)
    )
  })
})
const totalPages = computed(() => Math.max(1, Math.ceil(filteredItems.value.length / pageSize.value)))
const pageItems = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return filteredItems.value.slice(start, start + pageSize.value)
})
const rangeFrom = computed(() => (filteredItems.value.length ? (page.value - 1) * pageSize.value + 1 : 0))
const rangeTo = computed(() => Math.min(page.value * pageSize.value, filteredItems.value.length))

watch([search, rowFilter, pageSize, () => props.items], () => {
  page.value = 1
})
</script>

<template>
  <div class="space-y-4">
    <!-- Info batch -->
    <section data-testid="upload-preview-info" class="grid gap-3 rounded-xl border border-border bg-surface p-4 sm:grid-cols-2 lg:grid-cols-4">
      <div>
        <div class="text-2xs uppercase tracking-wide text-muted">Periode</div>
        <div class="text-sm font-semibold">{{ batchPeriodDesc || '—' }}</div>
      </div>
      <div>
        <div class="text-2xs uppercase tracking-wide text-muted">Tanggal Transaksi</div>
        <div class="text-sm font-semibold">{{ transactionDate ? dmy(transactionDate) : '—' }}</div>
      </div>
      <div>
        <div class="text-2xs uppercase tracking-wide text-muted">Nama File</div>
        <div class="truncate text-sm font-semibold" :title="filename">{{ filename || '—' }}</div>
      </div>
      <div>
        <div class="text-2xs uppercase tracking-wide text-muted">Baris Data</div>
        <div class="text-sm font-semibold tabular-nums">
          {{ fmtCount(items.length) }} pegawai · {{ fmtCount(donorCount) }} donatur
        </div>
      </div>
    </section>

    <!-- Rekap per dana: Nominal + Jumlah Donatur -->
    <section data-testid="upload-preview-totals" class="grid grid-cols-2 gap-3 md:grid-cols-4 2xl:grid-cols-8">
      <div
        v-for="f in HC_FUNDS"
        :key="f.key"
        :class="[
          'rounded-lg border px-3 py-2',
          totals[`${f.key}_count`] ? 'border-border bg-surface' : 'border-border/60 bg-surface/50 opacity-70',
        ]"
      >
        <div class="text-2xs font-semibold uppercase tracking-wide text-primary">{{ f.label }}</div>
        <div class="mt-1 whitespace-nowrap text-sm font-semibold tabular-nums">Rp {{ fmt(totals[`${f.key}_amount`]) }}</div>
        <div class="text-xs text-muted tabular-nums">{{ fmtCount(totals[`${f.key}_count`]) }} donatur</div>
        <div v-if="f.key === 'wakaf' && totals.wakaf_count" class="mt-1 text-2xs text-warning">Tidak diposting</div>
      </div>
      <div class="col-span-2 rounded-lg border border-primary bg-primary/5 px-3 py-2">
        <div class="text-2xs font-semibold uppercase tracking-wide text-primary">Grand Total</div>
        <div class="mt-1 whitespace-nowrap text-base font-bold tabular-nums text-primary">Rp {{ fmt(totals.grand_total) }}</div>
        <div class="text-xs text-muted tabular-nums">
          {{ fmtCount(donorCount) }} donatur · diposting Rp {{ fmt(posted.amount) }}
        </div>
      </div>
    </section>

    <Alert v-if="skippedCount > 0 || negativeCount > 0 || totals.wakaf_count > 0" variant="warning">
      <ul class="list-disc space-y-0.5 pl-4 text-xs">
        <li v-if="skippedCount > 0">
          {{ fmtCount(skippedCount) }} dari {{ fmtCount(items.length) }} baris tanpa nominal (atau hanya wakaf)
          tidak diposting; {{ fmtCount(posted.count) }} baris diproses (Rp {{ fmt(posted.amount) }}).
        </li>
        <li v-if="totals.wakaf_count > 0">
          Nominal wakaf Rp {{ fmt(totals.wakaf_amount) }} tercatat di batch tetapi tidak diposting
          (dana wakaf dikelola portal Wakaf).
        </li>
        <li v-if="negativeCount > 0">
          {{ fmtCount(negativeCount) }} baris memiliki nominal negatif (koreksi) total Rp {{ fmt(negativeAmount) }} —
          nominal negatif <strong>tidak diposting</strong> (sama dengan legacy), sehingga total diposting
          Rp {{ fmt(posted.amount) }} berbeda dari Grand Total file Rp {{ fmt(totals.grand_total) }}.
          Periksa baris tsb. (filter "Bernominal", angka merah) sebelum disetujui.
        </li>
      </ul>
    </Alert>

    <!-- Tabel rincian: toolbar → pagination → tabel -->
    <section>
      <div class="flex flex-wrap items-center gap-3 rounded-t-xl border border-border bg-surface px-3 py-2">
        <div class="relative w-full max-w-xs">
          <Search class="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" aria-hidden="true" />
          <Input v-model.trim="search" placeholder="Cari NIP, nama, business area…" class="pl-8" />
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
          </button>
        </div>
      </div>

      <div class="flex flex-wrap items-center justify-between gap-2 border-x border-border bg-surface px-3 py-2">
        <span class="text-xs text-muted tabular-nums">
          Menampilkan {{ fmtCount(rangeFrom) }}–{{ fmtCount(rangeTo) }} dari {{ fmtCount(filteredItems.length) }} baris
        </span>
        <TablePagination
          :page="page"
          :total-pages="totalPages"
          :page-size="pageSize"
          :page-size-options="[25, 50, 100, 250]"
          @prev="page = Math.max(1, page - 1)"
          @next="page = Math.min(totalPages, page + 1)"
          @update:page-size="pageSize = $event"
        />
      </div>

      <div class="overflow-x-auto rounded-b-xl border border-border">
        <table class="data-table">
          <thead>
            <tr>
              <th class="text-right">No</th>
              <th>NIP</th>
              <th>Nama</th>
              <th>Business Area</th>
              <th v-for="f in HC_FUNDS" :key="f.key" class="whitespace-nowrap text-right">{{ f.short }}</th>
              <th class="whitespace-nowrap text-right">Total ZIS</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="pageItems.length === 0">
              <td :colspan="5 + HC_FUNDS.length" class="py-8 text-center text-sm text-muted">
                Tidak ada baris yang cocok dengan pencarian / filter.
              </td>
            </tr>
            <tr v-for="item in pageItems" :key="item.data_no" :class="hcRowTotal(item) === 0 ? 'text-muted' : ''">
              <td class="text-right tabular-nums">{{ item.data_no }}</td>
              <td class="font-mono">{{ item.employee_number }}</td>
              <td class="whitespace-nowrap">{{ item.employee_name }}</td>
              <td class="whitespace-nowrap">
                <span class="font-mono text-xs">{{ item.business_area_code }}</span>
                <span class="ml-1.5 text-xs text-muted">{{ item.business_area_desc }}</span>
              </td>
              <td
                v-for="f in HC_FUNDS"
                :key="f.key"
                :class="['text-right tabular-nums', hcAmount(item, f.key) < 0 ? 'text-destructive' : '']"
              >
                <span v-if="hcAmount(item, f.key) !== 0">{{ fmt(hcAmount(item, f.key)) }}</span>
                <span v-else class="text-muted/60">–</span>
              </td>
              <td class="text-right font-medium tabular-nums">
                <span v-if="hcRowTotal(item) !== 0">{{ fmt(hcRowTotal(item)) }}</span>
                <span v-else class="text-muted/60">–</span>
              </td>
            </tr>
          </tbody>
          <tfoot>
            <tr class="border-t-2 border-border bg-background font-semibold">
              <td colspan="4" class="text-right text-xs uppercase tracking-wide text-muted">Total file</td>
              <td v-for="f in HC_FUNDS" :key="f.key" class="text-right tabular-nums">
                {{ fmt(totals[`${f.key}_amount`]) }}
              </td>
              <td class="text-right tabular-nums text-primary">{{ fmt(totals.grand_total) }}</td>
            </tr>
          </tfoot>
        </table>
      </div>
    </section>
  </div>
</template>
