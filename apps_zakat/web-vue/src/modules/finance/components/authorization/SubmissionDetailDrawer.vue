<script setup lang="ts">
import { computed, nextTick, ref, shallowRef, useId, watch } from 'vue'
import { AlertTriangle, CheckCircle, XCircle, X } from 'lucide-vue-next'
import { api, ApiError } from '@/shared/api/client'
import { dmyt } from '@/shared/utils/date'
import { useToast } from '@/shared/composables/useToast'
import StatusBadge from '@/modules/finance/components/authorization/StatusBadge.vue'
import Alert from '@/shared/components/Alert.vue'
import { useAuthStore } from '@/app/stores/auth.store'
import GenericPayload from '@/modules/finance/components/authorization/payload/GenericPayload.vue'
import { PAYLOAD_RENDERERS, WIDE_PAYLOAD_ENTITIES } from '@/modules/finance/components/authorization/payload'
import { OWN_SUBMISSION_HINT, canDecideEntity, isOwnSubmission, needsManualCheck } from '@/types/authorization'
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
const wide = computed(() => WIDE_PAYLOAD_ENTITIES.has(props.submission?.entity_type ?? ''))
// Entity bergate: aksi otorisasi/tolak hanya untuk pemegang menu approver-nya.
const canDecide = computed(() => canDecideEntity(props.submission?.entity_type, auth.menuActions))
const manualCheck = computed(() => needsManualCheck(props.submission))
// Maker-checker: pembuat tidak boleh mengotorisasi submission sendiri (menolak tetap boleh).
const isOwn = computed(() => isOwnSubmission(props.submission, auth.user?.username))
// Alasan penolakan terakhir dari server (guard 403/409 dsb.), tampil di area aksi.
const actionError = ref<string | null>(null)
const errMsg = (e: unknown, fallback: string) => (e instanceof ApiError && e.message ? e.message : fallback)
const rejectNotes = ref('')
const showRejectForm = ref(false)
const rejectTextarea = ref<HTMLTextAreaElement | null>(null)
const loading = shallowRef(false)

watch(() => props.open, (val) => {
  if (!val) { rejectNotes.value = ''; showRejectForm.value = false }
  actionError.value = null
})

watch(showRejectForm, async (show) => {
  if (show) {
    await nextTick()
    rejectTextarea.value?.focus()
  }
})

async function approve() {
  if (!props.submission) return
  loading.value = true
  actionError.value = null
  try {
    await api.post(`/api/finance/monitoring/authorization/submission/${props.submission.id}/approve`, { notes: null })
    toast.success('Submission diotorisasi')
    emit('approved', props.submission.id)
    emit('close')
  } catch (e) {
    actionError.value = errMsg(e, 'Otorisasi gagal')
    toast.error(`Otorisasi ditolak: ${actionError.value}`)
  } finally {
    loading.value = false
  }
}

async function reject() {
  if (!props.submission || !rejectNotes.value.trim()) return
  loading.value = true
  actionError.value = null
  try {
    await api.post(`/api/finance/monitoring/authorization/submission/${props.submission.id}/reject`, { notes: rejectNotes.value })
    toast.warning('Submission ditolak')
    emit('rejected', props.submission.id)
    emit('close')
  } catch (e) {
    actionError.value = errMsg(e, 'Penolakan gagal')
    toast.error(`Penolakan gagal: ${actionError.value}`)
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

// Tabel item generik hanya untuk entity tanpa renderer khusus (mis. hc_zis_upload punya `items` sendiri).
const items = computed<SubmissionItem[]>(() =>
  payloadRenderer.value ? [] : ((p.value.items as SubmissionItem[] | undefined) ?? []),
)
const totalAmount = computed(() =>
  items.value.reduce((s, i) => s + (Number(i.amount) || 0), 0)
)

// ── Per entity_type sections ──────────────────────────────────────────────────

type FieldRow = { label: string; value: string; wide?: boolean }
type Section = { title: string; fields: FieldRow[] }

// Entity yang masih memakai section hardcode (tanpa dispatcher / tanpa jalur submit): bukan generik.
const LEGACY_SECTION_ENTITIES = new Set(['upload_penghimpunan', 'kas'])
const useGeneric = computed(() =>
  !!props.submission && !payloadRenderer.value && !LEGACY_SECTION_ENTITIES.has(props.submission.entity_type))

const sections = computed<Section[]>(() => {
  const et = props.submission?.entity_type
  if (!et || !p.value) return []
  if (payloadRenderer.value) return []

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

  // Entity lain tanpa renderer/section khusus → GenericPayload (lihat template).
  return []
})

// Items table columns per entity
const hasAshnaf = computed(() => items.value.some(i => i.ashnaf && i.ashnaf !== 'L'))
const hasAmil   = computed(() => items.value.some(i => i.percentage_of_amil != null && i.percentage_of_amil > 0))
const hasDesc   = computed(() => items.value.some(i => i.description))
</script>

<template>
  <Teleport to="body">
    <Transition name="drawer">
      <div v-if="open && submission" class="fixed inset-0 z-50 flex items-center justify-center lg:p-4">
        <!-- Backdrop -->
        <div class="absolute inset-0 bg-black/40" @click="emit('close')" />

        <!-- Panel -->
        <div role="dialog" aria-modal="true" :aria-labelledby="dialogTitleId1" :class="['relative flex flex-col w-full max-lg:h-dvh lg:max-h-[90vh] lg:rounded-xl bg-surface shadow-2xl', wide ? 'lg:max-w-7xl' : 'lg:max-w-2xl']">

          <!-- ── Header (sticky) ──────────────────────────────────────── -->
          <div class="shrink-0 border-b bg-surface px-4 lg:px-6 py-4">
            <div class="flex items-start justify-between gap-3">
              <div class="min-w-0">
                <div class="flex flex-wrap items-center gap-2 mb-1">
                  <span class="max-lg:min-w-0 max-lg:break-words rounded-full bg-surface-muted px-2.5 py-0.5 text-xs font-medium text-secondary">
                    {{ submission.entity_label }}
                  </span>
                  <StatusBadge :status="submission.status" :manual-check="manualCheck" />
                </div>
                <h2 :id="dialogTitleId1" class="text-lg font-bold text-foreground">Submission #{{ submission.id }}</h2>
              </div>
              <button aria-label="Tutup" @click="emit('close')"
                      class="shrink-0 max-lg:flex max-lg:min-h-11 max-lg:min-w-11 max-lg:items-center max-lg:justify-center rounded-md p-1.5 text-subtle hover:bg-surface-muted hover:text-secondary transition">
                <X aria-hidden="true" class="w-5 h-5" />
              </button>
            </div>

            <!-- Meta: 4 kolom -->
            <div class="mt-3 grid grid-cols-2 lg:grid-cols-4 max-lg:break-words gap-3 rounded-lg bg-surface-muted px-4 py-3 text-xs">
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
          <div class="flex-1 max-lg:min-h-0 max-lg:overflow-x-hidden max-lg:break-words overflow-y-auto divide-y divide-border">

            <!-- Dispatch: perlu cek manual (PROCESSING + PERLU_CEK_MANUAL) / error dispatcher -->
            <div v-if="manualCheck || submission.dispatch_error" class="px-4 lg:px-6 py-4">
              <Alert :variant="manualCheck ? 'destructive' : 'default'">
                <AlertTriangle class="mt-0.5 w-4 h-4 shrink-0" />
                <div class="min-w-0 space-y-1">
                  <p class="font-semibold">
                    {{ manualCheck ? 'Perlu cek manual' : 'Proses otorisasi sebelumnya gagal' }}
                  </p>
                  <p v-if="manualCheck" class="text-xs">
                    Dispatcher sudah dimulai tetapi tidak tercatat selesai. Status tidak akan berubah
                    otomatis — periksa apakah transaksi sudah terposting sebelum tindakan lanjutan.
                  </p>
                  <p v-else-if="submission.status === 'PENDING'" class="text-xs">
                    Submission sudah disetujui, tetapi pencatatan transaksi ditolak sistem sehingga
                    dikembalikan ke status menunggu. Tidak ada transaksi yang terposting. Atasi penyebab
                    di bawah lalu otorisasi ulang, atau tolak agar inputer merevisi.
                  </p>
                  <p class="text-xs break-words"><span class="font-semibold">Penyebab:</span> {{ submission.dispatch_error }}</p>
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

            <!-- Fallback generik (entity tanpa renderer khusus) -->
            <GenericPayload v-if="useGeneric" :payload="p" :exclude="items.length ? ['items'] : []" />

            <!-- Sections (entity-specific fields) -->
            <div v-for="sec in sections" :key="sec.title" class="px-4 lg:px-6 py-5">
              <p class="text-2xs font-semibold uppercase tracking-wider text-subtle mb-3">
                {{ sec.title }}
              </p>
              <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-8 gap-y-3">
                <div v-for="f in sec.fields" :key="f.label"
                     :class="f.wide ? 'sm:col-span-2' : ''">
                  <dt class="text-xs text-subtle capitalize mb-0.5">{{ f.label }}</dt>
                  <dd class="text-sm font-medium text-foreground break-words">{{ f.value }}</dd>
                </div>
              </dl>
            </div>

            <!-- Items (penghimpunan / penyaluran) -->
            <div v-if="items.length" class="px-4 lg:px-6 py-5">
              <div class="flex items-center justify-between mb-3">
                <p class="text-2xs font-semibold uppercase tracking-wider text-subtle">
                  Item Transaksi ({{ items.length }})
                </p>
                <span class="text-sm font-bold text-foreground">{{ fmtRp(totalAmount) }}</span>
              </div>
              <div class="overflow-x-auto rounded-lg border border-border">
                <table class="data-table">
                  <thead>
                    <tr>
                      <th class="w-7">#</th>
                      <th>Produk / Rekening</th>
                      <th v-if="submission.entity_type === 'penghimpunan'">Jenis Dana</th>
                      <th v-if="hasAshnaf">Ashnaf</th>
                      <th v-if="hasAmil" class="text-right">% Amil</th>
                      <th class="text-right">Jumlah</th>
                      <th v-if="hasDesc">Ket.</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="(item, i) in items" :key="i"
                       >
                      <td class="text-subtle">{{ i + 1 }}</td>
                      <td>
                        <p class="font-medium text-foreground">
                          {{ item.product_name || `Produk #${item.product_id}` }}
                        </p>
                        <p v-if="item.account_no" class="text-subtle">{{ item.account_no }}</p>
                      </td>
                      <td v-if="submission.entity_type === 'penghimpunan'" class="text-muted">
                        {{ item.fund_entity != null ? (FUND_ENTITY[Number(item.fund_entity)] ?? item.fund_entity) : '—' }}
                      </td>
                      <td v-if="hasAshnaf" class="text-muted">
                        {{ item.ashnaf ? (ASHNAF[item.ashnaf] ?? item.ashnaf) : '—' }}
                      </td>
                      <td v-if="hasAmil" class="text-right text-muted">
                        {{ item.percentage_of_amil ? item.percentage_of_amil + '%' : '—' }}
                      </td>
                      <td class="text-right font-semibold text-foreground whitespace-nowrap">
                        {{ fmtRp(item.amount) }}
                      </td>
                      <td v-if="hasDesc" class="text-muted max-w-[140px] max-lg:break-words lg:truncate">
                        {{ item.description || '—' }}
                      </td>
                    </tr>
                    <!-- Total row -->
                    <tr class="border-t-2 bg-surface-muted">
                      <td :colspan="2 + (submission.entity_type === 'penghimpunan' ? 1 : 0) + (hasAshnaf ? 1 : 0) + (hasAmil ? 1 : 0)"
                          class="text-right font-semibold text-muted">Total</td>
                      <td class="text-right font-bold text-foreground whitespace-nowrap">
                        {{ fmtRp(totalAmount) }}
                      </td>
                      <td v-if="hasDesc" />
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>

            <!-- Approval Log -->
            <div v-if="submission.approval_log?.length" class="px-4 lg:px-6 py-5">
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
          <div v-if="submission.status === 'PENDING' && !props.readonly && !canDecide" class="shrink-0 border-t bg-surface px-4 lg:px-6 py-3 max-lg:pb-[calc(1rem+env(safe-area-inset-bottom))]">
            <p class="text-xs text-subtle">Anda tidak berwenang mengotorisasi jenis submission ini (hanya melihat).</p>
          </div>
          <div v-else-if="submission.status === 'PENDING' && !props.readonly" class="shrink-0 border-t bg-surface px-4 lg:px-6 py-4 max-lg:pb-[calc(1rem+env(safe-area-inset-bottom))]">
            <p v-if="isOwn" class="mb-3 rounded-md border border-warning/30 bg-warning/10 px-3 py-2 text-xs text-warning">
              {{ OWN_SUBMISSION_HINT }}. Anda masih bisa menolaknya.
            </p>
            <p v-if="actionError" role="alert" class="mb-3 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive">
              <span class="font-semibold">Ditolak sistem:</span> {{ actionError }}
            </p>
            <div v-if="!showRejectForm" class="flex gap-3">
              <button @click="approve" :disabled="loading || isOwn" :title="isOwn ? OWN_SUBMISSION_HINT : undefined"
                      class="flex-1 rounded-lg bg-green-600 max-lg:min-h-11 py-2.5 text-sm font-semibold text-white hover:bg-green-700 disabled:cursor-not-allowed disabled:opacity-50 transition">
                Otorisasi
              </button>
              <button @click="showRejectForm = true"
                      class="flex-1 rounded-lg border border-red-400 max-lg:min-h-11 py-2.5 text-sm font-semibold text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 transition">
                Tolak
              </button>
            </div>
            <div v-else class="space-y-2">
              <textarea ref="rejectTextarea" v-model="rejectNotes" rows="3" placeholder="Alasan penolakan (wajib)"
                        class="w-full rounded-md border border-border-strong bg-surface px-3 py-2 text-sm text-foreground placeholder:text-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary resize-none" />
              <div class="flex gap-2">
                <button @click="reject" :disabled="loading || !rejectNotes.trim()"
                        class="flex-1 rounded-lg bg-red-600 max-lg:min-h-11 py-2.5 text-sm font-semibold text-white hover:bg-red-700 disabled:opacity-50 transition">
                  Konfirmasi Tolak
                </button>
                <button @click="showRejectForm = false"
                        class="rounded-lg border px-5 max-lg:min-h-11 py-2.5 text-sm text-secondary hover:bg-surface-muted transition">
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
