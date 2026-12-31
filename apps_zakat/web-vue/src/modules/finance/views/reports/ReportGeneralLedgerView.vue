<script setup lang="ts">
import { ChevronDown, Download, Loader2, Search } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import DropdownMenu from '@/shared/components/DropdownMenu.vue'
import DropdownMenuItem from '@/shared/components/DropdownMenuItem.vue'
import Modal from '@/shared/components/Modal.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import Select from '@/shared/components/Select.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { dmy, todayIso } from '@/shared/utils/date'
import { useAuthStore } from '@/app/stores/auth.store'
import { useExportsStore } from '@/app/stores/exports.store'
import GeneralLedgerDetail from '@/modules/finance/components/reports/general-ledger/GeneralLedgerDetail.vue'
import GeneralLedgerSummary from '@/modules/finance/components/reports/general-ledger/GeneralLedgerSummary.vue'
import {
  buildGlQuery,
  CSV_SUGGEST_ROWS,
  estimateExportSeconds,
  fallbackFilename,
  fmtCount,
  formatDuration,
  glKey,
  isIsoDate,
  monthOptions,
  parseGlQuery,
  reportParams,
  summaryKey,
  type GLDetailPayload,
  type GLFilters,
  type GLSummaryPayload,
} from '@/modules/finance/components/reports/general-ledger/gl'

// Buku Besar (#52): Ringkasan per akun → Detail per akun berpaging di server.
//
// State filter hidup di URL query (begin, end, branch, account, page, page_size, q, month,
// idle=0) dan URL adalah sumber kebenaran tampilan: ada `account` → Detail, tidak → Ringkasan.
//
// PENGECUALIAN aturan "laporan tidak auto-load": bila URL sudah memuat filter lengkap
// (begin & end valid) — dari navigasi internal (klik baris, Back browser) atau deep link —
// data dimuat otomatis. Membuka menu tanpa query tetap menampilkan empty state dan baru
// memuat setelah user klik "Tampilkan".

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const toast = useToast()
const exportsStore = useExportsStore()

const canPickBranch = computed(() => auth.user?.branch_access === 'all')
const lockedBranch = computed(() => (canPickBranch.value ? undefined : (auth.user?.primary_branch ?? '')))

interface BranchOption { code: string; name: string }
interface AccountOption { code: string; name: string }

// --- Form filter (lokal; baru berlaku saat "Tampilkan") ---------------------------------
const year = new Date().getFullYear()
const begin = shallowRef<string>(`${year}-01-01`)
const end = shallowRef<string>(todayIso())
const branch = shallowRef<string>(auth.user?.primary_branch ?? '')
const account = shallowRef<string>('')
const hideIdle = shallowRef(false)
const branches = ref<BranchOption[]>([])
const accounts = ref<AccountOption[]>([])
const accountOptions = computed(() => accounts.value.map((a) => ({ value: a.code, label: `${a.code} — ${a.name}` })))

function formFilters(): GLFilters {
  return {
    begin: begin.value,
    end: end.value,
    branch: lockedBranch.value ?? branch.value,
    account: account.value,
    page: 1,
    pageSize: 25,
    q: '',
    month: '',
    hideIdle: hideIdle.value,
  }
}

async function loadBranches() {
  try {
    branches.value = await api.get<BranchOption[]>('/api/finance/report/general-ledger/branches')
    if (!branch.value && branches.value.length && !canPickBranch.value) branch.value = branches.value[0].code
  } catch {
    branches.value = []
  }
}

async function loadAccounts() {
  try {
    const url = branch.value
      ? `/api/finance/report/general-ledger/accounts?branch=${encodeURIComponent(branch.value)}`
      : '/api/finance/report/general-ledger/accounts'
    accounts.value = await api.get<AccountOption[]>(url)
  } catch {
    accounts.value = []
  }
}

function onBranchChange(v: unknown) {
  branch.value = String(v ?? '')
  account.value = ''
  void loadAccounts()
}

// --- Filter yang diterapkan = cermin URL ------------------------------------------------
const applied = computed(() => parseGlQuery(route.query, lockedBranch.value))
const appliedKey = computed(() => (applied.value ? glKey(applied.value) : ''))
const isDetail = computed(() => !!applied.value?.account)
const dirty = computed(() => {
  const a = applied.value
  if (!a) return false
  const f = formFilters()
  return glKey({ ...f, page: a.page, pageSize: a.pageSize, q: a.q, month: a.month }) !== appliedKey.value
})

function navigate(f: GLFilters, mode: 'push' | 'replace') {
  const query = buildGlQuery(f)
  return mode === 'push' ? router.push({ query }) : router.replace({ query })
}

// --- Data + penanganan respons usang (token permintaan) ---------------------------------
const summary = shallowRef<GLSummaryPayload | null>(null)
const summaryLoadedKey = shallowRef('')
const detail = shallowRef<GLDetailPayload | null>(null)
const detailLoadedKey = shallowRef('')
const summaryLoading = shallowRef(false)
const detailLoading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
let summaryToken = 0
let detailToken = 0

function fetchSummary(f: GLFilters): Promise<GLSummaryPayload> {
  const p: Record<string, string | undefined> = {}
  if (f.hideIdle) p.include_idle = 'false'
  return api.get<GLSummaryPayload>(`/api/finance/report/general-ledger/summary?${reportParams(f, p)}`)
}

async function loadSummary(f: GLFilters, force = false) {
  const key = summaryKey(f)
  if (!force && summary.value && summaryLoadedKey.value === key) return
  const token = ++summaryToken
  summaryLoading.value = true
  errorMsg.value = null
  if (summaryLoadedKey.value !== key) summary.value = null
  try {
    const res = await fetchSummary(f)
    if (token !== summaryToken) return
    summary.value = res
    summaryLoadedKey.value = key
  } catch (e) {
    if (token !== summaryToken) return
    summary.value = null
    summaryLoadedKey.value = ''
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat ringkasan Buku Besar'
    toast.error(errorMsg.value)
  } finally {
    if (token === summaryToken) summaryLoading.value = false
  }
}

async function loadDetail(f: GLFilters) {
  const token = ++detailToken
  const base = `${summaryKey(f)}|${f.account}`
  detailLoading.value = true
  errorMsg.value = null
  if (detailLoadedKey.value !== base) detail.value = null
  try {
    const res = await api.get<GLDetailPayload>(
      `/api/finance/report/general-ledger/detail?${reportParams(f, {
        account: f.account,
        page: f.page,
        page_size: f.pageSize,
        q: f.q,
        month: f.month,
      })}`,
    )
    if (token !== detailToken) return
    detail.value = res
    detailLoadedKey.value = base
  } catch (e) {
    if (token !== detailToken) return
    detail.value = null
    detailLoadedKey.value = ''
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat detail akun'
    toast.error(errorMsg.value)
  } finally {
    if (token === detailToken) detailLoading.value = false
  }
}

function load(force = false) {
  const f = applied.value
  if (!f) return
  if (f.account) void loadDetail(f)
  else void loadSummary(f, force)
}

// Sinkron form dari URL (deep link / Back) lalu muat. Batalkan hasil usang bila URL kosong.
watch(
  appliedKey,
  () => {
    const f = applied.value
    if (!f) {
      summaryToken++
      detailToken++
      summaryLoading.value = false
      detailLoading.value = false
      summary.value = null
      detail.value = null
      summaryLoadedKey.value = ''
      detailLoadedKey.value = ''
      errorMsg.value = null
      return
    }
    begin.value = f.begin
    end.value = f.end
    hideIdle.value = f.hideIdle
    account.value = f.account
    if (canPickBranch.value && branch.value !== f.branch) {
      branch.value = f.branch
      void loadAccounts()
    }
    load()
  },
  { immediate: true },
)

// --- Aksi filter ------------------------------------------------------------------------
function show() {
  if (!isIsoDate(begin.value) || !isIsoDate(end.value)) {
    toast.error('Tanggal awal dan akhir wajib diisi')
    return
  }
  if (begin.value > end.value) {
    toast.error('Tanggal awal tidak boleh lebih besar dari tanggal akhir')
    return
  }
  const f = formFilters()
  const same = applied.value && glKey(f) === appliedKey.value
  if (same) { load(true); return }
  void navigate(f, 'push')
}

function openAccount(code: string) {
  const a = applied.value
  if (!a) return
  void navigate({ ...a, account: code, page: 1, q: '', month: '' }, 'push')
}

function backToSummary() {
  const a = applied.value
  if (!a) return
  void navigate({ ...a, account: '', page: 1, q: '', month: '' }, 'push')
}

function patchDetail(patch: Partial<GLFilters>) {
  const a = applied.value
  if (!a) return
  void navigate({ ...a, page: 1, ...patch }, 'replace')
}

const months = computed(() => (applied.value ? monthOptions(applied.value.begin, applied.value.end) : []))

// --- Export -----------------------------------------------------------------------------
const EXPORT_BASE = '/api/finance/report/general-ledger'
const exporting = shallowRef(false)
const preparing = shallowRef(false)
const queueing = shallowRef(false)
const confirm = ref<{ kind: 'xlsx' | 'csv'; accounts: number; rows: number; filters: GLFilters } | null>(null)

function validFormFilters(): GLFilters | null {
  if (!isIsoDate(begin.value) || !isIsoDate(end.value) || begin.value > end.value) {
    toast.error('Isi tanggal awal dan akhir dengan benar sebelum export')
    return null
  }
  return formFilters()
}

async function runExport(f: GLFilters, kind: 'xlsx' | 'csv', opts: { scope?: 'detail' | 'summary'; account?: string }) {
  exporting.value = true
  try {
    const extra: Record<string, string | undefined> = {}
    if (kind === 'xlsx') extra.scope = opts.scope ?? 'detail'
    if (opts.account) extra.account = opts.account
    const name = fallbackFilename(f, { account: opts.account, summary: opts.scope === 'summary', ext: kind })
    // Nama file final dari Content-Disposition server; `name` hanya fallback.
    await api.downloadBlob(`${EXPORT_BASE}/export.${kind}`, name, reportParams(f, extra))
    toast.success('Export selesai, file diunduh')
  } catch (e) {
    toast.error(e instanceof ApiError ? `Export gagal: ${e.message}` : 'Export gagal')
  } finally {
    exporting.value = false
  }
}

function exportSummary() {
  const f = validFormFilters()
  if (f) void runExport(f, 'xlsx', { scope: 'summary' })
}

function exportCurrentAccount() {
  const a = applied.value
  if (a?.account) void runExport(a, 'xlsx', { scope: 'detail', account: a.account })
}

// Export detail lengkap: butuh jumlah baris → pakai ringkasan (cache bila filter sama).
async function prepareFullExport(kind: 'xlsx' | 'csv') {
  const f = validFormFilters()
  if (!f) return
  preparing.value = true
  try {
    let s = summary.value && summaryLoadedKey.value === summaryKey(f) ? summary.value : null
    if (!s) s = await fetchSummary(f)
    if (!s.totals.row_count) {
      toast.warning('Tidak ada transaksi pada periode dan cabang ini')
      return
    }
    confirm.value = { kind, accounts: s.totals.account_count, rows: s.totals.row_count, filters: f }
  } catch (e) {
    toast.error(e instanceof ApiError ? `Gagal menyiapkan export: ${e.message}` : 'Gagal menyiapkan export')
  } finally {
    preparing.value = false
  }
}

// Detail lengkap = job di belakang layar (#52 Fase 2); hasilnya muncul di menu Unduhan.
async function confirmExport() {
  const c = confirm.value
  if (!c) return
  queueing.value = true
  try {
    const params: Record<string, string> = { begin: c.filters.begin, end: c.filters.end }
    if (c.filters.branch) params.branch = c.filters.branch
    if (c.kind === 'xlsx') params.scope = 'detail'
    await exportsStore.create({ report: 'general_ledger', format: c.kind, params })
    confirm.value = null
    toast.success('Export diproses di belakang layar. Anda akan diberi tahu saat siap (menu Unduhan).')
  } catch (e) {
    if (e instanceof ApiError && e.status === 429) {
      toast.error(`Maksimal ${exportsStore.config.max_active_per_user} export berjalan bersamaan`)
    } else {
      toast.error(e instanceof ApiError ? `Export gagal dibuat: ${e.message}` : 'Export gagal dibuat')
    }
  } finally {
    queueing.value = false
  }
}

onMounted(async () => {
  await loadBranches()
  await loadAccounts()
})
</script>

<template>
  <div class="space-y-4">
    <div>
      <h1 class="text-xl font-bold tracking-tight">Buku Besar</h1>
      <p class="text-sm text-muted">Ringkasan saldo per akun; klik akun untuk menelusuri mutasi dan saldo berjalan.</p>
    </div>

    <!-- Filter bar -->
    <div class="rounded-xl border border-border bg-surface p-4 flex flex-wrap items-end gap-4" data-guide="general-ledger.filters">
      <div class="flex flex-col gap-1">
        <label class="text-xs font-medium text-muted">Cabang</label>
        <Select
          size="sm"
          :model-value="branch"
          :disabled="!canPickBranch"
          class="min-w-[14rem]"
          aria-label="Cabang"
          @update:model-value="onBranchChange"
        >
          <option v-if="canPickBranch" value="">Konsolidasi (Semua Cabang)</option>
          <option v-for="b in branches" :key="b.code" :value="b.code">{{ b.code }} — {{ b.name }}</option>
        </Select>
      </div>
      <div class="flex flex-col gap-1">
        <label class="text-xs font-medium text-muted">Akun</label>
        <div class="min-w-[20rem]">
          <SearchSelect v-model="account" data-guide="general-ledger.account" :options="accountOptions" all-label="Semua akun" placeholder="Cari no. / nama akun…" />
        </div>
      </div>
      <div class="flex flex-col gap-1">
        <label class="text-xs font-medium text-muted">Tanggal Awal</label>
        <DateField v-model="begin" />
      </div>
      <div class="flex flex-col gap-1">
        <label class="text-xs font-medium text-muted">Tanggal Akhir</label>
        <DateField v-model="end" />
      </div>
      <label class="flex items-center gap-2 h-9 text-xs text-foreground">
        <input v-model="hideIdle" data-guide="general-ledger.hide-idle" type="checkbox" class="accent-primary" />
        Sembunyikan akun tanpa mutasi
      </label>
      <Button size="sm" class="gap-1.5 h-9" data-guide="general-ledger.show" :disabled="summaryLoading || detailLoading" @click="show">
        <Search class="w-4 h-4" :class="{ 'animate-pulse': summaryLoading || detailLoading }" aria-hidden="true" /> Tampilkan
      </Button>

      <DropdownMenu>
        <template #trigger>
          <Button variant="outline" size="sm" class="gap-1.5 h-9" data-guide="general-ledger.export" :disabled="exporting || preparing">
            <Loader2 v-if="exporting || preparing" class="w-4 h-4 animate-spin" aria-hidden="true" />
            <Download v-else class="w-4 h-4" aria-hidden="true" />
            {{ exporting ? 'Mengekspor…' : preparing ? 'Menyiapkan…' : 'Export' }}
            <ChevronDown class="w-3.5 h-3.5" aria-hidden="true" />
          </Button>
        </template>
        <DropdownMenuItem @select="exportSummary">Ringkasan (.xlsx)</DropdownMenuItem>
        <DropdownMenuItem v-if="isDetail" @select="exportCurrentAccount">Detail akun ini (.xlsx)</DropdownMenuItem>
        <DropdownMenuItem @select="prepareFullExport('xlsx')">Detail lengkap (.xlsx)</DropdownMenuItem>
        <DropdownMenuItem @select="prepareFullExport('csv')">Detail lengkap (.csv)</DropdownMenuItem>
      </DropdownMenu>

      <p v-if="dirty" class="basis-full text-xs text-muted">Filter diubah — klik "Tampilkan" untuk menerapkan.</p>
    </div>

    <Alert v-if="errorMsg" variant="destructive" class="text-sm">{{ errorMsg }}</Alert>

    <div
      v-if="!applied"
      data-guide="general-ledger.result"
      class="rounded-xl border border-border bg-surface p-10 text-center text-sm text-muted italic"
    >
      Atur filter lalu klik "Tampilkan". Export dapat dipakai langsung tanpa menampilkan laporan.
    </div>

    <GeneralLedgerDetail
      v-else-if="isDetail"
      :data="detail"
      :loading="detailLoading"
      :page="applied.page"
      :page-size="applied.pageSize"
      :q="applied.q"
      :month="applied.month"
      :months="months"
      @back="backToSummary"
      @update:page="(p) => patchDetail({ page: p })"
      @update:page-size="(s) => patchDetail({ pageSize: s })"
      @update:q="(q) => patchDetail({ q })"
      @update:month="(m) => patchDetail({ month: m })"
    />

    <GeneralLedgerSummary v-else :data="summary" :loading="summaryLoading" @open="openAccount" />

    <!-- Konfirmasi export besar -->
    <Modal v-if="confirm" title="Export detail lengkap" size="sm" @close="confirm = null">
      <div class="space-y-3 text-sm">
        <p>
          Export <strong class="tabular-nums">{{ fmtCount(confirm.rows) }}</strong> transaksi dari
          <strong class="tabular-nums">{{ fmtCount(confirm.accounts) }}</strong> akun
          <span v-if="confirm.kind === 'xlsx'">(.xlsx)</span><span v-else>(.csv)</span>,
          periode {{ dmy(confirm.filters.begin) }} s/d {{ dmy(confirm.filters.end) }}.
        </p>
        <p class="text-muted">
          Perkiraan waktu ±{{ formatDuration(estimateExportSeconds(confirm.rows, confirm.kind)) }}. Export diproses di
          belakang layar; Anda akan diberi tahu saat siap (lihat menu Unduhan) dan dapat berpindah halaman.
          File tersimpan {{ exportsStore.config.retention_hours }} jam.
        </p>
        <Alert v-if="confirm.kind === 'xlsx' && confirm.rows > CSV_SUGGEST_ROWS" variant="default" class="text-xs">
          Data besar: format CSV lebih cepat dan lebih ringan untuk dibuka di aplikasi pivot.
        </Alert>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" :disabled="queueing" @click="confirm = null">Batal</Button>
          <Button size="sm" :disabled="queueing" @click="confirmExport">
            <Loader2 v-if="queueing" class="w-4 h-4 animate-spin" aria-hidden="true" />
            Proses di belakang layar
          </Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
