<script setup lang="ts">
// Tutup Buku & BackDate (legacy: Transaksi → Tutup Buku). Tulis lewat maker-checker (SPVACC mengajukan, ADM mengotorisasi);
// halaman ini menampilkan status, pengajuan yang berjalan, dan riwayat eksekusi.
import { AlertTriangle, CalendarCheck2, History, Lock, RefreshCw, Undo2 } from 'lucide-vue-next'
import { computed, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import BackdateModal from './BackdateModal.vue'
import CloseDayModal from './CloseDayModal.vue'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { dmy, dmyt } from '@/shared/utils/date'

// ── Types (isi `data` endpoint status) ────────────────────────────────────────

interface PendingRun {
  id: number
  status: string
  last_done_date: string | null
  chunks_done: number
  chunks_total: number
}

interface PendingItem {
  submission_id: number
  entity_type: 'accounting_close_day' | 'accounting_backdate'
  status: 'PENDING' | 'PROCESSING'
  process_date: string
  expected_active_date: string
  submitted_by: string
  submitted_at: string | null
  dispatch_error: string | null
  run: PendingRun | null
}

interface RunRow {
  id: number
  action: 'CLOSE' | 'BACKDATE'
  status: string
  from_date: string | null
  process_date: string | null
  last_done_date: string | null
  inputer_id: string | null
  approver_id: string | null
  started_at: string | null
  finished_at: string | null
  error: string | null
}

interface ClosingStatus {
  enabled: boolean
  active_date: string | null
  last_closed_date: string | null
  last_dailybalance_date: string | null
  today: string
  max_process_date: string | null
  next_year_exists: boolean
  pending: PendingItem[]
  runs: RunRow[]
}

// ── Label helpers ─────────────────────────────────────────────────────────────

const ACTION_LABEL: Record<string, string> = { CLOSE: 'Tutup Buku', BACKDATE: 'BackDate' }
const ENTITY_LABEL: Record<string, string> = { accounting_close_day: 'Tutup Buku', accounting_backdate: 'BackDate' }
const RUN_STATUS: Record<string, { label: string; cls: string }> = {
  DONE: { label: 'Selesai', cls: 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300' },
  RUNNING: { label: 'Berjalan', cls: 'bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300' },
  FAILED: { label: 'Gagal', cls: 'bg-red-100 dark:bg-red-500/20 text-red-700 dark:text-red-300' },
}
const runStatus = (s: string) => RUN_STATUS[s] ?? { label: s || '—', cls: 'bg-surface-muted text-muted' }

// ── State ─────────────────────────────────────────────────────────────────────

const toast = useToast()
const auth = useAuthStore()

const status = ref<ClosingStatus | null>(null)
const loading = shallowRef(false)
const loadFailed = shallowRef(false)
const showCloseDay = shallowRef(false)
const showBackdate = shallowRef(false)

// Hanya UX — penegakan sebenarnya di BFF (require_menu + branch_access).
const canCloseDay = computed(() => auth.hasMenu('finance.closing.close_day'))
const canBackdate = computed(() => auth.hasMenu('finance.closing.backdate'))

const enabled = computed(() => status.value?.enabled === true)
const pending = computed(() => status.value?.pending ?? [])
const hasPending = computed(() => pending.value.length > 0)
const hasProcessing = computed(() => pending.value.some((p) => p.status === 'PROCESSING'))
const activeDate = computed(() => status.value?.active_date ?? null)
const lastClosedDate = computed(() => status.value?.last_closed_date ?? null)
const maxProcessDate = computed(() => status.value?.max_process_date ?? null)

const closeDisabledReason = computed(() => {
  if (!enabled.value) return 'Tutup Buku dinonaktifkan di lingkungan ini'
  if (hasPending.value) return 'Masih ada pengajuan yang menunggu otorisasi atau sedang diproses'
  if (!activeDate.value || !maxProcessDate.value) return 'Hari aktif tidak tersedia'
  if (maxProcessDate.value < activeDate.value) return 'Tidak ada hari yang dapat ditutup'
  return undefined
})
const backdateDisabledReason = computed(() => {
  if (!enabled.value) return 'BackDate dinonaktifkan di lingkungan ini'
  if (hasPending.value) return 'Masih ada pengajuan yang menunggu otorisasi atau sedang diproses'
  if (!activeDate.value || !lastClosedDate.value) return 'Hari aktif tidak tersedia'
  return undefined
})

// ── Loader (+ auto-refresh 5 dtk selama ada pengajuan PROCESSING) ─────────────

let refreshTimer: ReturnType<typeof setTimeout> | null = null

function scheduleRefresh() {
  if (refreshTimer) clearTimeout(refreshTimer)
  refreshTimer = null
  if (hasProcessing.value) refreshTimer = setTimeout(() => void load(true), 5000)
}

async function load(silent = false) {
  if (!silent) loading.value = true
  try {
    status.value = await api.get<ClosingStatus>('/api/finance/closing/status')
    loadFailed.value = false
  } catch (e) {
    loadFailed.value = true
    if (!silent) toast.error(e instanceof ApiError ? e.message : 'Gagal memuat status Tutup Buku')
  } finally {
    if (!silent) loading.value = false
    scheduleRefresh()
  }
}

async function onSubmitted() {
  showCloseDay.value = false
  showBackdate.value = false
  await load()
}

onMounted(() => void load())
onBeforeUnmount(() => {
  if (refreshTimer) clearTimeout(refreshTimer)
})
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Tutup Buku" subtitle="Penutupan buku harian dan pembukaan ulang (BackDate) lewat otorisasi">
      <template #actions>
        <Button
          v-if="canCloseDay"
          size="sm"
          :disabled="!!closeDisabledReason"
          :title="closeDisabledReason"
          data-guide="closing.close-day"
          @click="showCloseDay = true"
        >
          <Lock aria-hidden="true" class="w-3.5 h-3.5" />
          Tutup Buku
        </Button>
        <Button
          v-if="canBackdate"
          size="sm"
          variant="outline"
          :disabled="!!backdateDisabledReason"
          :title="backdateDisabledReason"
          data-guide="closing.backdate"
          @click="showBackdate = true"
        >
          <Undo2 aria-hidden="true" class="w-3.5 h-3.5" />
          BackDate
        </Button>
        <Button size="sm" variant="outline" :disabled="loading" data-guide="closing.refresh" @click="load()">
          <RefreshCw aria-hidden="true" class="w-3.5 h-3.5" :class="loading ? 'animate-spin' : ''" />
          Refresh
        </Button>
      </template>
    </PageHeader>

    <Alert v-if="loadFailed && !status" variant="destructive">
      <AlertTriangle class="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
      <span>Status Tutup Buku tidak dapat dimuat. Coba Refresh.</span>
    </Alert>

    <Alert v-if="status && !enabled" variant="warning">
      <AlertTriangle class="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
      <span>
        Tutup Buku dinonaktifkan di lingkungan ini. Proses tutup buku masih dijalankan aplikasi lama.
        Halaman ini hanya menampilkan status.
      </span>
    </Alert>

    <!-- Kartu status -->
    <div class="rounded-xl border border-border bg-surface px-4 py-3 grid grid-cols-1 sm:grid-cols-3 gap-4" data-guide="closing.status">
      <div class="flex items-center gap-3">
        <span class="w-9 h-9 rounded-xl grid place-items-center shrink-0 bg-primary/10 text-primary">
          <CalendarCheck2 class="w-4.5 h-4.5" aria-hidden="true" />
        </span>
        <div>
          <div class="text-xs text-muted">Hari aktif</div>
          <div class="text-lg font-bold tabular-nums leading-tight">
            <template v-if="loading && !status">—</template>
            <template v-else>{{ activeDate ? dmy(activeDate) : 'Tidak ada' }}</template>
          </div>
        </div>
      </div>
      <div>
        <div class="text-xs text-muted">Tanggal tutup terakhir</div>
        <div class="text-lg font-bold tabular-nums leading-tight">{{ lastClosedDate ? dmy(lastClosedDate) : '—' }}</div>
      </div>
      <div>
        <div class="text-xs text-muted">Daily balance terakhir</div>
        <div class="text-lg font-bold tabular-nums leading-tight">
          {{ status?.last_dailybalance_date ? dmy(status.last_dailybalance_date) : '—' }}
        </div>
      </div>
    </div>

    <!-- Pengajuan berjalan -->
    <section v-if="hasPending" class="rounded-xl border border-border bg-surface overflow-hidden" aria-label="Pengajuan berjalan" data-guide="closing.pending">
      <div class="px-4 py-2 border-b border-border text-xs text-muted">
        Pengajuan yang belum selesai
        <span v-if="hasProcessing" class="ml-1">· diperbarui otomatis tiap 5 detik</span>
      </div>
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border">
            <tr>
              <th class="px-4 py-2 text-left font-medium">Jenis</th>
              <th class="px-4 py-2 text-left font-medium">Sampai tanggal</th>
              <th class="px-4 py-2 text-left font-medium">Pengaju</th>
              <th class="px-4 py-2 text-left font-medium">Diajukan</th>
              <th class="px-4 py-2 text-left font-medium">Status</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-for="p in pending" :key="p.submission_id" class="hover:bg-surface-muted transition-colors">
              <td class="px-4 py-1 text-xs font-medium">{{ ENTITY_LABEL[p.entity_type] ?? p.entity_type }}</td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ dmy(p.process_date) }}</td>
              <td class="px-4 py-1 text-xs">{{ p.submitted_by }}</td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ p.submitted_at ? dmyt(p.submitted_at) : '—' }}</td>
              <td class="px-4 py-1 text-xs">
                <span
                  class="inline-block px-1.5 py-px text-2xs font-semibold rounded bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300"
                >{{ p.status === 'PROCESSING' ? 'Diproses' : 'Menunggu otorisasi' }}</span>
                <span v-if="p.run && p.run.chunks_total > 0" class="ml-2 text-2xs text-muted tabular-nums">
                  tahap {{ p.run.chunks_done }}/{{ p.run.chunks_total }}
                  <template v-if="p.run.last_done_date">· sampai {{ dmy(p.run.last_done_date) }}</template>
                </span>
                <div v-if="p.dispatch_error" class="mt-0.5 text-2xs text-destructive">{{ p.dispatch_error }}</div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- Riwayat eksekusi -->
    <section class="rounded-xl border border-border bg-surface overflow-hidden" aria-label="Riwayat Tutup Buku" data-guide="closing.history">
      <div class="px-4 py-2 border-b border-border flex items-center gap-2 text-xs text-muted">
        <History class="w-3.5 h-3.5" aria-hidden="true" />
        <template v-if="loading && !status">Memuat...</template>
        <template v-else>Riwayat eksekusi terakhir ({{ status?.runs.length ?? 0 }})</template>
      </div>
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border">
            <tr>
              <th class="px-4 py-2 text-left font-medium">Aksi</th>
              <th class="px-4 py-2 text-left font-medium">Rentang</th>
              <th class="px-4 py-2 text-left font-medium">Selesai sampai</th>
              <th class="px-4 py-2 text-left font-medium">Pengaju</th>
              <th class="px-4 py-2 text-left font-medium">Otorisator</th>
              <th class="px-4 py-2 text-left font-medium">Mulai</th>
              <th class="px-4 py-2 text-left font-medium">Selesai</th>
              <th class="px-4 py-2 text-left font-medium">Status</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading && !status">
              <td colspan="8" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!status?.runs.length">
              <td colspan="8" class="px-4 py-8 text-center text-muted text-xs italic">Belum ada riwayat Tutup Buku.</td>
            </tr>
            <tr v-for="r in status?.runs ?? []" :key="r.id" class="hover:bg-surface-muted transition-colors">
              <td class="px-4 py-1 text-xs font-medium">{{ ACTION_LABEL[r.action] ?? r.action }}</td>
              <td class="px-4 py-1 text-xs tabular-nums">
                <template v-if="r.from_date">{{ dmy(r.from_date) }} – {{ dmy(r.process_date) }}</template>
                <template v-else>{{ dmy(r.process_date) }}</template>
              </td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ r.last_done_date ? dmy(r.last_done_date) : '—' }}</td>
              <td class="px-4 py-1 text-xs">{{ r.inputer_id ?? '—' }}</td>
              <td class="px-4 py-1 text-xs">{{ r.approver_id ?? '—' }}</td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ r.started_at ? dmyt(r.started_at) : '—' }}</td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ r.finished_at ? dmyt(r.finished_at) : '—' }}</td>
              <td class="px-4 py-1 text-xs">
                <span class="inline-block px-1.5 py-px text-2xs font-semibold rounded" :class="runStatus(r.status).cls">
                  {{ runStatus(r.status).label }}
                </span>
                <div v-if="r.error" class="mt-0.5 text-2xs text-destructive">{{ r.error }}</div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <CloseDayModal
      v-if="showCloseDay && activeDate && maxProcessDate"
      :active-date="activeDate"
      :max-process-date="maxProcessDate"
      @close="showCloseDay = false"
      @saved="onSubmitted"
    />
    <BackdateModal
      v-if="showBackdate && activeDate && lastClosedDate"
      :active-date="activeDate"
      :last-closed-date="lastClosedDate"
      @close="showBackdate = false"
      @saved="onSubmitted"
    />
  </div>
</template>
