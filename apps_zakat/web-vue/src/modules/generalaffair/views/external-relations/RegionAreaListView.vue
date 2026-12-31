<script setup lang="ts">
import { Pencil, Plus, Search, Trash2, Users } from 'lucide-vue-next'
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import type { MenuKey } from '@/shared/constants/menu-keys'

import ContactDrawer from '@/modules/generalaffair/components/external-relations/ContactDrawer.vue'

interface RegionAreaRow {
  region_area_id: number
  region_area_code: string
  region_area_name: string
  representative_count: number
}

interface Pagination {
  page: number
  page_size: number
  total: number
  total_pages: number
}

interface ListResponse {
  rows: RegionAreaRow[]
  pagination: Pagination
}

const MENU_KEY: MenuKey = 'generalaffair.external-relations.region'
const API_BASE = '/api/generalaffair/external-relations/regions'

const auth = useAuthStore()
const toast = useToast()
const { canAdd, canEdit, canDelete } = usePermission(MENU_KEY)

const hasViewMenu = computed(() => auth.hasMenu(MENU_KEY))
const showAdd = computed(() => hasViewMenu.value && canAdd.value)
const showEdit = computed(() => hasViewMenu.value && canEdit.value)
const showDelete = computed(() => hasViewMenu.value && canDelete.value)

const rows = ref<RegionAreaRow[]>([])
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
    const res = await api.get<ListResponse>(API_BASE, {
      page: page.value,
      page_size: pageSize.value,
      search: searchInput.value.trim() || undefined,
    })
    rows.value = res.rows
    totalRec.value = res.pagination.total
    totalPages.value = Math.max(1, res.pagination.total_pages)
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data wilayah'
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
const selectedRow = ref<RegionAreaRow | null>(null)

const form = ref({
  region_area_code: '',
  region_area_name: '',
})

const deleteOpen = shallowRef(false)
const deleteLoading = shallowRef(false)
const deleteError = shallowRef<string | null>(null)

function openCreate() {
  formMode.value = 'create'
  selectedRow.value = null
  formError.value = null
  form.value = { region_area_code: '', region_area_name: '' }
  formOpen.value = true
}

function openEdit(row: RegionAreaRow) {
  formMode.value = 'edit'
  selectedRow.value = row
  formError.value = null
  form.value = {
    region_area_code: row.region_area_code,
    region_area_name: row.region_area_name,
  }
  formOpen.value = true
}

function openDelete(row: RegionAreaRow) {
  selectedRow.value = row
  deleteError.value = null
  deleteOpen.value = true
}

async function saveRegion() {
  const code = form.value.region_area_code.trim().toUpperCase()
  const name = form.value.region_area_name.trim()
  if (!code || !name) {
    formError.value = 'Kode wilayah dan nama wilayah wajib diisi'
    return
  }

  formLoading.value = true
  formError.value = null
  try {
    const payload = { region_area_code: code, region_area_name: name }
    if (formMode.value === 'create') {
      await api.post(API_BASE, payload)
      toast.success('Wilayah berhasil ditambahkan')
    } else if (selectedRow.value) {
      await api.put(`${API_BASE}/${selectedRow.value.region_area_id}`, payload)
      toast.success('Wilayah berhasil diperbarui')
    }
    formOpen.value = false
    await loadData()
  } catch (e) {
    formError.value = e instanceof ApiError ? e.message : 'Gagal menyimpan wilayah'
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
    await api.delete(`${API_BASE}/${selectedRow.value.region_area_id}`)
    toast.success('Wilayah berhasil dihapus')
    deleteOpen.value = false
    await loadData()
  } catch (e) {
    deleteError.value = e instanceof ApiError ? e.message : 'Gagal menghapus wilayah'
    toast.error(deleteError.value)
  } finally {
    deleteLoading.value = false
  }
}

// ── Representatives Drawer ────────────────────────────────────────────────────

const drawerOpen = shallowRef(false)
const drawerRegion = ref<RegionAreaRow | null>(null)
const drawerEndpoint = computed(() =>
  drawerRegion.value ? `${API_BASE}/${drawerRegion.value.region_area_id}/representatives` : '',
)

function openRepresentatives(row: RegionAreaRow) {
  drawerRegion.value = row
  drawerOpen.value = true
}

onMounted(() => {
  void loadData()
})
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Perwakilan BPZIS & Kanwil" subtitle="Kelola data wilayah perwakilan BPZIS dan Kanwil.">
      <template #actions>
        <Button v-if="showAdd" size="sm" data-guide="region.add" @click="openCreate">
          <Plus aria-hidden="true" class="w-3.5 h-3.5" />
          Tambah Wilayah
        </Button>
      </template>
    </PageHeader>
    <div
      v-if="errorMsg"
      class="rounded-lg border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-4 py-3 text-sm text-red-700 dark:text-red-300"
    >
      {{ errorMsg }}
    </div>

    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <!-- Toolbar -->
      <div class="px-4 py-2.5 border-b border-border flex items-center justify-between gap-3" data-guide="region.search">
        <div class="relative flex-1 max-w-xs">
          <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input
            v-model="searchInput"
            size="sm"
            class="w-full pl-8"
            placeholder="Cari kode atau nama wilayah..."
          />
        </div>
      </div>

      <!-- Pagination (SELALU di atas tabel) -->
      <div class="px-4 py-2 border-b border-border flex flex-wrap items-center justify-between gap-2 gap-y-2" data-guide="region.pagination">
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
      <div class="overflow-x-auto" data-guide="region.table">
        <table v-stack-mobile class="data-table">
          <thead>
            <tr>
              <th class="w-36">Kode Wilayah</th>
              <th>Nama Wilayah</th>
              <th class="text-center w-32">Perwakilan</th>
              <th class="text-right w-32 col-actions">Aksi</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td colspan="4" class="py-8 text-center text-muted">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td colspan="4" class="py-8 text-center text-muted italic">
                Tidak ada data yang ditemukan.
              </td>
            </tr>
            <tr v-for="(row, idx) in rows" :key="row.region_area_id">
              <td class="font-mono text-secondary">{{ row.region_area_code }}</td>
              <td class="font-medium text-foreground">{{ row.region_area_name }}</td>
              <td class="text-center">
                <button
                  type="button"
                  class="inline-flex items-center gap-1 rounded px-2 py-0.5 text-2xs font-semibold bg-blue-50 dark:bg-blue-500/15 text-blue-700 dark:text-blue-300 hover:bg-blue-100 dark:hover:bg-blue-500/25 transition-colors tabular-nums"
                  @click="openRepresentatives(row)"
                >
                  <Users aria-hidden="true" class="w-3 h-3" />
                  {{ row.representative_count }}
                </button>
              </td>
              <td class="text-right">
                <div class="flex items-center justify-end gap-1" :data-guide="idx === 0 ? 'region.row-actions' : undefined">
                  <button
                    type="button"
                    aria-label="Kelola perwakilan"
                    title="Kelola Perwakilan"
                    class="rounded p-1.5 text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-500/15 transition-colors"
                    @click="openRepresentatives(row)"
                  >
                    <Users aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button
                    v-if="showEdit"
                    type="button"
                    aria-label="Edit wilayah"
                    title="Edit"
                    class="rounded p-1.5 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                    @click="openEdit(row)"
                  >
                    <Pencil aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button
                    v-if="showDelete"
                    type="button"
                    aria-label="Hapus wilayah"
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

    <!-- Modal Tambah/Edit Wilayah -->
    <Modal
      v-model:open="formOpen"
      :title="`${formMode === 'create' ? 'Tambah' : 'Edit'} Wilayah`"
      size="md"
    >
      <div class="space-y-4">
        <div
          v-if="formError"
          class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300"
        >
          {{ formError }}
        </div>
        <div class="flex flex-col gap-1">
          <label for="region-code" class="text-xs font-medium text-muted">
            Kode Wilayah <span class="text-red-500">*</span>
          </label>
          <Input
            id="region-code"
            v-model="form.region_area_code"
            maxlength="10"
            placeholder="Contoh: JKT (maks. 10 karakter)"
            class="uppercase"
          />
        </div>
        <div class="flex flex-col gap-1">
          <label for="region-name" class="text-xs font-medium text-muted">
            Nama Wilayah <span class="text-red-500">*</span>
          </label>
          <Input
            id="region-name"
            v-model="form.region_area_name"
            maxlength="100"
            placeholder="Contoh: KANWIL JAKARTA"
            @keyup.enter="saveRegion"
          />
        </div>
      </div>

      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="formOpen = false">Batal</Button>
          <Button size="sm" :disabled="formLoading" @click="saveRegion">
            {{ formLoading ? 'Menyimpan...' : 'Simpan' }}
          </Button>
        </div>
      </template>
    </Modal>

    <!-- Modal Konfirmasi Hapus Wilayah -->
    <Modal v-model:open="deleteOpen" title="Hapus Wilayah" size="sm">
      <div class="space-y-3">
        <div
          v-if="deleteError"
          class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300"
        >
          {{ deleteError }}
        </div>
        <p class="text-sm text-secondary">Apakah Anda yakin ingin menghapus wilayah berikut?</p>
        <div class="rounded border border-border bg-surface-muted px-4 py-3 text-sm font-semibold text-foreground">
          {{ selectedRow?.region_area_code }} — {{ selectedRow?.region_area_name }}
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
      :title="drawerRegion ? `${drawerRegion.region_area_code} — ${drawerRegion.region_area_name}` : ''"
      parent-label="Wilayah Perwakilan"
      :endpoint="drawerEndpoint"
      id-field="region_representation_id"
      :menu-key="MENU_KEY"
      contact-label="Perwakilan"
      @close="drawerOpen = false"
      @changed="loadData"
    />
  </div>
</template>
