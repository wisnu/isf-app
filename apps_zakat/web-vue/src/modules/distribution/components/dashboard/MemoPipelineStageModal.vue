<script setup lang="ts">
import { AlertTriangle } from 'lucide-vue-next'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import { computed, onScopeDispose, shallowRef, watch } from 'vue'

import { api, type QueryParams } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import Modal from '@/shared/components/Modal.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'
import { formatIdr } from '@/shared/utils/format'

import { STAGE_SORT_OPTIONS, type MemoCard, type MemoStageColumn, type MemoStageResponse, type StageSort } from './types'
import { PIPELINE_PATH } from './useMemoPipeline'

const open = defineModel<boolean>('open', { required: true })
const props = defineProps<{ column: MemoStageColumn; params: QueryParams; initialSort: StageSort }>()
const emit = defineEmits<{ select: [card: MemoCard] }>()
const toast = useToast()
const sort = shallowRef(props.initialSort)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const result = shallowRef<MemoStageResponse | null>(null)
const loading = shallowRef(false)
const error = shallowRef<string | null>(null)
let latestRequest = 0
const total = computed(() => result.value?.pagination.total ?? 0)
const totalPages = computed(() => Math.max(1, result.value?.pagination.total_pages ?? 1))
const from = computed(() => total.value ? (page.value - 1) * pageSize.value + 1 : 0)
const to = computed(() => Math.min(page.value * pageSize.value, total.value))

async function load() {
  const request = ++latestRequest
  loading.value = true
  error.value = null
  try {
    const response = await api.get<MemoStageResponse>(`${PIPELINE_PATH}/stage/${props.column.stage}`, {
      ...props.params, sort: sort.value, page: page.value, page_size: pageSize.value,
    })
    if (request !== latestRequest) return
    page.value = response.pagination.page
    pageSize.value = response.pagination.page_size
    result.value = response
  } catch (e) {
    if (request !== latestRequest) return
    error.value = e instanceof Error ? e.message : 'Gagal memuat daftar memo'
    result.value = null
    toast.error(error.value)
  } finally {
    if (request === latestRequest) loading.value = false
  }
}

function changeSize(size: number) {
  pageSize.value = size
  page.value = 1
  void load()
}
function changeSort(value: StageSort) {
  sort.value = value
  page.value = 1
  void load()
}
function goto(target: number) {
  page.value = target
  void load()
}

watch(open, (visible) => {
  if (visible) void load()
  else {
    latestRequest++
    loading.value = false
  }
}, { immediate: true })
onScopeDispose(() => { latestRequest++ })
</script>

<template>
  <Modal v-model:open="open" :title="`Daftar Memo · ${column.label}`" size="3xl">
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="flex items-center gap-2 px-3 py-2 border-b border-border">
        <label for="memo-stage-sort" class="text-xs text-muted">Urutan</label>
        <Select id="memo-stage-sort" :model-value="sort" class="w-48"
          @update:model-value="changeSort($event as StageSort)">
          <option v-for="option in STAGE_SORT_OPTIONS" :key="option.value" :value="option.value">{{ option.value === 'amount' && column.stage !== 'done' ? 'Sisa terbesar' : option.label }}</option>
        </Select>
      </div>
      <div class="flex flex-wrap items-center justify-between gap-2 px-3 py-2 border-b border-border">
        <span class="text-xs text-muted tabular-nums" aria-live="polite">
          {{ loading ? 'Memuat...' : `Menampilkan ${from}–${to} dari ${total}` }}
        </span>
        <TablePagination :page="page" :total-pages="totalPages" :page-size="pageSize" :loading="loading"
          @prev="goto(page - 1)" @next="goto(page + 1)" @update:page-size="changeSize" />
      </div>
      <Alert v-if="error" variant="destructive">
        <AlertTriangle class="w-4 h-4 shrink-0" aria-hidden="true" />
        <span class="flex-1">{{ error }}</span>
        <Button size="sm" variant="outline" @click="load">Coba lagi</Button>
      </Alert>
      <div class="overflow-x-auto">
        <DataTable :value="loading ? [] : result?.rows ?? []" lazy :loading="loading" data-key="memo_id"
          class="w-full text-xs" :pt="{ table: { class: 'w-full' }, headerRow: { class: 'bg-surface-muted text-muted text-left' }, bodyRow: { class: 'border-t border-border hover:bg-surface-muted cursor-pointer' } }"
          @row-click="emit('select', $event.data as MemoCard)">
          <template #empty>{{ loading ? 'Memuat...' : 'Tidak ada memo' }}</template>
          <Column header="Nomor / Jenis" class="p-2 min-w-[10rem]">
            <template #body="{ data }">
              <button type="button" class="text-left font-semibold text-foreground hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                @click.stop="emit('select', data)">{{ data.memo_number }}</button>
              <div class="text-muted">{{ data.memo_type === 'R' ? 'Rutin' : 'Non Rutin' }}</div>
            </template>
          </Column>
          <Column field="memo_subject" header="Perihal" class="p-2 min-w-[12rem]" />
          <Column field="branch_code" header="Cabang" class="p-2" />
          <Column header="Tanggal" class="p-2 whitespace-nowrap"><template #body="{ data }">{{ dmy(data.memo_date) }}</template></Column>
          <Column header="Nominal" class="p-2 whitespace-nowrap text-right"><template #body="{ data }">{{ formatIdr(data.memo_amount) }}</template></Column>
          <Column header="Realisasi" class="p-2 whitespace-nowrap text-right"><template #body="{ data }">{{ formatIdr(data.realized_amount) }}<div v-if="data.over_realized" class="text-red-700 dark:text-red-300">Lebih realisasi</div></template></Column>
          <Column header="Sisa" class="p-2 whitespace-nowrap text-right"><template #body="{ data }">{{ formatIdr(data.remaining_amount) }}</template></Column>
          <Column header="Umur" class="p-2 whitespace-nowrap"><template #body="{ data }">{{ data.age_days }} hari</template></Column>
        </DataTable>
      </div>
    </div>
    <template #footer><div class="flex justify-end"><Button size="sm" @click="open = false">Tutup</Button></div></template>
  </Modal>
</template>
