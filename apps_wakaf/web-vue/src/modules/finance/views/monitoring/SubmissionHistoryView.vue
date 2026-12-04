<script setup lang="ts">
import { RefreshCw } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'

import BudgetOwnerDeleteModal from '@/modules/finance/components/parameter/BudgetOwnerDeleteModal.vue'
import BudgetOwnerFormModal from '@/modules/finance/components/parameter/BudgetOwnerFormModal.vue'
import StatusBadge from '@/modules/finance/components/authorization/StatusBadge.vue'
import SubmissionDetailDrawer from '@/modules/finance/components/authorization/SubmissionDetailDrawer.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Modal from '@/shared/components/Modal.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { useAuthStore } from '@/app/stores/auth.store'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { dmyt, todayIso, toIsoDate } from '@/shared/utils/date'
import {
  ACTION_BADGE_CLASS, ACTION_LABEL, ENTITY_TYPE_OPTIONS,
  needsManualCheck, parsePayload, summaryText,
} from '@/types/authorization'
import type { SubmissionRow } from '@/types/authorization'
import type { OwnerRow, RevisionContext } from '@/types/budget-owner'

interface ListResponse {
  rows: SubmissionRow[]
  pagination: { page: number; limit: number; total: number; total_pages: number }
}

const BASE = '/api/finance/monitoring/authorization'

const toast = useToast()
const auth = useAuthStore()

// ── Filter ────────────────────────────────────────────────────────────────────
function defaultDateFrom(): string {
  const d = new Date()
  d.setMonth(d.getMonth() - 1)
  return toIsoDate(d)
}
const filterDateFrom = shallowRef(defaultDateFrom())
const filterDateTo = shallowRef(todayIso())
const filterEntityType = shallowRef<string | null>(null)
const filterStatus = shallowRef<string | null>(null)

const statusOptions = [
  { label: 'Semua Status', value: null },
  { label: 'Menunggu', value: 'PENDING' },
  { label: 'Diproses', value: 'PROCESSING' },
  { label: 'Terotorisasi', value: 'AUTHORIZED' },
  { label: 'Ditolak', value: 'REJECTED' },
  { label: 'Draft', value: 'DRAFT' },
]

// ── Data ──────────────────────────────────────────────────────────────────────
const rows = ref<SubmissionRow[]>([])
const total = shallowRef(0)
const totalPages = shallowRef(1)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)

async function load() {
  loading.value = true
  errorMsg.value = null
  try {
    const params = new URLSearchParams({ page: String(page.value), page_size: String(pageSize.value) })
    if (filterEntityType.value) params.set('entity_type', filterEntityType.value)
    if (filterStatus.value) params.set('status', filterStatus.value)
    if (filterDateFrom.value) params.set('date_from', filterDateFrom.value)
    if (filterDateTo.value) params.set('date_to', filterDateTo.value)
    const res = await api.get<ListResponse>(`${BASE}/my-submissions/?${params}`)
    rows.value = res.rows ?? []
    total.value = res.pagination?.total ?? 0
    totalPages.value = res.pagination?.total_pages || 1
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat riwayat submission'
    toast.error(errorMsg.value)
    rows.value = []
  } finally {
    loading.value = false
  }
}

function applyFilter() { page.value = 1; load() }
function prevPage() { if (page.value > 1) { page.value--; load() } }
function nextPage() { if (page.value < totalPages.value) { page.value++; load() } }
function changePageSize(s: number) { pageSize.value = s; page.value = 1; load() }

onMounted(load)

function actionOf(row: SubmissionRow): string {
  return String(parsePayload(row.payload).action ?? '')
}

// ── Detail drawer (readonly; ambil detail agar approval_log lengkap) ─────────
const drawerOpen = shallowRef(false)
const drawerRow = ref<SubmissionRow | null>(null)

async function openDetail(row: SubmissionRow) {
  try {
    drawerRow.value = await api.get<SubmissionRow>(`${BASE}/submission/${row.id}`)
    drawerOpen.value = true
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat detail')
  }
}
function onDrawerClose() { drawerOpen.value = false; drawerRow.value = null }

// ── REJECTED budget_owner: ubah & kirim ulang / hapus ────────────────────────
const REVISE_MENU: Record<string, string> = {
  create: 'finance.parameter.budget_owner.create',
  edit: 'finance.parameter.budget_owner.edit',
  delete: 'finance.parameter.budget_owner.delete',
}

function isRejectedOwner(row: SubmissionRow): boolean {
  return row.status === 'REJECTED' && row.entity_type === 'budget_owner'
}
// BFF mensyaratkan menu yang sama (sesuai payload.action tersimpan) untuk revisi & hapus.
function canRevise(row: SubmissionRow): boolean {
  const key = REVISE_MENU[actionOf(row)]
  return isRejectedOwner(row) && !!key && auth.hasMenu(key)
}

const revisionRow = ref<SubmissionRow | null>(null)
const reviseFormOpen = shallowRef(false)
const reviseDeleteOpen = shallowRef(false)

const revision = computed<RevisionContext | null>(() =>
  revisionRow.value
    ? { submissionId: revisionRow.value.id, payload: parsePayload(revisionRow.value.payload) }
    : null,
)
const reviseMode = computed<'create' | 'edit'>(() => (actionOf(revisionRow.value!) === 'create' ? 'create' : 'edit'))

/** Data owner untuk modal hapus-revisi, dari snapshot `before` + owner_id payload. */
const reviseDeleteRow = computed<Pick<OwnerRow, 'owner_id' | 'owner_code' | 'owner_name' | 'is_detail'> | null>(() => {
  if (!revision.value) return null
  const pl = revision.value.payload
  const before = pl.before && typeof pl.before === 'object' ? (pl.before as Record<string, unknown>) : {}
  return {
    owner_id: Number(pl.owner_id),
    owner_code: String(before.owner_code ?? ''),
    owner_name: String(before.owner_name ?? ''),
    is_detail: String(before.is_detail ?? 'F'),
  }
})

function openRevise(row: SubmissionRow) {
  revisionRow.value = row
  if (actionOf(row) === 'delete') reviseDeleteOpen.value = true
  else reviseFormOpen.value = true
}
function closeRevise() {
  reviseFormOpen.value = false
  reviseDeleteOpen.value = false
  revisionRow.value = null
}
function onRevised() { closeRevise(); load() }

// Hapus submission (DRAFT/REJECTED milik sendiri)
const deleteTarget = ref<SubmissionRow | null>(null)
const deleting = shallowRef(false)

async function confirmDeleteSubmission() {
  if (!deleteTarget.value) return
  deleting.value = true
  try {
    await api.delete(`${BASE}/submission/${deleteTarget.value.id}`)
    toast.success('Submission dihapus')
    deleteTarget.value = null
    await load()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal menghapus submission')
  } finally {
    deleting.value = false
  }
}
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Riwayat Submission" subtitle="Daftar submission yang pernah Anda kirim">
      <template #actions>
        <Button variant="outline" size="sm" class="gap-1.5 h-8 text-xs" :disabled="loading" @click="load()">
          <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': loading }" />
          Refresh
        </Button>
      </template>
    </PageHeader>

    <div v-if="errorMsg" class="rounded-lg border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-4 py-3 text-sm text-red-700 dark:text-red-300">{{ errorMsg }}</div>

    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <!-- Toolbar -->
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-end gap-3">
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Dari Tanggal</label>
          <DateField v-model="filterDateFrom" />
        </div>
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Sampai Tanggal</label>
          <DateField v-model="filterDateTo" />
        </div>
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Jenis Input</label>
          <select
            v-model="filterEntityType"
            class="h-9 rounded-lg px-2.5 text-xs border border-border bg-background focus:outline-none focus:ring-1 focus:ring-ring"
          >
            <option v-for="et in ENTITY_TYPE_OPTIONS" :key="String(et.value)" :value="et.value">{{ et.label }}</option>
          </select>
        </div>
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Status</label>
          <select
            v-model="filterStatus"
            class="h-9 rounded-lg px-2.5 text-xs border border-border bg-background focus:outline-none focus:ring-1 focus:ring-ring"
          >
            <option v-for="s in statusOptions" :key="String(s.value)" :value="s.value">{{ s.label }}</option>
          </select>
        </div>
        <Button size="sm" :disabled="loading" @click="applyFilter">Tampilkan</Button>
      </div>

      <!-- Pagination (di ATAS tabel) -->
      <div class="px-4 py-2 border-b border-border flex items-center justify-between">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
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
          :loading="loading"
          unit="submission"
          @prev="prevPage"
          @next="nextPage"
          @update:page-size="changePageSize"
        />
      </div>

      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border">
            <tr>
              <th class="px-4 py-2 text-left font-medium">ID</th>
              <th class="px-4 py-2 text-left font-medium">Jenis</th>
              <th class="px-4 py-2 text-left font-medium">Operasi</th>
              <th class="px-4 py-2 text-left font-medium">Ringkasan</th>
              <th class="px-4 py-2 text-left font-medium">Disubmit</th>
              <th class="px-4 py-2 text-center font-medium">Level</th>
              <th class="px-4 py-2 text-center font-medium">Status</th>
              <th class="px-4 py-2 text-right font-medium">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading">
              <td colspan="8" class="px-4 py-8 text-center text-muted-foreground text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td colspan="8" class="px-4 py-8 text-center text-muted-foreground text-xs italic">
                Tidak ada submission pada periode ini.
              </td>
            </tr>
            <tr v-for="row in rows" :key="row.id" class="hover:bg-muted/30 transition-colors">
              <td class="px-4 py-1 font-mono text-xs text-subtle">#{{ row.id }}</td>
              <td class="px-4 py-1 text-xs font-medium">{{ row.entity_label ?? row.entity_type }}</td>
              <td class="px-4 py-1">
                <span
                  v-if="actionOf(row)"
                  class="inline-block rounded px-1.5 py-px text-2xs font-bold uppercase tracking-wide"
                  :class="ACTION_BADGE_CLASS[actionOf(row)] ?? 'bg-surface-muted text-secondary'"
                >{{ ACTION_LABEL[actionOf(row)] ?? actionOf(row) }}</span>
                <span v-else class="text-xs text-subtle">—</span>
              </td>
              <td class="px-4 py-1 text-xs max-w-[240px] truncate">{{ summaryText(row) }}</td>
              <td class="px-4 py-1 text-xs text-muted whitespace-nowrap">{{ row.submitted_at ? dmyt(row.submitted_at) : '—' }}</td>
              <td class="px-4 py-1 text-center text-xs text-muted">{{ row.level_current }}/{{ row.level_required }}</td>
              <td class="px-4 py-1 text-center">
                <StatusBadge :status="row.status" :manual-check="needsManualCheck(row)" />
              </td>
              <td class="px-4 py-1 text-right">
                <div class="flex items-center justify-end gap-3 whitespace-nowrap">
                  <button type="button" class="text-xs font-medium text-primary hover:underline" @click="openDetail(row)">
                    Lihat Detail
                  </button>
                  <button
                    v-if="canRevise(row)"
                    type="button"
                    class="text-xs font-medium text-amber-700 dark:text-amber-300 hover:underline"
                    @click="openRevise(row)"
                  >{{ actionOf(row) === 'delete' ? 'Kirim Ulang' : 'Ubah & Kirim Ulang' }}</button>
                  <button
                    v-if="canRevise(row)"
                    type="button"
                    class="text-xs font-medium text-red-600 dark:text-red-400 hover:underline"
                    @click="deleteTarget = row"
                  >Hapus</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <SubmissionDetailDrawer
      :submission="drawerRow"
      :open="drawerOpen"
      readonly
      @close="onDrawerClose"
    />

    <!-- Revisi (REJECTED → PUT save-and-submit/{id}) -->
    <BudgetOwnerFormModal
      v-if="reviseFormOpen && revision"
      :mode="reviseMode"
      :initial-data="null"
      :revision="revision"
      @close="closeRevise"
      @saved="onRevised"
    />
    <BudgetOwnerDeleteModal
      v-if="reviseDeleteOpen && revision && reviseDeleteRow"
      :row="reviseDeleteRow"
      :revision="revision"
      @close="closeRevise"
      @deleted="onRevised"
    />

    <!-- Konfirmasi hapus submission -->
    <Modal v-if="deleteTarget" max-width="max-w-sm" @close="deleteTarget = null">
      <template #header>
        <h2 class="text-sm font-semibold text-red-600 dark:text-red-400">Hapus Submission</h2>
      </template>
      <p class="text-xs text-muted-foreground">
        Submission <span class="font-mono">#{{ deleteTarget.id }}</span> ({{ summaryText(deleteTarget) }})
        akan dihapus permanen dari riwayat Anda.
      </p>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" :disabled="deleting" @click="deleteTarget = null">Batal</Button>
          <Button variant="destructive" size="sm" :disabled="deleting" @click="confirmDeleteSubmission">
            {{ deleting ? 'Menghapus...' : 'Hapus' }}
          </Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
