<script setup lang="ts">
import { CheckCircle2, Eye, Pencil, Plus, Search, X, XCircle } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'

import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { useAuthStore } from '@/app/stores/auth.store'
import { dmy } from '@/shared/utils/date'
import { KIND_META } from '@/modules/fundraising/types/account-manager'
import type {
  AccountManagerKind,
  AccountManagerListResponse,
  AccountManagerPendingItem,
  AccountManagerRow,
} from '@/modules/fundraising/types/account-manager'

const props = defineProps<{ kind: AccountManagerKind }>()

const router = useRouter()
const toast = useToast()
const auth = useAuthStore()

const meta = computed(() => KIND_META[props.kind])
const isExternal = computed(() => props.kind === 'external')
const colCount = computed(() => (isExternal.value ? 9 : 8))
const apiBase = computed(() => `/api/fundraising/account-managers/${props.kind}`)

function can(action: string): boolean {
  return (auth.menuActions[meta.value.menuKey] ?? []).includes(action)
}

const rows = ref<AccountManagerRow[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const totalPages = shallowRef(1)
const totalRec = shallowRef(0)
const pageSize = shallowRef(25)
const searchInput = ref('')
const filterStatus = shallowRef('')

let searchTimer: ReturnType<typeof setTimeout> | null = null
watch(searchInput, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => { page.value = 1; loadData() }, 300)
})
watch(filterStatus, () => { page.value = 1; loadData() })

// ── Pengajuan tertunda (otorisasi) ─────────────────────────────────────────────
const pending = ref<AccountManagerPendingItem[]>([])
const pendingById = computed(() => {
  const m = new Map<number, AccountManagerPendingItem>()
  for (const p of pending.value) if (p.account_manager_id != null) m.set(p.account_manager_id, p)
  return m
})
const pendingNewCount = computed(() => pending.value.filter(p => p.action === 'create').length)

async function loadPending() {
  try {
    const res = await api.get<{ data: AccountManagerPendingItem[] }>(`${apiBase.value}/pending`)
    pending.value = res?.data ?? []
  } catch {
    pending.value = [] // informasi pelengkap — gagal tidak mengganggu daftar
  }
}

async function loadData() {
  loadPending()
  loading.value = true; errorMsg.value = null
  try {
    const params = new URLSearchParams({ page: String(page.value), page_size: String(pageSize.value) })
    if (searchInput.value.trim()) params.set('search', searchInput.value.trim())
    if (filterStatus.value) params.set('status', filterStatus.value)
    const res = await api.get<AccountManagerListResponse>(`${apiBase.value}?${params}`)
    rows.value = res.rows
    totalPages.value = res.pagination.total_pages || 1
    totalRec.value = res.pagination.total
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data'
    rows.value = []
  } finally {
    loading.value = false
  }
}

function prevPage() { if (page.value > 1) { page.value--; loadData() } }
function nextPage() { if (page.value < totalPages.value) { page.value++; loadData() } }
function changePageSize(s: number) { pageSize.value = s; page.value = 1; loadData() }

function goCreate() { router.push({ name: `${meta.value.routePrefix}-new` }) }
function goView(row: AccountManagerRow) {
  router.push({ name: `${meta.value.routePrefix}-detail`, params: { id: row.account_manager_id } })
}
function goEdit(row: AccountManagerRow) {
  if (pendingById.value.has(row.account_manager_id)) {
    toast.warning('Data ini masih memiliki perubahan yang menunggu otorisasi.')
    return
  }
  router.push({ name: `${meta.value.routePrefix}-edit`, params: { id: row.account_manager_id } })
}

// ── Aktifkan / Nonaktifkan (konfirmasi) ───────────────────────────────────────
const modalOpen = shallowRef(false)
const modalLoading = shallowRef(false)
const modalError = shallowRef<string | null>(null)
const selectedRow = ref<AccountManagerRow | null>(null)
const nextStatus = shallowRef<'A' | 'N'>('N')

function closeModal() { modalOpen.value = false }
function openStatus(row: AccountManagerRow, s: 'A' | 'N') {
  selectedRow.value = row; nextStatus.value = s; modalError.value = null; modalOpen.value = true
}

async function confirmStatus() {
  if (!selectedRow.value) return
  modalLoading.value = true; modalError.value = null
  try {
    await api.patch(`${apiBase.value}/${selectedRow.value.account_manager_id}/status`, { status: nextStatus.value })
    toast.success(`ZIS Account Manager berhasil ${nextStatus.value === 'A' ? 'diaktifkan' : 'dinonaktifkan'}.`)
    closeModal(); loadData()
  } catch (e) {
    const msg = e instanceof ApiError ? e.message : 'Gagal mengubah status.'
    modalError.value = msg
    toast.error(msg)
  } finally {
    modalLoading.value = false
  }
}

function kindLabel(k: string | null): string {
  return k === 'C' ? 'Korporat' : k === 'P' ? 'Personal' : '—'
}

// Prop kind bisa berganti saat pindah antar route yang memakai komponen sama.
watch(() => props.kind, () => { page.value = 1; searchInput.value = ''; filterStatus.value = ''; loadData() })

onMounted(loadData)
</script>

<template>
  <div class="space-y-4">
    <PageHeader :title="`Data ${meta.title}`" :subtitle="isExternal ? 'Daftar ZIS Account Manager independen (eksternal)' : 'Daftar ZIS Account Manager dari karyawan'">
      <template #actions>
        <Button v-if="can('tambah')" size="sm" class="gap-1.5 h-8 text-xs" @click="goCreate">
          <Plus class="w-3.5 h-3.5" /> Tambah
        </Button>
      </template>
    </PageHeader>

    <div v-if="pendingNewCount > 0" class="rounded-lg border border-blue-200 dark:border-blue-500/30 bg-blue-50 dark:bg-blue-500/15 px-4 py-2.5 text-xs text-blue-800 dark:text-blue-200">
      {{ pendingNewCount }} pengajuan baru menunggu otorisasi (belum muncul di daftar sampai disetujui).
    </div>

    <div v-if="errorMsg" class="rounded-lg border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-4 py-3 text-sm text-red-700 dark:text-red-300">{{ errorMsg }}</div>

    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <!-- Toolbar -->
      <div class="px-4 py-2.5 border-b border-border flex items-center gap-3 flex-wrap">
        <div class="relative flex-1 max-w-xs">
          <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted-foreground" />
          <Input v-model="searchInput" size="sm" class="w-full pl-8 pr-8" type="text" placeholder="Cari kode / nama / no HP..." />
          <button v-if="searchInput" aria-label="Hapus pencarian" class="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground" @click="searchInput = ''">
            <X aria-hidden="true" class="w-3 h-3" />
          </button>
        </div>
        <Select v-model="filterStatus" size="sm">
          <option value="">Semua Status</option>
          <option value="A">Aktif</option>
          <option value="N">NonAktif</option>
        </Select>
      </div>

      <!-- Pagination (di atas tabel) -->
      <div class="px-4 py-2 border-b border-border flex items-center justify-between">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="totalRec > 0">
            Showing {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, totalRec) }} of {{ totalRec }} records
          </template>
          <template v-else>Tidak ada data</template>
        </span>
        <TablePagination :page="page" :total-pages="totalPages" :total="totalRec" :page-size="pageSize"
          @prev="prevPage" @next="nextPage" @update:page-size="changePageSize" />
      </div>

      <!-- Tabel -->
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-xs font-semibold text-secondary dark:text-muted bg-surface-muted dark:bg-surface-muted/50 border-b border-border">
            <tr>
              <th class="px-4 py-2 text-left font-medium w-28">Kode</th>
              <th class="px-4 py-2 text-left font-medium">Nama</th>
              <th v-if="isExternal" class="px-4 py-2 text-left font-medium w-24">Jenis</th>
              <th class="px-4 py-2 text-left font-medium w-36">No HP</th>
              <th class="px-4 py-2 text-left font-medium">Alamat</th>
              <th class="px-4 py-2 text-left font-medium">Supervisor</th>
              <th class="px-4 py-2 text-left font-medium w-32">Tgl Bergabung</th>
              <th class="px-4 py-2 text-center font-medium w-24">Status</th>
              <th class="px-4 py-2 text-right font-medium w-28">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading"><td :colspan="colCount" class="px-4 py-8 text-center text-muted-foreground text-xs">Memuat...</td></tr>
            <tr v-else-if="rows.length === 0"><td :colspan="colCount" class="px-4 py-8 text-center text-muted-foreground text-xs italic">Belum ada data ZIS Account Manager.</td></tr>
            <tr v-for="row in rows" :key="row.account_manager_id" class="hover:bg-background/60">
              <td class="px-4 py-2 font-mono text-xs text-muted-foreground">{{ row.account_manager_code || '—' }}</td>
              <td class="px-4 py-2 font-medium">
                {{ row.name || '—' }}
                <span v-if="pendingById.has(row.account_manager_id)"
                  class="ml-1.5 inline-flex items-center rounded bg-amber-100 dark:bg-amber-500/20 px-1.5 py-px text-2xs font-semibold text-amber-700 dark:text-amber-300"
                  title="Ada perubahan yang menunggu otorisasi">Menunggu otorisasi</span>
              </td>
              <td v-if="isExternal" class="px-4 py-2 text-xs">{{ kindLabel(row.marketer_kind) }}</td>
              <td class="px-4 py-2 text-xs">{{ row.mobile_phone || '—' }}</td>
              <td class="px-4 py-2 text-xs">{{ row.address || '—' }}</td>
              <td class="px-4 py-2 text-xs">{{ row.supervisor_name || '—' }}</td>
              <td class="px-4 py-2 text-xs">{{ row.join_date ? dmy(row.join_date) : '—' }}</td>
              <td class="px-4 py-2 text-center">
                <span class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold"
                  :class="row.status === 'A' ? 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300' : 'bg-surface-muted text-muted'">
                  {{ row.status === 'A' ? 'Aktif' : 'NonAktif' }}
                </span>
              </td>
              <td class="px-4 py-2">
                <div class="flex items-center justify-end gap-0.5">
                  <button v-if="can('detail') || can('view')" aria-label="Lihat" class="p-1.5 rounded hover:bg-muted text-muted-foreground hover:text-foreground transition-colors" title="Lihat" @click="goView(row)">
                    <Eye aria-hidden="true" class="w-3.5 h-3.5" />
                  </button>
                  <button v-if="can('edit')" aria-label="Ubah" :disabled="pendingById.has(row.account_manager_id)"
                    class="p-1.5 rounded hover:bg-muted text-muted-foreground hover:text-blue-600 dark:hover:text-blue-400 transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
                    :title="pendingById.has(row.account_manager_id) ? 'Menunggu otorisasi' : 'Ubah'" @click="goEdit(row)">
                    <Pencil aria-hidden="true" class="w-3.5 h-3.5" />
                  </button>
                  <template v-if="can('edit')">
                    <button v-if="row.status === 'A'" aria-label="NonAktifkan" class="p-1.5 rounded hover:bg-amber-50 dark:hover:bg-amber-500/15 text-muted-foreground hover:text-amber-600 dark:hover:text-amber-400 transition-colors" title="NonAktifkan" @click="openStatus(row, 'N')">
                      <XCircle aria-hidden="true" class="w-3.5 h-3.5" />
                    </button>
                    <button v-else aria-label="Aktifkan" class="p-1.5 rounded hover:bg-emerald-50 dark:hover:bg-emerald-500/15 text-muted-foreground hover:text-emerald-600 dark:hover:text-emerald-400 transition-colors" title="Aktifkan" @click="openStatus(row, 'A')">
                      <CheckCircle2 aria-hidden="true" class="w-3.5 h-3.5" />
                    </button>
                  </template>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Konfirmasi status -->
    <Modal v-if="modalOpen" max-width="max-w-sm" @close="closeModal">
      <template #header>
        <h2 class="text-base font-semibold">{{ nextStatus === 'N' ? 'NonAktifkan' : 'Aktifkan' }} ZIS Account Manager</h2>
      </template>
      <div class="space-y-3">
        <div v-if="modalError" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ modalError }}</div>
        <div class="rounded border border-border bg-muted/30 px-4 py-3 text-sm">
          <p class="font-semibold">{{ selectedRow?.name }}</p>
          <p class="text-xs text-muted-foreground">Kode: {{ selectedRow?.account_manager_code || '—' }}</p>
        </div>
        <p class="text-sm">Apakah Anda yakin ingin <strong>{{ nextStatus === 'N' ? 'menonaktifkan' : 'mengaktifkan kembali' }}</strong> ZIS Account Manager ini?</p>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="closeModal">Batal</Button>
          <Button size="sm" :disabled="modalLoading" @click="confirmStatus">
            {{ modalLoading ? 'Memproses...' : (nextStatus === 'N' ? 'NonAktifkan' : 'Aktifkan') }}
          </Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
