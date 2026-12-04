<script setup lang="ts">
// Port dari zakat (2026-12-04, [ADMIN-USERS]). API: BFF wakaf /api/appadmin/branches
// → api-python wakaf modules/appadmin/branch (enterprise.cabang). Hak akses = BFF:
//   list/detail/parents → appadmin.branch.list (view)
//   create              → appadmin.branch.create (tambah)
//   edit/(de)activate   → appadmin.branch.edit (edit)
import { Building2, Pencil, Plus, Power, PowerOff, Search } from 'lucide-vue-next'
import { computed, onMounted, reactive, ref, shallowRef, watch } from 'vue'

import Button from '@/shared/components/Button.vue'
import Modal from '@/shared/components/Modal.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { api, ApiError } from '@/shared/api/client'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import type { MenuKey } from '@/shared/constants/menu-keys'

interface BranchListItem {
  branch_code: string
  branch_name: string
  branch_type: string | null
  branch_status: string | null
  parent_branch_code: string | null
  parent_branch_name: string | null
  is_active: boolean
}

interface BranchDetail extends BranchListItem {
  office_name: string | null
  office_npwp: string | null
  office_address: string | null
  office_postal_code: string | null
  office_phone1: string | null
  office_phone2: string | null
  office_phone3: string | null
  access_status: string | null
  created_by: string | null
  created_at: string | null
}

interface ParentBranchItem { branch_code: string; branch_name: string }

interface ListResp {
  rows: BranchListItem[]
  pagination: { page: number; limit: number; total: number; total_pages: number }
}

type StatusFilter = 'all' | 'active' | 'inactive'

const BRANCH_CREATE_MENU: MenuKey = 'appadmin.branch.create'
const BRANCH_EDIT_MENU: MenuKey = 'appadmin.branch.edit'

const toast = useToast()
const { canAdd } = usePermission(BRANCH_CREATE_MENU)
const { canEdit } = usePermission(BRANCH_EDIT_MENU)

const BRANCH_TYPE_OPTIONS = [
  { value: 'CP', label: 'Cabang Pembantu' },
  { value: 'CU', label: 'Cabang Umum' },
  { value: 'GM', label: 'Gerai' },
  { value: 'KS', label: 'Kantor Kas' },
  { value: 'NO', label: 'Pusat Non Operasional' },
  { value: 'PO', label: 'Pusat Operasional' },
]
// Tipe yang wajib punya cabang induk (selain itu induk dikirim null).
const TYPES_WITH_PARENT = ['CP', 'GM', 'KS']

// ----- list -----
const rows = ref<BranchListItem[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const totalPages = shallowRef(1)
const totalRec = shallowRef(0)
const pageSize = shallowRef(25)
const searchInput = ref('')
const statusFilter = ref<StatusFilter>('active')

let searchTimer: ReturnType<typeof setTimeout> | null = null
watch(searchInput, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => { page.value = 1; loadData() }, 300)
})
watch(statusFilter, () => { page.value = 1; loadData() })

async function loadData() {
  loading.value = true
  errorMsg.value = null
  try {
    const params = new URLSearchParams({ page: String(page.value), limit: String(pageSize.value) })
    if (searchInput.value.trim()) params.set('keyword', searchInput.value.trim())
    // api-python default status_aktif='T'; string kosong = semua status.
    const statusActive = statusFilter.value === 'active' ? 'T' : statusFilter.value === 'inactive' ? 'F' : ''
    params.set('status_active', statusActive)
    const res = await api.get<ListResp>(`/api/appadmin/branches?${params}`)
    rows.value = res.rows
    totalRec.value = res.pagination.total
    totalPages.value = Math.max(1, res.pagination.total_pages)
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data cabang'
    toast.error(errorMsg.value)
  } finally {
    loading.value = false
  }
}

function prevPage() {
  if (page.value > 1) { page.value--; loadData() }
}

function nextPage() {
  if (page.value < totalPages.value) { page.value++; loadData() }
}

function changePageSize(size: number) {
  pageSize.value = size
  page.value = 1
  loadData()
}

function branchTypeLabel(type: string | null): string {
  if (!type) return '—'
  return BRANCH_TYPE_OPTIONS.find(o => o.value === type)?.label ?? type
}

onMounted(loadData)

// ----- create/edit modal -----
const showForm = shallowRef(false)
const isEdit = shallowRef(false)
const saving = shallowRef(false)
const loadingDetail = shallowRef<string | null>(null)
const parentBranches = ref<ParentBranchItem[]>([])
const loadingParents = shallowRef(false)
const form = reactive({
  branch_code: '',
  branch_name: '',
  branch_type: 'CU',
  parent_branch_code: '',
  office_name: '',
  office_npwp: '',
  office_address: '',
  office_postal_code: '',
  office_phone1: '',
  office_phone2: '',
  office_phone3: '',
})
const formErrors = reactive<Record<string, string>>({})

const requiresParent = computed(() => TYPES_WITH_PARENT.includes(form.branch_type))
const parentOptions = computed(() =>
  parentBranches.value
    .filter(p => p.branch_code !== form.branch_code)
    .map(p => ({ value: p.branch_code, label: `${p.branch_code} — ${p.branch_name}` })),
)

function clearErrors() {
  Object.keys(formErrors).forEach(k => delete formErrors[k])
}

async function loadParentBranches() {
  loadingParents.value = true
  try {
    const res = await api.get<{ rows: ParentBranchItem[] }>('/api/appadmin/branches/parents')
    parentBranches.value = res.rows
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat daftar cabang induk')
  } finally {
    loadingParents.value = false
  }
}

function openCreate() {
  isEdit.value = false
  Object.assign(form, {
    branch_code: '', branch_name: '', branch_type: 'CU', parent_branch_code: '',
    office_name: '', office_npwp: '', office_address: '', office_postal_code: '',
    office_phone1: '', office_phone2: '', office_phone3: '',
  })
  clearErrors()
  showForm.value = true
  loadParentBranches()
}

async function openEdit(row: BranchListItem) {
  loadingDetail.value = row.branch_code
  try {
    const d = await api.get<BranchDetail>(`/api/appadmin/branches/${encodeURIComponent(row.branch_code)}`)
    isEdit.value = true
    Object.assign(form, {
      branch_code: d.branch_code,
      branch_name: d.branch_name ?? '',
      branch_type: d.branch_type ?? '',
      parent_branch_code: d.parent_branch_code ?? '',
      office_name: d.office_name ?? '',
      office_npwp: d.office_npwp ?? '',
      office_address: d.office_address ?? '',
      office_postal_code: d.office_postal_code ?? '',
      office_phone1: d.office_phone1 ?? '',
      office_phone2: d.office_phone2 ?? '',
      office_phone3: d.office_phone3 ?? '',
    })
    clearErrors()
    showForm.value = true
    loadParentBranches()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat detail cabang')
  } finally {
    loadingDetail.value = null
  }
}

function validate(): boolean {
  clearErrors()
  if (!isEdit.value && !form.branch_code.trim()) formErrors.branch_code = 'Kode cabang wajib diisi'
  if (!form.branch_name.trim()) formErrors.branch_name = 'Nama cabang wajib diisi'
  if (!form.branch_type) formErrors.branch_type = 'Tipe cabang wajib dipilih'
  if (requiresParent.value && !form.parent_branch_code) {
    formErrors.parent_branch_code = 'Cabang induk wajib diisi untuk tipe cabang ini'
  }
  return Object.keys(formErrors).length === 0
}

function nullIfBlank(v: string): string | null {
  const t = v.trim()
  return t === '' ? null : t
}

function buildBody() {
  return {
    branch_name: form.branch_name.trim(),
    branch_type: form.branch_type,
    parent_branch_code: requiresParent.value ? form.parent_branch_code : null,
    office_name: nullIfBlank(form.office_name),
    office_npwp: nullIfBlank(form.office_npwp),
    office_address: nullIfBlank(form.office_address),
    office_postal_code: nullIfBlank(form.office_postal_code),
    office_phone1: nullIfBlank(form.office_phone1),
    office_phone2: nullIfBlank(form.office_phone2),
    office_phone3: nullIfBlank(form.office_phone3),
  }
}

async function saveBranch() {
  if (!validate()) return
  saving.value = true
  try {
    if (isEdit.value) {
      await api.put(`/api/appadmin/branches/${encodeURIComponent(form.branch_code)}`, buildBody())
      toast.success('Cabang berhasil diperbarui')
    } else {
      await api.post('/api/appadmin/branches', { branch_code: form.branch_code.trim(), ...buildBody() })
      toast.success('Cabang baru berhasil ditambahkan')
    }
    showForm.value = false
    await loadData()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal menyimpan cabang')
  } finally {
    saving.value = false
  }
}

// ----- activate/deactivate -----
const showStatusModal = shallowRef(false)
const statusTarget = ref<BranchListItem | null>(null)
const savingStatus = shallowRef(false)

function openStatusToggle(row: BranchListItem) {
  statusTarget.value = row
  showStatusModal.value = true
}

async function confirmStatusToggle() {
  const target = statusTarget.value
  if (!target) return
  savingStatus.value = true
  const action = target.is_active ? 'deactivate' : 'activate'
  try {
    await api.patch(`/api/appadmin/branches/${encodeURIComponent(target.branch_code)}/${action}`, {})
    toast.success(target.is_active ? 'Cabang berhasil dinonaktifkan' : 'Cabang berhasil diaktifkan')
    showStatusModal.value = false
    await loadData()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengubah status cabang')
  } finally {
    savingStatus.value = false
  }
}
</script>

<template>
  <div class="p-4 sm:p-6 space-y-4">
    <PageHeader title="List Cabang" subtitle="Lihat dan kelola data cabang organisasi" />

    <div v-if="errorMsg" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-4 py-3 text-sm text-red-700 dark:text-red-300">
      {{ errorMsg }}
    </div>

    <div class="rounded border border-border overflow-hidden bg-surface">
      <!-- Toolbar -->
      <div class="flex flex-wrap items-center gap-2 rounded-t border-b border-border bg-surface px-4 py-3">
        <div class="relative flex-1 min-w-[180px]">
          <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <input
            v-model="searchInput"
            placeholder="Cari kode / nama cabang..."
            class="h-9 w-full rounded border border-border pl-8 pr-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
          />
        </div>

        <select
          v-model="statusFilter"
          class="h-9 rounded border border-border px-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
        >
          <option value="all">Semua Status</option>
          <option value="active">Aktif</option>
          <option value="inactive">Tidak Aktif</option>
        </select>

        <Button v-if="canAdd" size="sm" class="gap-1.5 h-9 ml-auto" @click="openCreate">
          <Plus class="w-3.5 h-3.5" />
          Tambah Cabang
        </Button>
      </div>

      <!-- Pagination bar (selalu di atas tabel) -->
      <div class="flex items-center justify-between border-b border-border bg-surface px-4 py-2">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="totalRec > 0">
            Menampilkan {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, totalRec) }} dari {{ totalRec }} cabang
          </template>
          <template v-else>Tidak ada data</template>
        </span>
        <TablePagination
          :page="page"
          :total-pages="totalPages"
          :total="totalRec"
          :page-size="pageSize"
          :page-size-options="[25, 50, 100]"
          unit="cabang"
          @prev="prevPage"
          @next="nextPage"
          @update:page-size="changePageSize"
        />
      </div>

      <!-- Table -->
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border bg-surface-50">
            <tr>
              <th class="px-4 py-2 text-left font-medium">Kode Cabang</th>
              <th class="px-4 py-2 text-left font-medium">Nama Cabang</th>
              <th class="px-4 py-2 text-left font-medium">Tipe Cabang</th>
              <th class="px-4 py-2 text-left font-medium">Cabang Induk</th>
              <th class="px-4 py-2 text-left font-medium">Status</th>
              <th v-if="canEdit" class="px-4 py-2 text-left font-medium">Aksi</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td :colspan="canEdit ? 6 : 5" class="px-4 py-8 text-center text-muted text-sm">Memuat data...</td>
            </tr>
            <tr v-else-if="rows.length === 0">
              <td :colspan="canEdit ? 6 : 5" class="px-4 py-8 text-center text-muted text-sm">Tidak ada cabang ditemukan</td>
            </tr>
            <template v-else>
            <tr
              v-for="row in rows"
              :key="row.branch_code"
              class="border-t border-border hover:bg-surface-50 transition-colors"
            >
              <td class="px-4 py-2 font-mono text-xs font-medium">{{ row.branch_code }}</td>
              <td class="px-4 py-2">{{ row.branch_name }}</td>
              <td class="px-4 py-2 text-xs">{{ branchTypeLabel(row.branch_type) }}</td>
              <td class="px-4 py-2 text-xs">
                <template v-if="row.parent_branch_code">
                  <span class="font-mono">{{ row.parent_branch_code }}</span>
                  <span v-if="row.parent_branch_name" class="text-muted"> — {{ row.parent_branch_name }}</span>
                </template>
                <span v-else class="text-muted">—</span>
              </td>
              <td class="px-4 py-2">
                <span
                  :class="row.is_active ? 'bg-green-50 dark:bg-green-500/15 text-green-700 dark:text-green-300' : 'bg-red-50 dark:bg-red-500/15 text-red-600 dark:text-red-400'"
                  class="inline-flex items-center rounded-full px-2 py-0.5 text-2xs font-medium"
                >
                  {{ row.is_active ? 'Aktif' : 'Tidak Aktif' }}
                </span>
              </td>
              <td v-if="canEdit" class="px-4 py-2">
                <div class="flex items-center gap-1">
                  <button
                    type="button"
                    class="rounded border border-border p-1 text-muted hover:border-primary hover:text-primary transition disabled:opacity-50"
                    title="Edit"
                    :disabled="loadingDetail === row.branch_code"
                    @click="openEdit(row)"
                  >
                    <Pencil class="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    :class="row.is_active ? 'hover:border-red-400 hover:text-red-500' : 'hover:border-green-500 hover:text-green-600 dark:hover:text-green-400'"
                    class="rounded border border-border p-1 text-muted transition"
                    :title="row.is_active ? 'Nonaktifkan' : 'Aktifkan'"
                    @click="openStatusToggle(row)"
                  >
                    <PowerOff v-if="row.is_active" class="w-3.5 h-3.5" />
                    <Power v-else class="w-3.5 h-3.5" />
                  </button>
                </div>
              </td>
            </tr>
            </template>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Create/Edit Modal -->
    <Modal v-if="showForm" max-width="max-w-2xl" @close="showForm = false">
      <template #header>
        <h2 class="flex items-center gap-2 text-base font-semibold">
          <Building2 class="w-4 h-4" />
          {{ isEdit ? 'Koreksi Data Cabang' : 'Input Data Cabang Baru' }}
        </h2>
      </template>

      <div class="space-y-5">
        <div class="space-y-3">
          <h3 class="text-sm font-semibold">Data Cabang</h3>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">Kode Cabang <span class="text-red-500">*</span></label>
              <input
                v-model="form.branch_code"
                :disabled="isEdit"
                placeholder="Contoh: 001"
                :class="formErrors.branch_code ? 'border-red-400' : 'border-border'"
                class="h-9 w-full rounded border px-3 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-primary disabled:opacity-60"
              />
              <p v-if="formErrors.branch_code" class="mt-0.5 text-xs text-red-500">{{ formErrors.branch_code }}</p>
            </div>
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">Nama Cabang <span class="text-red-500">*</span></label>
              <input
                v-model="form.branch_name"
                placeholder="Nama cabang"
                :class="formErrors.branch_name ? 'border-red-400' : 'border-border'"
                class="h-9 w-full rounded border px-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              />
              <p v-if="formErrors.branch_name" class="mt-0.5 text-xs text-red-500">{{ formErrors.branch_name }}</p>
            </div>
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">Tipe Cabang <span class="text-red-500">*</span></label>
              <select
                v-model="form.branch_type"
                :class="formErrors.branch_type ? 'border-red-400' : 'border-border'"
                class="h-9 w-full rounded border px-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              >
                <option value="">-- Pilih Tipe Cabang --</option>
                <option v-for="opt in BRANCH_TYPE_OPTIONS" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
              </select>
              <p v-if="formErrors.branch_type" class="mt-0.5 text-xs text-red-500">{{ formErrors.branch_type }}</p>
            </div>
            <div v-if="requiresParent">
              <label class="mb-1 block text-xs font-medium text-muted">Cabang Induk <span class="text-red-500">*</span></label>
              <SearchSelect
                v-model="form.parent_branch_code"
                :options="parentOptions"
                :loading="loadingParents"
                placeholder="Pilih cabang induk..."
              />
              <p v-if="formErrors.parent_branch_code" class="mt-0.5 text-xs text-red-500">{{ formErrors.parent_branch_code }}</p>
            </div>
          </div>
        </div>

        <div class="space-y-3">
          <h3 class="text-sm font-semibold">Data Kantor</h3>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">Nama Kantor</label>
              <input v-model="form.office_name" class="h-9 w-full rounded border border-border px-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary" />
            </div>
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">NPWP</label>
              <input v-model="form.office_npwp" class="h-9 w-full rounded border border-border px-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary" />
            </div>
          </div>
          <div>
            <label class="mb-1 block text-xs font-medium text-muted">Alamat</label>
            <input v-model="form.office_address" class="h-9 w-full rounded border border-border px-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary" />
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-4 gap-4">
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">Kode Pos</label>
              <input v-model="form.office_postal_code" class="h-9 w-full rounded border border-border px-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary" />
            </div>
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">Telepon 1</label>
              <input v-model="form.office_phone1" class="h-9 w-full rounded border border-border px-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary" />
            </div>
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">Telepon 2</label>
              <input v-model="form.office_phone2" class="h-9 w-full rounded border border-border px-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary" />
            </div>
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">Telepon 3</label>
              <input v-model="form.office_phone3" class="h-9 w-full rounded border border-border px-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary" />
            </div>
          </div>
        </div>
      </div>

      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" @click="showForm = false">Batal</Button>
          <Button variant="success" :disabled="saving" @click="saveBranch">
            {{ saving ? 'Menyimpan...' : 'Simpan' }}
          </Button>
        </div>
      </template>
    </Modal>

    <!-- Activate/Deactivate Confirm Modal -->
    <Modal v-if="showStatusModal && statusTarget" max-width="max-w-sm" @close="showStatusModal = false">
      <template #header>
        <h2 class="text-base font-semibold">
          {{ statusTarget.is_active ? 'Nonaktifkan Cabang' : 'Aktifkan Cabang' }}
        </h2>
      </template>

      <div class="space-y-3">
        <div class="rounded border border-border p-3 space-y-1.5">
          <div class="flex gap-3">
            <span class="text-muted text-xs w-24 shrink-0">Kode Cabang</span>
            <span class="font-mono text-xs font-medium">{{ statusTarget.branch_code }}</span>
          </div>
          <div class="flex gap-3">
            <span class="text-muted text-xs w-24 shrink-0">Nama Cabang</span>
            <span class="text-xs">{{ statusTarget.branch_name }}</span>
          </div>
        </div>
        <p class="text-sm text-muted">
          {{ statusTarget.is_active
            ? 'Cabang yang tidak aktif tidak akan muncul di pilihan cabang.'
            : 'Cabang akan aktif kembali dan tersedia di pilihan cabang.' }}
        </p>
      </div>

      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" @click="showStatusModal = false">Batal</Button>
          <Button
            :variant="statusTarget.is_active ? 'destructive' : 'success'"
            :disabled="savingStatus"
            @click="confirmStatusToggle"
          >
            {{ savingStatus ? 'Memproses...' : (statusTarget.is_active ? 'Nonaktifkan' : 'Aktifkan') }}
          </Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
