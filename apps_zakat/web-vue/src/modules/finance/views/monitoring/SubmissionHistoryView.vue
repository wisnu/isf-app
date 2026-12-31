<script setup lang="ts">
import { ClipboardList, RefreshCw } from 'lucide-vue-next'
import { onMounted, shallowRef, ref } from 'vue'

import StatusBadge from '@/modules/finance/components/authorization/StatusBadge.vue'
import SubmissionDetailDrawer from '@/modules/finance/components/authorization/SubmissionDetailDrawer.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { api } from '@/shared/api/client'
import { useBreakpoint } from '@/shared/composables/useBreakpoint'
import { useToast } from '@/shared/composables/useToast'
import { dmy, dmyt, todayIso, toIsoDate } from '@/shared/utils/date'
import { needsManualCheck } from '@/types/authorization'
import type { SubmissionRow } from '@/types/authorization'

interface ListResponse {
  rows: SubmissionRow[]
  pagination: { page: number; limit: number; total: number; total_pages: number }
}

// ── Filter state ──────────────────────────────────────────────────────────────

function defaultDateFrom(): string {
  const d = new Date()
  d.setMonth(d.getMonth() - 1)
  return toIsoDate(d)
}

const filterDateFrom = shallowRef(defaultDateFrom())
const filterDateTo = shallowRef(todayIso())
const filterEntityType = shallowRef<string | null>(null)
const filterStatus = shallowRef<string | null>(null)

const entityTypes = [
  { label: 'Semua Jenis', value: null },
  { label: 'Penghimpunan', value: 'penghimpunan' },
  { label: 'Penyaluran', value: 'penyaluran' },
  { label: 'Upload', value: 'upload_penghimpunan' },
  { label: 'Upload ZIS Multi Bank', value: 'zis_multi_bank_upload' },
  { label: 'Hapus ZIS Multi Bank', value: 'zis_multi_bank_delete' },
  { label: 'Upload ZIS Non Rutin', value: 'zis_non_routine_upload' },
  { label: 'Hapus ZIS Non Rutin', value: 'zis_non_routine_delete' },
  { label: 'COA', value: 'coa' },
  // [COA-KAS] entity `kas` dipecah
  { label: 'Kas Besar', value: 'cash_branch' },
  { label: 'Kas Kecil', value: 'petty_cash' },
  { label: 'Bank', value: 'bank' },
  { label: 'Buat Tahun Akuntansi', value: 'accounting_year_create' },
  { label: 'Ubah Hari Akuntansi', value: 'accounting_day_update' },
  { label: 'Tutup Buku', value: 'accounting_close_day' },
  { label: 'BackDate', value: 'accounting_backdate' },
]

const statusOptions = [
  { label: 'Semua Status', value: null },
  { label: 'Pending', value: 'PENDING' },
  { label: 'Diproses', value: 'PROCESSING' },
  { label: 'Diotorisasi', value: 'AUTHORIZED' },
  { label: 'Ditolak', value: 'REJECTED' },
  { label: 'Draft', value: 'DRAFT' },
]

// ── Data ──────────────────────────────────────────────────────────────────────

const toast = useToast()
// HP: tabel diganti kartu (#43), mengikuti pola halaman Otorisasi.
const { isDesktop } = useBreakpoint()
const rows = ref<SubmissionRow[]>([])
const total = shallowRef(0)
const totalPages = shallowRef(1)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const loading = shallowRef(false)
const hasLoaded = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)

async function load() {
  loading.value = true
  errorMsg.value = null
  try {
    const params = new URLSearchParams({
      page: String(page.value),
      page_size: String(pageSize.value),
    })
    if (filterEntityType.value) params.set('entity_type', filterEntityType.value)
    if (filterStatus.value) params.set('status', filterStatus.value)
    if (filterDateFrom.value) params.set('date_from', filterDateFrom.value)
    if (filterDateTo.value) params.set('date_to', filterDateTo.value)

    const res = await api.get<ListResponse>(`/api/finance/monitoring/authorization/my-submissions/?${params}`)
    rows.value = res.rows ?? []
    total.value = res.pagination?.total ?? 0
    totalPages.value = res.pagination?.total_pages ?? 1
    hasLoaded.value = true
  } catch {
    errorMsg.value = 'Gagal memuat riwayat submission'
    rows.value = []
  } finally {
    loading.value = false
  }
}

function goto(p: number) {
  page.value = Math.min(Math.max(1, p), totalPages.value)
  load()
}

function applyFilter() {
  page.value = 1
  load()
}

// ── Payload helpers ───────────────────────────────────────────────────────────

function parsePayload(payload: unknown): Record<string, any> {
  if (typeof payload === 'string') {
    try { return JSON.parse(payload) } catch { return {} }
  }
  return (payload as Record<string, any>) ?? {}
}

function summaryText(row: SubmissionRow): string {
  const p = parsePayload(row.payload)
  switch (row.entity_type) {
    case 'penghimpunan':
    case 'penyaluran':
      return p.donor_name ?? p.description ?? `${(p.items ?? []).length} item`
    case 'bank':
      return p.account_name ?? p.bank_account_no ?? '—'
    case 'coa':
      return p.account_name ?? p.account_code ?? '—'
    case 'kas':
      return p.account_name ?? p.name ?? p.code ?? '—'
    // [COA-KAS]
    case 'cash_branch':
    case 'petty_cash':
      return p.account_name ?? p.account_no ?? '—'
    case 'upload_penghimpunan':
      return p.filename ?? `${p.total_rows ?? p._list_summary?.total_rows ?? 0} baris`
    case 'zis_multi_bank_upload':
      return p.description ?? p.filename ?? `${p.total_rows ?? p._list_summary?.total_rows ?? 0} baris`
    case 'zis_multi_bank_delete':
      return `Hapus Batch #${p.batch_id ?? '—'}${p.filename ? ` (${p.filename})` : ''}`
    case 'zis_non_routine_upload':
      return p.description ?? p.filename ?? `${p.total_rows ?? p._list_summary?.total_rows ?? 0} baris`
    case 'zis_non_routine_delete':
      return `Hapus Batch #${p.batch_id ?? '—'}${p.filename ? ` (${p.filename})` : ''}`
    case 'accounting_year_create':
      return `Buat tahun ${p.year ?? '—'}`
    case 'accounting_day_update':
      return `${p.date ? dmy(String(p.date)) : '—'} → ${p.is_workday ? 'Hari kerja' : 'Libur'}`
    case 'accounting_close_day':
      return `Tutup buku s.d. ${p.process_date ? dmy(String(p.process_date)) : '—'}`
    case 'accounting_backdate':
      return `BackDate ke ${p.process_date ? dmy(String(p.process_date)) : '—'}`
    default:
      return p.description ?? p.filename ?? p.period_name ?? '—'
  }
}

function actionBadge(row: SubmissionRow): { text: string; cls: string } | null {
  const p = parsePayload(row.payload)
  if (!p.action) return null
  const a = String(p.action).toUpperCase()
  const cls = a === 'CREATE' ? 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'
            : a === 'DELETE' ? 'bg-red-100 dark:bg-red-500/20 text-red-700 dark:text-red-300'
            : a === 'EDIT'   ? 'bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300'
            : 'bg-surface-muted text-secondary'
  return { text: a, cls }
}

// ── Detail drawer ─────────────────────────────────────────────────────────────

const drawerOpen = ref(false)
const drawerRow = ref<SubmissionRow | null>(null)

let detailRequest = 0

async function openDetail(row: SubmissionRow) {
  const request = ++detailRequest
  try {
    const detail = await api.get<SubmissionRow>(`/api/finance/monitoring/authorization/my-submissions/${row.id}`)
    if (request !== detailRequest) return
    drawerRow.value = detail
    drawerOpen.value = true
  } catch {
    if (request === detailRequest) toast.error('Gagal memuat detail')
  }
}

function onDrawerClose() {
  detailRequest++
  drawerOpen.value = false
  drawerRow.value = null
}

onMounted(load)
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Riwayat Submission" subtitle="Daftar submission yang pernah Anda kirim">
      <template #actions>
        <Button variant="outline" size="sm" data-guide="submission-history.refresh" class="gap-1.5 h-8 text-xs" :disabled="loading" @click="load()">
          <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': loading }" />
          Refresh
        </Button>
      </template>
    </PageHeader>

    <!-- Filter bar -->
    <div data-guide="submission-history.filters" class="flex flex-wrap items-end gap-3 rounded-t border bg-surface px-4 py-3 max-sm:grid max-sm:grid-cols-2">
      <div>
        <label class="mb-1 block text-xs font-medium text-muted">Dari Tanggal</label>
        <DateField v-model="filterDateFrom" />
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium text-muted">Sampai Tanggal</label>
        <DateField v-model="filterDateTo" />
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium text-muted">Jenis Input</label>
        <Select
          size="sm"
          v-model="filterEntityType"
        >
          <option v-for="et in entityTypes" :key="String(et.value)" :value="et.value">
            {{ et.label }}
          </option>
        </Select>
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium text-muted">Status</label>
        <Select
          size="sm"
          v-model="filterStatus"
        >
          <option v-for="s in statusOptions" :key="String(s.value)" :value="s.value">
            {{ s.label }}
          </option>
        </Select>
      </div>
      <button
        type="button"
        data-guide="submission-history.show"
        class="h-9 rounded-lg bg-primary px-4 max-sm:col-span-2 max-sm:h-11 text-sm font-medium text-white hover:bg-primary/90 transition-colors disabled:opacity-50"
        :disabled="loading"
        @click="applyFilter"
      >
        Tampilkan
      </button>
    </div>

    <!-- Count bar -->
    <div data-guide="submission-history.count" class="flex items-center justify-between border-x bg-surface px-4 py-2 flex-wrap gap-x-3 gap-y-2">
      <span class="text-xs text-muted">
        <template v-if="loading">Memuat...</template>
        <template v-else-if="hasLoaded && total > 0">
          {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, total) }} dari {{ total }} submission
        </template>
        <template v-else-if="hasLoaded">Tidak ada submission ditemukan</template>
        <template v-else>Pilih filter lalu klik Tampilkan</template>
      </span>
      <TablePagination
        v-if="hasLoaded"
        :page="page"
        :total-pages="totalPages"
        :total="total"
        :page-size="pageSize"
        :loading="loading"
        unit="submission"
        @prev="goto(page - 1)"
        @next="goto(page + 1)"
        @update:page-size="pageSize = $event; goto(1)"
      />
    </div>

    <!-- Table (desktop) -->
    <div v-if="isDesktop" data-guide="submission-history.table" class="overflow-x-auto rounded-b border">
      <table class="data-table">
        <thead>
          <tr>
            <th>ID</th>
            <th>Jenis</th>
            <th>Operasi</th>
            <th>Ringkasan</th>
            <th>Disubmit</th>
            <th class="text-center">Level</th>
            <th class="text-center">Status</th>
            <th class="col-actions">Aksi</th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="loading && !rows.length">
            <td colspan="8" class="py-8 text-center text-subtle">Memuat...</td>
          </tr>
          <tr v-else-if="hasLoaded && rows.length === 0">
            <td colspan="8" class="py-8 text-center text-subtle">
              Tidak ada submission pada periode ini.
            </td>
          </tr>
          <tr v-else-if="!hasLoaded">
            <td colspan="8" class="py-8 text-center text-subtle italic">
              Pilih filter lalu klik Tampilkan
            </td>
          </tr>
          <tr
            v-for="row in rows"
            :key="row.id"
            class="focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary cursor-pointer"
            tabindex="0" @keydown.enter.self="openDetail(row)" @click="openDetail(row)"
          >
            <td class="font-mono text-subtle">#{{ row.id }}</td>
            <td class="font-medium">{{ row.entity_label ?? row.entity_type }}</td>
            <td>
              <span
                v-if="actionBadge(row)"
                :class="['inline-block rounded px-1.5 py-px text-2xs font-bold uppercase tracking-wide', actionBadge(row)!.cls]"
              >{{ actionBadge(row)!.text }}</span>
              <span v-else class="text-xs text-subtle">—</span>
            </td>
            <td class="text-foreground dark:text-secondary max-w-[220px] truncate">
              {{ summaryText(row) }}
            </td>
            <td class="text-muted">
              {{ row.submitted_at ? dmyt(row.submitted_at) : '—' }}
            </td>
            <td class="text-center text-muted">
              {{ row.level_current }}/{{ row.level_required }}
            </td>
            <td class="text-center">
              <StatusBadge :status="row.status" :manual-check="needsManualCheck(row)" />
            </td>
            <td>
              <button
                class="text-xs font-medium text-primary hover:underline"
                @click.stop="openDetail(row)"
              >
                Lihat Detail
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Kartu (HP) -->
    <div v-else class="space-y-2 rounded-b border bg-surface p-2">
      <p v-if="loading && !rows.length" class="py-8 text-center text-subtle">Memuat...</p>
      <p v-else-if="hasLoaded && !rows.length" class="py-8 text-center text-subtle">
        Tidak ada submission pada periode ini.
      </p>
      <p v-else-if="!hasLoaded" class="py-8 text-center text-subtle italic">Pilih filter lalu klik Tampilkan</p>
      <ul aria-label="Daftar submission" class="space-y-2">
        <li v-for="row in rows" :key="row.id" class="rounded-lg border bg-surface">
          <button type="button" :aria-label="`Lihat Detail submission #${row.id}`"
            class="block w-full min-w-0 space-y-2 rounded-lg p-3 text-left focus-visible:outline-2 focus-visible:outline-primary"
            @click="openDetail(row)">
            <span class="flex min-h-7 items-center justify-between gap-2">
              <span class="min-w-0 break-words text-sm font-semibold">{{ row.entity_label ?? row.entity_type }}</span>
              <StatusBadge class="shrink-0" :status="row.status" :manual-check="needsManualCheck(row)" />
            </span>
            <span class="flex flex-wrap items-center gap-2 text-xs text-secondary">
              <span v-if="actionBadge(row)"
                :class="['inline-block rounded px-1.5 py-px text-2xs font-bold uppercase tracking-wide', actionBadge(row)!.cls]"
              >{{ actionBadge(row)!.text }}</span>
              <span class="font-mono text-subtle">#{{ row.id }}</span>
            </span>
            <span class="block truncate text-xs text-foreground">{{ summaryText(row) }}</span>
            <span class="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span class="text-muted">{{ row.submitted_at ? dmyt(row.submitted_at) : '—' }}</span>
              <span class="text-muted">Level {{ row.level_current }}/{{ row.level_required }}</span>
            </span>
            <span class="block text-right text-xs font-medium text-primary">Lihat Detail</span>
          </button>
        </li>
      </ul>
    </div>

    <!-- Detail drawer (reuse komponen otorisasi, tanpa tombol approve/reject) -->
    <SubmissionDetailDrawer
      :submission="drawerRow"
      :open="drawerOpen"
      :readonly="true"
      @close="onDrawerClose"
      @approved="load(); onDrawerClose()"
      @rejected="load(); onDrawerClose()"
    />
  </div>
</template>
