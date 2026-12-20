<script setup lang="ts">
import { RefreshCw, ShieldCheck } from 'lucide-vue-next'
import { computed, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'

import Button from '@/shared/components/Button.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import StatusBadge from '@/modules/finance/components/authorization/StatusBadge.vue'
import SubmissionDetailDrawer from '@/modules/finance/components/authorization/SubmissionDetailDrawer.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import Select from '@/shared/components/Select.vue'
import { api } from '@/shared/api/client'
import { dmy, dmyt, todayIso, toIsoDate } from '@/shared/utils/date'
import { useToast } from '@/shared/composables/useToast'
import { useAuthStore } from '@/app/stores/auth.store'
import { canDecideEntity, isActivelyProcessing, needsManualCheck } from '@/types/authorization'
import type { SubmissionRow } from '@/types/authorization'
import { computeHcTotals, hcPostedSummary } from '@/modules/finance/components/upload/hc-zis'
import { computeZmbSummary } from '@/modules/finance/components/upload/zis-multi-bank'
import { computeZnrSummary } from '@/modules/finance/components/upload/zis-non-routine'
import { getBefore } from '@/modules/finance/components/authorization/payload/display'

const toast = useToast()

interface ListResponse {
  rows: SubmissionRow[]
  pagination: { page: number; limit: number; total: number; total_pages: number }
}

const rows = ref<SubmissionRow[]>([])
const total = shallowRef(0)
const totalPages = shallowRef(1)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const loading = shallowRef(false)
const hasLoaded = shallowRef(false)
const selectedIds = ref(new Set<number>())
const filterEntityType = shallowRef<string | null>(null)

function defaultDateFrom(): string {
  const d = new Date()
  d.setMonth(d.getMonth() - 1)
  return toIsoDate(d)
}
const filterDateFrom = shallowRef(defaultDateFrom())
const filterDateTo = shallowRef(todayIso())
const drawerOpen = ref(false)
const drawerSubmission = ref<SubmissionRow | null>(null)
const bulkLoading = shallowRef(false)
const bulkRejectNotes = ref('')
const showBulkRejectInput = ref(false)

const entityTypes = [
  { label: 'Semua', value: null },
  { label: 'Penghimpunan', value: 'penghimpunan' },
  { label: 'Penyaluran', value: 'penyaluran' },
  { label: 'Upload', value: 'upload_penghimpunan' },
  { label: 'Upload ZIS Rutin', value: 'hc_zis_upload' },
  { label: 'Hapus ZIS Rutin', value: 'hc_zis_delete' },
  { label: 'Ubah Tgl ZIS Rutin', value: 'hc_zis_update_date' },
  { label: 'Upload ZIS Multi Bank', value: 'zis_multi_bank_upload' },
  { label: 'Hapus ZIS Multi Bank', value: 'zis_multi_bank_delete' },
  { label: 'Upload ZIS Non Rutin', value: 'zis_non_routine_upload' },
  { label: 'Hapus ZIS Non Rutin', value: 'zis_non_routine_delete' },
  { label: 'COA', value: 'coa' },
  // [COA-KAS] entity `kas` dipecah
  { label: 'Kas Besar', value: 'cash_branch' },
  { label: 'Kas Kecil', value: 'petty_cash' },
  { label: 'Bank', value: 'bank' },
  { label: 'Depresiasi Aset Tetap', value: 'ga_asset_depreciation' },
  { label: 'Mutasi / Penghapusan Aset', value: 'ga_asset_mutation' },
  { label: 'Parameter Penggajian', value: 'hr_payroll_param' },
  { label: 'Slip Gaji', value: 'hr_salary_slip' },
  { label: 'Buat Tahun Akuntansi', value: 'accounting_year_create' },
  { label: 'Ubah Hari Akuntansi', value: 'accounting_day_update' },
  { label: 'Tutup Buku', value: 'accounting_close_day' },
  { label: 'BackDate', value: 'accounting_backdate' },
]

const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0 })
const fmt = (n: number) => idr.format(n)

const PAYMENT_LABEL: Record<string, string> = {
  K: 'Kas Kecil', C: 'Kas Cabang', B: 'Bank', A: 'Aset/GL',
}

type SummaryItem = { label: string; value: string; isAction?: boolean }

function parsePayload(payload: unknown): Record<string, any> {
  if (typeof payload === 'string') {
    try { return JSON.parse(payload) } catch { return {} }
  }
  return (payload as Record<string, any>) ?? {}
}

function rowTotal(row: SubmissionRow & { _parsed?: Record<string, any> }): string {
  const p = row._parsed ?? parsePayload(row.payload)
  // List upload memakai ringkasan server; payload lengkap tetap didukung.
  if (['hc_zis_upload', 'zis_multi_bank_upload', 'zis_non_routine_upload'].includes(row.entity_type)
      && typeof p._list_summary?.total_amount === 'number') {
    return fmt(p._list_summary.total_amount)
  }
  // Upload ZIS: total dihitung dari baris (sama dengan preview di drawer)
  if (row.entity_type === 'hc_zis_upload' && Array.isArray(p.items)) return fmt(computeHcTotals(p.items).grand_total)
  if (row.entity_type === 'zis_multi_bank_upload' && Array.isArray(p.rows)) return fmt(computeZmbSummary(p.rows).total_amount)
  if (row.entity_type === 'zis_non_routine_upload' && Array.isArray(p.rows)) return fmt(computeZnrSummary(p.rows).total_amount)
  // Hapus / ubah tanggal batch HC: total dari snapshot batch server (`_display.before`).
  if (row.entity_type === 'hc_zis_delete' || row.entity_type === 'hc_zis_update_date') {
    const t = Number(getBefore(p)?.total_amount)
    return t > 0 ? fmt(t) : '—'
  }
  const items: any[] = Array.isArray(p.items) ? p.items : []
  // Jurnal transaksi umum: nilai transaksi = total sisi debit (debit + kredit akan terhitung ganda).
  const journal = row.entity_type === 'transaksi_umum'
  const total = items.reduce((s, i) => s + (!journal || i.mutation_type === 'D' ? Number(i.amount) || 0 : 0), 0)
  if (total > 0) return fmt(total)
  // Entity bernominal tunggal di header (uang muka, pengembalian, anggaran, …).
  if (Number(p.amount) > 0) return fmt(Number(p.amount))
  if (typeof p.total_amount === 'number' && p.total_amount > 0) return fmt(p.total_amount)
  if (typeof p.summary?.total_amount === 'number' && p.summary.total_amount > 0) return fmt(p.summary.total_amount)
  if (row.entity_type === 'ga_asset_mutation' && Number(p.init_value) > 0) return fmt(Number(p.init_value))
  return '—'
}

function summaryFor(row: SubmissionRow & { _parsed?: Record<string, any> }): SummaryItem[] {
  const p = row._parsed ?? parsePayload(row.payload)
  const items: (SummaryItem | null)[] = []

  switch (row.entity_type) {
    case 'penghimpunan':
      items.push(
        p.donor_name ? { label: 'Donatur', value: p.donor_name } : null,
        p.payment_type ? { label: 'Bayar', value: PAYMENT_LABEL[p.payment_type] ?? p.payment_type } : null,
        p.items?.length ? { label: 'Item', value: `${p.items.length} produk` } : null,
      )
      break
    case 'penyaluran':
      items.push(
        p.description ? { label: 'Ket', value: p.description } : null,
        p.payment_type ? { label: 'Bayar', value: PAYMENT_LABEL[p.payment_type] ?? p.payment_type } : null,
        p.items?.length ? { label: 'Item', value: `${p.items.length} produk` } : null,
      )
      break
    case 'upload_penghimpunan':
      items.push(
        p.filename ? { label: 'File', value: p.filename } : null,
        (p.total_rows ?? p._list_summary?.total_rows ?? p.rows?.length) != null
          ? { label: 'Baris', value: String(p.total_rows ?? p._list_summary?.total_rows ?? p.rows?.length) }
          : null,
        p.total_amount != null ? { label: 'Total', value: fmt(p.total_amount) } : null,
      )
      break
    case 'hc_zis_upload': {
      const its: any[] = Array.isArray(p.items) ? p.items : []
      const count = p._list_summary?.total_rows ?? its.length
      const posted = p._list_summary?.posted_rows ?? hcPostedSummary(its).count
      items.push(
        p.batch_period_desc ? { label: 'Periode', value: p.batch_period_desc } : null,
        p.tanggal_transaksi ? { label: 'Tgl', value: dmy(p.tanggal_transaksi) } : null,
        count ? { label: 'Baris', value: `${count.toLocaleString('id-ID')} (${posted.toLocaleString('id-ID')} diposting)` } : null,
      )
      break
    }
    case 'hc_zis_delete':
    case 'hc_zis_update_date': {
      const isDelete = row.entity_type === 'hc_zis_delete'
      const before = getBefore(p) ?? {}
      const oldDate = before.transaction_date ?? p.tanggal_lama ?? p.transaction_date
      const rows = Number(before.total_rows)
      items.push(
        { label: 'Aksi', value: isDelete ? 'HAPUS BATCH' : 'UBAH TANGGAL', isAction: true },
        p.batch_id != null ? { label: 'Batch', value: `#${p.batch_id}` } : null,
        p.batch_period_desc ? { label: 'Periode', value: p.batch_period_desc } : null,
        isDelete
          ? (oldDate ? { label: 'Tgl', value: dmy(String(oldDate).slice(0, 10)) } : null)
          : (p.tanggal_baru
              ? { label: 'Tgl', value: `${oldDate ? dmy(String(oldDate).slice(0, 10)) : '—'} → ${dmy(String(p.tanggal_baru).slice(0, 10))}` }
              : null),
        rows > 0 ? { label: 'Baris', value: rows.toLocaleString('id-ID') } : null,
      )
      break
    }
    case 'zis_multi_bank_upload':
      items.push(
        p.filename ? { label: 'File', value: p.filename } : null,
        p.description ? { label: 'Ket', value: p.description } : null,
        (p.total_rows ?? p._list_summary?.total_rows ?? p.rows?.length) != null
          ? { label: 'Baris', value: String(p.total_rows ?? p._list_summary?.total_rows ?? p.rows?.length) }
          : null,
      )
      break
    case 'zis_multi_bank_delete':
      items.push(
        { label: 'Aksi', value: 'HAPUS BATCH', isAction: true },
        p.batch_id != null ? { label: 'Batch', value: `#${p.batch_id}` } : null,
        p.filename ? { label: 'File', value: p.filename } : null,
      )
      break
    case 'zis_non_routine_upload':
      items.push(
        p.filename ? { label: 'File', value: p.filename } : null,
        p.description ? { label: 'Ket', value: p.description } : null,
        (p.total_rows ?? p._list_summary?.total_rows ?? p.rows?.length) != null
          ? { label: 'Baris', value: String(p.total_rows ?? p._list_summary?.total_rows ?? p.rows?.length) }
          : null,
      )
      break
    case 'zis_non_routine_delete':
      items.push(
        { label: 'Aksi', value: 'HAPUS BATCH', isAction: true },
        p.batch_id != null ? { label: 'Batch', value: `#${p.batch_id}` } : null,
        p.filename ? { label: 'File', value: p.filename } : null,
      )
      break
    case 'coa':
      items.push(
        p.action ? { label: 'Aksi', value: String(p.action).toUpperCase(), isAction: true } : null,
        p.account_code ? { label: 'Kode', value: p.account_code } : null,
        p.account_name ? { label: 'Nama', value: p.account_name } : null,
        p.account_type ? { label: 'Tipe', value: p.account_type } : null,
      )
      break
    case 'kas':
      items.push(
        p.action ? { label: 'Aksi', value: String(p.action).toUpperCase(), isAction: true } : null,
        (p.account_name ?? p.name ?? p.code) ? { label: 'Nama', value: p.account_name ?? p.name ?? p.code } : null,
      )
      break
    // [COA-KAS]
    case 'cash_branch':
    case 'petty_cash':
      items.push(
        p.action ? { label: 'Aksi', value: String(p.action).toUpperCase(), isAction: true } : null,
        p.account_no ? { label: 'No. Rekening', value: p.account_no } : null,
        p.account_name ? { label: 'Nama', value: p.account_name } : null,
      )
      break
    // [FUND-OTORISASI] Donatur — hanya nama (field PII lain tampil di drawer detail)
    case 'donor_individual':
    case 'donor_corporate':
      items.push(
        p.action ? { label: 'Aksi', value: String(p.action).toUpperCase(), isAction: true } : null,
        p.donor_name ? { label: 'Nama', value: String(p.donor_name).toUpperCase() } : null,
        p.action === 'update' && p.donor_id ? { label: 'ID Donatur', value: String(p.donor_id) } : null,
      )
      break
    // [FUND-ZISAM] ZIS Account Manager — nama/karyawan + aksi saja
    case 'zisam_internal':
    case 'zisam_external':
      items.push(
        p.action ? { label: 'Aksi', value: String(p.action).toUpperCase(), isAction: true } : null,
        (p.name ?? p.employee_name) ? { label: 'Nama', value: String(p.name ?? p.employee_name).toUpperCase() } : null,
      )
      break
    // [FUND-MIGRATION 009] Target Penghimpunan
    case 'collection_target':
      items.push(
        p.action ? { label: 'Aksi', value: String(p.action).toUpperCase(), isAction: true } : null,
        p.period_year ? { label: 'Tahun', value: String(p.period_year) } : null,
        p.items?.length
          ? {
              label: 'Total',
              value: fmt(p.items.reduce((s: number, i: any) => s + (Number(i.target_amount) || 0), 0)),
            }
          : null,
        p.items?.length ? { label: 'Item', value: `${p.items.length} produk` } : null,
      )
      break
    case 'bank':
      items.push(
        p.action ? { label: 'Aksi', value: String(p.action).toUpperCase(), isAction: true } : null,
        p.account_name ? { label: 'Nama', value: p.account_name } : null,
        p.bank_account_no ? { label: 'No. Rek', value: p.bank_account_no } : null,
        (p.bank_name ?? p.bank_code) ? { label: 'Bank', value: p.bank_name ?? p.bank_code } : null,
      )
      break
    // [GA-ASSET] Depresiasi & Mutasi Aset Tetap
    case 'ga_asset_depreciation':
      items.push(
        { label: 'Aksi', value: 'PROSES', isAction: true },
        p.year ? { label: 'Tahun', value: String(p.year) } : null,
        p.summary?.total_assets != null ? { label: 'Aset', value: `${p.summary.total_assets} aset` } : null,
        p.summary?.total_transactions != null ? { label: 'Item', value: `${p.summary.total_transactions} transaksi` } : null,
      )
      break
    case 'ga_asset_mutation':
      items.push(
        p.action ? { label: 'Aksi', value: String(p.action).toUpperCase(), isAction: true } : null,
        p.register_number ? { label: 'Reg', value: p.register_number } : null,
        p.name ? { label: 'Aset', value: p.name } : null,
        p.status === '2' ? { label: 'Status', value: 'Dihapuskan' } : null,
      )
      break
    // [PERIODE-AKUNTANSI] Buat Tahun & Ubah Hari
    case 'accounting_year_create':
      items.push(
        { label: 'Aksi', value: 'CREATE', isAction: true },
        p.year ? { label: 'Tahun', value: String(p.year) } : null,
        p.summary?.holiday_count != null ? { label: 'Libur', value: `${p.summary.holiday_count} hari` } : null,
      )
      break
    case 'accounting_day_update':
      items.push(
        { label: 'Aksi', value: 'UPDATE', isAction: true },
        p.date ? { label: 'Tanggal', value: dmy(String(p.date)) } : null,
        typeof p.is_workday === 'boolean' ? { label: 'Menjadi', value: p.is_workday ? 'Hari kerja' : 'Libur' } : null,
      )
      break
    // [TUTUP-BUKU]
    case 'accounting_close_day':
      items.push(
        { label: 'Aksi', value: 'TUTUP BUKU', isAction: true },
        p.process_date ? { label: 'Sampai', value: dmy(String(p.process_date)) } : null,
        p.summary?.day_count != null ? { label: 'Hari', value: `${p.summary.day_count} hari` } : null,
      )
      break
    case 'accounting_backdate':
      items.push(
        { label: 'Aksi', value: 'BACKDATE', isAction: true },
        p.process_date ? { label: 'Ke tanggal', value: dmy(String(p.process_date)) } : null,
      )
      break
  }

  return items.filter((x): x is SummaryItem => x !== null)
}

const auth = useAuthStore()

// Hanya PENDING yang bisa diotorisasi/ditolak; PROCESSING tampil sebagai informasi saja.
// Entity bergate (donor/marketer) hanya bisa diputuskan pemegang menu approver-nya (SPVPHP).
function isSelectable(row: SubmissionRow): boolean {
  return row.status === 'PENDING' && canDecideEntity(row.entity_type, auth.menuActions)
}

const selectableRows = computed(() => rows.value.filter(isSelectable))
const selectedRows = computed(() => selectableRows.value.filter(r => selectedIds.value.has(r.id)))
const allSelected = computed(() =>
  selectableRows.value.length > 0 && selectableRows.value.every(r => selectedIds.value.has(r.id))
)
const someSelected = computed(() => selectedIds.value.size > 0 && !allSelected.value)

const parsedRows = computed(() =>
  rows.value.map(r => ({ ...r, _parsed: parsePayload(r.payload) }))
)

const showCount = computed(() => {
  const from = (page.value - 1) * pageSize.value + 1
  const to = Math.min(page.value * pageSize.value, total.value)
  return total.value > 0 ? `Showing ${from}–${to} of ${total.value} submission` : 'Tidak ada submission menunggu atau diproses'
})

function toggleAll() {
  if (allSelected.value) {
    selectedIds.value = new Set()
  } else {
    selectedIds.value = new Set(selectableRows.value.map(r => r.id))
  }
}

function toggleRow(id: number) {
  const row = rows.value.find(r => r.id === id)
  if (!row || !isSelectable(row)) return
  const next = new Set(selectedIds.value)
  next.has(id) ? next.delete(id) : next.add(id)
  selectedIds.value = next
}

function goto(target: number) {
  page.value = Math.min(Math.max(1, target), totalPages.value || 1)
  load()
}

/**
 * `silent` = auto-refresh: pilihan checkbox & input alasan tolak dipertahankan
 * (hanya id yang masih PENDING di halaman ini), agar refresh 5 detik tidak mengganggu.
 */
async function load(opts: { silent?: boolean } = {}) {
  loading.value = true
  if (!opts.silent) {
    selectedIds.value = new Set()
    showBulkRejectInput.value = false
  }
  try {
    const params = new URLSearchParams({
      page: String(page.value),
      page_size: String(pageSize.value),
    })
    if (filterEntityType.value) params.set('entity_type', filterEntityType.value)
    if (filterDateFrom.value) params.set('date_from', filterDateFrom.value)
    if (filterDateTo.value) params.set('date_to', filterDateTo.value)
    const res = await api.get<ListResponse>(`/api/finance/monitoring/authorization/pending/?${params}`)
    rows.value = res.rows
    if (opts.silent && selectedIds.value.size) {
      const stillSelectable = new Set(res.rows.filter(isSelectable).map(r => r.id))
      selectedIds.value = new Set([...selectedIds.value].filter(id => stillSelectable.has(id)))
    }
    total.value = res.pagination.total
    totalPages.value = res.pagination.total_pages
    hasLoaded.value = true
  } catch {
    toast.error('Gagal memuat data')
  } finally {
    loading.value = false
  }
}

onMounted(load)

// Auto-refresh setiap 5s saat ada submission PROCESSING yang masih bisa selesai sendiri.
// Baris PERLU_CEK_MANUAL diabaikan: statusnya hanya berubah lewat recovery manual,
// jadi refresh terus-menerus tidak berguna.
const hasProcessing = computed(() => rows.value.some(isActivelyProcessing))
let refreshTimer: ReturnType<typeof setInterval> | null = null

watch(hasProcessing, (val) => {
  if (val && !refreshTimer) {
    refreshTimer = setInterval(() => {
      if (!loading.value) load({ silent: true })
    }, 5000)
  } else if (!val && refreshTimer) {
    clearInterval(refreshTimer)
    refreshTimer = null
  }
}, { immediate: true })

onUnmounted(() => {
  if (refreshTimer) {
    clearInterval(refreshTimer)
    refreshTimer = null
  }
})

async function openDetail(row: SubmissionRow) {
  try {
    const res = await api.get<SubmissionRow>(`/api/finance/monitoring/authorization/submission/${row.id}`)
    drawerSubmission.value = res
    drawerOpen.value = true
  } catch {
    toast.error('Gagal memuat detail')
  }
}

async function bulkApprove() {
  const ids = selectedRows.value.map(r => r.id)
  if (!ids.length) return
  bulkLoading.value = true
  try {
    const res = await api.post<any[]>('/api/finance/monitoring/authorization/bulk/approve', { ids })
    const failed = res.filter((r: any) => r.error)
    if (failed.length) {
      toast.warning(`${failed.length} submission gagal diotorisasi`)
    } else {
      toast.success(`${ids.length} submission diotorisasi`)
    }
    await load()
  } catch {
    toast.error('Bulk approve gagal')
  } finally {
    bulkLoading.value = false
  }
}

async function bulkReject() {
  if (!bulkRejectNotes.value.trim()) return
  const ids = selectedRows.value.map(r => r.id)
  bulkLoading.value = true
  try {
    await api.post('/api/finance/monitoring/authorization/bulk/reject', { ids, notes: bulkRejectNotes.value })
    toast.warning(`${ids.length} submission ditolak`)
    bulkRejectNotes.value = ''
    await load()
  } catch {
    toast.error('Bulk reject gagal')
  } finally {
    bulkLoading.value = false
  }
}

function onApproved() { drawerOpen.value = false; load() }
function onRejected() { drawerOpen.value = false; load() }
</script>

<template>
  <div class="space-y-0">
    <PageHeader title="Otorisasi" subtitle="Daftar submission menunggu persetujuan atau sedang diproses">
      <template #actions>
        <Button variant="outline" size="sm" class="gap-1.5 h-8 text-xs" :disabled="loading" @click="load()">
          <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': loading }" />
          Refresh
        </Button>
      </template>
    </PageHeader>

    <!-- Toolbar: filter + bulk actions -->
    <div class="flex flex-wrap items-end gap-3 rounded-t border bg-surface px-4 py-3">
      <!-- Tanggal dari -->
      <div>
        <label class="mb-1 block text-xs font-medium text-muted">Dari Tanggal</label>
        <DateField v-model="filterDateFrom" />
      </div>
      <!-- Tanggal sampai -->
      <div>
        <label class="mb-1 block text-xs font-medium text-muted">Sampai Tanggal</label>
        <DateField v-model="filterDateTo" />
      </div>
      <!-- Entity type filter dropdown -->
      <div>
        <label class="mb-1 block text-xs font-medium text-muted">Jenis Input</label>
        <Select
          size="sm"
          v-model="filterEntityType"
          @change="page = 1; load()"
        >
          <option v-for="et in entityTypes" :key="String(et.value)" :value="et.value">
            {{ et.label }}
          </option>
        </Select>
      </div>

      <!-- Bulk actions (contextual — only when rows selected) -->
      <template v-if="selectedRows.length">
        <div class="ml-auto flex flex-wrap items-center gap-2">
          <span class="text-xs font-medium text-muted">{{ selectedRows.length }} dipilih</span>
          <button
            class="rounded border border-green-600 px-3 py-1 text-xs font-medium text-green-700 dark:text-green-300 hover:bg-green-50 dark:hover:bg-green-500/15 transition disabled:opacity-50"
            :disabled="bulkLoading"
            @click="bulkApprove"
          >Otorisasi ({{ selectedRows.length }})</button>
          <button
            class="rounded border border-red-400 px-3 py-1 text-xs font-medium text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 transition"
            @click="showBulkRejectInput = !showBulkRejectInput"
          >Tolak ({{ selectedRows.length }})</button>
          <template v-if="showBulkRejectInput">
            <Input
              size="sm"
              v-model="bulkRejectNotes"
              placeholder="Alasan penolakan"
              class="w-auto"
            />
            <button
              class="rounded border border-red-600 bg-red-600 px-3 py-1 text-xs font-medium text-white hover:bg-red-700 transition disabled:opacity-50"
              :disabled="!bulkRejectNotes.trim() || bulkLoading"
              @click="bulkReject"
            >Konfirmasi</button>
          </template>
        </div>
      </template>
    </div>

    <!-- Pagination TOP -->
    <div class="flex items-center justify-between border-x bg-surface px-4 py-2">
      <span class="text-xs text-muted">
        {{ hasLoaded ? showCount : 'Memuat...' }}
      </span>
      <TablePagination
        v-if="hasLoaded && totalPages > 1"
        :page="page"
        :total-pages="totalPages"
        :total="total"
        :page-size="pageSize"
        @prev="goto(page - 1)"
        @next="goto(page + 1)"
        @update:page-size="pageSize = $event; goto(1)"
      />
    </div>

    <!-- Table -->
    <div class="overflow-x-auto rounded-b border">
      <table class="data-table">
        <thead>
          <tr>
            <th class="w-10">
              <input
                type="checkbox"
                :checked="allSelected"
                :indeterminate="someSelected"
                :disabled="!selectableRows.length"
                class="cursor-pointer rounded border-border-strong disabled:cursor-not-allowed disabled:opacity-40"
                @change="toggleAll"
              />
            </th>
            <th>Jenis</th>
            <th>Inputer</th>
            <th>Cabang</th>
            <th>Disubmit</th>
            <th>Operasi</th>
            <th>Ringkasan</th>
            <th class="text-right">Total</th>
            <th class="text-center">Level</th>
            <th class="text-center">Status</th>
            <th class="col-actions">Aksi</th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="loading && !rows.length">
            <td colspan="11" class="py-8 text-center text-subtle">Memuat...</td>
          </tr>
          <tr v-else-if="hasLoaded && rows.length === 0">
            <td colspan="11" class="py-8 text-center text-subtle">
              Tidak ada submission menunggu atau diproses.
            </td>
          </tr>
          <tr
            v-for="row in parsedRows"
            :key="row.id"
          >
            <td>
              <input
                v-if="isSelectable(row)"
                type="checkbox"
                :checked="selectedIds.has(row.id)"
                class="cursor-pointer rounded border-border-strong"
                @change="toggleRow(row.id)"
              />
              <input
                v-else
                type="checkbox"
                disabled
                class="cursor-not-allowed rounded border-border opacity-40"
                :title="row.status === 'PENDING' ? 'Anda tidak berwenang mengotorisasi jenis submission ini' : needsManualCheck(row) ? 'Perlu cek manual — tidak bisa diotorisasi ulang' : 'Sedang diproses'"
              />
            </td>
            <td class="font-medium">{{ row.entity_label }}</td>
            <td class="text-secondary">{{ row.submitted_by }}</td>
            <td class="text-secondary">{{ row.branch_code }}</td>
            <td>{{ row.submitted_at ? dmyt(row.submitted_at) : '—' }}</td>
            <!-- Kolom Operasi: CREATE / EDIT / DELETE -->
            <td>
              <template v-if="row._parsed.action">
                <span
                  :class="[
                    'inline-block rounded px-1.5 py-px text-2xs font-bold uppercase tracking-wide',
                    row._parsed.action === 'create' ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300' :
                    row._parsed.action === 'delete' ? 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-300' :
                    (row._parsed.action === 'edit' || row._parsed.action === 'update') ? 'bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-300' :
                                                      'bg-surface-muted text-secondary'
                  ]"
                >{{ String(row._parsed.action).toUpperCase() }}</span>
              </template>
              <span v-else class="text-xs text-subtle">—</span>
            </td>
            <!-- Kolom Ringkasan: detail tanpa action -->
            <td>
              <div class="space-y-0.5">
                <div
                  v-for="item in summaryFor(row).filter(i => !i.isAction)"
                  :key="item.label"
                  class="flex items-baseline gap-1 text-xs"
                >
                  <span class="shrink-0 text-subtle">{{ item.label }}:</span>
                  <span class="truncate max-w-[180px] text-foreground dark:text-secondary">{{ item.value }}</span>
                </div>
                <span v-if="!summaryFor(row).filter(i => !i.isAction).length" class="text-xs text-subtle">—</span>
              </div>
            </td>
            <td class="text-right font-medium">{{ rowTotal(row) }}</td>
            <td class="text-center text-muted">
              {{ row.level_current }}/{{ row.level_required }}
            </td>
            <td class="text-center">
              <StatusBadge :status="row.status" :manual-check="needsManualCheck(row)" />
            </td>
            <td>
              <button
                class="text-xs font-medium text-primary hover:underline"
                @click="openDetail(row)"
              >Lihat Detail</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Detail Drawer -->
    <SubmissionDetailDrawer
      :open="drawerOpen"
      :submission="drawerSubmission"
      @close="drawerOpen = false"
      @approved="onApproved"
      @rejected="onRejected"
    />
  </div>
</template>
