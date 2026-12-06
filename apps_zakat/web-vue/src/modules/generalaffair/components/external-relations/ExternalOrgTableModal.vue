<script setup lang="ts">
import { Pencil, Plus, Search, Trash2, Users } from 'lucide-vue-next'
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import type { MenuKey } from '@/shared/constants/menu-keys'

import ContactDrawer from './ContactDrawer.vue'

interface ExternalOrgRow {
  ext_org_id: number
  code: string | null
  name: string
  address: string | null
  city: string | null
  description: string | null
  contact_count: number
}

interface Pagination {
  page: number
  page_size: number
  total: number
  total_pages: number
}

interface ListResponse {
  rows: ExternalOrgRow[]
  pagination: Pagination
}

const props = defineProps<{
  menuKey: MenuKey
  apiBase: string
  contactsSegment: 'contacts' | 'journalists'
  entityLabel: string
  contactLabel: string
}>()

const auth = useAuthStore()
const toast = useToast()
const { canAdd, canEdit, canDelete } = usePermission(props.menuKey)

const hasViewMenu = computed(() => auth.hasMenu(props.menuKey))
const showAdd = computed(() => hasViewMenu.value && canAdd.value)
const showEdit = computed(() => hasViewMenu.value && canEdit.value)
const showDelete = computed(() => hasViewMenu.value && canDelete.value)

const rows = ref<ExternalOrgRow[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const totalRec = shallowRef(0)
const totalPages = shallowRef(1)
const searchInput = shallowRef('')

let searchTimer: ReturnType<typeof setTimeout> | null = null
watch(searchInput, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    page.value = 1
    void loadData()
  }, 300)
})

onBeforeUnmount(() => {
  if (searchTimer) clearTimeout(searchTimer)
})

async function loadData() {
  loading.value = true
  errorMsg.value = null
  try {
    const res = await api.get<ListResponse>(props.apiBase, {
      page: page.value,
      page_size: pageSize.value,
      search: searchInput.value.trim() || undefined,
    })
    rows.value = res.rows
    totalRec.value = res.pagination.total
    totalPages.value = Math.max(1, res.pagination.total_pages)
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data'
    rows.value = []
    toast.error(errorMsg.value)
  } finally {
    loading.value = false
  }
}

function prevPage() {
  if (page.value > 1) {
    page.value--
    void loadData()
  }
}

function nextPage() {
  if (page.value < totalPages.value) {
    page.value++
    void loadData()
  }
}

function changePageSize(size: number) {
  pageSize.value = size
  page.value = 1
  void loadData()
}

// ── Create / Edit / Delete Modal ──────────────────────────────────────────────

const formOpen = shallowRef(false)
const formMode = shallowRef<'create' | 'edit'>('create')
const formLoading = shallowRef(false)
const formError = shallowRef<string | null>(null)
const selectedRow = ref<ExternalOrgRow | null>(null)

const form = ref({
  code: '',
  name: '',
  address: '',
  city: '',
  description: '',
})

const deleteOpen = shallowRef(false)
const deleteLoading = shallowRef(false)
const deleteError = shallowRef<string | null>(null)

function openCreate() {
  formMode.value = 'create'
  selectedRow.value = null
  formError.value = null
  form.value = { code: '', name: '', address: '', city: '', description: '' }
  formOpen.value = true
}

function openEdit(row: ExternalOrgRow) {
  formMode.value = 'edit'
  selectedRow.value = row
  formError.value = null
  form.value = {
    code: row.code ?? '',
    name: row.name ?? '',
    address: row.address ?? '',
    city: row.city ?? '',
    description: row.description ?? '',
  }
  formOpen.value = true
}

function openDelete(row: ExternalOrgRow) {
  selectedRow.value = row
  deleteError.value = null
  deleteOpen.value = true
}

async function saveOrg() {
  const name = form.value.name.trim()
  if (!name) {
    formError.value = `Nama ${props.entityLabel.toLowerCase()} wajib diisi`
    return
  }

  const payload = {
    code: form.value.code.trim() || null,
    name,
    address: form.value.address.trim() || null,
    city: form.value.city.trim() || null,
    description: form.value.description.trim() || null,
  }

  formLoading.value = true
  formError.value = null
  try {
    if (formMode.value === 'create') {
      await api.post(props.apiBase, payload)
      toast.success(`${props.entityLabel} berhasil ditambahkan`)
    } else if (selectedRow.value) {
      await api.put(`${props.apiBase}/${selectedRow.value.ext_org_id}`, payload)
      toast.success(`${props.entityLabel} berhasil diperbarui`)
    }
    formOpen.value = false
    await loadData()
  } catch (e) {
    formError.value = e instanceof ApiError ? e.message : 'Gagal menyimpan data'
    toast.error(formError.value)
  } finally {
    formLoading.value = false
  }
}

async function confirmDelete() {
  if (!selectedRow.value) return
  deleteLoading.value = true
  deleteError.value = null
  try {
    await api.delete(`${props.apiBase}/${selectedRow.value.ext_org_id}`)
    toast.success(`${props.entityLabel} berhasil dihapus`)
    deleteOpen.value = false
    await loadData()
  } catch (e) {
    deleteError.value = e instanceof ApiError ? e.message : 'Gagal menghapus data'
    toast.error(deleteError.value)
  } finally {
    deleteLoading.value = false
  }
}

// ── Contact Drawer ────────────────────────────────────────────────────────────

const drawerOpen = shallowRef(false)
const drawerOrg = ref<ExternalOrgRow | null>(null)
const drawerEndpoint = computed(() =>
  drawerOrg.value ? `${props.apiBase}/${drawerOrg.value.ext_org_id}/${props.contactsSegment}` : '',
)

function openContacts(row: ExternalOrgRow) {
  drawerOrg.value = row
  drawerOpen.value = true
}

onMounted(() => {
  void loadData()
})
</script>

<template>
  <div class="space-y-4">
    <div
      v-if="errorMsg"
      class="rounded-lg border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-4 py-3 text-sm text-red-700 dark:text-red-300"
    >
      {{ errorMsg }}
    </div>

    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <!-- Toolbar -->
      <div class="px-4 py-2.5 border-b border-border flex items-center justify-between gap-3">
        <div class="relative flex-1 max-w-xs">
          <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input
            v-model="searchInput"
            size="sm"
            class="w-full pl-8"
            placeholder="Cari kode, nama, kota..."
          />
        </div>
        <Button v-if="showAdd" size="sm" @click="openCreate">
          <Plus aria-hidden="true" class="w-3.5 h-3.5" />
          Tambah {{ entityLabel }}
        </Button>
      </div>

      <!-- Pagination (SELALU di atas tabel) -->
      <div class="px-4 py-2 border-b border-border flex items-center justify-between gap-2">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="totalRec > 0">
            {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, totalRec) }} dari {{ totalRec }} data
          </template>
          <template v-else>Tidak ada data</template>
        </span>
        <TablePagination
          :page="page"
          :total-pages="totalPages"
          :total="totalRec"
          :page-size="pageSize"
          :loading="loading"
          @prev="prevPage"
          @next="nextPage"
          @update:page-size="changePageSize"
        />
      </div>

      <!-- Table -->
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border">
            <tr>
              <th class="px-4 py-2 text-left font-medium w-28">Kode</th>
              <th class="px-4 py-2 text-left font-medium">Nama</th>
              <th class="px-4 py-2 text-left font-medium">Alamat</th>
              <th class="px-4 py-2 text-left font-medium">Kota</th>
              <th class="px-4 py-2 text-left font-medium">Keterangan</th>
              <th class="px-4 py-2 text-center font-medium w-28">{{ contactLabel }}</th>
              <th class="px-4 py-2 text-right font-medium w-32">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading">
              <td colspan="7" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td colspan="7" class="px-4 py-8 text-center text-muted text-xs italic">
                Tidak ada data yang ditemukan.
              </td>
            </tr>
            <tr v-for="row in rows" :key="row.ext_org_id" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs font-mono text-secondary">{{ row.code || '—' }}</td>
              <td class="px-4 py-1 text-xs font-medium text-foreground">{{ row.name }}</td>
              <td class="px-4 py-1 text-xs text-secondary">{{ row.address || '—' }}</td>
              <td class="px-4 py-1 text-xs text-secondary">{{ row.city || '—' }}</td>
              <td class="px-4 py-1 text-xs text-secondary">{{ row.description || '—' }}</td>
              <td class="px-4 py-1 text-center">
                <button
                  type="button"
                  class="inline-flex items-center gap-1 rounded px-2 py-0.5 text-2xs font-semibold bg-blue-50 dark:bg-blue-500/15 text-blue-700 dark:text-blue-300 hover:bg-blue-100 dark:hover:bg-blue-500/25 transition-colors tabular-nums"
                  @click="openContacts(row)"
                >
                  <Users aria-hidden="true" class="w-3 h-3" />
                  {{ row.contact_count }}
                </button>
              </td>
              <td class="px-4 py-1 text-right">
                <div class="flex items-center justify-end gap-1">
                  <button
                    type="button"
                    :aria-label="`Kelola ${contactLabel}`"
                    :title="`Kelola ${contactLabel}`"
                    class="rounded p-1.5 text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-500/15 transition-colors"
                    @click="openContacts(row)"
                  >
                    <Users aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button
                    v-if="showEdit"
                    type="button"
                    aria-label="Edit"
                    title="Edit"
                    class="rounded p-1.5 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                    @click="openEdit(row)"
                  >
                    <Pencil aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button
                    v-if="showDelete"
                    type="button"
                    aria-label="Hapus"
                    title="Hapus"
                    class="rounded p-1.5 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 transition-colors"
                    @click="openDelete(row)"
                  >
                    <Trash2 aria-hidden="true" class="w-4 h-4" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Modal Form Tambah/Edit -->
    <Modal
      v-model:open="formOpen"
      :title="`${formMode === 'create' ? 'Tambah' : 'Edit'} ${entityLabel}`"
      size="lg"
    >
      <div class="space-y-4">
        <div
          v-if="formError"
          class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300"
        >
          {{ formError }}
        </div>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div class="flex flex-col gap-1">
            <label for="ext-org-code" class="text-xs font-semibold text-muted uppercase tracking-wide">
              Kode
            </label>
            <Input
              id="ext-org-code"
              v-model="form.code"
              maxlength="20"
              placeholder="Opsional (maks. 20 karakter)"
            />
          </div>
          <div class="flex flex-col gap-1">
            <label for="ext-org-city" class="text-xs font-semibold text-muted uppercase tracking-wide">
              Kota
            </label>
            <Input
              id="ext-org-city"
              v-model="form.city"
              maxlength="100"
              placeholder="Kota"
            />
          </div>
          <div class="flex flex-col gap-1 sm:col-span-2">
            <label for="ext-org-name" class="text-xs font-semibold text-muted uppercase tracking-wide">
              Nama {{ entityLabel }} <span class="text-red-500">*</span>
            </label>
            <Input
              id="ext-org-name"
              v-model="form.name"
              maxlength="150"
              placeholder="Masukkan nama"
            />
          </div>
          <div class="flex flex-col gap-1 sm:col-span-2">
            <label for="ext-org-address" class="text-xs font-semibold text-muted uppercase tracking-wide">
              Alamat
            </label>
            <Input
              id="ext-org-address"
              v-model="form.address"
              maxlength="100"
              placeholder="Alamat lengkap"
            />
          </div>
          <div class="flex flex-col gap-1 sm:col-span-2">
            <label for="ext-org-desc" class="text-xs font-semibold text-muted uppercase tracking-wide">
              Keterangan
            </label>
            <textarea
              id="ext-org-desc"
              v-model="form.description"
              rows="3"
              maxlength="200"
              placeholder="Keterangan tambahan (opsional)"
              class="w-full rounded-md border border-border-strong bg-surface px-3 py-1.5 text-sm text-foreground placeholder:text-subtle focus:outline-none focus:ring-2 focus:ring-primary resize-y min-h-[72px]"
            />
          </div>
        </div>
      </div>

      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="formOpen = false">Batal</Button>
          <Button size="sm" :disabled="formLoading" @click="saveOrg">
            {{ formLoading ? 'Menyimpan...' : 'Simpan' }}
          </Button>
        </div>
      </template>
    </Modal>

    <!-- Modal Konfirmasi Hapus -->
    <Modal
      v-model:open="deleteOpen"
      :title="`Hapus ${entityLabel}`"
      size="sm"
    >
      <div class="space-y-3">
        <div
          v-if="deleteError"
          class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300"
        >
          {{ deleteError }}
        </div>
        <p class="text-sm text-secondary">Apakah Anda yakin ingin menghapus data berikut?</p>
        <div class="rounded border border-border bg-surface-muted px-4 py-3 text-sm font-semibold text-foreground">
          {{ selectedRow?.name }}
        </div>
        <p class="text-xs text-red-600 dark:text-red-400 font-medium">
          Tindakan ini tidak dapat dibatalkan.
        </p>
      </div>

      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="deleteOpen = false">Batal</Button>
          <Button variant="destructive" size="sm" :disabled="deleteLoading" @click="confirmDelete">
            {{ deleteLoading ? 'Menghapus...' : 'Hapus' }}
          </Button>
        </div>
      </template>
    </Modal>

    <!-- Contact Drawer -->
    <ContactDrawer
      :open="drawerOpen"
      :title="drawerOrg?.name ?? ''"
      :parent-label="entityLabel"
      :endpoint="drawerEndpoint"
      id-field="ext_contact_id"
      :menu-key="menuKey"
      :contact-label="contactLabel"
      @close="drawerOpen = false"
      @changed="loadData"
    />
  </div>
</template>
