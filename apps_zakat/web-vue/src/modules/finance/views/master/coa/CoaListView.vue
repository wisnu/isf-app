<script setup lang="ts">
import { Check, Download, FileText, Folder, Pencil, Plus, RefreshCw, Search, Trash2, X } from 'lucide-vue-next'
import { computed, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'

import { useAuthStore } from '@/app/stores/auth.store'
import StatusBadge from '@/modules/finance/components/authorization/StatusBadge.vue'
import { COA_NAME_MAX, COA_TYPE_OPTIONS } from '@/modules/finance/views/master/coa/coa-types'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { todayIso } from '@/shared/utils/date'

interface CoaRow {
  code: string
  name: string | null
  type_code: string | null
  type_label: string
  level: number | null
  is_detail: boolean
  is_system: boolean
  parent: string | null
  balance: number
}

interface CoaList {
  rows: CoaRow[]
  stats: { total: number; by_type: Record<string, number> }
  pagination: { page: number; page_size: number; total: number; total_pages: number }
}

const TYPE_OPTIONS = COA_TYPE_OPTIONS

const TYPE_BADGE: Record<string, string> = {
  'Harta':      'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/30 dark:text-emerald-300',
  'Hutang':     'bg-rose-100 text-rose-800 dark:bg-rose-900/30 dark:text-rose-300',
  'Saldo Dana': 'bg-blue-100 text-blue-800 dark:bg-blue-900/30 dark:text-blue-300',
  'Pendapatan': 'bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300',
  'Biaya':      'bg-violet-100 text-violet-800 dark:bg-violet-900/30 dark:text-violet-300',
}

function typeBadgeClass(label: string) {
  return TYPE_BADGE[label] ?? 'bg-background text-muted border border-border'
}

interface CoaSubmission {
  id: number
  status: 'DRAFT' | 'PENDING' | 'PROCESSING' | 'AUTHORIZED' | 'REJECTED'
  submitted_by: string | null
  submitted_at: string | null
  payload: {
    action?: 'create' | 'edit' | 'delete'
    account_code?: string
    account_name?: string
    account_type?: string
  }
}

const ACTION_LABEL: Record<string, string> = { create: 'Tambah', edit: 'Ubah', delete: 'Hapus' }

const router = useRouter()
const toast = useToast()
const auth = useAuthStore()

// Aksi menu `finance.coa` (RBAC per payload.action: create→tambah, edit→edit, delete→hapus)
const canAction = (action: 'tambah' | 'edit' | 'hapus') =>
  (auth.menuActions['finance.coa'] ?? []).includes(action)

// ── Submissions (otorisasi) ────────────────────────────────────────────────────
const submissions = ref<CoaSubmission[]>([])

async function loadSubmissions() {
  try {
    const res = await api.get<{ rows: CoaSubmission[] }>(
      '/api/finance/monitoring/authorization/my-submissions/?entity_type=coa',
    )
    submissions.value = res.rows ?? []
  } catch {
    // silent
  }
}

// ── Data ──────────────────────────────────────────────────────────────────────
const allRows = ref<CoaRow[]>([])
const statsData = shallowRef<{ total: number; by_type: Record<string, number> } | null>(null)
const loading = shallowRef(false)
const exporting = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)

// ── Filter state ───────────────────────────────────────────────────────────────
const f = reactive({
  global: '',
  typeLabels: [] as string[],
  isDetail: null as boolean | null,
})

const hasActiveFilter = computed(
  () => f.global !== '' || f.typeLabels.length > 0 || f.isDetail !== null,
)

function clearFilters() {
  f.global = ''
  f.typeLabels = []
  f.isDetail = null
}

function toggleType(label: string) {
  const idx = f.typeLabels.indexOf(label)
  if (idx >= 0) f.typeLabels.splice(idx, 1)
  else f.typeLabels.push(label)
}

// ── Client-side filtering ──────────────────────────────────────────────────────
const filteredRows = computed(() => {
  let rows = allRows.value

  const g = f.global.trim().toLowerCase()
  if (g) rows = rows.filter(r =>
    r.code.toLowerCase().includes(g) ||
    (r.name ?? '').toLowerCase().includes(g) ||
    r.type_label.toLowerCase().includes(g) ||
    (r.parent ?? '').toLowerCase().includes(g),
  )

  if (f.typeLabels.length) {
    rows = rows.filter(r => f.typeLabels.includes(r.type_label))
  }

  if (f.isDetail !== null) {
    rows = rows.filter(r => r.is_detail === f.isDetail)
  }

  return rows
})

// ── Pagination client-side ─────────────────────────────────────────────────────
const pageSize = shallowRef(25)
const currentPage = shallowRef(1)

const totalPages = computed(() => Math.max(1, Math.ceil(filteredRows.value.length / pageSize.value)))
const pagedRows = computed(() => {
  const start = (currentPage.value - 1) * pageSize.value
  return filteredRows.value.slice(start, start + pageSize.value)
})

watch([() => f.global, () => f.typeLabels.length, () => f.isDetail], () => { currentPage.value = 1 })
watch(pageSize, () => { currentPage.value = 1 })

// ── API ────────────────────────────────────────────────────────────────────────
async function loadAll() {
  loading.value = true
  errorMsg.value = null
  try {
    const first = await api.get<CoaList>('/api/finance/master/coa/accounts?page=1&page_size=500')
    const restPages = Array.from({ length: first.pagination.total_pages - 1 }, (_, i) =>
      api.get<CoaList>(`/api/finance/master/coa/accounts?page=${i + 2}&page_size=500`)
    )
    const rest = await Promise.all(restPages)
    allRows.value = [...first.rows, ...rest.flatMap(r => r.rows)]
    statsData.value = first.stats
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat COA'
  } finally {
    loading.value = false
  }
}

async function exportXlsx() {
  exporting.value = true
  errorMsg.value = null
  try {
    const today = todayIso().replace(/-/g, '')
    const domain = (import.meta.env.VITE_PORTAL_DOMAIN as string | undefined) ?? ''
    const suggested = domain ? `coa-${domain}-${today}.xlsx` : `coa-${today}.xlsx`
    await api.downloadBlob('/api/finance/master/coa/accounts.xlsx', suggested)
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? `Export gagal: ${e.message}` : 'Export gagal'
  } finally {
    exporting.value = false
  }
}


// ── Ubah / Hapus (maker-checker) ─────────────────────────────────────────────
const editTarget = shallowRef<CoaRow | null>(null)
const editName = shallowRef('')
const deleteTarget = shallowRef<CoaRow | null>(null)
const acting = shallowRef(false)
const actionError = shallowRef<string | null>(null)

function openEdit(row: CoaRow) {
  editTarget.value = row
  editName.value = row.name ?? ''
  actionError.value = null
}

function openDelete(row: CoaRow) {
  deleteTarget.value = row
  actionError.value = null
}

async function submitAction(payload: Record<string, unknown>, okMessage: string): Promise<boolean> {
  acting.value = true
  actionError.value = null
  try {
    await api.post('/api/finance/monitoring/authorization/save-and-submit/', {
      entity_type: 'coa',
      module: 'keuangan',
      payload,
    })
    toast.success(okMessage)
    void loadSubmissions()
    return true
  } catch (e: unknown) {
    actionError.value = e instanceof Error ? e.message : 'Gagal mengirim pengajuan'
    toast.error(actionError.value)
    return false
  } finally {
    acting.value = false
  }
}

async function confirmEdit() {
  const row = editTarget.value
  if (!row) return
  const name = editName.value.trim()
  if (!name) { actionError.value = 'Nama rekening wajib diisi'; return }
  if (name === (row.name ?? '').trim()) { actionError.value = 'Tidak ada perubahan nama'; return }
  if (await submitAction(
    { action: 'edit', account_code: row.code, account_name: name },
    'Permintaan ubah rekening dikirim untuk otorisasi',
  )) editTarget.value = null
}

async function confirmDelete() {
  const row = deleteTarget.value
  if (!row) return
  if (await submitAction(
    { action: 'delete', account_code: row.code },
    'Permintaan hapus rekening dikirim untuk otorisasi',
  )) deleteTarget.value = null
}

onMounted(() => {
  void loadAll()
  void loadSubmissions()
})
</script>

<template>
  <div class="space-y-4">
    <!-- Header -->
    <PageHeader title="Chart of Accounts" subtitle="Akun perkiraan dari transaction.account">
      <template #actions>
        <Button variant="outline" size="sm" class="gap-1.5 h-8 text-xs" :disabled="loading" @click="loadAll">
          <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': loading }" />
          Reload
        </Button>
        <Button
          variant="outline" size="sm" data-guide="coa.export" class="gap-1.5 h-8 text-xs"
          :disabled="exporting || loading || !allRows.length"
          @click="exportXlsx"
        >
          <Download class="w-3.5 h-3.5" :class="{ 'animate-pulse': exporting }" />
          {{ exporting ? 'Mengekspor…' : 'Export Excel' }}
        </Button>
        <Button v-if="canAction('tambah')" data-guide="coa.add" size="sm" class="gap-1.5 h-8 text-xs" @click="router.push({ name: 'finance-coa-create' })">
          <Plus class="w-3.5 h-3.5" />
          Tambah Rekening
        </Button>
      </template>
    </PageHeader>

    <!-- Stats ringkas -->
    <div v-if="statsData" class="flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted">
      <span>Total: <strong class="text-foreground">{{ statsData.total }}</strong></span>
      <span v-for="(n, label) in statsData.by_type" :key="label">
        {{ label }}: <strong class="text-foreground">{{ n }}</strong>
      </span>
    </div>

    <Alert v-if="errorMsg" variant="destructive" class="py-2 text-xs">
      <strong>Error:</strong> {{ errorMsg }}
    </Alert>

    <!-- Pending submissions -->
    <div v-if="submissions.length > 0" class="rounded-lg border border-amber-200 bg-amber-50 dark:bg-amber-900/10 dark:border-amber-800 p-3">
      <p class="mb-2 text-xs font-semibold uppercase tracking-wide text-amber-700 dark:text-amber-400">
        Pengajuan Rekening ({{ submissions.length }})
      </p>
      <div class="space-y-1">
        <div
          v-for="sub in submissions"
          :key="sub.id"
          class="flex items-center gap-3 rounded bg-surface px-3 py-1.5 text-xs border border-border"
        >
          <span class="font-mono text-muted">#{{ sub.id }}</span>
          <span class="text-2xs font-semibold uppercase text-muted">{{ ACTION_LABEL[sub.payload.action ?? ''] ?? '—' }}</span>
          <span class="font-semibold">{{ sub.payload.account_code }}</span>
          <span class="text-muted truncate flex-1">{{ sub.payload.account_name }}</span>
          <StatusBadge :status="sub.status" />
        </div>
      </div>
    </div>

    <!-- Table card -->
    <div class="rounded-xl border border-border bg-surface overflow-hidden">

      <!-- Toolbar: filter + search -->
      <div data-guide="coa.filters" class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-3">
        <!-- Clear filter -->
        <div class="flex items-center gap-2 shrink-0">
          <Button
            variant="outline" size="sm" class="gap-1 h-7 text-xs"
            :disabled="!hasActiveFilter"
            @click="clearFilters"
          >
            <X class="w-3 h-3" />
            Clear
          </Button>
        </div>

        <!-- Type filter chips -->
        <div class="flex items-center gap-1 flex-wrap">
          <button
            v-for="t in TYPE_OPTIONS"
            :key="t.code"
            type="button"
            :class="[
              'text-2xs font-semibold uppercase px-1.5 py-px rounded border transition-colors cursor-pointer',
              f.typeLabels.includes(t.label)
                ? typeBadgeClass(t.label) + ' ring-1 ring-offset-1 ring-current'
                : 'border-border text-muted/60 hover:border-muted',
            ]"
            @click="toggleType(t.label)"
          >{{ t.label }}</button>
        </div>

        <!-- Sifat toggle -->
        <div class="flex items-center rounded-lg border border-border overflow-hidden text-xs shrink-0">
          <button
            v-for="opt in [{ v: null, l: 'Semua' }, { v: true, l: 'Detail' }, { v: false, l: 'Grup' }]"
            :key="String(opt.v)"
            type="button"
            :class="[
              'px-2.5 py-1 transition-colors border-r border-border last:border-0',
              f.isDetail === opt.v
                ? 'bg-primary text-primary-foreground font-medium'
                : 'text-muted hover:bg-background',
            ]"
            @click="f.isDetail = opt.v"
          >{{ opt.l }}</button>
        </div>

        <!-- Global search -->
        <div class="relative ml-auto">
          <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted pointer-events-none" />
          <Input
            size="sm"
            v-model="f.global"
            placeholder="Cari kode, nama, tipe…"
            class="pl-8 pr-3 w-52"
          />
        </div>
      </div>

      <!-- Pagination -->
      <div data-guide="coa.pagination" class="px-4 py-2 border-b border-border flex items-center justify-between flex-wrap gap-x-3 gap-y-2">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="allRows.length">
            {{ (currentPage - 1) * pageSize + 1 }}–{{ Math.min(currentPage * pageSize, filteredRows.length) }}
            dari {{ filteredRows.length }} akun
          </template>
        </span>
        <TablePagination
          :page="currentPage"
          :total-pages="totalPages"
          :total="filteredRows.length"
          :page-size="pageSize"
          :loading="loading"
          unit="akun"
          @prev="currentPage--"
          @next="currentPage++"
          @update:page-size="pageSize = $event"
        />
      </div>

      <!-- Native table -->
      <div class="overflow-x-auto">
        <table v-stack-mobile data-guide="coa.table" class="data-table">
          <thead>
            <tr>
              <th class="w-28">Kode</th>
              <th>Nama Akun</th>
              <th class="w-28">Tipe</th>
              <th class="w-24">Parent</th>
              <th class="text-center w-20">Sifat</th>
              <th v-if="canAction('edit') || canAction('hapus')" class="text-center w-20">Aksi</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td colspan="6" class="py-8 text-center text-muted">Memuat...</td>
            </tr>
            <tr v-else-if="pagedRows.length === 0">
              <td colspan="6" class="py-8 text-center text-muted italic">
                Tidak ada akun yang cocok dengan filter.
              </td>
            </tr>
            <tr
              v-for="r in pagedRows"
              :key="r.code"
            >
              <td class="font-mono tabular-nums text-muted">
                {{ r.code }}
              </td>
              <td>
                <div
                  class="flex items-center gap-1 leading-snug"
                  :style="{ paddingLeft: Math.max(0, r.level ?? 0) * 14 + 'px' }"
                >
                  <Folder v-if="!r.is_detail" class="w-3 h-3 text-muted/40 shrink-0" />
                  <FileText v-else class="w-3 h-3 text-muted/25 shrink-0" />
                  <span :class="!r.is_detail ? 'font-semibold' : ''">{{ r.name ?? '—' }}</span>
                </div>
              </td>
              <td>
                <span :class="['inline-block text-2xs font-semibold uppercase tracking-wide px-1.5 py-px rounded', typeBadgeClass(r.type_label)]">
                  {{ r.type_label }}
                </span>
              </td>
              <td class="font-mono text-muted/60">
                {{ r.parent ?? '—' }}
              </td>
              <td class="text-center">
                <span v-if="r.is_detail" class="inline-flex items-center gap-0.5 text-2xs font-medium px-1.5 py-px rounded bg-positive/10 text-positive border border-positive/20">
                  <Check class="w-2 h-2" /> DETAIL
                </span>
                <span v-else class="inline-block text-2xs font-medium px-1.5 py-px rounded bg-muted/10 text-muted border border-border">
                  GRUP
                </span>
              </td>
              <td v-if="canAction('edit') || canAction('hapus')" class="text-center">
                <span v-if="r.is_system" class="text-2xs text-muted">Sistem</span>
                <div v-else class="inline-flex items-center gap-1">
                  <button
                    v-if="canAction('edit')"
                    type="button"
                    class="rounded p-1 text-muted hover:bg-surface-muted hover:text-foreground"
                    :aria-label="`Ubah nama rekening ${r.code}`"
                    @click="openEdit(r)"
                  ><Pencil class="h-3.5 w-3.5" /></button>
                  <button
                    v-if="canAction('hapus')"
                    type="button"
                    class="rounded p-1 text-muted hover:bg-red-50 hover:text-red-600"
                    :aria-label="`Hapus rekening ${r.code}`"
                    @click="openDelete(r)"
                  ><Trash2 class="h-3.5 w-3.5" /></button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
    <!-- Ubah nama rekening -->
    <Modal :open="editTarget !== null" title="Ubah Nama Rekening" size="sm" @close="editTarget = null">
      <div v-if="editTarget" class="space-y-3">
        <Alert v-if="actionError" variant="destructive" class="py-2 text-xs">{{ actionError }}</Alert>
        <p class="text-xs text-muted">
          Hanya nama yang dapat diubah. Kode <span class="font-mono text-foreground">{{ editTarget.code }}</span>,
          tipe, induk, dan sifat rekening tidak berubah.
        </p>
        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Nama Rekening</label>
          <Input v-model="editName" :maxlength="COA_NAME_MAX" placeholder="Nama rekening" />
        </div>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" :disabled="acting" @click="editTarget = null">Batal</Button>
          <Button size="sm" :disabled="acting" @click="confirmEdit">{{ acting ? 'Mengirim...' : 'Submit Otorisasi' }}</Button>
        </div>
      </template>
    </Modal>

    <!-- Hapus rekening -->
    <Modal :open="deleteTarget !== null" title="Hapus Rekening" size="sm" @close="deleteTarget = null">
      <div v-if="deleteTarget" class="space-y-3">
        <Alert v-if="actionError" variant="destructive" class="py-2 text-xs">{{ actionError }}</Alert>
        <p class="text-sm">
          Ajukan penghapusan rekening
          <span class="font-mono font-semibold">{{ deleteTarget.code }}</span> — {{ deleteTarget.name }}?
        </p>
        <p class="text-xs text-muted">
          Rekening hanya dapat dihapus bila belum dipakai (jurnal, induk/CPA, GL interface, kas/bank) dan
          saldonya nol. Instance rekening di seluruh cabang ikut dihapus setelah disetujui supervisor.
        </p>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" :disabled="acting" @click="deleteTarget = null">Batal</Button>
          <Button size="sm" variant="destructive" :disabled="acting" @click="confirmDelete">{{ acting ? 'Mengirim...' : 'Ajukan Hapus' }}</Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
