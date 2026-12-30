<script setup lang="ts">
// Monitoring Uang Muka — UM yang sudah diserahkan tetapi belum di-LPJ, menurut umur.
//
// PENGECUALIAN aturan "report tidak auto-load" (disetujui user 2026-12-23): halaman ini adalah
// snapshot "hari ini" tanpa filter wajib dan query ringan, sehingga data dimuat di onMounted.
// Tidak ada export. Ganti cabang / "Muat ulang" memuat ulang data.
import { AlertTriangle, CheckCircle2, ClipboardCheck, History, RefreshCw, User } from 'lucide-vue-next'
import { computed, onMounted, shallowRef } from 'vue'
import { useRouter } from 'vue-router'

import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'
import { useAuthStore } from '@/app/stores/auth.store'

type BucketKey = 'd0_30' | 'd31_60' | 'd60_plus'
type TabKey = 'all' | 'follow_up' | BucketKey

interface MonitorItem {
  transaction_item_id: number
  transaction_no: string
  reference_no: string | null
  actual_date: string
  age_days: number
  bucket: BucketKey
  branch_code: string
  account_no: string
  employee_id: string | null
  employee_name: string
  description: string | null
  amount: number
  amount_idr: number
  currency: string | null
}
interface Bucket { key: BucketKey; label: string; count: number; amount: number; percent: number }
interface MonitorData {
  as_of: string
  branch: string | null
  summary: {
    outstanding_count: number
    outstanding_amount: number
    employee_count: number
    follow_up: { count: number; amount: number; employee_count: number }
  }
  buckets: Bucket[]
  items: MonitorItem[]
  truncated: boolean
}
interface EmployeeGroup {
  key: string
  name: string
  branch: string
  items: MonitorItem[]
  total: number
  oldest: number
}
interface BranchOption { code: string; name: string | null }

const auth = useAuthStore()
const router = useRouter()
const toast = useToast()

const isAllAccess = computed(() => auth.user?.branch_access === 'all')
const canLpj = computed(() => auth.hasMenu('finance.transactions.cash_advance_lpj'))
const canHistory = computed(() => auth.hasMenu('finance.inquiry.cash_advance'))

const data = shallowRef<MonitorData | null>(null)
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const branches = shallowRef<BranchOption[]>([])
const branch = shallowRef('')
const tab = shallowRef<TabKey>('all')
const page = shallowRef(1)
const pageSize = shallowRef(25)

const idr = new Intl.NumberFormat('id-ID', { maximumFractionDigits: 0 })
const rp = (n: number | null | undefined) => `Rp ${idr.format(Math.round(n ?? 0))}`

// Warna + ikon + teks (bukan warna saja) per bucket.
const BUCKET_STYLE: Record<BucketKey, { badge: string; bar: string; dot: string }> = {
  d0_30: { badge: 'bg-positive/10 text-positive border-positive/30', bar: 'bg-positive', dot: 'bg-positive' },
  d31_60: { badge: 'bg-warning/10 text-warning border-warning/30', bar: 'bg-warning', dot: 'bg-warning' },
  d60_plus: { badge: 'bg-destructive/10 text-destructive border-destructive/30', bar: 'bg-destructive', dot: 'bg-destructive' },
}

const items = computed(() => data.value?.items ?? [])
const tabs = computed<{ key: TabKey; label: string; count: number }[]>(() => {
  const by = (k: BucketKey) => items.value.filter(i => i.bucket === k).length
  return [
    { key: 'all', label: 'Semua', count: items.value.length },
    { key: 'follow_up', label: '> 30 hari', count: by('d31_60') + by('d60_plus') },
    { key: 'd0_30', label: '0–30', count: by('d0_30') },
    { key: 'd31_60', label: '31–60', count: by('d31_60') },
    { key: 'd60_plus', label: '> 60', count: by('d60_plus') },
  ]
})
const filtered = computed(() => {
  if (tab.value === 'all') return items.value
  if (tab.value === 'follow_up') return items.value.filter(i => i.bucket !== 'd0_30')
  return items.value.filter(i => i.bucket === tab.value)
})
// Unit paginasi = grup karyawan (items sudah terurut nama, tertua dulu).
const groups = computed<EmployeeGroup[]>(() => {
  const map = new Map<string, EmployeeGroup>()
  for (const it of filtered.value) {
    let g = map.get(it.account_no)
    if (!g) {
      g = { key: it.account_no, name: it.employee_name, branch: it.branch_code, items: [], total: 0, oldest: 0 }
      map.set(it.account_no, g)
    }
    g.items.push(it)
    g.total += it.amount_idr
    g.oldest = Math.max(g.oldest, it.age_days)
  }
  return [...map.values()]
})
const totalPages = computed(() => Math.max(1, Math.ceil(groups.value.length / pageSize.value)))
const pagedGroups = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return groups.value.slice(start, start + pageSize.value)
})
const showCount = computed(() => {
  const total = groups.value.length
  if (!total) return '0 karyawan'
  const from = (page.value - 1) * pageSize.value + 1
  const to = Math.min(page.value * pageSize.value, total)
  return `Menampilkan ${from}–${to} dari ${total} karyawan (${filtered.value.length} uang muka)`
})
const branchLabel = computed(() => auth.user?.primary_branch ?? '—')

function setTab(k: TabKey) {
  tab.value = k
  page.value = 1
}

async function loadBranches() {
  if (!isAllAccess.value) return
  try {
    branches.value = await api.get<BranchOption[]>('/api/finance/inquiry/cash-advance-monitor/branches')
  } catch {
    toast.error('Gagal memuat daftar cabang')
  }
}

async function load() {
  loading.value = true
  errorMsg.value = null
  page.value = 1
  try {
    const qs = branch.value ? `?branch=${encodeURIComponent(branch.value)}` : ''
    data.value = await api.get<MonitorData>(`/api/finance/inquiry/cash-advance-monitor${qs}`)
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data monitoring uang muka.'
    toast.error(errorMsg.value)
  } finally {
    loading.value = false
  }
}

function createLpj(it: MonitorItem) {
  void router.push({
    name: 'finance-transactions-cash-advance-lpj-create',
    query: {
      employee_id: it.employee_id ?? '',
      employee_name: it.employee_name,
      ref_transaction_no: it.transaction_no,
    },
  })
}
function viewHistory(it: MonitorItem) {
  void router.push({ name: 'finance-inquiry-cash-advance', query: { account_no: it.account_no } })
}

onMounted(async () => {
  await loadBranches()
  await load()
})
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 class="text-xl font-bold tracking-tight">Monitoring Uang Muka</h1>
        <p class="text-sm text-muted">
          Uang muka yang sudah diserahkan tetapi belum di-LPJ, menurut umur sejak tanggal penyerahan.
          <span v-if="data"> Per {{ dmy(data.as_of) }}.</span>
        </p>
      </div>
      <div data-guide="cash-advance-monitor.branch" class="flex items-center gap-2">
        <div v-if="isAllAccess" class="flex items-center gap-2">
          <label class="text-xs font-medium text-muted" for="cam-branch">Cabang</label>
          <Select id="cam-branch" v-model="branch" size="sm" :disabled="loading" @update:model-value="load">
            <option value="">Semua cabang</option>
            <option v-for="b in branches" :key="b.code" :value="b.code">{{ b.code }} {{ b.name ?? '' }}</option>
          </Select>
        </div>
        <span v-else class="text-xs text-muted">Cabang <strong class="text-foreground">{{ branchLabel }}</strong></span>
        <Button size="sm" variant="outline" data-guide="cash-advance-monitor.refresh" class="gap-1.5 h-9" :disabled="loading" @click="load">
          <RefreshCw class="w-4 h-4" :class="{ 'animate-spin': loading }" aria-hidden="true" />
          Muat ulang
        </Button>
      </div>
    </div>

    <Alert v-if="errorMsg" variant="destructive">
      <span class="flex-1">{{ errorMsg }}</span>
      <Button size="sm" variant="outline" @click="load">Coba lagi</Button>
    </Alert>
    <Alert v-if="data?.truncated" variant="warning">
      Data dipotong pada 5.000 uang muka pertama. Pilih cabang tertentu untuk hasil lengkap.
    </Alert>

    <!-- Loading skeleton -->
    <div v-if="loading && !data" class="space-y-4" aria-busy="true">
      <div class="grid gap-4 lg:grid-cols-[minmax(0,22rem)_1fr]">
        <div class="h-40 rounded-xl bg-surface-muted animate-pulse" />
        <div class="h-40 rounded-xl bg-surface-muted animate-pulse" />
      </div>
      <div class="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        <div v-for="n in 6" :key="n" class="h-32 rounded-lg bg-surface-muted animate-pulse" />
      </div>
    </div>

    <template v-if="data">
      <!-- Ringkasan -->
      <div class="grid gap-4 lg:grid-cols-[minmax(0,22rem)_1fr]">
        <div data-guide="cash-advance-monitor.follow-up" class="rounded-xl bg-slate-800 p-5 text-white">
          <div class="flex items-center gap-2 text-xs font-semibold uppercase tracking-widest text-white/70">
            <AlertTriangle class="w-4 h-4" aria-hidden="true" />
            Perlu ditindaklanjuti
          </div>
          <div class="mt-3 text-3xl font-bold tabular-nums">{{ rp(data.summary.follow_up.amount) }}</div>
          <div class="mt-1 text-sm text-white/80">
            {{ data.summary.follow_up.count }} UM · {{ data.summary.follow_up.employee_count }} karyawan
          </div>
          <div class="mt-3 text-xs text-white/60">umur &gt; 30 hari</div>
          <div class="mt-3 border-t border-white/15 pt-3 text-xs text-white/70">
            Total outstanding {{ rp(data.summary.outstanding_amount) }} ·
            {{ data.summary.outstanding_count }} UM · {{ data.summary.employee_count }} karyawan
          </div>
        </div>

        <div data-guide="cash-advance-monitor.aging" class="rounded-xl border border-border bg-surface p-5">
          <h2 class="text-sm font-semibold">Komposisi umur uang muka</h2>
          <div
            class="mt-3 flex h-3 w-full overflow-hidden rounded-full bg-surface-muted"
            role="img"
            :aria-label="data.buckets.map(b => `${b.label} ${b.percent}%`).join(', ')"
          >
            <div
              v-for="b in data.buckets"
              :key="b.key"
              :class="BUCKET_STYLE[b.key].bar"
              :style="{ width: `${b.percent}%` }"
            />
          </div>
          <ul class="mt-4 space-y-2">
            <li v-for="b in data.buckets" :key="b.key" class="flex items-center gap-2 text-sm">
              <span class="h-2.5 w-2.5 rounded-sm shrink-0" :class="BUCKET_STYLE[b.key].dot" aria-hidden="true" />
              <span class="w-28 font-medium">{{ b.label }}</span>
              <span class="tabular-nums">{{ rp(b.amount) }}</span>
              <span class="text-muted">· {{ b.count }} UM · {{ b.percent }}%</span>
            </li>
          </ul>
        </div>
      </div>

      <!-- Tab -->
      <div data-guide="cash-advance-monitor.tabs" class="flex flex-wrap gap-2" role="tablist" aria-label="Filter umur">
        <button
          v-for="t in tabs"
          :key="t.key"
          role="tab"
          :aria-selected="tab === t.key"
          class="rounded-full border px-3 py-1 text-xs font-medium transition-colors"
          :class="tab === t.key ? 'border-primary bg-primary text-primary-foreground' : 'border-border bg-surface text-muted hover:bg-surface-muted'"
          @click="setTab(t.key)"
        >
          {{ t.label }} <span class="tabular-nums opacity-80">{{ t.count }}</span>
        </button>
      </div>

      <!-- Empty state -->
      <div
        v-if="!groups.length"
        class="flex flex-col items-center gap-2 rounded-xl border border-border bg-surface p-12 text-center text-muted"
      >
        <CheckCircle2 class="w-8 h-8 text-positive" aria-hidden="true" />
        <p>Tidak ada uang muka yang belum di-LPJ</p>
      </div>

      <template v-else>
        <!-- Paginasi di ATAS grid (unit = karyawan) -->
        <div class="flex flex-wrap items-center justify-between gap-2">
          <span class="text-xs text-muted tabular-nums">{{ showCount }}</span>
          <TablePagination
            :page="page"
            :total-pages="totalPages"
            :page-size="pageSize"
            :loading="loading"
            @prev="page--"
            @next="page++"
            @update:page-size="(n: number) => { pageSize = n; page = 1 }"
          />
        </div>

        <section
          v-for="(g, gi) in pagedGroups"
          :data-guide="gi === 0 ? 'cash-advance-monitor.employee' : undefined"
          :key="g.key"
          class="rounded-xl border border-border bg-surface overflow-hidden"
        >
          <header class="flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-border bg-surface-muted px-4 py-2.5 text-sm">
            <span class="flex items-center gap-1.5 font-semibold">
              <User class="w-4 h-4 text-muted" aria-hidden="true" />{{ g.name }}
            </span>
            <span class="text-xs text-muted">{{ g.key }} · cabang {{ g.branch }}</span>
            <span class="text-xs text-muted">{{ g.items.length }} UM</span>
            <span class="font-semibold tabular-nums">{{ rp(g.total) }}</span>
            <span class="text-xs text-muted">tertua {{ g.oldest }} hari</span>
          </header>
          <div class="grid gap-3 p-3 md:grid-cols-2 xl:grid-cols-3">
            <article v-for="it in g.items" :key="it.transaction_item_id" class="rounded-lg border border-border p-3 text-sm">
              <div class="flex items-start justify-between gap-2">
                <span class="font-mono text-xs break-all">{{ it.transaction_no }}</span>
                <span
                  class="shrink-0 rounded-full border px-2 py-0.5 text-xs font-semibold tabular-nums"
                  :class="BUCKET_STYLE[it.bucket].badge"
                >{{ it.age_days }} hari</span>
              </div>
              <div class="mt-2 flex items-baseline justify-between gap-2">
                <span class="text-xs text-muted">{{ dmy(it.actual_date) }}</span>
                <span class="font-semibold tabular-nums">{{ rp(it.amount) }}</span>
              </div>
              <p v-if="it.reference_no || it.description" class="mt-1 line-clamp-2 text-xs text-muted">
                {{ [it.reference_no, it.description].filter(Boolean).join(' · ') }}
              </p>
              <div v-if="canLpj || canHistory" class="mt-3 flex flex-wrap gap-2">
                <Button v-if="canLpj" size="sm" class="gap-1.5" @click="createLpj(it)">
                  <ClipboardCheck class="w-3.5 h-3.5" aria-hidden="true" />Buat LPJ
                </Button>
                <Button v-if="canHistory" size="sm" variant="outline" class="gap-1.5" @click="viewHistory(it)">
                  <History class="w-3.5 h-3.5" aria-hidden="true" />Lihat riwayat
                </Button>
              </div>
            </article>
          </div>
        </section>
      </template>
    </template>
  </div>
</template>
