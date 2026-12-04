<script setup lang="ts">
import { CheckCircle2, Pencil, Plus, Trash2, X } from 'lucide-vue-next'
import { onMounted, reactive, ref, shallowRef, useId, watch } from 'vue'
import { useRouter } from 'vue-router'

import Button from '@/shared/components/Button.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import Card from '@/shared/components/Card.vue'
import CardContent from '@/shared/components/CardContent.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import Tooltip from '@/shared/components/Tooltip.vue'
import { api, ApiError } from '@/shared/api/client'
import { formatIdr } from '@/shared/utils/format'
import { useToast } from '@/shared/composables/useToast'

const dialogTitleId1 = useId()

// ── Types ─────────────────────────────────────────────────────────────────────

interface BudgetOwner { owner_id: string; owner_name: string }
interface Period { period_id: number; period_value: number }
interface BudgetItem {
  budget_id: number
  budget_code: string
  item_group: string
  item_name: string
  amount: number
  realization: number | null
  /** Ada edit/hapus (budget_update/budget_delete) yang menunggu otorisasi → baris dikunci. */
  on_hold?: boolean
}

interface BudgetList {
  rows: BudgetItem[]
  pagination: { page: number; limit: number; total: number; total_pages: number }
}

interface SelectOption { value: string; label: string }

/** Hasil save-and-submit otorisasi (entity `budget_update` / `budget_delete`). */
interface SubmitResponse { submission_id: number; status: string; entity_type?: string }

const HOLD_TITLE = 'Perubahan/penghapusan anggaran ini sedang menunggu otorisasi supervisor'

// ── State ─────────────────────────────────────────────────────────────────────

const router = useRouter()
const toast = useToast()

const owners = ref<SelectOption[]>([])
const periods = ref<SelectOption[]>([])
const selectedOwner = ref('')
const selectedPeriod = ref('')
const ownersLoading = shallowRef(false)
const periodsLoading = shallowRef(false)

const rows = ref<BudgetItem[]>([])
const loading = shallowRef(false)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const totalPages = shallowRef(1)
const totalRecords = shallowRef(0)

const changedItems = ref<Set<number>>(new Set())

const modalOpen = shallowRef(false)
const modalMode = shallowRef<'edit' | 'delete'>('edit')
const selectedItem = ref<BudgetItem | null>(null)
const saving = shallowRef(false)
const lastSubmission = ref<(SubmitResponse & { budget_code: string; kind: 'edit' | 'delete' }) | null>(null)

const form = reactive({
  budget_code: '',
  item_group: '',
  item_name: '',
  amount: 0,
})

// ── Lookup data ───────────────────────────────────────────────────────────────

async function loadOwners() {
  ownersLoading.value = true
  try {
    const res = await api.get<{ data: BudgetOwner[] }>('/api/finance/budget/owners')
    owners.value = (res.data ?? []).map((o) => ({
      value: o.owner_id,
      label: o.owner_name,
    }))
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat daftar pemilik')
  } finally {
    ownersLoading.value = false
  }
}

async function loadPeriods() {
  if (!selectedOwner.value) return
  periodsLoading.value = true
  try {
    const res = await api.get<{ data: Period[] }>(`/api/finance/budget/periods/${selectedOwner.value}`)
    periods.value = (res.data ?? []).map((p) => ({
      value: String(p.period_id),
      label: String(p.period_value),
    }))
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat periode')
  } finally {
    periodsLoading.value = false
  }
}

// ── Load budget data ──────────────────────────────────────────────────────────

async function loadBudgets() {
  if (!selectedOwner.value || !selectedPeriod.value) return

  loading.value = true
  changedItems.value.clear()
  try {
    const params = new URLSearchParams({
      owner_id: selectedOwner.value,
      period_id: selectedPeriod.value,
      page: String(page.value),
      limit: String(pageSize.value),
    })
    const res = await api.get<BudgetList>(`/api/finance/budget/?${params}`)
    rows.value = res.rows
    totalRecords.value = res.pagination.total
    totalPages.value = res.pagination.total_pages || 1
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat anggaran')
    rows.value = []
  } finally {
    loading.value = false
  }
}

watch(selectedOwner, () => {
  selectedPeriod.value = ''
  periods.value = []
  rows.value = []
  if (selectedOwner.value) loadPeriods()
})

watch(selectedPeriod, () => {
  page.value = 1
  if (selectedPeriod.value) loadBudgets()
})

// ── Modal handlers ────────────────────────────────────────────────────────────

function resetForm() {
  form.budget_code = ''
  form.item_group = ''
  form.item_name = ''
  form.amount = 0
}

function openEdit(item: BudgetItem) {
  if (item.on_hold) return
  modalMode.value = 'edit'
  selectedItem.value = item
  form.budget_code = item.budget_code
  form.item_group = item.item_group
  form.item_name = item.item_name
  form.amount = item.amount
  modalOpen.value = true
}

function openDelete(item: BudgetItem) {
  if (item.on_hold) return
  modalMode.value = 'delete'
  selectedItem.value = item
  form.budget_code = item.budget_code
  form.item_group = item.item_group
  form.item_name = item.item_name
  form.amount = item.amount
  modalOpen.value = true
}

function closeModal() {
  modalOpen.value = false
  selectedItem.value = null
  resetForm()
}

// ── Submit handlers ───────────────────────────────────────────────────────────

async function submitForm() {
  if (!form.budget_code.trim()) { toast.error('Kode Budget wajib diisi'); return }
  if (!form.item_group.trim()) { toast.error('Kelompok Kegiatan wajib diisi'); return }
  if (!form.item_name.trim()) { toast.error('Rincian Kebutuhan wajib diisi'); return }
  if (form.amount <= 0) { toast.error('Nilai Anggaran harus lebih dari 0'); return }

  if (!selectedItem.value) return

  saving.value = true
  try {
    // Edit lewat otorisasi (TRANS037): data anggaran baru berubah setelah disetujui supervisor.
    const budgetCode = form.budget_code.trim()
    const res = await api.put<SubmitResponse>(`/api/finance/budget/${selectedItem.value.budget_id}`, {
      budget_code: budgetCode,
      item_group: form.item_group.trim(),
      item_name: form.item_name.trim(),
      amount: form.amount,
    })
    lastSubmission.value = { ...res, budget_code: budgetCode, kind: 'edit' }
    toast.success(`Perubahan anggaran diajukan (submission #${res.submission_id}). Silakan diotorisasi.`)
    closeModal()
    loadBudgets()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengajukan perubahan anggaran')
  } finally {
    saving.value = false
  }
}

async function submitDelete() {
  const item = selectedItem.value
  if (!item) return
  saving.value = true
  try {
    // Hapus lewat otorisasi (`budget_delete`): baris baru terhapus setelah disetujui supervisor.
    const res = await api.delete<SubmitResponse>(`/api/finance/budget/${item.budget_id}`)
    lastSubmission.value = { ...res, budget_code: item.budget_code, kind: 'delete' }
    toast.success(`Penghapusan anggaran diajukan (submission #${res.submission_id}). Silakan diotorisasi.`)
    closeModal()
    loadBudgets()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengajukan penghapusan anggaran')
  } finally {
    saving.value = false
  }
}

// ── Inline edit ───────────────────────────────────────────────────────────────

function onAmountChange(budgetId: number) {
  // Budget on-hold tidak boleh direvisi (api-python juga menolak 409 BUDGET_ON_HOLD).
  if (rows.value.some((r) => r.budget_id === budgetId && r.on_hold)) return
  changedItems.value.add(budgetId)
}

async function submitRevision() {
  if (changedItems.value.size === 0) {
    toast.error('Tidak ada perubahan yang disimpan')
    return
  }

  const items = rows.value
    .filter((r) => changedItems.value.has(r.budget_id))
    .map((r) => ({ budget_id: r.budget_id, amount: r.amount }))

  loading.value = true
  try {
    await api.post('/api/finance/budget/revise', { items })
    toast.success('Revisi anggaran berhasil disimpan')
    changedItems.value.clear()
    loadBudgets()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal menyimpan revisi')
  } finally {
    loading.value = false
  }
}

onMounted(loadOwners)
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Revisi Anggaran" subtitle="Ubah dan revisi data anggaran yang sudah ada" />

    <!-- Filter card -->
    <Card>
      <CardContent class="p-5">
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4 items-end">
          <div>
            <label class="mb-1.5 block text-sm font-medium">
              Pemilik Anggaran <span class="text-red-500">*</span>
            </label>
            <SearchSelect
              v-model="selectedOwner"
              :options="owners"
              :loading="ownersLoading"
              placeholder="Pilih pemilik..."
            />
          </div>
          <div>
            <label class="mb-1.5 block text-sm font-medium">
              Periode <span class="text-red-500">*</span>
            </label>
            <SearchSelect
              v-model="selectedPeriod"
              :options="periods"
              :loading="periodsLoading"
              :disabled="!selectedOwner"
              placeholder="Pilih periode..."
            />
          </div>
        </div>

        <div class="flex justify-end gap-2 mt-4">
          <Button
            variant="outline"
            size="sm"
            :disabled="!selectedOwner || !selectedPeriod"
            @click="loadBudgets"
          >
            Muat Data
          </Button>
        </div>
      </CardContent>
    </Card>

    <!-- Toolbar + Table card (hanya muncul setelah muat data) -->
    <!-- Edit anggaran diajukan → menunggu otorisasi -->
    <div
      v-if="lastSubmission"
      class="flex flex-wrap items-center gap-3 rounded-lg border border-emerald-200 dark:border-emerald-500/30 bg-emerald-50 dark:bg-emerald-500/15 px-4 py-3 text-sm text-emerald-800 dark:text-emerald-300"
    >
      <CheckCircle2 class="h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
      <span class="flex-1">
        {{ lastSubmission.kind === 'delete' ? 'Penghapusan' : 'Perubahan' }} anggaran
        <span class="font-mono font-semibold">{{ lastSubmission.budget_code }}</span>
        diajukan (submission <span class="font-mono font-semibold">#{{ lastSubmission.submission_id }}</span>,
        status {{ lastSubmission.status }}).
        {{ lastSubmission.kind === 'delete' ? 'Anggaran dihapus' : 'Data berubah' }} setelah disetujui supervisor.
      </span>
      <Button size="sm" @click="router.push({ name: 'finance-monitoring-authorization' })">Lihat Otorisasi</Button>
      <button
        type="button"
        class="rounded p-1 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-100 dark:hover:bg-emerald-500/20"
        aria-label="Tutup"
        @click="lastSubmission = null"
      >
        <X aria-hidden="true" class="h-4 w-4" />
      </button>
    </div>

    <template v-if="rows.length > 0 || loading">
      <div class="rounded-xl border border-border bg-surface overflow-hidden">
        <!-- Toolbar -->
        <div class="px-4 py-2.5 border-b border-border flex items-center justify-between gap-3">
          <div></div>
          <div class="flex items-center gap-2">
            <Button size="sm" @click="router.push({ name: 'finance-budget-revise-create' })">
              <Plus class="w-3.5 h-3.5 mr-1" /> Tambah
            </Button>
          </div>
        </div>

        <!-- Pagination -->
        <div class="px-4 py-2 border-b border-border flex items-center justify-between">
          <span class="text-xs text-muted tabular-nums">
            <template v-if="loading">Memuat...</template>
            <template v-else-if="totalRecords > 0">
              {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, totalRecords) }}
              dari {{ totalRecords }} anggaran
            </template>
            <template v-else>Tidak ada anggaran</template>
          </span>
          <TablePagination
            :page="page"
            :total-pages="totalPages"
            :total="totalRecords"
            :page-size="pageSize"
            :loading="loading"
            unit="anggaran"
            @prev="page > 1 && (page--, loadBudgets())"
            @next="page < totalPages && (page++, loadBudgets())"
            @update:page-size="(s) => { pageSize = s; page = 1; loadBudgets() }"
          />
        </div>

        <!-- Table -->
        <div class="overflow-x-auto">
          <table class="w-full text-sm">
            <thead class="text-xs font-semibold text-secondary dark:text-muted bg-surface-muted dark:bg-surface-muted/50 border-b border-border">
              <tr>
                <th class="px-4 py-2 text-left font-medium">Kode Budget</th>
                <th class="px-4 py-2 text-left font-medium">Kelompok Kegiatan</th>
                <th class="px-4 py-2 text-left font-medium">Rincian Kebutuhan</th>
                <th class="px-4 py-2 text-right font-medium">Anggaran</th>
                <th class="px-4 py-2 text-right font-medium">Realisasi</th>
                <th class="px-4 py-2 text-right font-medium">Sisa</th>
                <th class="px-4 py-2 text-right font-medium w-20">Aksi</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-border">
              <tr v-if="loading">
                <td colspan="7" class="px-4 py-8 text-center text-muted">Memuat...</td>
              </tr>
              <tr v-else-if="rows.length === 0">
                <td colspan="7" class="px-4 py-8 text-center text-muted italic">
                  Tidak ada anggaran yang ditemukan.
                </td>
              </tr>
              <tr v-for="row in rows" :key="row.budget_id" class="hover:bg-muted/30">
                <td class="px-4 py-1 text-xs font-mono">
                  {{ row.budget_code }}
                  <span
                    v-if="row.on_hold"
                    class="ml-1.5 inline-flex items-center rounded-full bg-amber-100 px-1.5 py-0.5 font-sans text-2xs font-medium text-amber-800 dark:bg-amber-900/30 dark:text-amber-300"
                    :title="HOLD_TITLE"
                  >
                    Menunggu otorisasi
                  </span>
                </td>
                <td class="px-4 py-1 text-xs">{{ row.item_group }}</td>
                <td class="px-4 py-1 text-xs">{{ row.item_name }}</td>
                <td class="px-4 py-1 text-right text-xs">
                  {{ formatIdr(row.amount) }}
                </td>
                <td class="px-4 py-1 text-right text-xs">
                  {{ row.realization ? formatIdr(row.realization) : '—' }}
                </td>
                <td class="px-4 py-1 text-right text-xs font-medium">
                  {{
                    formatIdr(row.amount - (row.realization ?? 0))
                  }}
                </td>
                <td class="px-4 py-1 text-right">
                  <div class="flex items-center justify-end gap-1">
                    <Tooltip side="top">
                      <template #trigger>
                        <button aria-label="Ubah"
                          class="p-1 rounded hover:bg-muted transition-colors disabled:cursor-not-allowed disabled:opacity-40"
                          :disabled="row.on_hold"
                          @click="openEdit(row)"
                        >
                          <Pencil aria-hidden="true" class="w-3.5 h-3.5 text-muted-foreground" />
                        </button>
                      </template>
                      {{ row.on_hold ? HOLD_TITLE : 'Ubah' }}
                    </Tooltip>
                    <Tooltip side="top">
                      <template #trigger>
                        <button aria-label="Hapus"
                          class="p-1 rounded hover:bg-red-50 dark:hover:bg-red-500/15 transition-colors disabled:cursor-not-allowed disabled:opacity-40"
                          :disabled="row.on_hold"
                          @click="openDelete(row)"
                        >
                          <Trash2 aria-hidden="true" class="w-3.5 h-3.5 text-red-500" />
                        </button>
                      </template>
                      {{ row.on_hold ? HOLD_TITLE : 'Hapus' }}
                    </Tooltip>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Tombol simpan revisi (di bawah tabel jika ada perubahan) -->
      <div v-if="changedItems.size > 0" class="flex justify-end gap-2">
        <Button variant="outline" @click="changedItems.clear()">Batalkan Perubahan</Button>
        <Button @click="submitRevision">Simpan Revisi ({{ changedItems.size }} item)</Button>
      </div>
    </template>

    <!-- Form Modal -->
    <Teleport to="body">
      <div
        v-if="modalOpen"
        class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
        @click.self="closeModal"
      >
        <div role="dialog" aria-modal="true" :aria-labelledby="dialogTitleId1" class="w-full max-w-2xl rounded-xl border border-border bg-surface shadow-xl flex flex-col max-h-[90vh]">
          <!-- Header -->
          <div class="flex items-center justify-between border-b border-border px-6 py-4 shrink-0">
            <div>
              <h2 :id="dialogTitleId1" class="text-base font-semibold" :class="modalMode === 'delete' ? 'text-red-700 dark:text-red-300' : ''">
                {{ modalMode === 'edit' ? 'Ubah Anggaran' : 'Konfirmasi Hapus Anggaran' }}
              </h2>
              <p v-if="modalMode === 'delete'" class="text-xs mt-0.5 text-red-500">
                Periksa data berikut sebelum menghapus
              </p>
            </div>
            <button aria-label="Tutup"
              type="button"
              class="rounded-lg p-1.5 text-muted hover:bg-background transition-colors"
              @click="closeModal"
            >
              <X aria-hidden="true" class="w-4 h-4" />
            </button>
          </div>

          <!-- Body -->
          <div v-if="modalMode !== 'delete'" class="overflow-y-auto px-6 py-5 space-y-4">
            <div>
              <label class="mb-1 block text-xs font-medium">
                Kode Budget <span class="text-red-500">*</span>
              </label>
              <input
                v-model="form.budget_code"
                placeholder="mis. BUD-001"
                class="h-9 w-full rounded-lg border border-border px-2.5 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>

            <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label class="mb-1 block text-xs font-medium">
                  Kelompok Kegiatan <span class="text-red-500">*</span>
                </label>
                <input
                  v-model="form.item_group"
                  placeholder="mis. Program Zakat"
                  class="h-9 w-full rounded-lg border border-border px-2.5 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                />
              </div>
              <div>
                <label class="mb-1 block text-xs font-medium">
                  Rincian Kebutuhan <span class="text-red-500">*</span>
                </label>
                <input
                  v-model="form.item_name"
                  placeholder="mis. Operasional Kantor"
                  class="h-9 w-full rounded-lg border border-border px-2.5 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                />
              </div>
            </div>

            <div>
              <label class="mb-1 block text-xs font-medium">
                Nilai Anggaran <span class="text-red-500">*</span>
              </label>
              <input
                v-model.number="form.amount"
                type="number"
                placeholder="0"
                class="h-9 w-full rounded-lg border border-border px-2.5 text-sm tabular-nums focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>
          </div>

          <div v-else class="overflow-y-auto px-6 py-5 space-y-3 pointer-events-none select-none">
            <div>
              <p class="text-xs text-muted">Kode Budget</p>
              <p class="text-sm font-medium">{{ form.budget_code }}</p>
            </div>
            <div>
              <p class="text-xs text-muted">Kelompok Kegiatan</p>
              <p class="text-sm font-medium">{{ form.item_group }}</p>
            </div>
            <div>
              <p class="text-xs text-muted">Rincian Kebutuhan</p>
              <p class="text-sm font-medium">{{ form.item_name }}</p>
            </div>
            <div>
              <p class="text-xs text-muted">Nilai Anggaran</p>
              <p class="text-sm font-medium">{{ formatIdr(form.amount) }}</p>
            </div>
            <div class="rounded-lg border border-red-200 bg-red-50 dark:bg-red-900/10 dark:border-red-800 px-3 py-2 text-xs text-red-700 dark:text-red-400">
              ⚠ Penghapusan diajukan ke Otorisasi; data anggaran ini akan dihapus setelah disetujui
              supervisor. Selama menunggu, anggaran tidak dapat diubah, direvisi, atau dihapus lagi.
            </div>
          </div>

          <!-- Footer -->
          <div class="border-t border-border px-6 py-3 shrink-0 flex justify-end gap-2">
            <Button variant="outline" size="sm" @click="closeModal">Batal</Button>
            <button
              v-if="modalMode === 'delete'"
              type="button"
              class="inline-flex items-center gap-1.5 rounded-md bg-red-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-red-700 transition-colors disabled:opacity-60"
              :disabled="saving"
              @click="submitDelete"
            >
              {{ saving ? 'Mengajukan...' : 'Ajukan Penghapusan' }}
            </button>
            <Button v-else size="sm" :disabled="saving" @click="submitForm">
              {{ saving ? 'Mengajukan...' : 'Ajukan Perubahan' }}
            </Button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>
