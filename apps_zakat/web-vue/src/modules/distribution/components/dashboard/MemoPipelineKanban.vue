<script setup lang="ts">
import { ChevronLeft, ChevronRight, RefreshCw } from 'lucide-vue-next'
import { computed, nextTick, onMounted, shallowRef } from 'vue'
import { useRouter } from 'vue-router'

import { useAuthStore } from '@/app/stores/auth.store'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import Select from '@/shared/components/Select.vue'
import { formatIdr } from '@/shared/utils/format'

import {
  AGING_STAGES, MEMO_NON_REGULAR_KEY, MEMO_REGULAR_KEY, STAGE_SORT_OPTIONS,
  type MemoCard, type MemoStage, type MemoStageColumn, type StageSort,
} from './types'
import MemoPipelineCard from './MemoPipelineCard.vue'
import MemoPipelineDetailModal from './MemoPipelineDetailModal.vue'
import MemoPipelineStageModal from './MemoPipelineStageModal.vue'
import MemoPipelineSummary from './MemoPipelineSummary.vue'
import { openSinceIso, useMemoPipeline, type OpenSincePreset } from './useMemoPipeline'

const OPEN_SINCE_PRESETS: { value: OpenSincePreset; label: string }[] = [
  { value: 'last_12_months', label: '1 tahun terakhir' },
  { value: 'current_year', label: 'Tahun berjalan' },
]

const router = useRouter()
const auth = useAuthStore()
const { dateFrom, dateTo, memoType, mode, openSince, search, agedOnly, overRealizedOnly, loading, error, data,
  appliedParams, sorts, stageLoading, stageErrors, load, sortStage } = useMemoPipeline()

const canRegular = computed(() => auth.hasMenu(MEMO_REGULAR_KEY))
const canNonRegular = computed(() => auth.hasMenu(MEMO_NON_REGULAR_KEY))
const columns = computed(() => data.value?.stages ?? [])
const doneCollapsed = shallowRef(true)
const focused = shallowRef<'open' | 'awaiting_lpj' | null>(null)
const board = shallowRef<HTMLElement | null>(null)
const stageOpen = shallowRef(false)
const selectedStage = shallowRef<MemoStageColumn | null>(null)
const detailOpen = shallowRef(false)
const selected = shallowRef<MemoCard | null>(null)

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
async function focusStage(stage: MemoStage) {
  await nextTick()
  const target = board.value?.querySelector<HTMLElement>(`[data-stage="${stage}"]`)
  target?.focus({ preventScroll: true })
  target?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
}
function selectTile(tile: 'open' | 'aged' | 'awaiting_lpj' | 'over') {
  if (tile === 'aged') {
    agedOnly.value = !agedOnly.value
    focused.value = null
  } else if (tile === 'over') {
    overRealizedOnly.value = !overRealizedOnly.value
    focused.value = null
  } else {
    focused.value = focused.value === tile ? null : tile
    if (focused.value) void focusStage(tile === 'open' ? 'memo' : 'awaiting_lpj')
  }
}
onMounted(() => void load())
</script>

<template>
  <section class="space-y-3 min-w-0" aria-label="Posisi penyaluran per memo">
    <h2 class="text-sm font-semibold text-foreground">Posisi Penyaluran per Memo</h2>
    <div class="flex flex-wrap items-end gap-3">
      <fieldset class="space-y-1">
        <legend class="text-xs text-muted">Mode</legend>
        <div class="flex rounded-lg border border-border p-0.5 bg-surface-muted">
          <button type="button" class="rounded-md px-3 py-2 text-xs font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            :class="mode === 'open' ? 'bg-surface text-foreground shadow-sm' : 'text-muted'" :aria-pressed="mode === 'open'" @click="mode = 'open'">Belum selesai</button>
          <button type="button" class="rounded-md px-3 py-2 text-xs font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            :class="mode === 'range' ? 'bg-surface text-foreground shadow-sm' : 'text-muted'" :aria-pressed="mode === 'range'" @click="mode = 'range'">Rentang tanggal</button>
        </div>
      </fieldset>
      <fieldset v-if="mode === 'open'" class="space-y-1">
        <legend class="text-xs text-muted">Memo belum selesai sejak</legend>
        <div class="flex flex-wrap items-center gap-2">
          <DateField v-model="openSince" aria-label="Memo belum selesai sejak" />
          <div class="flex gap-1">
            <button v-for="p in OPEN_SINCE_PRESETS" :key="p.value" type="button"
              class="rounded-md border px-2 py-1.5 text-2xs font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              :class="openSince === openSinceIso(p.value) ? 'border-primary text-foreground bg-surface' : 'border-border text-muted hover:text-foreground'"
              :aria-pressed="openSince === openSinceIso(p.value)" @click="openSince = openSinceIso(p.value)">{{ p.label }}</button>
          </div>
        </div>
      </fieldset>
      <fieldset class="space-y-1">
        <legend class="text-xs text-muted">{{ mode === 'open' ? 'Periode memo selesai' : 'Periode memo' }}</legend>
        <div class="flex flex-wrap gap-2">
          <label class="flex items-center gap-1 text-xs text-muted">Dari <DateField v-model="dateFrom" /></label>
          <label class="flex items-center gap-1 text-xs text-muted">Sampai <DateField v-model="dateTo" /></label>
        </div>
      </fieldset>
      <div class="flex flex-col gap-1">
        <label for="memo-pipeline-type" class="text-xs text-muted">Jenis</label>
        <Select id="memo-pipeline-type" v-model="memoType" class="w-32">
          <option value="">Semua</option>
          <option value="R">Rutin</option>
          <option value="N">Non Rutin</option>
        </Select>
      </div>
      <div class="flex flex-col gap-1 min-w-0">
        <label for="memo-pipeline-search" class="text-xs text-muted">Cari memo</label>
        <Input id="memo-pipeline-search" v-model="search" type="search" maxlength="100" placeholder="Nomor atau perihal" />
      </div>
      <label class="flex items-center gap-1.5 h-9 text-xs text-muted">
        <input v-model="agedOnly" type="checkbox" class="accent-primary focus-visible:ring-2 focus-visible:ring-primary" /> Hanya &gt; 90 hari
      </label>
      <Button size="sm" variant="outline" :disabled="loading" aria-label="Muat ulang" title="Muat ulang" @click="load">
        <RefreshCw class="w-4 h-4" :class="loading ? 'animate-spin' : ''" aria-hidden="true" />
      </Button>
    </div>

    <MemoPipelineSummary :summary="data?.summary" :loading="loading && !data" :error="error" :aged-only="agedOnly"
      :over-realized-only="overRealizedOnly" :focused="focused" @select="selectTile" @retry="load" />

    <div v-if="loading && !data" class="flex gap-3 overflow-x-auto max-lg:w-full lg:grid lg:grid-cols-4" aria-busy="true">
      <div v-for="n in 4" :key="n" class="min-w-[260px] lg:min-w-0 flex-1 max-lg:shrink-0 rounded-xl border border-border bg-surface-muted p-3 space-y-2 animate-pulse">
        <div class="h-4 w-2/3 rounded bg-border" />
        <div v-for="k in 3" :key="k" class="h-24 rounded-lg bg-border" />
      </div>
    </div>
    <div v-else-if="columns.length" ref="board" class="flex gap-3 overflow-x-auto max-lg:w-full max-lg:max-w-full pb-1 lg:grid lg:overflow-visible transition-opacity"
      :aria-busy="loading" 
      :class="[doneCollapsed ? 'lg:grid-cols-[repeat(3,minmax(0,1fr))_minmax(0,0.65fr)]' : 'lg:grid-cols-4', loading ? 'opacity-60' : '']">
      <section v-for="col in columns" :key="col.stage" :data-stage="col.stage" tabindex="-1"
        :aria-label="col.label"
        class="min-w-[260px] lg:min-w-0 flex-1 max-lg:shrink-0 rounded-xl border border-border bg-surface-muted flex flex-col focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        :class="(focused === 'open' && AGING_STAGES.includes(col.stage)) || focused === col.stage ? 'ring-1 ring-primary' : ''">
        <header class="px-3 py-2.5 border-b border-border space-y-2">
          <div class="flex flex-wrap items-center justify-between gap-1">
            <h3 class="text-xs font-semibold uppercase tracking-wide text-foreground">{{ col.label }}</h3>
            <span class="px-1.5 py-px text-2xs font-semibold rounded bg-surface text-muted border border-border tabular-nums">{{ col.count }}</span>
          </div>
          <div class="text-xs text-muted tabular-nums break-words">
            {{ AGING_STAGES.includes(col.stage) ? 'Sisa' : 'Total' }} <span class="font-semibold text-foreground">{{ formatIdr(AGING_STAGES.includes(col.stage) ? col.remaining_amount : col.total_amount) }}</span>
          </div>
          <div v-if="col.aged_count && AGING_STAGES.includes(col.stage)" class="text-2xs font-medium text-red-700 dark:text-red-300">{{ col.aged_count }} memo &gt; 90 hari</div>
          <Select :key="`${sorts[col.stage]}-${stageErrors[col.stage] ?? ''}`" :model-value="sorts[col.stage]" size="sm" :aria-label="`Urutan ${col.label}`" :disabled="stageLoading[col.stage]"
            @update:model-value="sortStage(col.stage, $event as StageSort)">
            <option v-for="option in STAGE_SORT_OPTIONS" :key="option.value" :value="option.value">{{ option.value === 'amount' && col.stage !== 'done' ? 'Sisa terbesar' : option.label }}</option>
          </Select>
          <Button v-if="col.stage === 'done'" size="sm" variant="outline" class="w-full max-lg:hidden" :aria-expanded="!doneCollapsed" @click="doneCollapsed = !doneCollapsed">
            <component :is="doneCollapsed ? ChevronLeft : ChevronRight" class="w-3.5 h-3.5" aria-hidden="true" />
            {{ doneCollapsed ? 'Bentangkan' : 'Ciutkan' }}
          </Button>
        </header>
        <div class="p-2 space-y-2 flex-1 max-h-[560px] overflow-y-auto" :aria-busy="Boolean(stageLoading[col.stage])">
          <p v-if="stageLoading[col.stage]" class="text-xs text-muted px-2 py-2">Memuat...</p>
          <Alert v-if="stageErrors[col.stage]" variant="destructive">{{ stageErrors[col.stage] }}</Alert>
          <p v-if="!col.items.length" class="px-2 py-6 text-center text-xs text-muted italic">Tidak ada memo</p>
          <MemoPipelineCard v-for="(card, index) in col.items"
            :key="card.memo_id" :class="col.stage === 'done' && doneCollapsed && index >= 5 ? 'lg:hidden' : ''" :card="card" :stage="col.stage" @select="openCard" />
        </div>
        <footer class="px-3 py-2 border-t border-border">
          <Button size="sm" variant="outline" class="w-full" :disabled="!col.count || stageLoading[col.stage]" @click="openStage(col)">Lihat semua {{ col.count }}</Button>
        </footer>
      </section>
    </div>

    <MemoPipelineStageModal v-if="selectedStage && stageOpen" v-model:open="stageOpen"
      :column="selectedStage" :params="appliedParams" :initial-sort="sorts[selectedStage.stage]" @select="openCard" />
    <MemoPipelineDetailModal v-if="selected && detailOpen" v-model:open="detailOpen"
      :memo-id="selected.memo_id" :memo-number="selected.memo_number" :can-open-page="canOpenPage(selected.memo_type)" @open-page="openMemoPage" />
  </section>
</template>
