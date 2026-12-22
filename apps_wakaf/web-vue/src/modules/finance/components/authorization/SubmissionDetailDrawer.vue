<script setup lang="ts">
import { computed, nextTick, ref, shallowRef, watch } from 'vue'
import type { Component } from 'vue'
import { AlertTriangle, CheckCircle, XCircle, X } from 'lucide-vue-next'

import Alert from '@/shared/components/Alert.vue'
import StatusBadge from '@/modules/finance/components/authorization/StatusBadge.vue'
import BudgetOwnerPayload from '@/modules/finance/components/authorization/payload/BudgetOwnerPayload.vue'
import { api, ApiError } from '@/shared/api/client'
import { useAuthStore } from '@/app/stores/auth.store'
import { useToast } from '@/shared/composables/useToast'
import { dmyt } from '@/shared/utils/date'
import { canDecideSubmission, needsManualCheck, parsePayload } from '@/types/authorization'
import type { SubmissionRow } from '@/types/authorization'

const props = defineProps<{ submission: SubmissionRow | null; open: boolean; readonly?: boolean }>()
const emit = defineEmits<{
  close: []
  approved: [id: number]
  rejected: [id: number]
}>()

const toast = useToast()
const auth = useAuthStore()
const canDecide = computed(() => canDecideSubmission(auth.menuActions))
const manualCheck = computed(() => needsManualCheck(props.submission))
const rejectNotes = ref('')
const rejectInput = ref<HTMLTextAreaElement | null>(null)
const showRejectForm = shallowRef(false)
const loading = shallowRef(false)

/** Renderer payload per entity_type; entity tanpa renderer jatuh ke tabel key/value teks. */
const PAYLOAD_RENDERERS: Record<string, Component> = {
  budget_owner: BudgetOwnerPayload,
}

const payload = computed(() => parsePayload(props.submission?.payload))
const renderer = computed<Component | null>(() => {
  const et = props.submission?.entity_type
  return et ? (PAYLOAD_RENDERERS[et] ?? null) : null
})

const fallbackFields = computed(() =>
  Object.entries(payload.value)
    .filter(([, val]) => val !== null && val !== undefined && val !== '')
    .map(([k, val]) => ({
      label: k.replace(/_/g, ' '),
      value: typeof val === 'object' ? JSON.stringify(val) : String(val),
    })),
)

watch(() => props.open, (val) => {
  if (!val) { rejectNotes.value = ''; showRejectForm.value = false }
})

async function openRejectForm() {
  showRejectForm.value = true
  await nextTick()
  rejectInput.value?.focus()
}

async function approve() {
  if (!props.submission || !canDecide.value || props.readonly || props.submission.status !== 'PENDING' || loading.value) return
  loading.value = true
  try {
    await api.post(`/api/finance/monitoring/authorization/submission/${props.submission.id}/approve`, {})
    toast.success('Submission diotorisasi')
    emit('approved', props.submission.id)
    emit('close')
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Otorisasi gagal')
  } finally {
    loading.value = false
  }
}

async function reject() {
  if (!props.submission || !canDecide.value || props.readonly || props.submission.status !== 'PENDING' || loading.value || !rejectNotes.value.trim()) return
  loading.value = true
  try {
    await api.post(`/api/finance/monitoring/authorization/submission/${props.submission.id}/reject`, {
      notes: rejectNotes.value.trim(),
    })
    toast.warning('Submission ditolak')
    emit('rejected', props.submission.id)
    emit('close')
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Penolakan gagal')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <div v-if="open && submission" class="fixed inset-0 z-50 flex items-center justify-center lg:p-4">
      <div class="absolute inset-0 bg-black/40" @click="emit('close')" />

      <div role="dialog" aria-modal="true" :aria-label="`Submission #${submission.id}`" class="relative flex flex-col w-full h-dvh lg:h-auto lg:max-w-2xl lg:max-h-[90vh] lg:rounded-xl bg-surface shadow-2xl">
        <!-- Header -->
        <div class="shrink-0 border-b bg-surface px-4 lg:px-6 py-4">
          <div class="flex items-start justify-between gap-3">
            <div class="min-w-0">
              <div class="flex flex-wrap items-center gap-2 mb-1">
                <span class="rounded-full bg-surface-muted px-2.5 py-0.5 text-xs font-medium text-secondary">
                  {{ submission.entity_label }}
                </span>
                <StatusBadge :status="submission.status" :manual-check="manualCheck" />
              </div>
              <h2 class="text-lg font-bold text-foreground">Submission #{{ submission.id }}</h2>
            </div>
            <button
              type="button"
              aria-label="Tutup detail"
              class="shrink-0 rounded-md p-1.5 max-lg:size-11 max-lg:grid max-lg:place-items-center text-subtle hover:bg-surface-muted hover:text-secondary transition"
              @click="emit('close')"
            >
              <X class="w-5 h-5" />
            </button>
          </div>

          <div class="mt-3 grid grid-cols-2 lg:grid-cols-4 gap-3 rounded-lg bg-surface-muted px-4 py-3 text-xs">
            <div>
              <p class="text-subtle mb-0.5">Inputer</p>
              <p class="font-semibold text-foreground break-words">{{ submission.submitted_by }}</p>
            </div>
            <div>
              <p class="text-subtle mb-0.5">Cabang</p>
              <p class="font-semibold text-foreground break-words">{{ submission.branch_code }}</p>
            </div>
            <div class="col-span-2">
              <p class="text-subtle mb-0.5">Disubmit</p>
              <p class="font-semibold text-foreground break-words">
                {{ submission.submitted_at ? dmyt(submission.submitted_at) : '—' }}
              </p>
            </div>
          </div>
        </div>

        <!-- Body -->
        <div class="min-h-0 min-w-0 flex-1 overflow-y-auto overflow-x-hidden divide-y divide-border">
          <!-- Dispatch: perlu cek manual / error dispatcher -->
          <div v-if="manualCheck || submission.dispatch_error" class="px-4 lg:px-6 py-4">
            <Alert :variant="manualCheck ? 'destructive' : 'default'">
              <AlertTriangle class="mt-0.5 w-4 h-4 shrink-0" />
              <div class="min-w-0 space-y-1">
                <p class="font-semibold">{{ manualCheck ? 'Perlu cek manual' : 'Dispatcher gagal' }}</p>
                <p v-if="manualCheck" class="text-xs">
                  Dispatcher sudah dimulai tetapi tidak tercatat selesai. Status tidak akan berubah
                  otomatis — periksa apakah perubahan sudah tercatat sebelum tindakan lanjutan.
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

          <!-- Payload -->
          <div class="px-4 lg:px-6 py-5">
            <p class="text-2xs font-semibold uppercase tracking-wider text-subtle mb-3">Data Pengajuan</p>
            <component :is="renderer" v-if="renderer" :payload="payload" />
            <dl v-else class="grid grid-cols-1 sm:grid-cols-2 gap-x-8 gap-y-3">
              <div v-for="f in fallbackFields" :key="f.label" class="min-w-0">
                <dt class="text-xs text-subtle capitalize mb-0.5">{{ f.label }}</dt>
                <dd class="text-sm font-medium text-foreground break-words">{{ f.value }}</dd>
              </div>
              <p v-if="!fallbackFields.length" class="text-xs text-subtle italic">Tidak ada data.</p>
            </dl>
          </div>

          <!-- Approval log -->
          <div v-if="submission.approval_log?.length" class="px-4 lg:px-6 py-5">
            <p class="text-2xs font-semibold uppercase tracking-wider text-subtle mb-3">Riwayat Otorisasi</p>
            <div class="space-y-2">
              <div
                v-for="(log, i) in submission.approval_log"
                :key="`${log.level}-${i}`"
                class="flex items-start gap-3 rounded-lg border px-4 py-3"
                :class="log.status === 'APPROVED' ? 'border-emerald-100 dark:border-emerald-500/30 bg-emerald-50 dark:bg-emerald-500/15' : 'border-red-100 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15'"
              >
                <span class="mt-0.5 shrink-0" :class="log.status === 'APPROVED' ? 'text-emerald-500' : 'text-red-500'">
                  <CheckCircle v-if="log.status === 'APPROVED'" class="w-4 h-4" />
                  <XCircle v-else class="w-4 h-4" />
                </span>
                <div class="min-w-0 flex-1">
                  <div class="flex items-center justify-between gap-2 flex-wrap">
                    <p class="text-sm font-medium text-foreground">
                      {{ log.authorizer_id }}
                      <span class="ml-1 text-xs text-subtle font-normal">· Level {{ log.level }}</span>
                    </p>
                    <span class="text-xs text-subtle shrink-0">{{ dmyt(log.logged_at) }}</span>
                  </div>
                  <p v-if="log.notes" class="mt-0.5 text-xs text-secondary break-words">{{ log.notes }}</p>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- Actions (approve hanya PENDING) -->
        <div v-if="submission.status === 'PENDING' && !props.readonly && canDecide" class="shrink-0 border-t bg-surface px-4 lg:px-6 py-3 max-lg:pb-[calc(1rem+env(safe-area-inset-bottom))]">
          <div v-if="!showRejectForm" class="flex gap-3">
            <button
              type="button"
              class="flex-1 rounded-lg bg-emerald-600 py-2 max-lg:min-h-11 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50 transition"
              :disabled="loading"
              @click="approve"
            >{{ loading ? 'Memproses...' : 'Otorisasi' }}</button>
            <button
              type="button"
              class="flex-1 rounded-lg border border-red-400 py-2 max-lg:min-h-11 text-xs font-semibold text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 transition"
              :disabled="loading"
              @click="openRejectForm"
            >Tolak</button>
          </div>
          <div v-else class="space-y-2">
            <textarea
              ref="rejectInput"
              v-model="rejectNotes"
              rows="3"
              maxlength="500"
              placeholder="Alasan penolakan (wajib)"
              class="w-full rounded-lg border border-border px-2.5 py-2 max-lg:min-h-11 text-xs resize-none focus:outline-none focus:ring-1 focus:ring-ring"
            />
            <div class="flex gap-2">
              <button
                type="button"
                class="flex-1 rounded-lg bg-red-600 py-2 max-lg:min-h-11 text-xs font-semibold text-white hover:bg-red-700 disabled:opacity-50 transition"
                :disabled="loading || !rejectNotes.trim()"
                @click="reject"
              >{{ loading ? 'Memproses...' : 'Konfirmasi Tolak' }}</button>
              <button
                type="button"
                class="rounded-lg border border-border px-5 py-2 max-lg:min-h-11 text-xs text-secondary hover:bg-surface-muted transition"
                :disabled="loading"
                @click="showRejectForm = false"
              >Batal</button>
            </div>
          </div>
        </div>
        <div v-else-if="submission.status === 'PENDING' && !props.readonly"
          class="shrink-0 border-t px-4 py-3 text-xs text-muted lg:px-6">
          Anda tidak berwenang mengotorisasi submission ini.
        </div>
      </div>
    </div>
  </Teleport>
</template>
