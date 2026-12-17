<script setup lang="ts">
import {
  AlertTriangle,
  CheckCircle2,
  CircleDashed,
  Clock,
  List,
  Loader2,
  Upload,
  XCircle,
} from 'lucide-vue-next'
import { computed, shallowRef, watch, type FunctionalComponent } from 'vue'
import { RouterLink } from 'vue-router'

import { useAuthStore } from '@/app/stores/auth.store'
import Card from '@/shared/components/Card.vue'
import CardContent from '@/shared/components/CardContent.vue'
import CardDescription from '@/shared/components/CardDescription.vue'
import CardHeader from '@/shared/components/CardHeader.vue'
import CardTitle from '@/shared/components/CardTitle.vue'
import { dmy } from '@/shared/utils/date'
import { formatIdr, formatIdrShort, formatNumber } from '@/shared/utils/format'

import type { HcMonth, HcMonthStatus, HcStatusData } from './types'

const props = defineProps<{
  data: HcStatusData | null
  loading: boolean
  error: string | null
}>()

defineEmits<{ retry: [] }>()

const auth = useAuthStore()

const MONTH_NAMES = [
  'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
  'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember',
]

/** 'YYYY-MM' → 'Juli 2026' */
function periodLabel(period: string): string {
  const [y, m] = period.split('-')
  return `${MONTH_NAMES[Number(m) - 1] ?? period} ${y}`
}

function monthShort(period: string): string {
  return (MONTH_NAMES[Number(period.slice(5, 7)) - 1] ?? period).slice(0, 3)
}

interface StatusStyle {
  icon: FunctionalComponent
  label: string
  tile: string
  iconClass: string
}

const STATUS: Record<HcMonthStatus, StatusStyle> = {
  uploaded: {
    icon: CheckCircle2,
    label: 'Sudah diupload',
    tile: 'border-positive/40 bg-positive/10',
    iconClass: 'text-positive',
  },
  missing: {
    icon: XCircle,
    label: 'Terlewat',
    tile: 'border-destructive/40 bg-destructive/10',
    iconClass: 'text-destructive',
  },
  due: {
    icon: Clock,
    label: 'Belum diupload',
    tile: 'border-warning/50 bg-warning/10',
    iconClass: 'text-warning',
  },
  upcoming: {
    icon: CircleDashed,
    label: 'Akan datang',
    tile: 'border-border bg-surface-muted',
    iconClass: 'text-muted',
  },
}

// Bulan berjalan menurut jam browser (server menentukan status; ini hanya untuk teks banner).
const currentPeriod = computed(() => {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`
})

const currentMonth = computed<HcMonth | null>(
  () => props.data?.months.find((m) => m.period === currentPeriod.value) ?? null,
)

const banner = computed<{ kind: 'success' | 'warning'; text: string } | null>(() => {
  const cm = currentMonth.value
  if (!cm) return null
  const label = periodLabel(cm.period)
  if (cm.status === 'uploaded') {
    return { kind: 'success', text: `HC ${label} sudah diupload tgl ${dmy(cm.uploaded_at)}` }
  }
  return { kind: 'warning', text: `HC ${label} belum diupload` }
})

/** Total nominal HC setahun (hanya bila server mengirim nominal — user all-branch). */
const yearTotal = computed<{ amount: number; months: number } | null>(() => {
  const withAmount = (props.data?.months ?? []).filter(
    (m) => m.status === 'uploaded' && m.total_amount !== null,
  )
  if (!withAmount.length) return null
  return { amount: withAmount.reduce((sum, m) => sum + (m.total_amount ?? 0), 0), months: withAmount.length }
})

const missingPeriods = computed(() => props.data?.summary.missing_periods ?? [])

const selected = shallowRef<string | null>(null)
const selectedMonth = computed<HcMonth | null>(
  () => props.data?.months.find((m) => m.period === selected.value && m.status === 'uploaded') ?? null,
)

// Ganti tahun/data → pilihan lama dibuang.
watch(
  () => props.data?.year,
  () => {
    selected.value = null
  },
)

function toggle(m: HcMonth) {
  if (m.status !== 'uploaded') return
  selected.value = selected.value === m.period ? null : m.period
}

function tileLabel(m: HcMonth): string {
  const base = `${periodLabel(m.period)}: ${STATUS[m.status].label}`
  if (m.status !== 'uploaded') return base
  const amount = m.total_amount !== null ? `, ${formatIdr(m.total_amount)}` : ''
  return `${base}, ${formatNumber(m.employee_count ?? 0)} karyawan${amount}`
}

function signed(n: number): string {
  return `${n > 0 ? '+' : ''}${formatNumber(n)}`
}

function signedIdr(n: number): string {
  return `${n > 0 ? '+' : ''}${formatIdr(n)}`
}

const canUpload = computed(() => auth.hasMenu('finance.upload.zis_routine'))
const canList = computed(() => auth.hasMenu('finance.upload.zis_routine_list'))

const linkClass =
  'inline-flex h-9 items-center justify-center gap-2 rounded-md border border-border bg-surface px-3 text-sm font-medium text-foreground transition-colors hover:bg-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary'
</script>

<template>
  <Card>
    <CardHeader class="pb-2">
      <div class="flex flex-wrap items-start justify-between gap-2">
        <div>
          <CardTitle>Status Upload HC</CardTitle>
          <CardDescription>Payroll karyawan (ZIS rutin) — satu batch per bulan</CardDescription>
          <p v-if="yearTotal && data" class="mt-2 text-sm text-muted">
            Total HC {{ data.year }}:
            <span class="text-base font-semibold text-foreground tabular-nums">{{ formatIdr(yearTotal.amount) }}</span>
            ({{ yearTotal.months }} bulan)
          </p>
        </div>
        <div v-if="canUpload || canList" class="flex flex-wrap gap-2">
          <RouterLink v-if="canUpload" :to="{ name: 'finance-upload-zis-routine' }" :class="linkClass">
            <Upload class="h-4 w-4" aria-hidden="true" />Upload HC
          </RouterLink>
          <RouterLink v-if="canList" :to="{ name: 'finance-upload-zis-routine-list' }" :class="linkClass">
            <List class="h-4 w-4" aria-hidden="true" />Daftar Upload
          </RouterLink>
        </div>
      </div>
    </CardHeader>
    <CardContent class="space-y-4 p-5 pt-0">
      <div v-if="loading" class="py-8 text-center text-xs text-muted">
        <Loader2 class="mr-1 inline h-4 w-4 animate-spin" aria-hidden="true" />Memuat...
      </div>

      <div v-else-if="error" class="py-6 text-center text-xs">
        <span class="inline-flex items-center gap-1 text-destructive">
          <AlertTriangle class="h-4 w-4" aria-hidden="true" />Gagal memuat status upload HC
        </span>
        <span class="mt-0.5 block text-muted">{{ error }}</span>
        <button
          type="button"
          class="mt-1 rounded text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          @click="$emit('retry')"
        >
          Coba lagi
        </button>
      </div>

      <template v-else-if="data">
        <!-- Banner bulan berjalan + bulan terlewat -->
        <div class="space-y-2" role="status">
          <div
            v-if="banner"
            class="flex items-center gap-2 rounded-md border px-3 py-2 text-sm"
            :class="banner.kind === 'success' ? STATUS.uploaded.tile : STATUS.due.tile"
          >
            <component
              :is="banner.kind === 'success' ? STATUS.uploaded.icon : STATUS.due.icon"
              class="h-4 w-4 shrink-0"
              :class="banner.kind === 'success' ? STATUS.uploaded.iconClass : STATUS.due.iconClass"
              aria-hidden="true"
            />
            <span class="text-foreground">{{ banner.text }}</span>
          </div>
          <div
            v-if="missingPeriods.length"
            class="flex items-start gap-2 rounded-md border px-3 py-2 text-sm"
            :class="STATUS.missing.tile"
          >
            <XCircle class="mt-0.5 h-4 w-4 shrink-0" :class="STATUS.missing.iconClass" aria-hidden="true" />
            <span class="text-foreground">
              Bulan terlewat tahun {{ data.year }}:
              {{ missingPeriods.map(periodLabel).join(', ') }}
            </span>
          </div>
        </div>

        <!-- Grid 12 bulan -->
        <ul class="grid grid-cols-3 gap-2 sm:grid-cols-4 lg:grid-cols-6" aria-label="Status upload HC per bulan">
          <li v-for="m in data.months" :key="m.period">
            <component
              :is="m.status === 'uploaded' ? 'button' : 'div'"
              :type="m.status === 'uploaded' ? 'button' : undefined"
              :aria-pressed="m.status === 'uploaded' ? selected === m.period : undefined"
              :aria-label="tileLabel(m)"
              class="flex h-full w-full flex-col items-start gap-1 rounded-md border px-3 py-2 text-left"
              :class="[
                STATUS[m.status].tile,
                m.status === 'uploaded'
                  ? 'cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary'
                  : '',
                selected === m.period ? 'ring-2 ring-primary' : '',
              ]"
              @click="toggle(m)"
            >
              <span class="flex w-full items-center justify-between text-xs font-medium text-foreground">
                {{ monthShort(m.period) }}
                <component :is="STATUS[m.status].icon" class="h-4 w-4" :class="STATUS[m.status].iconClass" aria-hidden="true" />
              </span>
              <span v-if="m.status === 'uploaded'" class="text-2xs text-muted">
                {{ dmy(m.uploaded_at) }}<br />{{ formatNumber(m.employee_count ?? 0) }} karyawan
              </span>
              <span
                v-if="m.status === 'uploaded' && m.total_amount !== null"
                class="text-xs font-semibold text-foreground tabular-nums"
                :title="formatIdr(m.total_amount)"
              >
                {{ formatIdrShort(m.total_amount) }}
              </span>
              <span v-else class="text-2xs text-muted">{{ STATUS[m.status].label }}</span>
            </component>
          </li>
        </ul>

        <!-- Detail bulan terpilih -->
        <dl v-if="selectedMonth" class="grid grid-cols-2 gap-x-4 gap-y-2 rounded-md border border-border bg-surface-muted p-3 text-sm sm:grid-cols-3">
          <div class="col-span-full text-xs font-semibold text-foreground">
            Detail HC {{ periodLabel(selectedMonth.period) }}
          </div>
          <div>
            <dt class="text-2xs uppercase tracking-widest text-muted">Karyawan</dt>
            <dd class="text-foreground">{{ formatNumber(selectedMonth.employee_count ?? 0) }}</dd>
          </div>
          <div>
            <dt class="text-2xs uppercase tracking-widest text-muted">Donatur baru</dt>
            <dd class="text-foreground">{{ formatNumber(selectedMonth.new_employee_count ?? 0) }}</dd>
          </div>
          <div v-if="selectedMonth.total_amount !== null">
            <dt class="text-2xs uppercase tracking-widest text-muted">Total</dt>
            <dd class="text-foreground">{{ formatIdr(selectedMonth.total_amount) }}</dd>
          </div>
          <div>
            <dt class="text-2xs uppercase tracking-widest text-muted">Tgl transaksi</dt>
            <dd class="text-foreground">{{ dmy(selectedMonth.transaction_date) || '–' }}</dd>
          </div>
          <div>
            <dt class="text-2xs uppercase tracking-widest text-muted">Tgl upload</dt>
            <dd class="text-foreground">{{ dmy(selectedMonth.uploaded_at) || '–' }}</dd>
          </div>
          <div v-if="selectedMonth.uploaded_by">
            <dt class="text-2xs uppercase tracking-widest text-muted">Diupload oleh</dt>
            <dd class="text-foreground">{{ selectedMonth.uploaded_by }}</dd>
          </div>
          <div v-if="selectedMonth.prev_delta">
            <dt class="text-2xs uppercase tracking-widest text-muted">Δ karyawan vs bulan lalu</dt>
            <dd class="text-foreground">
              {{ selectedMonth.prev_delta.employee_count !== null ? signed(selectedMonth.prev_delta.employee_count) : '–' }}
            </dd>
          </div>
          <div v-if="selectedMonth.prev_delta && selectedMonth.prev_delta.total_amount !== null">
            <dt class="text-2xs uppercase tracking-widest text-muted">Δ total vs bulan lalu</dt>
            <dd class="text-foreground">{{ signedIdr(selectedMonth.prev_delta.total_amount) }}</dd>
          </div>
          <div v-if="!selectedMonth.prev_delta" class="col-span-full text-xs text-muted">
            Tidak ada batch bulan sebelumnya sebagai pembanding.
          </div>
        </dl>
      </template>
    </CardContent>
  </Card>
</template>
