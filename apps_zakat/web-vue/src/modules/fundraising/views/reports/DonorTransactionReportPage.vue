<script setup lang="ts">
import { shallowRef, watch } from 'vue'

import ReportActions from '@/modules/fundraising/components/ReportActions.vue'
import ReportTable from '@/modules/fundraising/components/ReportTable.vue'
import type { ReportColumn } from '@/modules/fundraising/components/ReportTable.vue'
import { useFundraisingReport } from '@/modules/fundraising/composables/useFundraisingReport'
import { MAX_RANGE_DAYS, validateDateRange } from '@/modules/fundraising/utils/report-validation'
import { api } from '@/shared/api/client'
import DateField from '@/shared/components/DateField.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import { formatNumber } from '@/shared/utils/format'

interface DonorLookup {
  donor_id: number
  donor_no?: string
  donor_name: string
}

const dateFrom = shallowRef<string | null>(null)
const dateTo = shallowRef<string | null>(null)
const donorId = shallowRef<number | string | null>(null)
const donorOptions = shallowRef<{ value: number | string; label: string }[]>([])
const donorLoading = shallowRef(false)

const report = useFundraisingReport({
  path: '/api/fundraising/report/donor-transaction',
  filename: 'TransaksiPerDonatur.xlsx',
  validate: () => validateDateRange(dateFrom.value, dateTo.value, MAX_RANGE_DAYS),
  params: () => ({
    date_from: dateFrom.value,
    date_to: dateTo.value,
    donor_id: donorId.value === null ? null : String(donorId.value),
  }),
})
watch([dateFrom, dateTo, donorId], () => report.reset())

// Lookup donatur: minimal 2 karakter (server limit 20)
async function searchDonors(q: string): Promise<void> {
  const term = q.trim()
  if (term.length < 2) return
  donorLoading.value = true
  try {
    const res = await api.get<DonorLookup[] | { rows: DonorLookup[] }>(
      '/api/fundraising/report/lookup/donors',
      { q: term },
    )
    const list = Array.isArray(res) ? res : res.rows
    donorOptions.value = list.map((d) => ({
      value: d.donor_id,
      label: d.donor_no ? d.donor_no + ' - ' + d.donor_name : d.donor_name,
    }))
  } catch {
    donorOptions.value = []
  } finally {
    donorLoading.value = false
  }
}

const columns: ReportColumn[] = [
  { key: 'donor_no', label: 'No. Donatur' },
  { key: 'donor_name', label: 'Nama Donatur' },
  { key: 'work_identity_number', label: 'NIP/Identitas' },
  { key: 'transaction_date', label: 'Tanggal', type: 'date' },
  { key: 'amount', label: 'Jumlah', type: 'number' },
  { key: 'account_name', label: 'Akun' },
  { key: 'donor_kind', label: 'Jenis Donasi' },
]

function sum(key: string): string {
  return formatNumber(Number(report.summary.value?.[key] ?? 0))
}
</script>

<template>
  <div class="space-y-4">
    <div>
      <h1 class="text-xl font-bold tracking-tight">Laporan Transaksi Per Donatur</h1>
      <p class="text-sm text-muted">Riwayat transaksi donasi per donatur (Rutin / Non Rutin)</p>
    </div>
    <div class="space-y-4 rounded-xl border border-border bg-surface p-4" data-guide="donor-transaction.filters">
      <div class="flex flex-wrap items-end gap-4">
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Tanggal Dari</label>
          <DateField v-model="dateFrom" />
        </div>
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Sampai</label>
          <DateField v-model="dateTo" />
        </div>
        <div class="flex min-w-[18rem] flex-col gap-1">
          <label class="text-xs font-medium text-muted">Donatur (opsional, ketik min. 2 karakter)</label>
          <SearchSelect
            v-model="donorId"
            :options="donorOptions"
            all-label="Semua donatur"
            placeholder="Cari donatur…"
            remote
            :loading="donorLoading"
            @search="searchDonors"
          />
        </div>
      </div>
      <ReportActions :report="report" />
    </div>

    <div v-if="!report.hasLoaded.value" class="rounded-xl border border-border bg-surface/30 p-10 text-center text-sm italic text-muted">Pilih filter lalu klik Tampilkan</div>
    <template v-else>
      <div class="grid gap-3 sm:grid-cols-3">
        <div class="rounded-xl border border-border bg-surface p-3">
          <div class="text-xs text-muted">Total Rutin</div>
          <div class="text-lg font-semibold tabular-nums">{{ sum('total_routine') }}</div>
        </div>
        <div class="rounded-xl border border-border bg-surface p-3">
          <div class="text-xs text-muted">Total Non Rutin</div>
          <div class="text-lg font-semibold tabular-nums">{{ sum('total_non_routine') }}</div>
        </div>
        <div class="rounded-xl border border-border bg-surface p-3">
          <div class="text-xs text-muted">Total</div>
          <div class="text-lg font-semibold tabular-nums">{{ sum('total') }}</div>
        </div>
      </div>
      <ReportTable :report="report" :columns="columns" />
    </template>
  </div>
</template>
