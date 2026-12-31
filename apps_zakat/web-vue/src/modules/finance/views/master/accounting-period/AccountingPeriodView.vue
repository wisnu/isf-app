<script setup lang="ts">
// Periode Akuntansi (tahap 1 lihat saja; tahap 2 Buat Tahun + Ubah Hari lewat maker-checker). Legacy: Parameter → Periode Akuntansi
// (AccountingYear_query → AccountingPeriode → AccountingDay). Status O=Buka, A=Aktif, C=Tutup.
import { AlertTriangle, CalendarCheck2, Plus, RefreshCw } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import CreateYearModal, { type NextYearInfo } from './CreateYearModal.vue'
import EditDayModal, { type EditableDay } from './EditDayModal.vue'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { dmy, todayIso } from '@/shared/utils/date'

// ── Types ─────────────────────────────────────────────────────────────────────

type PeriodStatus = 'O' | 'A' | 'C' | ''

interface ActiveDay {
  active_date: string
  year: string
  period: number
  day: number
}

interface AccountingYear {
  year: string
  description: string
  status: PeriodStatus
  period_count: number
  closed_count: number
}

interface AccountingMonth {
  period: number
  description: string
  status: PeriodStatus
  is_last_period: boolean
  day_count: number
  workday_count: number
  closed_day_count: number
  start_date: string | null
  end_date: string | null
}

interface AccountingDay {
  day: number
  date: string
  description: string
  status: PeriodStatus
  is_workday: boolean
  is_last_day: boolean
}

// ── Status helpers ────────────────────────────────────────────────────────────

const STATUS: Record<string, { label: string; cls: string }> = {
  A: { label: 'Aktif', cls: 'bg-primary/10 text-primary ring-1 ring-primary/30' },
  O: { label: 'Buka', cls: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300' },
  C: { label: 'Tutup', cls: 'bg-surface-muted text-muted' },
}
const statusOf = (s: string) => STATUS[s] ?? { label: s || '—', cls: 'bg-surface-muted text-muted' }

const WEEKDAYS = ['Sen', 'Sel', 'Rab', 'Kam', 'Jum', 'Sab', 'Min']

// ── State ─────────────────────────────────────────────────────────────────────

const toast = useToast()
const auth = useAuthStore()

interface PendingItem {
  submission_id: number
  entity_type: 'accounting_year_create' | 'accounting_day_update'
  status: 'PENDING' | 'PROCESSING'
  year: number | null
  date: string | null
  is_workday: boolean | null
}

const nextYear = ref<NextYearInfo | null>(null)
const pending = ref<PendingItem[]>([])
const showCreateYear = shallowRef(false)
const editingDay = ref<EditableDay | null>(null)

// Hanya UX — penegakan sebenarnya di BFF (require_menu + branch_access).
const canCreateYear = computed(() => auth.hasMenu('finance.parameter.accounting_period.create_year'))
const canEditDay = computed(() => auth.hasMenu('finance.parameter.accounting_period.edit_day'))
const pendingYearItem = computed(() => pending.value.find((p) => p.entity_type === 'accounting_year_create') ?? null)
const hasPendingYear = computed(() => pendingYearItem.value !== null || nextYear.value?.pending_submission_id != null)
const pendingDayMap = computed(() => {
  const m = new Map<string, PendingItem>()
  for (const p of pending.value) if (p.entity_type === 'accounting_day_update' && p.date) m.set(p.date, p)
  return m
})
const pendingLabel = (p: PendingItem) => (p.status === 'PROCESSING' ? 'Diproses' : 'Menunggu otorisasi')

/** Sel hari boleh diubah: sub-key ∧ date > active_date ∧ (O ∨ (C ∧ libur)). */
function isDayEditable(d: AccountingDay): boolean {
  if (!canEditDay.value || !active.value) return false
  if (d.date <= active.value.active_date) return false
  return d.status === 'O' || (d.status === 'C' && !d.is_workday)
}
function onDayClick(d: AccountingDay) {
  if (!isDayEditable(d) || pendingDayMap.value.has(d.date)) return
  editingDay.value = { date: d.date, description: d.description, is_workday: d.is_workday }
}
async function onSubmitted() {
  showCreateYear.value = false
  editingDay.value = null
  await loadPending()
}

async function loadPending() {
  if (!canCreateYear.value && !canEditDay.value) {
    pending.value = []
    return
  }
  try {
    pending.value = (await api.get<PendingItem[]>('/api/finance/master/accounting-period/pending')) ?? []
  } catch {
    pending.value = [] // pelengkap saja; kegagalan tidak menghalangi halaman
  }
  if (canCreateYear.value) {
    try {
      nextYear.value = await api.get<NextYearInfo>('/api/finance/master/accounting-period/next-year')
    } catch {
      nextYear.value = null
    }
  }
}

const active = ref<ActiveDay | null>(null)
const years = ref<AccountingYear[]>([])
const loadingYears = shallowRef(false)

const selectedYear = shallowRef<string | null>(null)
const months = ref<AccountingMonth[]>([])
const loadingMonths = shallowRef(false)

const selectedMonth = shallowRef<number | null>(null)
const days = ref<AccountingDay[]>([])
const loadingDays = shallowRef(false)

// ── Derived ───────────────────────────────────────────────────────────────────

const activeMonthLabel = computed(() => {
  if (!active.value) return ''
  const m = months.value.find((x) => x.period === active.value?.period)
  return selectedYear.value === active.value.year && m ? m.description : `${active.value.period}/${active.value.year}`
})

/** Selisih hari antara tanggal akuntansi aktif dan hari ini (positif = tertinggal). */
const lagDays = computed(() => {
  if (!active.value) return 0
  const a = Date.parse(active.value.active_date)
  const t = Date.parse(todayIso())
  return Math.round((t - a) / 86_400_000)
})

const selectedMonthRow = computed(() => months.value.find((m) => m.period === selectedMonth.value) ?? null)

/** Sel kosong di awal grid kalender (minggu dimulai Senin). */
const leadingBlanks = computed(() => {
  const first = days.value[0]
  if (!first) return 0
  const dow = new Date(`${first.date}T00:00:00`).getDay() // 0 = Minggu
  return (dow + 6) % 7
})

// ── Loaders ───────────────────────────────────────────────────────────────────

async function loadOverview() {
  loadingYears.value = true
  void loadPending()
  try {
    const res = await api.get<{ active: ActiveDay | null; years: AccountingYear[] }>(
      '/api/finance/master/accounting-period/',
    )
    active.value = res.active
    years.value = res.years ?? []
    const keep = years.value.some((y) => y.year === selectedYear.value)
    if (!keep) {
      const initial = active.value?.year ?? years.value.find((y) => y.status !== 'C')?.year ?? years.value[0]?.year
      if (initial) await selectYear(initial)
    } else if (selectedYear.value) {
      await selectYear(selectedYear.value, selectedMonth.value)
    }
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat periode akuntansi')
  } finally {
    loadingYears.value = false
  }
}

async function selectYear(year: string, keepMonth: number | null = null) {
  selectedYear.value = year
  selectedMonth.value = null
  days.value = []
  loadingMonths.value = true
  try {
    const res = await api.get<AccountingMonth[]>(
      `/api/finance/master/accounting-period/years/${year}/periods`,
    )
    months.value = res ?? []
    const initial =
      keepMonth ??
      (active.value?.year === year ? active.value.period : null) ??
      months.value.find((m) => m.status !== 'C')?.period ??
      months.value[0]?.period ??
      null
    if (initial !== null) await selectMonth(initial)
  } catch (e) {
    months.value = []
    toast.error(e instanceof ApiError ? e.message : `Gagal memuat bulan tahun ${year}`)
  } finally {
    loadingMonths.value = false
  }
}

async function selectMonth(period: number) {
  if (!selectedYear.value) return
  selectedMonth.value = period
  loadingDays.value = true
  try {
    const res = await api.get<AccountingDay[]>(
      `/api/finance/master/accounting-period/years/${selectedYear.value}/periods/${period}/days`,
    )
    days.value = res ?? []
  } catch (e) {
    days.value = []
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat hari akuntansi')
  } finally {
    loadingDays.value = false
  }
}

onMounted(loadOverview)
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Periode Akuntansi" subtitle="Tahun, bulan, dan hari akuntansi beserta statusnya">
      <template #actions>
        <Button
          v-if="canCreateYear && nextYear"
          size="sm"
          :disabled="hasPendingYear"
          data-guide="accounting-period.create-year"
          :title="hasPendingYear ? 'Masih ada pengajuan tahun yang menunggu otorisasi' : undefined"
          @click="showCreateYear = true"
        >
          <Plus aria-hidden="true" class="w-3.5 h-3.5" />
          Buat Tahun {{ nextYear.year }}
        </Button>
        <Button size="sm" variant="outline" :disabled="loadingYears" data-guide="accounting-period.refresh" @click="loadOverview">
          <RefreshCw aria-hidden="true" class="w-3.5 h-3.5" :class="loadingYears ? 'animate-spin' : ''" />
          Refresh
        </Button>
      </template>
    </PageHeader>

    <!-- Periode aktif -->
    <div class="rounded-xl border border-border bg-surface px-4 py-3 flex flex-wrap items-center gap-x-6 gap-y-2" data-guide="accounting-period.active">
      <div class="flex items-center gap-3">
        <span class="w-9 h-9 rounded-xl grid place-items-center shrink-0 bg-primary/10 text-primary">
          <CalendarCheck2 class="w-4.5 h-4.5" aria-hidden="true" />
        </span>
        <div>
          <div class="text-xs text-muted">Tanggal akuntansi aktif</div>
          <div class="text-lg font-bold tabular-nums leading-tight">
            <template v-if="loadingYears && !active">—</template>
            <template v-else-if="active">{{ dmy(active.active_date) }}</template>
            <template v-else>Tidak ada</template>
          </div>
        </div>
      </div>
      <div v-if="active" class="text-sm text-muted">
        Periode <span class="font-semibold text-foreground">{{ activeMonthLabel }}</span>
        · Tahun <span class="font-semibold text-foreground">{{ active.year }}</span>
      </div>
    </div>

    <Alert v-if="!loadingYears && !active" variant="destructive">
      <AlertTriangle class="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
      <span>Tidak ada hari akuntansi yang berstatus aktif. Transaksi yang memeriksa periode akan ditolak.</span>
    </Alert>
    <Alert v-else-if="active && lagDays > 1" variant="warning">
      <AlertTriangle class="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
      <span>
        Tanggal akuntansi aktif tertinggal <strong class="tabular-nums">{{ lagDays }} hari</strong> dari hari ini
        ({{ dmy(todayIso()) }}). Penutupan periode belum dijalankan.
      </span>
    </Alert>

    <Alert v-if="pendingYearItem" variant="warning">
      <span>
        Pembuatan tahun akuntansi <strong class="tabular-nums">{{ pendingYearItem.year }}</strong>
        {{ pendingYearItem.status === 'PROCESSING' ? 'sedang diproses.' : 'menunggu otorisasi.' }}
      </span>
    </Alert>

    <div class="grid grid-cols-1 xl:grid-cols-[18rem_minmax(0,1fr)] gap-4 items-start">
      <!-- Tahun -->
      <section class="rounded-xl border border-border bg-surface overflow-hidden" aria-label="Tahun akuntansi" data-guide="accounting-period.years">
        <div class="px-4 py-2 border-b border-border text-xs text-muted tabular-nums">
          <template v-if="loadingYears">Memuat…</template>
          <template v-else>{{ years.length }} tahun akuntansi</template>
        </div>
        <div class="overflow-x-auto max-h-[32rem]">
          <table v-stack-mobile class="data-table">
            <thead>
              <tr>
                <th>Tahun</th>
                <th>Status</th>
                <th class="text-right">Bulan ditutup</th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="!loadingYears && years.length === 0">
                <td colspan="3" class="py-8 text-center text-muted italic">Belum ada tahun akuntansi.</td>
              </tr>
              <tr
                v-for="y in years"
                :key="y.year"
                class="cursor-pointer"
                :class="y.year === selectedYear ? 'bg-primary/5 font-semibold' : ''"
                :aria-selected="y.year === selectedYear"
                tabindex="0"
                @click="selectYear(y.year)"
                @keydown.enter="selectYear(y.year)"
              >
                <td class="tabular-nums">{{ y.year }}</td>
                <td>
                  <span class="inline-block text-2xs font-semibold px-1.5 py-px rounded" :class="statusOf(y.status).cls">
                    {{ statusOf(y.status).label }}
                  </span>
                  <span
                    v-if="pendingYearItem && pendingYearItem.year !== null && String(pendingYearItem.year) === y.year"
                    class="ml-1 inline-block text-2xs font-semibold px-1.5 py-px rounded bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300"
                  >{{ pendingLabel(pendingYearItem) }}</span>
                </td>
                <td class="text-right tabular-nums" :class="y.period_count !== 12 ? 'text-warning' : 'text-muted'">
                  {{ y.closed_count }}/{{ y.period_count }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <div class="space-y-4 min-w-0">
        <!-- Bulan -->
        <section class="rounded-xl border border-border bg-surface overflow-hidden" aria-label="Periode bulan" data-guide="accounting-period.months">
          <div class="px-4 py-2 border-b border-border text-xs text-muted">
            <template v-if="loadingMonths">Memuat…</template>
            <template v-else-if="selectedYear">Periode bulan tahun <span class="font-semibold text-foreground">{{ selectedYear }}</span></template>
            <template v-else>Pilih tahun</template>
          </div>
          <div class="overflow-x-auto">
            <table v-stack-mobile class="data-table">
              <thead>
                <tr>
                  <th class="w-12 text-right">#</th>
                  <th>Bulan</th>
                  <th>Rentang tanggal</th>
                  <th class="text-right">Hari kerja</th>
                  <th class="text-right">Hari ditutup</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                <tr v-if="!loadingMonths && selectedYear && months.length === 0">
                  <td colspan="6" class="py-8 text-center text-muted italic">Tahun ini belum memiliki periode bulan.</td>
                </tr>
                <tr
                  v-for="m in months"
                  :key="m.period"
                  class="cursor-pointer"
                  :class="m.period === selectedMonth ? 'bg-primary/5 font-semibold' : ''"
                  :aria-selected="m.period === selectedMonth"
                  tabindex="0"
                  @click="selectMonth(m.period)"
                  @keydown.enter="selectMonth(m.period)"
                >
                  <td class="text-right tabular-nums text-muted">{{ m.period }}</td>
                  <td>
                    {{ m.description }}
                    <span v-if="m.is_last_period" class="ml-1 text-2xs font-medium text-muted">(akhir tahun)</span>
                  </td>
                  <td class="tabular-nums text-muted">
                    <template v-if="m.start_date">{{ dmy(m.start_date) }} – {{ dmy(m.end_date) }}</template>
                    <template v-else>—</template>
                  </td>
                  <td class="text-right tabular-nums">{{ m.workday_count }}/{{ m.day_count }}</td>
                  <td class="text-right tabular-nums">{{ m.closed_day_count }}</td>
                  <td>
                    <span class="inline-block text-2xs font-semibold px-1.5 py-px rounded" :class="statusOf(m.status).cls">
                      {{ statusOf(m.status).label }}
                    </span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <!-- Hari (kalender) -->
        <section v-if="selectedMonth !== null" class="rounded-xl border border-border bg-surface" aria-label="Hari akuntansi" data-guide="accounting-period.days">
          <div class="px-4 py-2 border-b border-border flex flex-wrap items-center justify-between gap-2">
            <span class="text-xs text-muted">
              Hari akuntansi <span class="font-semibold text-foreground">{{ selectedMonthRow?.description }}</span>
            </span>
            <div class="flex flex-wrap items-center gap-3 text-2xs text-muted">
              <span class="flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-sm bg-primary" />Aktif</span>
              <span class="flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-sm bg-emerald-500/70" />Buka</span>
              <span class="flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-sm bg-border" />Tutup</span>
              <span class="flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-sm border border-dashed border-border-strong" />Libur</span>
            </div>
          </div>
          <div class="p-3">
            <div v-if="loadingDays" class="py-6 text-center text-sm text-muted">Memuat…</div>
            <div v-else-if="days.length === 0" class="py-6 text-center text-sm text-muted italic">
              Bulan ini belum memiliki hari akuntansi.
            </div>
            <div v-else class="grid grid-cols-7 gap-1.5">
              <div v-for="w in WEEKDAYS" :key="w" class="text-center text-2xs font-semibold uppercase tracking-wide text-muted pb-1">
                {{ w }}
              </div>
              <div v-for="n in leadingBlanks" :key="`b${n}`" aria-hidden="true" />
              <component
                :is="isDayEditable(d) && !pendingDayMap.has(d.date) ? 'button' : 'div'"
                v-for="d in days"
                :key="d.day"
                :type="isDayEditable(d) && !pendingDayMap.has(d.date) ? 'button' : undefined"
                class="rounded-lg px-2 py-1.5 min-h-[3rem] flex flex-col justify-between text-xs border text-left"
                :class="[
                  isDayEditable(d) && !pendingDayMap.has(d.date) ? 'cursor-pointer hover:ring-2 hover:ring-primary/40 focus-visible:ring-2 focus-visible:ring-primary' : '',
                  d.status === 'A'
                    ? 'bg-primary text-primary-foreground border-primary'
                    : d.status === 'C'
                      ? 'bg-surface-muted text-muted border-transparent'
                      : 'bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-900/20 dark:text-emerald-200 dark:border-emerald-800/50',
                  !d.is_workday ? 'border-dashed !border-border-strong' : '',
                ]"
                :title="`${d.description} · ${statusOf(d.status).label}${d.is_workday ? '' : ' · Libur'}`"
                @click="onDayClick(d)"
              >
                <span class="font-bold tabular-nums">{{ d.day }}</span>
                <span class="text-2xs opacity-80">{{ d.is_workday ? statusOf(d.status).label : 'Libur' }}</span>
                <span
                  v-if="pendingDayMap.get(d.date)"
                  class="text-2xs font-semibold px-1 rounded bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300"
                >{{ pendingLabel(pendingDayMap.get(d.date)!) }}</span>
              </component>
            </div>
          </div>
        </section>
      </div>
    </div>

    <CreateYearModal v-if="showCreateYear && nextYear" :info="nextYear" @close="showCreateYear = false" @saved="onSubmitted" />
    <EditDayModal v-if="editingDay" :day="editingDay" @close="editingDay = null" @saved="onSubmitted" />
  </div>
</template>
