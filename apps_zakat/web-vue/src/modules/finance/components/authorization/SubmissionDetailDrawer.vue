<script setup lang="ts">
import { computed, ref, shallowRef, useId, watch } from 'vue'
import { AlertTriangle, CheckCircle, XCircle, X } from 'lucide-vue-next'
import { api } from '@/shared/api/client'
import { dmyt, dmy } from '@/shared/utils/date'
import { useToast } from '@/shared/composables/useToast'
import StatusBadge from '@/modules/finance/components/authorization/StatusBadge.vue'
import Alert from '@/shared/components/Alert.vue'
import { useAuthStore } from '@/app/stores/auth.store'
import { PAYLOAD_RENDERERS } from '@/modules/finance/components/authorization/payload'
import { canDecideEntity, needsManualCheck } from '@/types/authorization'
import type { SubmissionItem, SubmissionRow } from '@/types/authorization'

const dialogTitleId1 = useId()

const props = defineProps<{ submission: SubmissionRow | null; open: boolean; readonly?: boolean }>()
const emit = defineEmits<{
  (e: 'close'): void
  (e: 'approved', id: number): void
  (e: 'rejected', id: number): void
}>()

const toast = useToast()
const auth = useAuthStore()
// Renderer payload khusus (mis. donatur) — menggantikan section generik.
const payloadRenderer = computed(() => PAYLOAD_RENDERERS[props.submission?.entity_type ?? ''] ?? null)
// Entity bergate: aksi otorisasi/tolak hanya untuk pemegang menu approver-nya.
const canDecide = computed(() => canDecideEntity(props.submission?.entity_type, auth.menuActions))
const manualCheck = computed(() => needsManualCheck(props.submission))
const rejectNotes = ref('')
const showRejectForm = ref(false)
const loading = shallowRef(false)

// ── Lookup resolver (untuk kode → nama saat payload tidak menyertakan nama) ──
const bankMap = ref<Record<string, string>>({})
const branchMap = ref<Record<string, string>>({})
const lookupLoaded = shallowRef(false)

async function loadBankLookups() {
  if (lookupLoaded.value) return
  try {
    const [banks, branches] = await Promise.all([
      api.get<{ data: { bank_code: string; bank_short_name: string | null; bank_name: string | null }[] }>('/api/finance/master/bank/lookup/banks'),
      api.get<{ data: { branch_code: string; branch_name: string | null }[] }>('/api/finance/master/bank/lookup/branches'),
    ])
    for (const b of banks.data ?? []) bankMap.value[b.bank_code] = b.bank_short_name ?? b.bank_name ?? b.bank_code
    for (const b of branches.data ?? []) branchMap.value[b.branch_code] = b.branch_name ?? b.branch_code
    lookupLoaded.value = true
  } catch { /* silent */ }
}

watch(() => props.submission, (sub) => {
  if (sub?.entity_type === 'bank') loadBankLookups()
}, { immediate: true })

watch(() => props.open, (val) => {
  if (!val) { rejectNotes.value = ''; showRejectForm.value = false }
})

async function approve() {
  if (!props.submission) return
  loading.value = true
  try {
    await api.post(`/api/finance/monitoring/authorization/submission/${props.submission.id}/approve`, { notes: null })
    toast.success('Submission diotorisasi')
    emit('approved', props.submission.id)
    emit('close')
  } catch {
    toast.error('Otorisasi gagal')
  } finally {
    loading.value = false
  }
}

async function reject() {
  if (!props.submission || !rejectNotes.value.trim()) return
  loading.value = true
  try {
    await api.post(`/api/finance/monitoring/authorization/submission/${props.submission.id}/reject`, { notes: rejectNotes.value })
    toast.warning('Submission ditolak')
    emit('rejected', props.submission.id)
    emit('close')
  } catch {
    toast.error('Penolakan gagal')
  } finally {
    loading.value = false
  }
}

// ── Helpers ───────────────────────────────────────────────────────────────────

const p = computed<Record<string, any>>(() => {
  const raw = props.submission?.payload
  if (!raw) return {}
  if (typeof raw === 'string') { try { return JSON.parse(raw) } catch { return {} } }
  return raw as Record<string, any>
})

const PAYMENT: Record<string, string> = {
  K: 'Kas Kecil', C: 'Kas Cabang', B: 'Bank', A: 'Aset/GL',
}
const ASHNAF: Record<string, string> = {
  F: 'Fakir', M: 'Miskin', A: 'Amil', R: 'Riqab',
  G: 'Gharimin', S: 'Sabilillah', I: 'Ibnu Sabil', L: 'Lainnya',
}
const FUND_ENTITY: Record<number, string> = {
  1: 'Zakat', 2: 'Infaq', 3: 'Wakaf', 4: 'Amil', 5: 'Non-Halal',
}

const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0 })
const fmtRp = (n: number | string | null | undefined) => 'Rp ' + idr.format(Number(n) || 0)
const v = (val: unknown, fallback = '—') =>
  val === null || val === undefined || val === '' ? fallback : String(val)

const items = computed<SubmissionItem[]>(() => (p.value.items as SubmissionItem[] | undefined) ?? [])
const totalAmount = computed(() =>
  items.value.reduce((s, i) => s + (Number(i.amount) || 0), 0)
)

// ── Per entity_type sections ──────────────────────────────────────────────────

type FieldRow = { label: string; value: string; wide?: boolean }
type Section = { title: string; fields: FieldRow[] }

const sections = computed<Section[]>(() => {
  const et = props.submission?.entity_type
  if (!et || !p.value) return []
  if (payloadRenderer.value) return []

  if (et === 'penghimpunan') {
    const secs: Section[] = []
    if (p.value.donor_name || p.value.donor_no) {
      secs.push({
        title: 'Informasi Donatur',
        fields: [
          { label: 'Nama Donatur', value: v(p.value.donor_name) },
          { label: 'No. Donatur',  value: v(p.value.donor_no) },
        ],
      })
    }
    secs.push({
      title: 'Detail Transaksi',
      fields: [
        { label: 'Tanggal',        value: dmy(p.value.actual_date) },
        { label: 'Jenis Bayar',    value: PAYMENT[p.value.payment_type] ?? v(p.value.payment_type) },
        { label: 'Rekening',       value: v(p.value.payment_account_no) },
        { label: 'No. Referensi',  value: v(p.value.reference_no) },
        { label: 'Keterangan',     value: v(p.value.description), wide: true },
        { label: 'Mata Uang',      value: v(p.value.currency_code) },
        { label: 'Cabang Produk',  value: v(p.value.product_branch_code) },
      ].filter(f => f.value !== '—'),
    })
    return secs
  }

  if (et === 'penyaluran') {
    return [{
      title: 'Detail Transaksi',
      fields: [
        { label: 'Tanggal',        value: dmy(p.value.actual_date) },
        { label: 'Jenis Bayar',    value: PAYMENT[p.value.payment_type] ?? v(p.value.payment_type) },
        { label: 'Rekening Bayar', value: v(p.value.payment_account_no) },
        { label: 'Sumber Dana',    value: v(p.value.fund_account_no) },
        { label: 'No. Referensi',  value: v(p.value.reference_no) },
        { label: 'Keterangan',     value: v(p.value.description), wide: true },
        { label: 'Dibayarkan Kpd', value: v(p.value.paid_to) },
        { label: 'Cabang Produk',  value: v(p.value.product_branch_code) },
      ].filter(f => f.value !== '—'),
    }]
  }

  if (et === 'upload_penghimpunan') {
    return [{
      title: 'Info Upload',
      fields: [
        { label: 'File',         value: v(p.value.filename) },
        { label: 'Total Baris',  value: v(p.value.total_rows ?? p.value.rows?.length) },
        { label: 'Total Jumlah', value: p.value.total_amount != null ? fmtRp(p.value.total_amount) : '—' },
        { label: 'Cabang',       value: v(p.value.branch_code) },
      ].filter(f => f.value !== '—'),
    }]
  }

  if (et === 'zis_multi_bank_upload') {
    return [{
      title: 'Info Upload ZIS Multi Bank',
      fields: [
        { label: 'File',         value: v(p.value.filename) },
        { label: 'Keterangan',   value: v(p.value.description), wide: true },
        { label: 'Total Baris',  value: v(p.value.total_rows ?? p.value.rows?.length) },
        { label: 'Total Jumlah', value: p.value.total_amount != null ? fmtRp(p.value.total_amount) : '—' },
      ].filter(f => f.value !== '—'),
    }]
  }

  if (et === 'zis_multi_bank_delete') {
    return [{
      title: 'Detail Hapus Batch Upload ZIS Multi Bank',
      fields: [
        { label: 'Batch ID',     value: p.value.batch_id != null ? `#${p.value.batch_id}` : '—' },
        { label: 'File',         value: v(p.value.filename) },
        { label: 'Keterangan',   value: v(p.value.description), wide: true },
        { label: 'Total Baris',  value: v(p.value.total_rows) },
        { label: 'Total Jumlah', value: p.value.total_amount != null ? fmtRp(p.value.total_amount) : '—' },
      ].filter(f => f.value !== '—'),
    }]
  }

  if (et === 'coa') {
    return [{
      title: 'Detail Akun',
      fields: [
        { label: 'Kode Akun',   value: v(p.value.account_no) },
        { label: 'Nama Akun',   value: v(p.value.account_name) },
        { label: 'Tipe',        value: v(p.value.account_type) },
        { label: 'Parent',      value: v(p.value.parent_no) },
        { label: 'Level Akhir', value: p.value.is_detail ? 'Ya' : 'Tidak' },
      ].filter(f => f.value !== '—'),
    }]
  }

  if (et === 'kas') {
    return [{
      title: 'Detail Kas',
      fields: [
        { label: 'Nama',  value: v(p.value.account_name ?? p.value.name) },
        { label: 'Kode',  value: v(p.value.code ?? p.value.account_no) },
      ].filter(f => f.value !== '—'),
    }]
  }

  if (et === 'bank') {
    return [{
      title: 'Detail Rekening Bank',
      fields: [
        { label: 'Aksi',          value: v(p.value.action ? String(p.value.action).toUpperCase() : null) },
        { label: 'Kode Rekening', value: v(p.value.account_no) },
        { label: 'Nama Rekening', value: v(p.value.account_name) },
        { label: 'No. Rekening',  value: v(p.value.bank_account_no) },
        { label: 'Bank',    value: v(p.value.bank_name ?? (p.value.bank_code ? `${p.value.bank_code} — ${bankMap.value[p.value.bank_code] ?? p.value.bank_code}` : null)) },
        { label: 'Cabang',  value: v(p.value.branch_name ?? (p.value.branch_code ? `${p.value.branch_code} — ${branchMap.value[p.value.branch_code] ?? p.value.branch_code}` : null)) },
        { label: 'Valuta',        value: v(p.value.currency_code) },
        { label: 'GL Interface',  value: v(p.value.account_interface) },
        { label: 'Tgl Buka',      value: p.value.opening_date ? dmy(p.value.opening_date) : '—' },
        { label: 'Rek. Amil',     value: p.value.is_amil_account === true ? 'Ya' : p.value.is_amil_account === false ? 'Tidak' : '—' },
      ].filter(f => f.value !== '—'),
    }]
  }

  // Fallback: generic key-value
  return [{
    title: 'Data Input',
    fields: Object.entries(p.value)
      .filter(([k, v]) => k !== 'items' && v !== null && v !== undefined && v !== '')
      .map(([k, v]) => ({
        label: k.replace(/_/g, ' '),
        value: typeof v === 'object' ? JSON.stringify(v) : String(v),
      })),
  }]
})

// Items table columns per entity
const hasAshnaf = computed(() => items.value.some(i => i.ashnaf && i.ashnaf !== 'L'))
const hasAmil   = computed(() => items.value.some(i => i.percentage_of_amil != null && i.percentage_of_amil > 0))
const hasDesc   = computed(() => items.value.some(i => i.description))
</script>

<template>
  <Teleport to="body">
    <Transition name="drawer">
      <div v-if="open && submission" class="fixed inset-0 z-50 flex items-center justify-center p-4">
        <!-- Backdrop -->
        <div class="absolute inset-0 bg-black/40" @click="emit('close')" />

        <!-- Panel -->
        <div role="dialog" aria-modal="true" :aria-labelledby="dialogTitleId1" class="relative flex flex-col w-full max-w-2xl max-h-[90vh] rounded-xl bg-surface shadow-2xl">

          <!-- ── Header (sticky) ──────────────────────────────────────── -->
          <div class="shrink-0 border-b bg-surface px-6 py-4">
            <div class="flex items-start justify-between gap-3">
              <div class="min-w-0">
                <div class="flex flex-wrap items-center gap-2 mb-1">
                  <span class="rounded-full bg-surface-muted px-2.5 py-0.5 text-xs font-medium text-secondary">
                    {{ submission.entity_label }}
                  </span>
                  <StatusBadge :status="submission.status" :manual-check="manualCheck" />
                </div>
                <h2 :id="dialogTitleId1" class="text-lg font-bold text-foreground">Submission #{{ submission.id }}</h2>
              </div>
              <button aria-label="Tutup" @click="emit('close')"
                      class="shrink-0 rounded-md p-1.5 text-subtle hover:bg-surface-muted hover:text-secondary transition">
                <X aria-hidden="true" class="w-5 h-5" />
              </button>
            </div>

            <!-- Meta: 4 kolom -->
            <div class="mt-3 grid grid-cols-4 gap-3 rounded-lg bg-surface-muted px-4 py-3 text-xs">
              <div>
                <p class="text-subtle mb-0.5">Inputer</p>
                <p class="font-semibold text-foreground">{{ submission.submitted_by }}</p>
              </div>
              <div>
                <p class="text-subtle mb-0.5">Cabang</p>
                <p class="font-semibold text-foreground">{{ submission.branch_code }}</p>
              </div>
              <div class="col-span-2">
                <p class="text-subtle mb-0.5">Disubmit</p>
                <p class="font-semibold text-foreground">
                  {{ submission.submitted_at ? dmyt(submission.submitted_at) : '—' }}
                </p>
              </div>
            </div>
          </div>

          <!-- ── Scrollable body ──────────────────────────────────────── -->
          <div class="flex-1 overflow-y-auto divide-y divide-border">

            <!-- Dispatch: perlu cek manual (PROCESSING + PERLU_CEK_MANUAL) / error dispatcher -->
            <div v-if="manualCheck || submission.dispatch_error" class="px-6 py-4">
              <Alert :variant="manualCheck ? 'destructive' : 'default'">
                <AlertTriangle class="mt-0.5 w-4 h-4 shrink-0" />
                <div class="min-w-0 space-y-1">
                  <p class="font-semibold">
                    {{ manualCheck ? 'Perlu cek manual' : 'Dispatcher gagal' }}
                  </p>
                  <p v-if="manualCheck" class="text-xs">
                    Dispatcher sudah dimulai tetapi tidak tercatat selesai. Status tidak akan berubah
                    otomatis — periksa apakah transaksi sudah terposting sebelum tindakan lanjutan.
                  </p>
                  <p class="text-xs break-words font-mono">{{ submission.dispatch_error }}</p>
                  <p v-if="submission.dispatch_started_at || submission.dispatched_at" class="text-xs opacity-80">
                    <span v-if="submission.dispatch_started_at">Dispatch dimulai: {{ dmyt(submission.dispatch_started_at) }}</span>
                    <span v-if="submission.dispatch_started_at && submission.dispatched_at"> · </span>
                    <span v-if="submission.dispatched_at">Dispatch selesai: {{ dmyt(submission.dispatched_at) }}</span>
                  </p>
                </div>
              </Alert>
            </div>

            <!-- Renderer payload khusus entity (PAYLOAD_RENDERERS) -->
            <component :is="payloadRenderer" v-if="payloadRenderer" :submission="submission" :payload="p" />

            <!-- Sections (entity-specific fields) -->
            <div v-for="sec in sections" :key="sec.title" class="px-6 py-5">
              <p class="text-2xs font-semibold uppercase tracking-wider text-subtle mb-3">
                {{ sec.title }}
              </p>
              <dl class="grid grid-cols-2 gap-x-8 gap-y-3">
                <div v-for="f in sec.fields" :key="f.label"
                     :class="f.wide ? 'col-span-2' : ''">
                  <dt class="text-xs text-subtle capitalize mb-0.5">{{ f.label }}</dt>
                  <dd class="text-sm font-medium text-foreground break-words">{{ f.value }}</dd>
                </div>
              </dl>
            </div>

            <!-- Items (penghimpunan / penyaluran) -->
            <div v-if="items.length" class="px-6 py-5">
              <div class="flex items-center justify-between mb-3">
                <p class="text-2xs font-semibold uppercase tracking-wider text-subtle">
                  Item Transaksi ({{ items.length }})
                </p>
                <span class="text-sm font-bold text-foreground">{{ fmtRp(totalAmount) }}</span>
              </div>
              <div class="overflow-x-auto rounded-lg border border-border">
                <table class="w-full text-xs">
                  <thead class="bg-surface-muted text-subtle font-semibold">
                    <tr>
                      <th class="px-3 py-2 text-left w-7">#</th>
                      <th class="px-3 py-2 text-left">Produk / Rekening</th>
                      <th v-if="submission.entity_type === 'penghimpunan'" class="px-3 py-2 text-left">Jenis Dana</th>
                      <th v-if="hasAshnaf" class="px-3 py-2 text-left">Ashnaf</th>
                      <th v-if="hasAmil" class="px-3 py-2 text-right">% Amil</th>
                      <th class="px-3 py-2 text-right">Jumlah</th>
                      <th v-if="hasDesc" class="px-3 py-2 text-left">Ket.</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="(item, i) in items" :key="i"
                        class="border-t border-border hover:bg-surface-muted/60">
                      <td class="px-3 py-2 text-subtle">{{ i + 1 }}</td>
                      <td class="px-3 py-2">
                        <p class="font-medium text-foreground">
                          {{ item.product_name || `Produk #${item.product_id}` }}
                        </p>
                        <p v-if="item.account_no" class="text-subtle">{{ item.account_no }}</p>
                      </td>
                      <td v-if="submission.entity_type === 'penghimpunan'" class="px-3 py-2 text-muted">
                        {{ item.fund_entity != null ? (FUND_ENTITY[Number(item.fund_entity)] ?? item.fund_entity) : '—' }}
                      </td>
                      <td v-if="hasAshnaf" class="px-3 py-2 text-muted">
                        {{ item.ashnaf ? (ASHNAF[item.ashnaf] ?? item.ashnaf) : '—' }}
                      </td>
                      <td v-if="hasAmil" class="px-3 py-2 text-right text-muted">
                        {{ item.percentage_of_amil ? item.percentage_of_amil + '%' : '—' }}
                      </td>
                      <td class="px-3 py-2 text-right font-semibold text-foreground whitespace-nowrap">
                        {{ fmtRp(item.amount) }}
                      </td>
                      <td v-if="hasDesc" class="px-3 py-2 text-muted max-w-[140px] truncate">
                        {{ item.description || '—' }}
                      </td>
                    </tr>
                    <!-- Total row -->
                    <tr class="border-t-2 border-border bg-surface-muted">
                      <td :colspan="2 + (submission.entity_type === 'penghimpunan' ? 1 : 0) + (hasAshnaf ? 1 : 0) + (hasAmil ? 1 : 0)"
                          class="px-3 py-2.5 text-right text-xs font-semibold text-muted">Total</td>
                      <td class="px-3 py-2.5 text-right text-sm font-bold text-foreground whitespace-nowrap">
                        {{ fmtRp(totalAmount) }}
                      </td>
                      <td v-if="hasDesc" />
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>

            <!-- Approval Log -->
            <div v-if="submission.approval_log?.length" class="px-6 py-5">
              <p class="text-2xs font-semibold uppercase tracking-wider text-subtle mb-3">
                Riwayat Otorisasi
              </p>
              <div class="space-y-2">
                <div v-for="log in submission.approval_log" :key="log.level"
                     class="flex items-start gap-3 rounded-lg border px-4 py-3"
                     :class="log.status === 'APPROVED'
                       ? 'border-green-100 dark:border-green-500/30 bg-green-50 dark:bg-green-500/15'
                       : 'border-red-100 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15'">
                  <span class="mt-0.5 shrink-0"
                        :class="log.status === 'APPROVED' ? 'text-green-500' : 'text-red-500'">
                    <CheckCircle v-if="log.status === 'APPROVED'" class="w-4 h-4" />
                    <XCircle v-else class="w-4 h-4" />
                  </span>
                  <div class="min-w-0 flex-1">
                    <div class="flex items-center justify-between gap-2 flex-wrap">
                      <p class="text-sm font-medium text-foreground">
                        {{ log.authorizer_id === 'SYSTEM_AUTO' ? 'Sistem (dalam limit)' : log.authorizer_id }}
                        <span class="ml-1 text-xs text-subtle font-normal">· Level {{ log.level }}</span>
                      </p>
                      <span class="text-xs text-subtle shrink-0">{{ dmyt(log.logged_at) }}</span>
                    </div>
                    <p v-if="log.notes" class="mt-0.5 text-xs text-secondary">{{ log.notes }}</p>
                  </div>
                </div>
              </div>
            </div>

          </div>

          <!-- ── Actions (sticky bottom) ─────────────────────────────── -->
          <div v-if="submission.status === 'PENDING' && !props.readonly && !canDecide" class="shrink-0 border-t bg-surface px-6 py-3">
            <p class="text-xs text-subtle">Anda tidak berwenang mengotorisasi jenis submission ini (hanya melihat).</p>
          </div>
          <div v-else-if="submission.status === 'PENDING' && !props.readonly" class="shrink-0 border-t bg-surface px-6 py-4">
            <div v-if="!showRejectForm" class="flex gap-3">
              <button @click="approve" :disabled="loading"
                      class="flex-1 rounded-lg bg-green-600 py-2.5 text-sm font-semibold text-white hover:bg-green-700 disabled:opacity-50 transition">
                Otorisasi
              </button>
              <button @click="showRejectForm = true"
                      class="flex-1 rounded-lg border border-red-400 py-2.5 text-sm font-semibold text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 transition">
                Tolak
              </button>
            </div>
            <div v-else class="space-y-2">
              <textarea v-model="rejectNotes" rows="3" placeholder="Alasan penolakan (wajib)"
                        class="w-full rounded-md border border-border-strong bg-surface px-3 py-2 text-sm text-foreground placeholder:text-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary resize-none" />
              <div class="flex gap-2">
                <button @click="reject" :disabled="loading || !rejectNotes.trim()"
                        class="flex-1 rounded-lg bg-red-600 py-2.5 text-sm font-semibold text-white hover:bg-red-700 disabled:opacity-50 transition">
                  Konfirmasi Tolak
                </button>
                <button @click="showRejectForm = false"
                        class="rounded-lg border px-5 py-2.5 text-sm text-secondary hover:bg-surface-muted transition">
                  Batal
                </button>
              </div>
            </div>
          </div>

        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.drawer-enter-active, .drawer-leave-active { transition: opacity 0.2s ease; }
.drawer-enter-from, .drawer-leave-to { opacity: 0; }
</style>
