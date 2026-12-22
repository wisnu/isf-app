<script setup lang="ts">
import { useRoute, useRouter } from 'vue-router'
import { RefreshCw } from 'lucide-vue-next'
import { computed, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'

import StatusBadge from '@/modules/finance/components/authorization/StatusBadge.vue'
import SubmissionDetailDrawer from '@/modules/finance/components/authorization/SubmissionDetailDrawer.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Modal from '@/shared/components/Modal.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { api, ApiError } from '@/shared/api/client'
import { useAuthStore } from '@/app/stores/auth.store'
import { useBreakpoint } from '@/shared/composables/useBreakpoint'
import { useToast } from '@/shared/composables/useToast'
import { dmyt, todayIso, toIsoDate } from '@/shared/utils/date'
import {
  ACTION_BADGE_CLASS, ACTION_LABEL, ENTITY_TYPE_OPTIONS,
  canDecideSubmission, isActivelyProcessing, needsManualCheck, parsePayload, summaryText,
} from '@/types/authorization'
import type { SubmissionRow } from '@/types/authorization'

const toast = useToast()
const auth = useAuthStore()
const { isDesktop } = useBreakpoint()
const route = useRoute()
const router = useRouter()
const detailId = computed(() => {
  const id = route.query.id
  return typeof id === 'string' && /^\d+$/.test(id) && Number.isSafeInteger(Number(id)) && Number(id) > 0
    ? Number(id) : null
})
let detailRequest = 0

interface ListResponse {
  rows: SubmissionRow[]
  pagination: { page: number; limit: number; total: number; total_pages: number }
}
interface BulkResult { id: number; status: string; error?: string | null }

const BASE = '/api/finance/monitoring/authorization'

const rows = ref<SubmissionRow[]>([])
const total = shallowRef(0)
const totalPages = shallowRef(1)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const selectedIds = ref(new Set<number>())
const filterEntityType = shallowRef<string | null>(null)

function defaultDateFrom(): string {
  const d = new Date()
  d.setMonth(d.getMonth() - 1)
  return toIsoDate(d)
}
const filterDateFrom = shallowRef(defaultDateFrom())
const filterDateTo = shallowRef(todayIso())

const drawerOpen = shallowRef(false)
const drawerSubmission = ref<SubmissionRow | null>(null)
const bulkLoading = shallowRef(false)
const rejectModalOpen = shallowRef(false)
const bulkRejectNotes = ref('')

// Hanya PENDING yang bisa diotorisasi/ditolak; PROCESSING tampil sebagai informasi saja.
function isSelectable(row: SubmissionRow): boolean {
  return row.status === 'PENDING' && canDecideSubmission(auth.menuActions)
}

const selectableRows = computed(() => rows.value.filter(isSelectable))
const selectedRows = computed(() => selectableRows.value.filter((r) => selectedIds.value.has(r.id)))
const allSelected = computed(() =>
  selectableRows.value.length > 0 && selectableRows.value.every((r) => selectedIds.value.has(r.id)),
)
const someSelected = computed(() => selectedRows.value.length > 0 && !allSelected.value)

function toggleAll() {
  selectedIds.value = allSelected.value ? new Set() : new Set(selectableRows.value.map((r) => r.id))
}
function toggleRow(id: number) {
  const row = rows.value.find((r) => r.id === id)
  if (!row || !isSelectable(row)) return
  const next = new Set(selectedIds.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  selectedIds.value = next
}

/**
 * `silent` = auto-refresh: centang baris PENDING dipertahankan (hanya id yang masih
 * PENDING di halaman ini), agar refresh 5 detik tidak mengganggu pekerjaan checker.
 */
async function load(opts: { silent?: boolean } = {}) {
  loading.value = true
  errorMsg.value = null
  if (!opts.silent) selectedIds.value = new Set()
  try {
    const params = new URLSearchParams({ page: String(page.value), page_size: String(pageSize.value) })
    if (filterEntityType.value) params.set('entity_type', filterEntityType.value)
    if (filterDateFrom.value) params.set('date_from', filterDateFrom.value)
    if (filterDateTo.value) params.set('date_to', filterDateTo.value)
    const res = await api.get<ListResponse>(`${BASE}/pending/?${params}`)
    rows.value = res.rows ?? []
    if (opts.silent && selectedIds.value.size) {
      const stillSelectable = new Set(rows.value.filter(isSelectable).map((r) => r.id))
      selectedIds.value = new Set([...selectedIds.value].filter((id) => stillSelectable.has(id)))
    }
    total.value = res.pagination?.total ?? 0
    totalPages.value = res.pagination?.total_pages || 1
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data'
    if (!opts.silent) toast.error(errorMsg.value)
  } finally {
    loading.value = false
  }
}

function applyFilter() { page.value = 1; load() }
function prevPage() { if (page.value > 1) { page.value--; load() } }
function nextPage() { if (page.value < totalPages.value) { page.value++; load() } }
function changePageSize(s: number) { pageSize.value = s; page.value = 1; load() }

onMounted(() => load())

// Auto-refresh 5 dtk hanya selama ada PROCESSING yang masih bisa selesai sendiri.
// Baris PERLU_CEK_MANUAL diabaikan: statusnya hanya berubah lewat recovery manual.
const hasProcessing = computed(() => rows.value.some(isActivelyProcessing))
let refreshTimer: ReturnType<typeof setInterval> | null = null

function stopTimer() {
  if (refreshTimer) { clearInterval(refreshTimer); refreshTimer = null }
}

watch(hasProcessing, (val) => {
  if (val && !refreshTimer) {
    refreshTimer = setInterval(() => { if (!loading.value) load({ silent: true }) }, 5000)
  } else if (!val) {
    stopTimer()
  }
}, { immediate: true })

onUnmounted(() => {
  ++detailRequest
  stopTimer()
})

async function openDetail(id: number) {
  if (detailId.value !== id) {
    await router.replace({ query: { ...route.query, id: String(id) } })
    return
  }
  const request = ++detailRequest
  drawerOpen.value = false
  try {
    const detail = await api.get<SubmissionRow>(`${BASE}/submission/${id}`)
    if (request !== detailRequest || detailId.value !== id) return
    drawerSubmission.value = detail
    drawerOpen.value = true
  } catch {
    if (request !== detailRequest || detailId.value !== id) return
    toast.error('Submission tidak ditemukan atau Anda tidak berwenang')
    await closeDetail()
  }
}

async function closeDetail() {
  ++detailRequest
  drawerOpen.value = false
  drawerSubmission.value = null
  if (route.query.id === undefined) return
  const query = { ...route.query }
  delete query.id
  await router.replace({ query })
}

watch(() => route.query.id, () => {
  if (detailId.value !== null) {
    void openDetail(detailId.value)
  } else {
    ++detailRequest
    drawerOpen.value = false
    drawerSubmission.value = null
  }
}, { immediate: true })

async function bulkApprove() {
  const ids = selectedRows.value.map((r) => r.id)
  if (!ids.length || bulkLoading.value) return
  bulkLoading.value = true
  try {
    const res = await api.post<BulkResult[]>(`${BASE}/bulk/approve`, { ids })
    const failed = (res ?? []).filter((r) => r.error)
    if (failed.length) {
      toast.warning(`${failed.length} dari ${ids.length} submission gagal diotorisasi: ${failed[0].error}`)
    } else {
      toast.success(`${ids.length} submission diotorisasi`)
    }
    await load()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Otorisasi massal gagal')
  } finally {
    bulkLoading.value = false
  }
}

function openRejectModal() { bulkRejectNotes.value = ''; rejectModalOpen.value = true }

async function bulkReject() {
  const notes = bulkRejectNotes.value.trim()
  const ids = selectedRows.value.map((r) => r.id)
  if (!notes || !ids.length || bulkLoading.value) return
  bulkLoading.value = true
  try {
    const res = await api.post<BulkResult[]>(`${BASE}/bulk/reject`, { ids, notes })
    const failed = (res ?? []).filter((r) => r.error)
    if (failed.length) {
      toast.warning(`${failed.length} dari ${ids.length} submission gagal ditolak: ${failed[0].error}`)
    } else {
      toast.warning(`${ids.length} submission ditolak`)
    }
    rejectModalOpen.value = false
    await load()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Penolakan massal gagal')
  } finally {
    bulkLoading.value = false
  }
}

function actionOf(row: SubmissionRow): string {
  return String(parsePayload(row.payload).action ?? '')
}

function onDrawerDone() { load() }
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Otorisasi" subtitle="Daftar submission menunggu persetujuan atau sedang diproses">
      <template #actions>
        <Button variant="outline" size="sm" class="gap-1.5 h-8 text-xs" :disabled="loading" @click="load()">
          <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': loading }" />
          Refresh
        </Button>
      </template>
    </PageHeader>

    <div v-if="errorMsg" class="rounded-lg border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-4 py-3 text-sm text-red-700 dark:text-red-300">{{ errorMsg }}</div>

    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <!-- Toolbar: filter + bulk actions -->
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-end gap-3 max-lg:grid max-lg:grid-cols-2 max-[360px]:grid-cols-1">
        <div class="flex min-w-0 flex-col gap-1">
          <label class="text-xs font-medium text-muted">Dari Tanggal</label>
          <DateField v-model="filterDateFrom" />
        </div>
        <div class="flex min-w-0 flex-col gap-1">
          <label class="text-xs font-medium text-muted">Sampai Tanggal</label>
          <DateField v-model="filterDateTo" />
        </div>
        <div class="flex min-w-0 flex-col gap-1 max-lg:col-span-full">
          <label class="text-xs font-medium text-muted">Jenis Input</label>
          <select
            v-model="filterEntityType"
            class="h-9 rounded-lg px-2.5 text-xs border border-border bg-background focus:outline-none focus:ring-1 focus:ring-ring"
            @change="applyFilter"
          >
            <option v-for="et in ENTITY_TYPE_OPTIONS" :key="String(et.value)" :value="et.value">{{ et.label }}</option>
          </select>
        </div>
        <Button size="sm" class="max-lg:col-span-full max-lg:min-h-11" :disabled="loading" @click="applyFilter">Tampilkan</Button>

        <div v-if="selectedRows.length" class="ml-auto flex flex-wrap items-center gap-2 max-lg:fixed max-lg:inset-x-0 max-lg:bottom-[calc(3.5rem+env(safe-area-inset-bottom))] max-lg:z-40 max-lg:justify-center max-lg:border-t max-lg:border-border max-lg:bg-surface max-lg:p-3">
          <span class="text-xs font-medium text-muted max-lg:basis-full max-lg:text-center">{{ selectedRows.length }} dipilih</span>
          <button
            type="button"
            class="rounded border border-emerald-600 px-3 py-1 max-lg:min-h-11 text-xs font-medium text-emerald-700 dark:text-emerald-300 hover:bg-emerald-50 dark:hover:bg-emerald-500/15 transition disabled:opacity-50"
            :disabled="bulkLoading"
            @click="bulkApprove"
          >Otorisasi ({{ selectedRows.length }})</button>
          <button
            type="button"
            class="rounded border border-red-400 px-3 py-1 max-lg:min-h-11 text-xs font-medium text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 transition disabled:opacity-50"
            :disabled="bulkLoading"
            @click="openRejectModal"
          >Tolak ({{ selectedRows.length }})</button>
        </div>
      </div>

      <!-- Pagination (di ATAS tabel) -->
      <div class="px-4 py-2 border-b border-border flex flex-wrap gap-y-2 items-center justify-between">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading && !rows.length">Memuat...</template>
          <template v-else-if="total > 0">
            {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, total) }} dari {{ total }} data
          </template>
          <template v-else>Tidak ada data</template>
        </span>
        <TablePagination
          :page="page"
          :total-pages="totalPages"
          :total="total"
          :page-size="pageSize"
          unit="submission"
          @prev="prevPage"
          @next="nextPage"
          @update:page-size="changePageSize"
        />
      </div>

      <div v-if="isDesktop" class="overflow-x-auto">
        <table class="data-table">
          <thead>
            <tr>
              <th class="w-10">
                <input
                  type="checkbox"
                  :checked="allSelected"
                  :indeterminate="someSelected"
                  :disabled="!selectableRows.length"
                  class="cursor-pointer rounded border-border-strong disabled:cursor-not-allowed disabled:opacity-40"
                  @change="toggleAll"
                />
              </th>
              <th>Jenis</th>
              <th>Operasi</th>
              <th>Ringkasan</th>
              <th>Inputer</th>
              <th>Cabang</th>
              <th>Disubmit</th>
              <th class="text-center">Level</th>
              <th class="text-center">Status</th>
              <th class="text-right col-actions">Aksi</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading && !rows.length">
              <td colspan="10" class="py-8 text-center text-muted-foreground">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td colspan="10" class="py-8 text-center text-muted-foreground italic">
                Tidak ada submission menunggu atau diproses.
              </td>
            </tr>
            <tr v-for="row in rows" :key="row.id">
              <td>
                <input
                  v-if="isSelectable(row)"
                  type="checkbox"
                  :checked="selectedIds.has(row.id)"
                  class="cursor-pointer rounded border-border-strong"
                  @change="toggleRow(row.id)"
                />
                <input
                  v-else
                  type="checkbox"
                  disabled
                  class="cursor-not-allowed rounded border-border opacity-40"
                  :title="needsManualCheck(row) ? 'Perlu cek manual — tidak bisa diotorisasi ulang' : row.status === 'PENDING' ? 'Anda tidak berwenang mengotorisasi submission' : 'Sedang diproses'"
                />
              </td>
              <td class="font-medium">{{ row.entity_label }}</td>
              <td>
                <span
                  v-if="actionOf(row)"
                  class="inline-block rounded px-1.5 py-px text-2xs font-bold uppercase tracking-wide"
                  :class="ACTION_BADGE_CLASS[actionOf(row)] ?? 'bg-surface-muted text-secondary'"
                >{{ ACTION_LABEL[actionOf(row)] ?? actionOf(row) }}</span>
                <span v-else class="text-xs text-subtle">—</span>
              </td>
              <td class="max-w-[240px] truncate">{{ summaryText(row) }}</td>
              <td class="text-secondary">{{ row.submitted_by }}</td>
              <td class="text-secondary">{{ row.branch_code }}</td>
              <td class="whitespace-nowrap">{{ row.submitted_at ? dmyt(row.submitted_at) : '—' }}</td>
              <td class="text-center text-muted">{{ row.level_current }}/{{ row.level_required }}</td>
              <td class="text-center">
                <StatusBadge :status="row.status" :manual-check="needsManualCheck(row)" />
              </td>
              <td class="text-right">
                <button
                  type="button"
                  class="text-xs font-medium text-primary hover:underline"
                  @click="openDetail(row.id)"
                >Lihat Detail</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else class="space-y-2 p-2" :class="{ 'pb-28': selectedRows.length }">
        <label class="flex min-h-11 items-center gap-2 px-3 text-sm font-medium">
          <input type="checkbox" :checked="allSelected" :indeterminate="someSelected"
            :disabled="!selectableRows.length" class="size-5 rounded border-border-strong disabled:opacity-40"
            @change="toggleAll" />
          Pilih semua
        </label>
        <p v-if="loading && !rows.length" class="py-8 text-center text-muted">Memuat...</p>
        <p v-else-if="!rows.length" class="py-8 text-center text-muted">Tidak ada submission menunggu atau diproses.</p>
        <ul aria-label="Daftar submission" class="space-y-2">
          <li v-for="row in rows" :key="row.id" class="relative rounded-lg border border-border bg-surface">
            <label class="absolute left-1 top-1 z-10 flex size-11 items-center justify-center">
              <input type="checkbox" :aria-label="`Pilih submission #${row.id}`"
                :title="isSelectable(row) ? undefined : row.status === 'PENDING' ? 'Anda tidak berwenang mengotorisasi submission' : needsManualCheck(row) ? 'Perlu cek manual' : 'Sedang diproses'"
                :checked="selectedIds.has(row.id)" :disabled="!isSelectable(row)"
                class="size-5 rounded border-border-strong disabled:opacity-40" @change="toggleRow(row.id)" />
            </label>
            <button type="button" :aria-label="`Lihat Detail submission #${row.id}`"
              class="block w-full min-w-0 space-y-2 rounded-lg p-3 text-left focus-visible:outline-2 focus-visible:outline-primary"
              @click="openDetail(row.id)">
              <span class="flex min-h-7 items-center justify-between gap-2 pl-9">
                <span class="min-w-0 break-words text-sm font-semibold">{{ row.entity_label }}</span>
                <StatusBadge class="shrink-0" :status="row.status" :manual-check="needsManualCheck(row)" />
              </span>
              <span class="flex flex-wrap items-center gap-2 text-xs text-secondary">
                <span v-if="actionOf(row)" class="rounded px-1.5 py-px text-2xs font-bold uppercase tracking-wide"
                  :class="ACTION_BADGE_CLASS[actionOf(row)] ?? 'bg-surface-muted text-secondary'">{{ ACTION_LABEL[actionOf(row)] ?? actionOf(row) }}</span>
                <span class="break-all">{{ row.branch_code }} · {{ row.submitted_by }}</span>
              </span>
              <span class="block truncate text-xs">{{ summaryText(row) }}</span>
              <span class="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
                <span>{{ row.submitted_at ? dmyt(row.submitted_at) : '—' }}</span>
                <span>Level {{ row.level_current }}/{{ row.level_required }}</span>
              </span>
              <span class="block text-right text-xs font-medium text-primary">Lihat Detail</span>
            </button>
          </li>
        </ul>
      </div>
    </div>

    <SubmissionDetailDrawer
      :open="drawerOpen"
      :submission="drawerSubmission"
      @close="closeDetail"
      @approved="onDrawerDone"
      @rejected="onDrawerDone"
    />

    <!-- Modal catatan tolak massal -->
    <Modal v-if="rejectModalOpen" max-width="max-w-sm" @close="rejectModalOpen = false">
      <template #header>
        <h2 class="text-sm font-semibold">Tolak {{ selectedRows.length }} Submission</h2>
      </template>
      <div class="flex flex-col gap-1">
        <label class="text-xs font-medium text-muted">Alasan penolakan <span class="text-red-500">*</span></label>
        <textarea
          v-model="bulkRejectNotes"
          rows="4"
          maxlength="500"
          placeholder="Wajib diisi (maks. 500 karakter)"
          class="w-full rounded-lg border border-border bg-background px-2.5 py-2 text-xs resize-none focus:outline-none focus:ring-1 focus:ring-ring"
        />
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" class="max-lg:min-h-11" :disabled="bulkLoading" @click="rejectModalOpen = false">Batal</Button>
          <Button
            variant="destructive"
            size="sm"
            class="max-lg:min-h-11"
            :disabled="bulkLoading || !bulkRejectNotes.trim()"
            @click="bulkReject"
          >{{ bulkLoading ? 'Memproses...' : 'Tolak' }}</Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
