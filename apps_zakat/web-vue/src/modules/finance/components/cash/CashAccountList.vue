<script setup lang="ts">
import { Pencil, Plus, Search, Trash2 } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'

import Button from '@/shared/components/Button.vue'
import Card from '@/shared/components/Card.vue'
import CardContent from '@/shared/components/CardContent.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import Tooltip from '@/shared/components/Tooltip.vue'
import { api, ApiError } from '@/shared/api/client'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'
import { formatIdr } from '@/shared/utils/format'
import { FUND_CATEGORY_LABEL, type CashAccountRow } from '@/modules/finance/components/cash/cash-options'

// Daftar rekening kas (data nyata). Tulis (tambah/ubah/hapus) hanya lewat otorisasi `save-and-submit`.
const props = defineProps<{
  kind: 'cash_branch' | 'petty_cash'
  menuKey: string
  createRoute: string
  editRoute: string // nama route edit (param `accountNo`)
}>()

interface ListResponse {
  rows: CashAccountRow[]
  pagination: { page: number; page_size: number; total: number; total_pages: number }
}
interface Detail extends CashAccountRow {
  account_interface: string | null
  opening_date: string | null
}

const router = useRouter()
const toast = useToast()
const { canAdd, canEdit, canDelete } = usePermission(props.menuKey)

const isPetty = computed(() => props.kind === 'petty_cash')
const base = computed(() => (isPetty.value ? '/api/finance/master/petty-cash' : '/api/finance/master/cash-branch'))
const noun = computed(() => (isPetty.value ? 'Kas Kecil' : 'Kas Besar'))
const colCount = computed(() => (isPetty.value ? 10 : 8))

const rows = ref<CashAccountRow[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const totalPages = shallowRef(1)
const totalRecords = shallowRef(0)
const searchInput = ref('')

let searchTimer: ReturnType<typeof setTimeout> | null = null
watch(searchInput, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => { page.value = 1; void load() }, 400)
})

async function load() {
  loading.value = true
  errorMsg.value = null
  try {
    const params = new URLSearchParams({ page: String(page.value), page_size: String(pageSize.value) })
    if (searchInput.value.trim()) params.set('search', searchInput.value.trim())
    const res = await api.get<ListResponse>(`${base.value}/accounts?${params}`)
    rows.value = res.rows
    totalPages.value = res.pagination.total_pages || 1
    totalRecords.value = res.pagination.total
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : `Gagal memuat data rekening ${noun.value.toLowerCase()}`
    rows.value = []
  } finally {
    loading.value = false
  }
}

function prevPage() { if (page.value > 1) { page.value--; void load() } }
function nextPage() { if (page.value < totalPages.value) { page.value++; void load() } }
function changePageSize(size: number) { pageSize.value = size; page.value = 1; void load() }

const totalIdr = computed(() =>
  rows.value.filter((r) => r.currency_code === 'IDR').reduce((s, r) => s + (r.balance ?? 0), 0))

// ── Hapus (via otorisasi) ──────────────────────────────────────────────────────
const deleteOpen = shallowRef(false)
const deleteLoading = shallowRef(false)
const submitting = shallowRef(false)
const deleteError = shallowRef<string | null>(null)
const deleteDetail = ref<Detail | null>(null)

async function openDelete(accountNo: string) {
  deleteDetail.value = null
  deleteError.value = null
  deleteOpen.value = true
  deleteLoading.value = true
  try {
    deleteDetail.value = await api.get<Detail>(`${base.value}/accounts/${encodeURIComponent(accountNo)}`)
  } catch {
    toast.error('Gagal memuat detail rekening')
    deleteOpen.value = false
  } finally {
    deleteLoading.value = false
  }
}

async function submitDelete() {
  const d = deleteDetail.value
  if (!d) return
  submitting.value = true
  deleteError.value = null
  try {
    await api.post('/api/finance/monitoring/authorization/save-and-submit/', {
      entity_type: props.kind,
      module: 'keuangan',
      // branch_code = cabang rekening → BFF menolak (403) user single-branch di luar cabangnya
      payload: { action: 'delete', account_no: d.account_no, branch_code: d.branch_code },
    })
    toast.success('Permintaan hapus rekening dikirim untuk otorisasi')
    deleteOpen.value = false
    await load()
  } catch (e: unknown) {
    const msg = e instanceof ApiError ? e.message : 'Gagal mengirim pengajuan hapus'
    deleteError.value = msg
    toast.error(msg)
  } finally {
    submitting.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="space-y-4">
    <PageHeader
      :title="`Rekening ${noun}`"
      :subtitle="isPetty ? 'Daftar rekening petty cash milik LAZ' : 'Daftar rekening kas besar per cabang dan valuta'"
    >
      <template #actions>
        <Button v-if="canAdd" data-guide="cash-account-list.add" size="sm" class="gap-1.5 h-8 text-xs" @click="router.push({ name: createRoute })">
          <Plus class="w-3.5 h-3.5" />
          Tambah Rekening
        </Button>
      </template>
    </PageHeader>

    <div data-guide="cash-account-list.summary" class="grid grid-cols-1 sm:grid-cols-2 gap-3">
      <Card>
        <CardContent class="p-4">
          <p class="text-xs uppercase tracking-wide text-muted">Jumlah Rekening</p>
          <p class="text-2xl font-bold tabular-nums">{{ totalRecords }}</p>
        </CardContent>
      </Card>
      <Card>
        <CardContent class="p-4">
          <p class="text-xs uppercase tracking-wide text-muted">Total Saldo IDR (halaman ini)</p>
          <p class="text-2xl font-bold tabular-nums text-positive">{{ formatIdr(totalIdr) }}</p>
        </CardContent>
      </Card>
    </div>

    <div
      v-if="errorMsg"
      class="rounded-lg border border-red-200 bg-red-50 dark:bg-red-900/10 dark:border-red-800 px-4 py-3 text-sm text-red-700 dark:text-red-400"
    >
      <strong>Error:</strong> {{ errorMsg }}
    </div>

    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border flex items-center gap-3">
        <div data-guide="cash-account-list.search" class="relative">
          <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted pointer-events-none" />
          <Input size="sm" v-model="searchInput" placeholder="Cari no., nama, kode kas..." class="pl-8 pr-3 w-64" />
        </div>
      </div>

      <div data-guide="cash-account-list.pagination" class="px-4 py-2 border-b border-border flex items-center justify-between flex-wrap gap-x-3 gap-y-2">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="totalRecords > 0">
            {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, totalRecords) }}
            dari {{ totalRecords }} rekening
          </template>
          <template v-else>Tidak ada rekening</template>
        </span>
        <TablePagination
          :page="page"
          :total-pages="totalPages"
          :total="totalRecords"
          :page-size="pageSize"
          :loading="loading"
          unit="rekening"
          @prev="prevPage"
          @next="nextPage"
          @update:page-size="changePageSize"
        />
      </div>

      <div data-guide="cash-account-list.table" class="overflow-x-auto">
        <table v-stack-mobile class="data-table">
          <thead>
            <tr>
              <th>No. Rekening</th>
              <th>Nama Rekening</th>
              <th>Kode Kas</th>
              <th>Cabang</th>
              <th>Valuta</th>
              <th v-if="isPetty">Pemegang</th>
              <th v-if="isPetty">Jenis Dana</th>
              <th class="text-right">Saldo</th>
              <th class="text-center">Status</th>
              <th class="col-actions">Aksi</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading"><td :colspan="colCount" class="py-8 text-center text-muted">Memuat...</td></tr>
            <tr v-else-if="rows.length === 0">
              <td :colspan="colCount" class="py-8 text-center text-muted italic">Tidak ada rekening {{ noun.toLowerCase() }} yang ditemukan.</td>
            </tr>
            <tr v-for="r in rows" :key="r.account_no">
              <td class="font-mono tabular-nums whitespace-nowrap text-muted">{{ r.account_no }}</td>
              <td>{{ r.account_name ?? '—' }}</td>
              <td class="font-mono text-muted">{{ r.cash_code ?? '—' }}</td>
              <td class="text-muted">{{ r.branch_code ?? '—' }}</td>
              <td>
                <span class="inline-block text-2xs font-semibold px-1.5 py-px rounded bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300">
                  {{ r.currency_code ?? '—' }}
                </span>
              </td>
              <td v-if="isPetty" class="font-mono text-muted">{{ r.holder_username ?? '—' }}</td>
              <td v-if="isPetty" class="text-muted">{{ r.fund_category ? (FUND_CATEGORY_LABEL[r.fund_category] ?? r.fund_category) : '—' }}</td>
              <td class="text-right tabular-nums whitespace-nowrap font-medium">
                <template v-if="r.currency_code === 'IDR'">{{ r.balance != null ? formatIdr(r.balance) : '—' }}</template>
                <template v-else>{{ r.balance != null ? r.balance.toLocaleString('id-ID', { minimumFractionDigits: 2 }) : '—' }}</template>
              </td>
              <td class="text-center">
                <span
                  v-if="r.status === 'A'"
                  class="inline-block text-2xs font-semibold px-1.5 py-px rounded bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300"
                >Aktif</span>
                <span v-else class="inline-block text-2xs font-semibold px-1.5 py-px rounded bg-surface-muted text-muted">Non-aktif</span>
              </td>
              <td>
                <div class="flex items-center gap-1">
                  <Tooltip v-if="canEdit" side="top">
                    <template #trigger>
                      <button
                        aria-label="Ubah"
                        class="p-1.5 rounded hover:bg-muted text-muted-foreground hover:text-foreground transition-colors"
                        @click="router.push({ name: editRoute, params: { accountNo: r.account_no } })"
                      >
                        <Pencil aria-hidden="true" class="w-3.5 h-3.5" />
                      </button>
                    </template>
                    Ubah
                  </Tooltip>
                  <Tooltip v-if="canDelete" side="top">
                    <template #trigger>
                      <button
                        aria-label="Hapus"
                        class="p-1.5 rounded hover:bg-red-50 dark:hover:bg-red-500/15 text-muted-foreground hover:text-red-600 dark:hover:text-red-400 transition-colors"
                        @click="openDelete(r.account_no)"
                      >
                        <Trash2 aria-hidden="true" class="w-3.5 h-3.5" />
                      </button>
                    </template>
                    Hapus
                  </Tooltip>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <Modal v-model:open="deleteOpen" :title="`Ajukan Hapus Rekening — ${deleteDetail?.account_no ?? ''}`" size="md">
      <div v-if="deleteLoading" class="space-y-3">
        <div v-for="i in 3" :key="i" class="h-4 w-full rounded bg-muted/10 animate-pulse" />
      </div>
      <div v-else-if="deleteDetail" class="space-y-3">
        <dl class="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
          <div><dt class="text-2xs font-medium uppercase tracking-wide text-muted">No. Rekening</dt><dd class="font-mono text-xs">{{ deleteDetail.account_no }}</dd></div>
          <div><dt class="text-2xs font-medium uppercase tracking-wide text-muted">Nama Rekening</dt><dd class="text-xs">{{ deleteDetail.account_name ?? '—' }}</dd></div>
          <div><dt class="text-2xs font-medium uppercase tracking-wide text-muted">Cabang</dt><dd class="text-xs">{{ deleteDetail.branch_code ?? '—' }}</dd></div>
          <div><dt class="text-2xs font-medium uppercase tracking-wide text-muted">Valuta</dt><dd class="text-xs">{{ deleteDetail.currency_code ?? '—' }}</dd></div>
          <div><dt class="text-2xs font-medium uppercase tracking-wide text-muted">GL Interface</dt><dd class="font-mono text-xs">{{ deleteDetail.account_interface ?? '—' }}</dd></div>
          <div><dt class="text-2xs font-medium uppercase tracking-wide text-muted">Saldo</dt><dd class="tabular-nums text-xs">{{ deleteDetail.balance != null ? formatIdr(deleteDetail.balance) : '—' }}</dd></div>
          <div><dt class="text-2xs font-medium uppercase tracking-wide text-muted">Tgl Buka</dt><dd class="text-xs">{{ dmy(deleteDetail.opening_date) || '—' }}</dd></div>
        </dl>
        <div class="rounded-lg border border-red-200 bg-red-50 dark:bg-red-900/10 dark:border-red-800 px-3 py-2 text-xs text-red-700 dark:text-red-400">
          Pengajuan hapus akan diproses setelah disetujui supervisor. Rekening yang sudah memiliki transaksi atau saldo tidak dapat dihapus.
        </div>
        <div v-if="deleteError" class="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 dark:bg-red-900/10 dark:border-red-800 dark:text-red-400">
          {{ deleteError }}
        </div>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" :disabled="submitting" @click="deleteOpen = false">Batal</Button>
          <button
            type="button"
            class="inline-flex items-center gap-1.5 rounded-md bg-red-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-50 transition-colors"
            :disabled="submitting || deleteLoading || !deleteDetail"
            @click="submitDelete"
          >
            {{ submitting ? 'Mengirim...' : 'Ajukan Hapus' }}
          </button>
        </div>
      </template>
    </Modal>
  </div>
</template>
