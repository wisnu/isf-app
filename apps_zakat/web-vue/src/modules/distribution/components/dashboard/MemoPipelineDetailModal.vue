<script setup lang="ts">
import { AlertTriangle, ExternalLink } from 'lucide-vue-next'
import { computed, watch } from 'vue'

import { api } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import Modal from '@/shared/components/Modal.vue'
import { useFetch } from '@/shared/composables/useFetch'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'
import { formatIdr } from '@/shared/utils/format'

import { AGING_THRESHOLD_DAYS, STAGE_BADGE_CLASS, type MemoPipelineDetail, type MemoRealization } from './types'

const open = defineModel<boolean>('open', { required: true })

const props = defineProps<{
  memoId: number | null
  /** Nomor memo dari kartu — judul sementara selama detail dimuat. */
  memoNumber?: string | null
  /** Tampilkan tombol ke halaman memo (user punya menu jenis memo ini). */
  canOpenPage: boolean
}>()

const emit = defineEmits<{ 'open-page': [memoType: 'R' | 'N'] }>()

const toast = useToast()

// api.get sudah membuka amplop { data } → langsung MemoPipelineDetail.
const q = useFetch<MemoPipelineDetail>(() =>
  api.get<MemoPipelineDetail>(`/api/distribution/dashboard/memo-pipeline/${props.memoId}`),
)
const detail = computed(() => q.data.value)

async function load() {
  if (props.memoId == null) return
  q.data.value = null
  await q.load()
  if (q.error.value) toast.error(q.error.value)
}

watch(
  () => [open.value, props.memoId] as const,
  ([isOpen]) => {
    if (isOpen) void load()
  },
  { immediate: true },
)

const remaining = computed(() => {
  const d = detail.value
  return d ? Math.max(d.memo_amount - d.realized_amount, 0) : 0
})
const realizedPct = computed(() => {
  const d = detail.value
  if (!d || d.memo_amount <= 0) return 0
  return Math.round((d.realized_amount / d.memo_amount) * 100)
})
const detailTotal = computed(() => detail.value?.details.reduce((s, x) => s + x.amount, 0) ?? 0)

function advanceLabel(r: MemoRealization): string {
  return r.status_receivables === 'Y' ? 'Ya' : 'Tidak'
}

function lpjLabel(r: MemoRealization): string {
  if (r.status_receivables !== 'Y') return '-'
  return r.status_reclpj === 'Y' ? 'Sudah' : 'Belum'
}

function lpjClass(r: MemoRealization): string {
  if (r.status_receivables !== 'Y') return 'text-muted'
  return r.status_reclpj === 'Y'
    ? 'text-emerald-700 dark:text-emerald-300'
    : 'font-semibold text-amber-700 dark:text-amber-300'
}

function openPage() {
  const t = detail.value?.memo_type
  if (t) emit('open-page', t)
}
</script>

<template>
  <Modal v-model:open="open" size="xl">
    <template #header>
      <div class="flex flex-wrap items-center gap-2">
        <h2 class="text-base font-semibold text-foreground">
          {{ detail?.memo_number || memoNumber || 'Detail Memo' }}
        </h2>
        <span
          v-if="detail"
          class="px-2 py-0.5 text-2xs font-semibold rounded"
          :class="STAGE_BADGE_CLASS[detail.stage]"
        >{{ detail.stage_label }}</span>
        <span
          v-if="detail && detail.realized_amount > detail.memo_amount"
          class="px-2 py-0.5 text-2xs font-semibold rounded bg-red-50 text-red-700 dark:bg-red-500/15 dark:text-red-300"
        >Lebih realisasi</span>
        <span
          v-if="detail?.memo_type"
          class="px-2 py-0.5 text-2xs font-semibold rounded bg-surface-muted text-muted"
        >{{ detail.memo_type === 'R' ? 'Rutin' : 'Non Rutin' }}</span>
      </div>
      <p v-if="detail?.memo_subject" class="mt-0.5 text-xs text-muted">{{ detail.memo_subject }}</p>
    </template>

    <!-- Loading -->
    <div v-if="q.loading.value" class="space-y-3 animate-pulse" aria-busy="true">
      <div class="h-16 rounded-lg bg-surface-muted"></div>
      <div class="h-24 rounded-lg bg-surface-muted"></div>
      <div class="h-32 rounded-lg bg-surface-muted"></div>
    </div>

    <!-- Error -->
    <Alert v-else-if="q.error.value" variant="destructive">
      <AlertTriangle class="w-4 h-4 mt-0.5 shrink-0" aria-hidden="true" />
      <span class="flex-1">{{ q.error.value }}</span>
      <Button size="sm" variant="outline" @click="load">Coba lagi</Button>
    </Alert>

    <div v-else-if="detail" class="space-y-5">
      <!-- Info memo -->
      <dl class="grid grid-cols-2 sm:grid-cols-4 gap-x-4 gap-y-3 rounded-lg bg-surface-muted px-4 py-3 text-xs">
        <div>
          <dt class="text-muted">Tanggal Memo</dt>
          <dd class="font-medium text-foreground tabular-nums">{{ dmy(detail.memo_date) }}</dd>
        </div>
        <div>
          <dt class="text-muted">Umur</dt>
          <dd
            class="font-medium tabular-nums"
            :class="detail.age_days > AGING_THRESHOLD_DAYS && (detail.stage === 'memo' || detail.stage === 'partial')
              ? 'text-amber-700 dark:text-amber-300'
              : 'text-foreground'"
          >{{ detail.age_days }} hari</dd>
        </div>
        <div>
          <dt class="text-muted">Cabang</dt>
          <dd class="font-medium text-foreground">{{ detail.branch_code || '-' }}</dd>
        </div>
        <div>
          <dt class="text-muted">Inputer</dt>
          <dd class="font-medium text-foreground">{{ detail.user_input || '-' }}</dd>
        </div>
        <div class="col-span-2">
          <dt class="text-muted">Dari</dt>
          <dd class="font-medium text-foreground">{{ detail.memo_from || '-' }}</dd>
        </div>
        <div class="col-span-2">
          <dt class="text-muted">Kepada</dt>
          <dd class="font-medium text-foreground">{{ detail.memo_to || '-' }}</dd>
        </div>
      </dl>

      <!-- Ringkasan nominal -->
      <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div class="rounded-lg border border-border px-3 py-2">
          <p class="text-2xs uppercase tracking-wide text-muted">Nominal Memo</p>
          <p class="text-sm font-semibold text-foreground tabular-nums">{{ formatIdr(detail.memo_amount) }}</p>
        </div>
        <div class="rounded-lg border border-border px-3 py-2">
          <p class="text-2xs uppercase tracking-wide text-muted">Terealisasi ({{ realizedPct }}%)</p>
          <p class="text-sm font-semibold text-emerald-700 dark:text-emerald-300 tabular-nums">{{ formatIdr(detail.realized_amount) }}</p>
        </div>
        <div class="rounded-lg border border-border px-3 py-2">
          <p class="text-2xs uppercase tracking-wide text-muted">Sisa</p>
          <p class="text-sm font-semibold text-foreground tabular-nums">{{ formatIdr(remaining) }}</p>
        </div>
        <div class="rounded-lg border border-border px-3 py-2">
          <p class="text-2xs uppercase tracking-wide text-muted">Pengembalian</p>
          <p class="text-sm font-semibold text-foreground tabular-nums">{{ formatIdr(detail.return_amount) }}</p>
        </div>
      </div>

      <!-- Realisasi -->
      <section class="space-y-2">
        <h3 class="text-xs font-semibold uppercase tracking-wide text-foreground">
          Realisasi <span class="font-normal text-muted">({{ detail.realizations.length }})</span>
        </h3>
        <div class="overflow-x-auto rounded-lg border border-border">
          <table class="w-full text-xs">
            <thead class="bg-surface-muted text-left text-muted">
              <tr>
                <th class="px-3 py-2 font-medium">Tanggal</th>
                <th class="px-3 py-2 font-medium">Keterangan</th>
                <th class="px-3 py-2 font-medium">Lokasi</th>
                <th class="px-3 py-2 font-medium text-right">Nominal</th>
                <th class="px-3 py-2 font-medium">Uang Muka</th>
                <th class="px-3 py-2 font-medium">LPJ</th>
                <th class="px-3 py-2 font-medium text-right">Pengembalian</th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="!detail.realizations.length">
                <td colspan="7" class="px-3 py-4 text-center text-muted italic">Belum ada realisasi</td>
              </tr>
              <tr v-for="r in detail.realizations" :key="r.realization_id" class="border-t border-border">
                <td class="px-3 py-2 tabular-nums whitespace-nowrap">{{ dmy(r.realization_date) }}</td>
                <td class="px-3 py-2 text-foreground">{{ r.realization_description || '-' }}</td>
                <td class="px-3 py-2 text-muted">{{ r.realization_location || '-' }}</td>
                <td class="px-3 py-2 text-right tabular-nums">{{ formatIdr(r.realization_amount) }}</td>
                <td class="px-3 py-2">{{ advanceLabel(r) }}</td>
                <td class="px-3 py-2" :class="lpjClass(r)">{{ lpjLabel(r) }}</td>
                <td class="px-3 py-2 text-right tabular-nums">
                  {{ r.return_count ? formatIdr(r.return_amount) : '-' }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
      <!-- Rincian mustahiq -->
      <section class="space-y-2">
        <h3 class="text-xs font-semibold uppercase tracking-wide text-foreground">
          Rincian Mustahiq <span class="font-normal text-muted">({{ detail.details.length }})</span>
        </h3>
        <div class="overflow-x-auto rounded-lg border border-border">
          <table class="w-full text-xs">
            <thead class="bg-surface-muted text-left text-muted">
              <tr>
                <th class="px-3 py-2 font-medium">Mustahiq</th>
                <th class="px-3 py-2 font-medium">Produk</th>
                <th class="px-3 py-2 font-medium">Program</th>
                <th class="px-3 py-2 font-medium text-right">Nominal</th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="!detail.details.length">
                <td colspan="4" class="px-3 py-4 text-center text-muted italic">Tidak ada rincian</td>
              </tr>
              <tr v-for="d in detail.details" :key="d.memo_detail_id" class="border-t border-border">
                <td class="px-3 py-2 text-foreground">{{ d.mustahiq_name || '-' }}</td>
                <td class="px-3 py-2 text-muted">{{ d.product_name || '-' }}</td>
                <td class="px-3 py-2 text-muted">{{ d.program_detail_name || '-' }}</td>
                <td class="px-3 py-2 text-right tabular-nums">{{ formatIdr(d.amount) }}</td>
              </tr>
            </tbody>
            <tfoot v-if="detail.details.length > 1" class="border-t border-border bg-surface-muted">
              <tr>
                <td colspan="3" class="px-3 py-2 font-medium text-muted">Total</td>
                <td class="px-3 py-2 text-right font-semibold tabular-nums">{{ formatIdr(detailTotal) }}</td>
              </tr>
            </tfoot>
          </table>
        </div>
      </section>

    </div>

    <template #footer>
      <div class="flex items-center justify-end gap-2">
        <Button v-if="canOpenPage && detail" size="sm" variant="outline" @click="openPage">
          <ExternalLink class="w-3.5 h-3.5" aria-hidden="true" />
          Buka halaman memo
        </Button>
        <Button size="sm" @click="open = false">Tutup</Button>
      </div>
    </template>
  </Modal>
</template>
