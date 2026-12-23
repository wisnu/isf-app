<script setup lang="ts">
import { ArrowLeft, Search } from 'lucide-vue-next'
import { computed, onBeforeUnmount, shallowRef, watch } from 'vue'

import Button from '@/shared/components/Button.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { dmy } from '@/shared/utils/date'

import { fmtAmount, fmtCount, type GLDetailPayload } from './gl'

// Level 2: detail satu akun, paging di server. Komponen ini presentasional —
// pemuatan data + sinkron URL ada di ReportGeneralLedgerView.
const props = defineProps<{
  data: GLDetailPayload | null
  loading: boolean
  page: number
  pageSize: number
  q: string
  month: string
  months: { value: string; label: string }[]
}>()

const emit = defineEmits<{
  back: []
  'update:page': [number]
  'update:pageSize': [number]
  'update:q': [string]
  'update:month': [string]
}>()

// Input cari lokal + debounce ±400 ms agar tidak memanggil server tiap ketikan.
const searchInput = shallowRef(props.q)
let timer: ReturnType<typeof setTimeout> | null = null
watch(() => props.q, (v) => { if (v !== searchInput.value.trim()) searchInput.value = v })
watch(searchInput, (v) => {
  if (timer) clearTimeout(timer)
  timer = setTimeout(() => { if (v.trim() !== props.q) emit('update:q', v.trim()) }, 400)
})
onBeforeUnmount(() => { if (timer) clearTimeout(timer) })

const total = computed(() => props.data?.total ?? 0)
const totalPages = computed(() => Math.max(1, Math.ceil(total.value / props.pageSize)))
const from = computed(() => (total.value ? (props.page - 1) * props.pageSize + 1 : 0))
const to = computed(() => Math.min(props.page * props.pageSize, total.value))
const acc = computed(() => props.data?.account ?? null)
const filtered = computed(() => !!props.q || !!props.month)
</script>

<template>
  <div class="space-y-3">
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <!-- Header akun (sticky) -->
      <div class="sticky top-0 z-10 bg-surface border-b border-border px-4 py-2.5 space-y-1.5">
        <div class="flex flex-wrap items-center gap-3">
          <Button variant="outline" size="sm" @click="emit('back')">
            <ArrowLeft class="w-3.5 h-3.5" aria-hidden="true" /> Kembali ke ringkasan
          </Button>
          <h2 v-if="acc" class="text-sm font-semibold">{{ acc.account_code }} — {{ acc.account_name }}</h2>
          <div v-else class="h-4 w-56 rounded bg-surface-muted animate-pulse" aria-hidden="true" />
        </div>
        <dl v-if="acc" class="flex flex-wrap gap-x-6 gap-y-1 text-xs text-muted">
          <div>Saldo Awal <dd class="inline tabular-nums text-foreground">{{ fmtAmount(acc.opening_balance) }}</dd></div>
          <div>Debet <dd class="inline tabular-nums text-foreground">{{ fmtAmount(acc.total_debit) }}</dd></div>
          <div>Kredit <dd class="inline tabular-nums text-foreground">{{ fmtAmount(acc.total_credit) }}</dd></div>
          <div>Saldo Akhir <dd class="inline tabular-nums font-semibold text-foreground">{{ fmtAmount(acc.closing_balance) }}</dd></div>
          <div>Jml Trx <dd class="inline tabular-nums text-foreground">{{ fmtCount(acc.row_count) }}</dd></div>
        </dl>
      </div>

      <!-- Toolbar: cari + bulan -->
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-3">
        <div class="relative flex-1 max-w-xs min-w-[12rem]">
          <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" aria-hidden="true" />
          <input
            v-model="searchInput"
            placeholder="Cari no. transaksi / keterangan / sub akun…"
            aria-label="Cari transaksi"
            class="h-9 w-full rounded pl-8 pr-3 text-xs border border-border-strong bg-surface text-foreground
                   focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          />
        </div>
        <label class="flex items-center gap-2 text-xs text-muted">
          Bulan
          <Select
            size="sm"
            :model-value="month"
            aria-label="Filter bulan"
            class="min-w-[10rem]"
            @update:model-value="emit('update:month', String($event ?? ''))"
          >
            <option value="">Semua</option>
            <option v-for="m in months" :key="m.value" :value="m.value">{{ m.label }}</option>
          </Select>
        </label>
      </div>

      <!-- Pagination (di ATAS tabel) -->
      <div class="px-4 py-2 border-b border-border flex flex-wrap items-center justify-between gap-2">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading && !data">Memuat…</template>
          <template v-else-if="total > 0">
            Menampilkan {{ fmtCount(from) }}–{{ fmtCount(to) }} dari {{ fmtCount(total) }} transaksi
            <template v-if="filtered"> (terfilter)</template>
          </template>
          <template v-else>Tidak ada transaksi</template>
        </span>
        <TablePagination
          :page="page"
          :total-pages="totalPages"
          :page-size="pageSize"
          :loading="loading"
          @prev="page > 1 && emit('update:page', page - 1)"
          @next="page < totalPages && emit('update:page', page + 1)"
          @update:page-size="(s: number) => emit('update:pageSize', s)"
        />
      </div>

      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border">
            <tr>
              <th scope="col" class="px-4 py-2 text-left font-medium">Tanggal</th>
              <th scope="col" class="px-4 py-2 text-left font-medium">No. Transaksi</th>
              <th scope="col" class="px-4 py-2 text-left font-medium min-w-[16rem]">Keterangan</th>
              <th scope="col" class="px-4 py-2 text-left font-medium">Sub / Lawan</th>
              <th scope="col" class="px-4 py-2 text-right font-medium">Debet</th>
              <th scope="col" class="px-4 py-2 text-right font-medium">Kredit</th>
              <th scope="col" class="px-4 py-2 text-right font-medium">Saldo</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border" :class="{ 'opacity-60': loading && data }">
            <template v-if="loading && !data">
              <tr v-for="i in 8" :key="i" aria-hidden="true">
                <td v-for="j in 7" :key="j" class="px-4 py-2"><div class="h-3 rounded bg-surface-muted animate-pulse" /></td>
              </tr>
            </template>
            <template v-else-if="data">
              <tr class="bg-surface-muted text-xs italic text-muted">
                <td class="px-4 py-1" colspan="6">Saldo awal halaman</td>
                <td class="px-4 py-1 text-right tabular-nums not-italic font-medium text-foreground">
                  {{ fmtAmount(data.page_opening_balance) }}
                </td>
              </tr>
              <tr v-if="!data.rows.length">
                <td colspan="7" class="px-4 py-8 text-center text-muted text-xs italic">
                  Tidak ada transaksi yang ditemukan.
                </td>
              </tr>
              <tr
                v-for="(r, i) in data.rows"
                :key="`${r.transactionno}-${i}`"
                class="hover:bg-surface-muted transition-colors"
              >
                <td class="px-4 py-1 text-xs whitespace-nowrap tabular-nums">{{ dmy(r.journal_date) }}</td>
                <td class="px-4 py-1 text-xs font-mono whitespace-nowrap">{{ r.transactionno }}</td>
                <td class="px-4 py-1 text-xs whitespace-pre-line">
                  {{ r.description }}
                  <span
                    v-if="r.is_mirror"
                    title="Cermin CPA"
                    class="ml-1 inline-block rounded px-1.5 py-px text-2xs font-semibold bg-surface-muted text-muted align-middle"
                  >Cermin</span>
                </td>
                <td class="px-4 py-1 text-xs text-muted">{{ r.subaccount }}<span v-if="r.lawan"> · {{ r.lawan }}</span></td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ fmtAmount(r.debit) }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ fmtAmount(r.credit) }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums font-medium">{{ fmtAmount(r.running_balance) }}</td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
