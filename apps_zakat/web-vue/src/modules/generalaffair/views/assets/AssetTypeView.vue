<script setup lang="ts">
import { Eye, Pencil, Plus, Search } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'

interface AssetTypeRow {
  asset_type_id: number
  code: string | null
  name: string
  description: string | null
  parent_type_id: number
  parent_type_code: string | null
  parent_type_name: string | null
  depreciation_months: number
  is_depreciable: 'T' | 'F'
}

interface AssetTypeGroup {
  asset_type_id: number
  code: string | null
  name: string
}

interface GLInterfaceRow {
  code: string
  description: string
  account_code: string
  account_name: string
}

interface CoaOption {
  account_code: string
  account_name: string
}

const DEFAULT_GLI: GLInterfaceRow[] = [
  { code: 'ASSET_T', description: 'GL ASSET TETAP', account_code: '', account_name: '' },
  { code: 'DEPR_T', description: 'GL AKUMULASI PENYUSUTAN ASSET TETAP', account_code: '', account_name: '' },
  { code: 'COST_T', description: 'GL BIAYA PENYUSUTAN ASSET TETAP', account_code: '', account_name: '' },
  { code: 'ASSET_K', description: 'GL ASSET KELOLAAN', account_code: '', account_name: '' },
  { code: 'DEPR_K', description: 'GL AKUMULASI PENYUSUTAN ASSET KELOLAAN', account_code: '', account_name: '' },
  { code: 'COST_K_ZA', description: 'GL BIAYA PENYUSUTAN ASSET KELOLAAN (ZAKAT)', account_code: '', account_name: '' },
  { code: 'COST_K_IFT', description: 'GL BIAYA PENYUSUTAN ASSET KELOLAAN (INFAQ TERIKAT)', account_code: '', account_name: '' },
  { code: 'COST_K_IFTT', description: 'GL BIAYA PENYUSUTAN ASSET KELOLAAN (INFAQ TIDAK TERIKAT)', account_code: '', account_name: '' },
  { code: 'COST_K_WA', description: 'GL BIAYA PENYUSUTAN ASSET KELOLAAN (WAKAF)', account_code: '', account_name: '' },
]

const toast = useToast()
const { canAdd, canEdit, canDetail } = usePermission('generalaffair.parameter.asset-type')

const rows = ref<AssetTypeRow[]>([])
const groups = ref<AssetTypeGroup[]>([])
const coaCache = ref<Record<string, string>>({})
const coaSearchResults = ref<CoaOption[]>([])
const coaLoading = shallowRef(false)

const loading = shallowRef(false)
const saving = shallowRef(false)
const searchInput = shallowRef('')
const filterGroup = shallowRef<string>('')
const page = shallowRef(1)
const pageSize = shallowRef(25)
const total = shallowRef(0)
const totalPages = shallowRef(0)

const modalOpen = shallowRef(false)
const modalMode = shallowRef<'create' | 'edit' | 'view'>('create')
const editingId = shallowRef<number | null>(null)

const form = ref({
  name: '',
  code: '',
  description: '',
  parent_type_id: '' as string | number,
  depreciation_months: 0,
  is_depreciable: 'T' as 'T' | 'F',
  gl_interfaces: DEFAULT_GLI.map(g => ({ ...g })),
})

const coaOptions = computed(() => {
  const seen = new Map<string, string>()
  for (const c of coaSearchResults.value) {
    seen.set(c.account_code, `${c.account_code} — ${c.account_name}`)
  }
  for (const g of form.value.gl_interfaces) {
    if (g.account_code && !seen.has(g.account_code)) {
      const labelName = g.account_name || coaCache.value[g.account_code] || ''
      seen.set(g.account_code, labelName ? `${g.account_code} — ${labelName}` : g.account_code)
    }
  }
  return Array.from(seen.entries()).map(([value, label]) => ({ value, label }))
})

async function loadGroups() {
  try {
    const res = await api.get<{ rows: AssetTypeGroup[] }>('/api/generalaffair/asset-types/groups')
    groups.value = res.rows ?? []
  } catch {
    toast.error('Gagal memuat grup aset')
  }
}

async function loadList() {
  loading.value = true
  try {
    const res = await api.get<{ rows: AssetTypeRow[]; pagination: { total: number; total_pages: number } }>(
      '/api/generalaffair/asset-types',
      {
        search: searchInput.value.trim() || undefined,
        parent_type_id: filterGroup.value || undefined,
        page: page.value,
        page_size: pageSize.value,
      },
    )
    rows.value = res.rows ?? []
    total.value = res.pagination?.total ?? 0
    totalPages.value = res.pagination?.total_pages ?? 0
  } catch {
    toast.error('Gagal memuat daftar jenis aset')
  } finally {
    loading.value = false
  }
}

async function searchCoa(query: string) {
  coaLoading.value = true
  try {
    const res = await api.get<{ rows: CoaOption[] }>('/api/generalaffair/asset-types/lookup/coa', {
      search: query || undefined,
      limit: 50,
    })
    coaSearchResults.value = res.rows ?? []
    for (const c of coaSearchResults.value) {
      coaCache.value[c.account_code] = c.account_name
    }
  } catch {
    // silent lookup failure
  } finally {
    coaLoading.value = false
  }
}

function resetForm() {
  form.value = {
    name: '',
    code: '',
    description: '',
    parent_type_id: groups.value[0]?.asset_type_id ?? '',
    depreciation_months: 48,
    is_depreciable: 'T',
    gl_interfaces: DEFAULT_GLI.map(g => ({ ...g })),
  }
}

function openCreate() {
  modalMode.value = 'create'
  editingId.value = null
  resetForm()
  modalOpen.value = true
  searchCoa('')
}

async function openExisting(row: AssetTypeRow, mode: 'edit' | 'view') {
  modalMode.value = mode
  editingId.value = row.asset_type_id
  modalOpen.value = true
  searchCoa('')
  try {
    const detail = await api.get<AssetTypeRow & { gl_interfaces: GLInterfaceRow[] }>(
      `/api/generalaffair/asset-types/${row.asset_type_id}`,
    )
    form.value = {
      name: detail.name ?? '',
      code: detail.code ?? '',
      description: detail.description ?? '',
      parent_type_id: detail.parent_type_id,
      depreciation_months: detail.depreciation_months ?? 0,
      is_depreciable: detail.is_depreciable === 'F' ? 'F' : 'T',
      gl_interfaces: (detail.gl_interfaces?.length ? detail.gl_interfaces : DEFAULT_GLI).map(g => ({
        code: g.code,
        description: g.description,
        account_code: g.account_code ?? '',
        account_name: g.account_name ?? '',
      })),
    }
  } catch {
    toast.error('Gagal memuat detail jenis aset')
    modalOpen.value = false
  }
}

function onSelectCoa(item: GLInterfaceRow, code: string) {
  item.account_code = code || ''
  item.account_name = code ? (coaCache.value[code] ?? item.account_name ?? '') : ''
}

function onDepreciableChange() {
  if (form.value.is_depreciable === 'F') {
    form.value.depreciation_months = 0
  }
}

async function save() {
  if (!form.value.name.trim()) {
    toast.warning('Nama jenis aset wajib diisi')
    return
  }
  if (!form.value.parent_type_id) {
    toast.warning('Grup aset wajib dipilih')
    return
  }
  if (form.value.is_depreciable === 'T' && Number(form.value.depreciation_months) <= 0) {
    toast.warning('Masa manfaat harus > 0 bulan untuk aset yang disusutkan')
    return
  }

  saving.value = true
  try {
    const payload = {
      name: form.value.name.trim(),
      code: form.value.code.trim() || null,
      description: form.value.description.trim() || null,
      parent_type_id: Number(form.value.parent_type_id),
      depreciation_months: Number(form.value.depreciation_months) || 0,
      is_depreciable: form.value.is_depreciable,
      gl_interfaces: form.value.gl_interfaces.map(g => ({
        code: g.code,
        description: g.description,
        account_code: g.account_code || null,
        account_name: g.account_name || null,
      })),
    }
    if (modalMode.value === 'create') {
      await api.post('/api/generalaffair/asset-types', payload)
      toast.success('Jenis aset berhasil ditambahkan')
    } else if (editingId.value) {
      await api.put(`/api/generalaffair/asset-types/${editingId.value}`, payload)
      toast.success('Jenis aset berhasil diperbarui')
    }
    modalOpen.value = false
    await loadList()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal menyimpan jenis aset')
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  await loadGroups()
  await loadList()
})
</script>

<template>
  <div class="p-3 sm:p-4 space-y-3">
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <!-- Toolbar -->
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center justify-between gap-3">
        <div class="flex flex-wrap items-center gap-2 flex-1">
          <div class="relative flex-1 min-w-[200px] max-w-xs">
            <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" aria-hidden="true" />
            <input
              v-model="searchInput"
              type="text"
              placeholder="Cari nama atau kode jenis aset..."
              class="h-8 w-full rounded border border-border bg-background pl-8 pr-3 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
              @keyup.enter="page = 1; loadList()"
            />
          </div>
          <Select v-model="filterGroup" size="sm" class="w-44" @change="page = 1; loadList()">
            <option value="">Semua Grup Aset</option>
            <option v-for="g in groups" :key="g.asset_type_id" :value="String(g.asset_type_id)">
              {{ g.name }}
            </option>
          </Select>
          <Button variant="outline" size="sm" @click="page = 1; loadList()">Filter</Button>
        </div>

        <Button v-if="canAdd" size="sm" @click="openCreate">
          <Plus class="w-3.5 h-3.5 mr-1" aria-hidden="true" /> Tambah Jenis Aset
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
              <th class="px-4 py-2 text-left font-medium">Kode</th>
              <th class="px-4 py-2 text-left font-medium">Nama Jenis Aset</th>
              <th class="px-4 py-2 text-left font-medium">Grup Aset</th>
              <th class="px-4 py-2 text-right font-medium">Masa Manfaat</th>
              <th class="px-4 py-2 text-center font-medium">Penyusutan</th>
              <th class="px-4 py-2 text-right font-medium w-28">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading">
              <td colspan="6" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td colspan="6" class="px-4 py-8 text-center text-muted text-xs italic">
                Tidak ada jenis aset yang ditemukan.
              </td>
            </tr>
            <tr v-for="row in rows" :key="row.asset_type_id" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs font-mono text-secondary">{{ row.code || '—' }}</td>
              <td class="px-4 py-1 text-xs font-medium text-foreground">{{ row.name }}</td>
              <td class="px-4 py-1 text-xs text-secondary">{{ row.parent_type_name || '—' }}</td>
              <td class="px-4 py-1 text-xs text-right tabular-nums">{{ row.depreciation_months }} bln</td>
              <td class="px-4 py-1 text-xs text-center">
                <span
                  class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold"
                  :class="row.is_depreciable === 'T'
                    ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300'
                    : 'bg-surface-muted text-muted'"
                >
                  {{ row.is_depreciable === 'T' ? 'Disusutkan' : 'Non-Depresiasi' }}
                </span>
              </td>
              <td class="px-4 py-1 text-right">
                <div class="inline-flex items-center justify-end gap-1">
                  <button
                    v-if="canDetail"
                    aria-label="Lihat detail jenis aset"
                    title="Lihat Detail"
                    class="rounded p-1.5 text-muted hover:bg-surface-muted hover:text-foreground"
                    @click="openExisting(row, 'view')"
                  >
                    <Eye class="h-4 w-4" aria-hidden="true" />
                  </button>
                  <button
                    v-if="canEdit"
                    aria-label="Ubah jenis aset"
                    title="Ubah"
                    class="rounded p-1.5 text-indigo-500 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 hover:text-indigo-700 dark:hover:text-indigo-300"
                    @click="openExisting(row, 'edit')"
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

    <!-- Modal CRUD / Detail -->
    <Modal
      v-model:open="modalOpen"
      :title="modalMode === 'create' ? 'Tambah Jenis Aset' : modalMode === 'edit' ? 'Ubah Jenis Aset' : 'Detail Jenis Aset'"
      size="xl"
    >
      <div class="space-y-4">
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div class="flex flex-col gap-1">
            <label class="text-xs font-semibold text-muted uppercase tracking-wide">
              Grup Aset <span class="text-red-500">*</span>
            </label>
            <Select v-model="form.parent_type_id" :disabled="modalMode === 'view'">
              <option value="" disabled>Pilih grup aset...</option>
              <option v-for="g in groups" :key="g.asset_type_id" :value="g.asset_type_id">
                {{ g.name }}
              </option>
            </Select>
          </div>
          <div class="flex flex-col gap-1">
            <label class="text-xs font-semibold text-muted uppercase tracking-wide">
              Nama Jenis Aset <span class="text-red-500">*</span>
            </label>
            <Input v-model="form.name" :disabled="modalMode === 'view'" placeholder="Contoh: KENDARAAN RODA 4" />
          </div>
          <div class="flex flex-col gap-1">
            <label class="text-xs font-semibold text-muted uppercase tracking-wide">Kode Jenis Aset</label>
            <Input v-model="form.code" :disabled="modalMode === 'view'" placeholder="Opsional (otomatis bila kosong)" />
          </div>
          <div class="grid grid-cols-2 gap-2">
            <div class="flex flex-col gap-1">
              <label class="text-xs font-semibold text-muted uppercase tracking-wide">Disusutkan</label>
              <Select v-model="form.is_depreciable" :disabled="modalMode === 'view'" @change="onDepreciableChange">
                <option value="T">Ya (Disusutkan)</option>
                <option value="F">Tidak (Non-Depresiasi)</option>
              </Select>
            </div>
            <div class="flex flex-col gap-1">
              <label class="text-xs font-semibold text-muted uppercase tracking-wide">Masa Manfaat (Bulan)</label>
              <Input
                v-model.number="form.depreciation_months"
                type="number"
                min="0"
                :disabled="modalMode === 'view' || form.is_depreciable === 'F'"
              />
            </div>
          </div>
        </div>

        <div class="flex flex-col gap-1">
          <label class="text-xs font-semibold text-muted uppercase tracking-wide">Deskripsi</label>
          <Input v-model="form.description" :disabled="modalMode === 'view'" placeholder="Opsional" />
        </div>

        <!-- 9-row GL Interface -->
        <div class="space-y-2">
          <p class="text-xs font-semibold text-muted uppercase tracking-wide">
            List GL Interface (Opsional untuk non-depresiasi, wajib saat proses depresiasi)
          </p>
          <div class="overflow-x-auto rounded-lg border border-border">
            <table class="w-full text-xs">
              <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border">
                <tr>
                  <th class="px-3 py-2 text-left font-medium w-28">Kode</th>
                  <th class="px-3 py-2 text-left font-medium">Deskripsi</th>
                  <th class="px-3 py-2 text-left font-medium w-80">Akun GL (COA Detail)</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-border">
                <tr v-for="item in form.gl_interfaces" :key="item.code">
                  <td class="px-3 py-1.5 font-mono text-secondary">{{ item.code }}</td>
                  <td class="px-3 py-1.5 text-foreground">{{ item.description }}</td>
                  <td class="px-3 py-1.5">
                    <template v-if="modalMode === 'view'">
                      <span class="text-xs text-foreground">
                        {{ item.account_code ? `${item.account_code} — ${item.account_name}` : '—' }}
                      </span>
                    </template>
                    <SearchSelect
                      v-else
                      :model-value="item.account_code"
                      :options="coaOptions"
                      :loading="coaLoading"
                      remote
                      placeholder="Pilih COA..."
                      @search="searchCoa"
                      @update:model-value="(val) => onSelectCoa(item, String(val || ''))"
                    />
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="modalOpen = false">
            {{ modalMode === 'view' ? 'Tutup' : 'Batal' }}
          </Button>
          <Button v-if="modalMode !== 'view'" size="sm" :disabled="saving" @click="save">
            {{ saving ? 'Menyimpan...' : 'Simpan' }}
          </Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
