<script setup lang="ts">
import { Eye, Pencil, Plus, Search } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'
import { useRouter } from 'vue-router'

import { useAuthStore } from '@/app/stores/auth.store'
import { api } from '@/shared/api/client'
import BranchSelect from '@/shared/components/BranchSelect.vue'
import Button from '@/shared/components/Button.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'

interface AssetRow {
  asset_id: number
  register_number: string
  name: string
  asset_type_id: number
  asset_type_name: string | null
  category: 'T' | 'K'
  register_date: string | null
  init_value: number
  book_value: number
  status: '1' | '2'
  branch_code: string
}

interface AssetTypeOption {
  asset_type_id: number
  name: string
}

interface PendingItem {
  submission_id: number
  entity_type: string
  action: string
  asset_id: number | null
}

const router = useRouter()
const auth = useAuthStore()
const toast = useToast()
const { canAdd, canEdit, canDetail } = usePermission('generalaffair.asset.list')

const rows = ref<AssetRow[]>([])
const assetTypes = ref<AssetTypeOption[]>([])
const pendingMap = ref<Record<number, PendingItem>>({})
const loading = shallowRef(false)

const searchInput = shallowRef('')
const filterTypeId = shallowRef<string | number>('')
const filterCategory = shallowRef('')
const filterStatus = shallowRef('')
const filterBranch = shallowRef('')

const page = shallowRef(1)
const pageSize = shallowRef(25)
const total = shallowRef(0)
const totalPages = shallowRef(0)

const isAllBranch = computed(() => auth.user?.branch_access === 'all')
const typeOptions = computed(() =>
  assetTypes.value.map(t => ({ value: t.asset_type_id, label: t.name })),
)

const fmtIdr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0, maximumFractionDigits: 2 })
const rp = (n: number) => 'Rp ' + fmtIdr.format(n || 0)

async function loadAssetTypes() {
  try {
    const res = await api.get<{ rows: AssetTypeOption[] }>('/api/generalaffair/assets/lookup/types')
    assetTypes.value = res.rows ?? []
  } catch {
    // ignore lookup failure
  }
}

async function loadPending() {
  try {
    const res = await api.get<{ rows: PendingItem[] }>('/api/generalaffair/assets/pending')
    const map: Record<number, PendingItem> = {}
    for (const p of res.rows ?? []) {
      if (p.asset_id) map[p.asset_id] = p
    }
    pendingMap.value = map
  } catch {
    // non-fatal
  }
}

async function loadList() {
  loading.value = true
  try {
    const res = await api.get<{ rows: AssetRow[]; pagination: { total: number; total_pages: number } }>(
      '/api/generalaffair/assets',
      {
        search: searchInput.value.trim() || undefined,
        asset_type_id: filterTypeId.value ? Number(filterTypeId.value) : undefined,
        category: filterCategory.value || undefined,
        status: filterStatus.value || undefined,
        branch: isAllBranch.value ? (filterBranch.value || undefined) : undefined,
        page: page.value,
        page_size: pageSize.value,
      },
    )
    rows.value = res.rows ?? []
    total.value = res.pagination?.total ?? 0
    totalPages.value = res.pagination?.total_pages ?? 0
  } catch {
    toast.error('Gagal memuat daftar aset tetap')
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  await Promise.all([loadAssetTypes(), loadPending(), loadList()])
})
</script>

<template>
  <div class="p-3 sm:p-4 space-y-3">
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <!-- Toolbar -->
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center justify-between gap-2">
        <div class="flex flex-wrap items-center gap-2 flex-1">
          <div class="relative min-w-[200px] flex-1 max-w-xs">
            <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" aria-hidden="true" />
            <input
              v-model="searchInput"
              type="text"
              placeholder="Cari nama atau no. register..."
              class="h-9 w-full rounded-lg border border-border bg-background pl-8 pr-3 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
              @keyup.enter="page = 1; loadList()"
            />
          </div>

          <div class="w-52">
            <SearchSelect
              v-model="filterTypeId"
              :options="typeOptions"
              all-label="Semua Jenis Asset"
              placeholder="Jenis Asset..."
            />
          </div>

          <Select v-model="filterCategory" size="sm" class="w-36" @change="page = 1; loadList()">
            <option value="">Semua Kategori</option>
            <option value="T">Aset Tetap</option>
            <option value="K">Aset Kelolaan</option>
          </Select>

          <Select v-model="filterStatus" size="sm" class="w-32" @change="page = 1; loadList()">
            <option value="">Semua Status</option>
            <option value="1">Tersedia</option>
            <option value="2">Dihapuskan</option>
          </Select>

          <div v-if="isAllBranch" class="w-48">
            <BranchSelect
              v-model="filterBranch"
              endpoint="/api/generalaffair/assets/lookup/branches"
              placeholder="Semua Cabang"
            />
          </div>

          <Button variant="outline" size="sm" @click="page = 1; loadList()">Filter</Button>
        </div>

        <Button v-if="canAdd" size="sm" @click="router.push({ name: 'generalaffair-asset-create' })">
          <Plus class="w-3.5 h-3.5 mr-1" aria-hidden="true" /> Tambah Asset
        </Button>
      </div>

      <!-- Pagination ON TOP -->
      <div class="px-4 py-2 border-b border-border flex items-center justify-between gap-2">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="total > 0">
            {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, total) }} dari {{ total }} data
          </template>
          <template v-else>Tidak ada data</template>
        </span>
        <TablePagination
          :page="page"
          :total-pages="totalPages || 1"
          :total="total"
          :page-size="pageSize"
          :loading="loading"
          @prev="page > 1 && (page--, loadList())"
          @next="page < totalPages && (page++, loadList())"
          @update:page-size="(s) => { pageSize = s; page = 1; loadList() }"
        />
      </div>

      <!-- Table -->
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border bg-surface-muted">
            <tr>
              <th class="px-4 py-2 text-left font-medium">No. Register</th>
              <th class="px-4 py-2 text-left font-medium">Nama Asset</th>
              <th class="px-4 py-2 text-left font-medium">Jenis Asset</th>
              <th class="px-4 py-2 text-left font-medium">Kategori</th>
              <th class="px-4 py-2 text-left font-medium">Tgl Perolehan</th>
              <th class="px-4 py-2 text-right font-medium">Nilai Perolehan</th>
              <th class="px-4 py-2 text-right font-medium">Nilai Buku</th>
              <th class="px-4 py-2 text-center font-medium">Status</th>
              <th class="px-4 py-2 text-right font-medium w-24">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading">
              <td colspan="9" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td colspan="9" class="px-4 py-8 text-center text-muted text-xs italic">
                Tidak ada data aset tetap yang ditemukan.
              </td>
            </tr>
            <tr v-for="row in rows" :key="row.asset_id" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs font-mono text-secondary">{{ row.register_number }}</td>
              <td class="px-4 py-1 text-xs font-medium text-foreground">
                {{ row.name }}
                <span
                  v-if="pendingMap[row.asset_id]"
                  class="ml-1.5 inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold bg-amber-100 text-amber-700 dark:bg-amber-500/20 dark:text-amber-300"
                >
                  Menunggu Otorisasi
                </span>
              </td>
              <td class="px-4 py-1 text-xs text-secondary">{{ row.asset_type_name || '—' }}</td>
              <td class="px-4 py-1 text-xs text-secondary">
                {{ row.category === 'K' ? 'Aset Kelolaan' : 'Aset Tetap' }}
              </td>
              <td class="px-4 py-1 text-xs text-secondary whitespace-nowrap">{{ dmy(row.register_date) }}</td>
              <td class="px-4 py-1 text-xs text-right tabular-nums whitespace-nowrap">{{ rp(row.init_value) }}</td>
              <td class="px-4 py-1 text-xs text-right tabular-nums whitespace-nowrap font-medium">{{ rp(row.book_value) }}</td>
              <td class="px-4 py-1 text-xs text-center">
                <span
                  class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold"
                  :class="row.status === '1'
                    ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300'
                    : 'bg-red-100 text-red-700 dark:bg-red-500/20 dark:text-red-300'"
                >
                  {{ row.status === '1' ? 'Tersedia' : 'Dihapuskan' }}
                </span>
              </td>
              <td class="px-4 py-1 text-right">
                <div class="inline-flex items-center justify-end gap-1">
                  <button
                    v-if="canDetail"
                    aria-label="Lihat detail asset"
                    title="Detail"
                    class="rounded p-1.5 text-muted hover:bg-surface-muted hover:text-foreground"
                    @click="router.push({ name: 'generalaffair-asset-detail', params: { id: row.asset_id } })"
                  >
                    <Eye class="h-4 w-4" aria-hidden="true" />
                  </button>
                  <button
                    v-if="canEdit"
                    aria-label="Ubah asset"
                    title="Ubah"
                    class="rounded p-1.5 text-indigo-500 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 hover:text-indigo-700 dark:hover:text-indigo-300"
                    @click="router.push({ name: 'generalaffair-asset-edit', params: { id: row.asset_id } })"
                  >
                    <Pencil class="h-4 w-4" aria-hidden="true" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
