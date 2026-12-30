<script setup lang="ts">
import { AlertTriangle, RefreshCw } from 'lucide-vue-next'
import { computed, onMounted, shallowRef } from 'vue'
import { useRouter } from 'vue-router'

import { useAuthStore } from '@/app/stores/auth.store'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import Select from '@/shared/components/Select.vue'
import { formatIdr } from '@/shared/utils/format'

import {
  AGING_STAGES, MEMO_NON_REGULAR_KEY, MEMO_REGULAR_KEY,
  type MemoCard, type MemoStageColumn,
} from './types'
import MemoPipelineCard from './MemoPipelineCard.vue'
import MemoPipelineDetailModal from './MemoPipelineDetailModal.vue'
import MemoPipelineStageModal from './MemoPipelineStageModal.vue'
import MemoPipelineSummary from './MemoPipelineSummary.vue'
import { PERIOD_OPTIONS, useMemoPipeline } from './useMemoPipeline'

/** Kolom Selesai ringkas: hanya beberapa kartu teratas, sisanya lewat "Lihat semua". */
const DONE_PREVIEW = 5

const router = useRouter()
const auth = useAuthStore()
const { period, memoType, agedOnly, overRealizedOnly, loading, error, data, appliedParams, load } = useMemoPipeline()

const canRegular = computed(() => auth.hasMenu(MEMO_REGULAR_KEY))
const canNonRegular = computed(() => auth.hasMenu(MEMO_NON_REGULAR_KEY))
const columns = computed(() => data.value?.stages ?? [])
const stageOpen = shallowRef(false)
const selectedStage = shallowRef<MemoStageColumn | null>(null)
const detailOpen = shallowRef(false)
const selected = shallowRef<MemoCard | null>(null)

function visibleItems(col: MemoStageColumn): MemoCard[] {
  return col.stage === 'done' ? col.items.slice(0, DONE_PREVIEW) : col.items
}
function canOpenPage(type: 'R' | 'N' | null | undefined): boolean {
  return type === 'R' ? canRegular.value : type === 'N' ? canNonRegular.value : false
}
function openCard(card: MemoCard) {
  stageOpen.value = false
  selected.value = card
  detailOpen.value = true
}
function openStage(column: MemoStageColumn) {
  selectedStage.value = column
  stageOpen.value = true
}
function openMemoPage(type: 'R' | 'N') {
  if (!canOpenPage(type)) return
  detailOpen.value = false
  void router.push({ name: type === 'R' ? 'distribution-program-memo-regular' : 'distribution-program-memo-non-regular' })
}
function toggleFilter(filter: 'aged' | 'over') {
  if (filter === 'aged') agedOnly.value = !agedOnly.value
  else overRealizedOnly.value = !overRealizedOnly.value
}
onMounted(() => void load())
</script>

<template>
  <section class="space-y-3 min-w-0" aria-label="Posisi penyaluran per memo">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <h2 class="text-sm font-semibold text-foreground">Posisi Penyaluran per Memo</h2>
      <div class="flex flex-wrap items-center gap-2" data-guide="dist-dashboard.pipeline-filters">
        <Select v-model="period" class="w-44" aria-label="Periode memo">
          <option v-for="p in PERIOD_OPTIONS" :key="p.value" :value="p.value">{{ p.label }}</option>
        </Select>
        <Select v-model="memoType" class="w-32" aria-label="Jenis memo">
          <option value="">Semua jenis</option>
          <option value="R">Rutin</option>
          <option value="N">Non Rutin</option>
        </Select>
        <Button size="sm" variant="outline" :disabled="loading" aria-label="Muat ulang" title="Muat ulang" @click="load">
          <RefreshCw class="w-4 h-4" :class="loading ? 'animate-spin' : ''" aria-hidden="true" />
        </Button>
      </div>
    </div>

    <Alert v-if="error && !loading" variant="destructive">
      <AlertTriangle class="w-4 h-4 mt-0.5 shrink-0" aria-hidden="true" />
      <span class="flex-1">{{ error }}</span>
      <Button size="sm" variant="outline" @click="load">Coba lagi</Button>
    </Alert>

    <MemoPipelineSummary data-guide="dist-dashboard.pipeline-summary" :summary="data?.summary" :loading="loading" :aged-only="agedOnly"
      :over-realized-only="overRealizedOnly" @toggle="toggleFilter" />
    <p v-if="period === 'all'" class="text-2xs text-muted">Kolom Selesai menampilkan memo 1 tahun terakhir.</p>

    <div v-if="loading && !data" class="flex gap-3 overflow-x-auto max-lg:w-full lg:grid lg:grid-cols-4" aria-busy="true">
      <div v-for="n in 4" :key="n" class="min-w-[260px] lg:min-w-0 flex-1 max-lg:shrink-0 rounded-xl border border-border bg-surface-muted p-3 space-y-2 animate-pulse">
        <div class="h-4 w-2/3 rounded bg-border" />
        <div v-for="k in 3" :key="k" class="h-20 rounded-lg bg-border" />
      </div>
    </div>
    <div v-else-if="columns.length" data-guide="dist-dashboard.pipeline-board"
      class="flex gap-3 overflow-x-auto max-lg:w-full max-lg:max-w-full pb-1 lg:grid lg:grid-cols-[repeat(3,minmax(0,1fr))_minmax(0,0.75fr)] lg:overflow-visible transition-opacity"
      :class="loading ? 'opacity-60' : ''" :aria-busy="loading">
      <section v-for="col in columns" :key="col.stage" :aria-label="col.label"
        class="min-w-[260px] lg:min-w-0 flex-1 max-lg:shrink-0 rounded-xl border border-border bg-surface-muted flex flex-col">
        <header class="px-3 py-2.5 border-b border-border">
          <div class="flex items-center justify-between gap-1">
            <h3 class="text-xs font-semibold uppercase tracking-wide text-foreground truncate">{{ col.label }}</h3>
            <span class="px-1.5 py-px text-2xs font-semibold rounded bg-surface text-muted border border-border tabular-nums">{{ col.count }}</span>
          </div>
          <div class="mt-0.5 text-xs text-muted tabular-nums truncate">
            {{ AGING_STAGES.includes(col.stage) ? 'Sisa' : 'Total' }}
            <span class="font-semibold text-foreground">{{ formatIdr(AGING_STAGES.includes(col.stage) ? col.remaining_amount : col.total_amount) }}</span>
          </div>
        </header>
        <div class="p-2 space-y-2 flex-1 max-h-[560px] overflow-y-auto">
          <p v-if="!col.items.length" class="px-2 py-6 text-center text-xs text-muted italic">Tidak ada memo</p>
          <MemoPipelineCard v-for="card in visibleItems(col)" :key="card.memo_id" :card="card" :stage="col.stage" @select="openCard" />
        </div>
        <footer v-if="col.count > visibleItems(col).length" class="px-2 py-1.5 border-t border-border">
          <button type="button" class="w-full rounded-md px-2 py-1.5 text-xs font-medium text-primary hover:bg-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            @click="openStage(col)">Lihat semua {{ col.count }}</button>
        </footer>
      </section>
    </div>

    <MemoPipelineStageModal v-if="selectedStage && stageOpen" v-model:open="stageOpen"
      :column="selectedStage" :params="appliedParams" :initial-sort="selectedStage.default_sort" @select="openCard" />
    <MemoPipelineDetailModal v-if="selected && detailOpen" v-model:open="detailOpen"
      :memo-id="selected.memo_id" :memo-number="selected.memo_number" :can-open-page="canOpenPage(selected.memo_type)" @open-page="openMemoPage" />
  </section>
</template>
