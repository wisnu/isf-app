<script setup lang="ts">
import { AlertTriangle, Clock, RefreshCw, Undo2 } from 'lucide-vue-next'
import { computed, onMounted, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'

import { useAuthStore } from '@/app/stores/auth.store'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Select from '@/shared/components/Select.vue'
import { dmy } from '@/shared/utils/date'
import { formatIdr } from '@/shared/utils/format'

import {
  AGING_STAGES,
  AGING_THRESHOLD_DAYS,
  MEMO_NON_REGULAR_KEY,
  MEMO_REGULAR_KEY,
  type MemoCard,
  type MemoStageColumn,
} from './types'
import MemoPipelineDetailModal from './MemoPipelineDetailModal.vue'
import { useMemoPipeline } from './useMemoPipeline'

const router = useRouter()
const auth = useAuthStore()
const { dateFrom, dateTo, memoType, loading, error, data, load } = useMemoPipeline()

const canRegular = computed(() => auth.hasMenu(MEMO_REGULAR_KEY))
const canNonRegular = computed(() => auth.hasMenu(MEMO_NON_REGULAR_KEY))

const columns = computed<MemoStageColumn[]>(() => data.value?.stages ?? [])
const itemLimit = computed(() => data.value?.item_limit ?? 50)

// Lebar progress bar tanpa inline style: bucket 0–100 step 5 (kelas literal agar terdeteksi Tailwind).
const WIDTH_BUCKETS: Record<number, string> = {
  0: 'w-[0%]',
  5: 'w-[5%]',
  10: 'w-[10%]',
  15: 'w-[15%]',
  20: 'w-[20%]',
  25: 'w-[25%]',
  30: 'w-[30%]',
  35: 'w-[35%]',
  40: 'w-[40%]',
  45: 'w-[45%]',
  50: 'w-[50%]',
  55: 'w-[55%]',
  60: 'w-[60%]',
  65: 'w-[65%]',
  70: 'w-[70%]',
  75: 'w-[75%]',
  80: 'w-[80%]',
  85: 'w-[85%]',
  90: 'w-[90%]',
  95: 'w-[95%]',
  100: 'w-[100%]',
}

function progressPct(c: MemoCard): number {
  if (c.memo_amount <= 0) return 0
  return Math.min(100, Math.max(0, (c.realized_amount / c.memo_amount) * 100))
}

function widthClass(c: MemoCard): string {
  return WIDTH_BUCKETS[Math.round(progressPct(c) / 5) * 5] ?? 'w-[0%]'
}

function showAging(col: MemoStageColumn, c: MemoCard): boolean {
  return AGING_STAGES.includes(col.stage) && c.age_days > AGING_THRESHOLD_DAYS
}

function canOpenPage(memoType: 'R' | 'N' | null | undefined): boolean {
  return memoType === 'R' ? canRegular.value : memoType === 'N' ? canNonRegular.value : false
}

// ── Modal detail kartu ──
const detailOpen = shallowRef(false)
const selected = shallowRef<MemoCard | null>(null)

function openCard(c: MemoCard) {
  selected.value = c
  detailOpen.value = true
}

function openMemoPage(memoType: 'R' | 'N') {
  if (!canOpenPage(memoType)) return
  detailOpen.value = false
  void router.push({
    name: memoType === 'R' ? 'distribution-program-memo-regular' : 'distribution-program-memo-non-regular',
  })
}

watch([dateFrom, dateTo, memoType], () => void load())
onMounted(() => void load())
</script>

<template>
  <section class="space-y-3 max-lg:min-w-0" aria-label="Posisi penyaluran per memo">
    <div class="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h2 class="text-sm font-semibold text-foreground">Posisi Penyaluran per Memo</h2>
        <p class="text-xs text-muted">Setiap kartu adalah satu memo realisasi, dikelompokkan menurut tahap penyaluran.</p>
      </div>
      <div class="flex flex-wrap items-end gap-2">
        <div class="flex flex-col gap-1">
          <label class="text-xs text-muted">Tanggal Awal</label>
          <DateField v-model="dateFrom" />
        </div>
        <div class="flex flex-col gap-1">
          <label class="text-xs text-muted">Tanggal Akhir</label>
          <DateField v-model="dateTo" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="memo-pipeline-type" class="text-xs text-muted">Jenis</label>
          <Select id="memo-pipeline-type" v-model="memoType" class="w-36" aria-label="Jenis memo">
            <option value="">Semua</option>
            <option value="R">Rutin</option>
            <option value="N">Non Rutin</option>
          </Select>
        </div>
        <Button size="sm" variant="outline" :disabled="loading" aria-label="Muat ulang" title="Muat ulang" @click="load">
          <RefreshCw class="w-3.5 h-3.5" :class="loading ? 'animate-spin' : ''" aria-hidden="true" />
        </Button>
      </div>
    </div>

    <Alert v-if="error && !loading" variant="destructive">
      <AlertTriangle class="w-4 h-4 mt-0.5 shrink-0" aria-hidden="true" />
      <span class="flex-1">{{ error }}</span>
      <Button size="sm" variant="outline" @click="load">Coba lagi</Button>
    </Alert>

    <!-- Skeleton -->
    <div v-if="loading" class="flex gap-3 overflow-x-auto max-lg:w-full max-lg:max-w-full lg:grid lg:grid-cols-4 lg:overflow-visible" aria-busy="true">
      <div
        v-for="n in 4"
        :key="n"
        class="min-w-[260px] lg:min-w-0 flex-1 max-lg:shrink-0 rounded-xl border border-border bg-surface-muted p-3 space-y-2 animate-pulse"
      >
        <div class="h-4 w-2/3 rounded bg-border"></div>
        <div class="h-3 w-1/2 rounded bg-border"></div>
        <div v-for="k in 3" :key="k" class="h-20 rounded-lg bg-border"></div>
      </div>
    </div>

    <!-- Kolom kanban -->
    <div
      v-else-if="columns.length"
      class="flex gap-3 overflow-x-auto max-lg:w-full max-lg:max-w-full pb-1 lg:grid lg:grid-cols-4 lg:overflow-visible"
    >
      <div
        v-for="col in columns"
        :key="col.stage"
        class="min-w-[260px] lg:min-w-0 flex-1 max-lg:shrink-0 rounded-xl border border-border bg-surface-muted flex flex-col"
      >
        <header class="px-3 py-2.5 border-b border-border">
          <div class="flex items-center justify-between gap-2">
            <h3 class="text-xs font-semibold uppercase tracking-wide text-foreground">{{ col.label }}</h3>
            <span class="px-1.5 py-px text-2xs font-semibold rounded bg-surface text-muted border border-border tabular-nums">
              {{ col.count }}
            </span>
          </div>
          <div class="mt-0.5 text-xs text-muted tabular-nums">{{ formatIdr(col.total_amount) }}</div>
        </header>

        <div class="p-2 space-y-2 flex-1 max-h-[560px] overflow-y-auto">
          <p v-if="!col.items.length" class="px-2 py-6 text-center text-xs text-muted italic">Tidak ada memo</p>

          <button
            v-for="card in col.items"
            :key="card.memo_id"
            type="button"
            class="w-full text-left rounded-lg border border-border bg-surface p-2.5 space-y-1.5 cursor-pointer hover:border-blue-300 dark:hover:border-blue-500/40 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
            :aria-label="`Lihat detail memo ${card.memo_number}`"
            @click="openCard(card)"
          >
            <div class="flex items-start justify-between gap-2">
              <span class="text-xs font-semibold text-foreground truncate" :title="card.memo_number">{{ card.memo_number }}</span>
              <span
                class="shrink-0 px-1.5 py-px text-2xs font-semibold rounded"
                :class="card.memo_type === 'R'
                  ? 'bg-blue-50 text-blue-700 dark:bg-blue-500/15 dark:text-blue-300'
                  : 'bg-surface-muted text-muted'"
              >{{ card.memo_type === 'R' ? 'Rutin' : 'Non Rutin' }}</span>
            </div>
            <p class="text-xs text-muted truncate" :title="card.memo_subject ?? ''">{{ card.memo_subject || '-' }}</p>
            <div class="text-2xs text-muted tabular-nums">{{ dmy(card.memo_date) }}</div>

            <div
              class="h-1.5 w-full rounded-full bg-surface-muted overflow-hidden"
              role="progressbar"
              aria-label="Persentase terealisasi"
              :aria-valuenow="Math.round(progressPct(card))"
              aria-valuemin="0"
              aria-valuemax="100"
            >
              <div class="h-full rounded-full bg-emerald-500" :class="widthClass(card)"></div>
            </div>
            <div class="flex items-center justify-between text-2xs text-muted tabular-nums max-lg:flex-wrap max-lg:gap-1">
              <span>{{ formatIdr(card.realized_amount) }}</span>
              <span>{{ formatIdr(card.memo_amount) }}</span>
            </div>

            <div v-if="showAging(col, card) || card.has_return" class="flex flex-wrap gap-1">
              <span
                v-if="showAging(col, card)"
                class="inline-flex items-center gap-1 px-1.5 py-px text-2xs font-semibold rounded bg-amber-100 text-amber-700 dark:bg-amber-500/20 dark:text-amber-300"
              >
                <Clock class="w-3 h-3" aria-hidden="true" /> &gt; {{ AGING_THRESHOLD_DAYS }} hari
              </span>
              <span
                v-if="card.has_return"
                class="inline-flex items-center gap-1 px-1.5 py-px text-2xs font-semibold rounded bg-surface-muted text-muted"
              >
                <Undo2 class="w-3 h-3" aria-hidden="true" /> Ada pengembalian
              </span>
            </div>
          </button>
        </div>

        <footer v-if="col.count > col.items.length" class="px-3 py-1.5 border-t border-border text-2xs text-muted">
          Menampilkan {{ col.items.length || itemLimit }} dari {{ col.count }}
        </footer>
      </div>
    </div>

    <MemoPipelineDetailModal
      v-if="selected"
      v-model:open="detailOpen"
      :memo-id="selected.memo_id"
      :memo-number="selected.memo_number"
      :can-open-page="canOpenPage(selected.memo_type)"
      @open-page="openMemoPage"
    />
  </section>
</template>
