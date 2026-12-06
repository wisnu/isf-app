<script setup lang="ts">
import { Pencil, Plus, Search, Trash2, X } from 'lucide-vue-next'
import { computed, onBeforeUnmount, ref, shallowRef, useId, watch } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import type { MenuKey } from '@/shared/constants/menu-keys'

export interface ContactRow {
  region_representation_id?: number
  ext_contact_id?: number
  individu_id: number
  name: string
  address_street: string | null
  address_kecamatan: string | null
  address_kelurahan: string | null
  address_city: string | null
  phone_number: string | null
}

interface Pagination {
  page: number
  page_size: number
  total: number
  total_pages: number
}

interface ContactListResponse {
  rows: ContactRow[]
  pagination: Pagination
}

const props = defineProps<{
  open: boolean
  title: string
  parentLabel: string
  endpoint: string
  idField: 'region_representation_id' | 'ext_contact_id'
  menuKey: MenuKey
  contactLabel: string
}>()

const emit = defineEmits<{
  close: []
  changed: []
}>()

const auth = useAuthStore()
const toast = useToast()
const { canAdd, canEdit, canDelete } = usePermission(props.menuKey)
const titleId = useId()

const hasViewMenu = computed(() => auth.hasMenu(props.menuKey))
const showAdd = computed(() => hasViewMenu.value && canAdd.value)
const showEdit = computed(() => hasViewMenu.value && canEdit.value)
const showDelete = computed(() => hasViewMenu.value && canDelete.value)

const rows = ref<ContactRow[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const totalRec = shallowRef(0)
const totalPages = shallowRef(1)
const searchInput = shallowRef('')

let searchTimer: ReturnType<typeof setTimeout> | null = null
watch(searchInput, () => {
  if (!props.open) return
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    page.value = 1
    void loadContacts()
  }, 300)
})

onBeforeUnmount(() => {
  if (searchTimer) clearTimeout(searchTimer)
})

watch(
  () => [props.open, props.endpoint] as const,
  ([isOpen, ep]) => {
    if (isOpen && ep) {
      page.value = 1
      searchInput.value = ''
      errorMsg.value = null
      void loadContacts()
    }
  },
  { immediate: true },
)

function contactIdOf(row: ContactRow): number {
  return Number(row[props.idField] ?? 0)
}

function formatAddress(row: ContactRow): string {
  const parts = [row.address_street, row.address_kelurahan, row.address_kecamatan]
    .map((v) => (v ?? '').trim())
    .filter(Boolean)
  return parts.length ? parts.join(', ') : '—'
}

async function loadContacts() {
  if (!props.endpoint) return
  loading.value = true
  errorMsg.value = null
  try {
    const res = await api.get<ContactListResponse>(props.endpoint, {
      page: page.value,
      page_size: pageSize.value,
      search: searchInput.value.trim() || undefined,
    })
    rows.value = res.rows
    totalRec.value = res.pagination.total
    totalPages.value = Math.max(1, res.pagination.total_pages)
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat daftar kontak'
    rows.value = []
    toast.error(errorMsg.value)
  } finally {
    loading.value = false
  }
}

function prevPage() {
  if (page.value > 1) {
    page.value--
    void loadContacts()
  }
}

function nextPage() {
  if (page.value < totalPages.value) {
    page.value++
    void loadContacts()
  }
}

function changePageSize(size: number) {
  pageSize.value = size
  page.value = 1
  void loadContacts()
}

// ── Form & Delete Modal ───────────────────────────────────────────────────────

const formOpen = shallowRef(false)
const formMode = shallowRef<'create' | 'edit'>('create')
const formLoading = shallowRef(false)
const formError = shallowRef<string | null>(null)
const selectedRow = ref<ContactRow | null>(null)

const form = ref({
  name: '',
  phone_number: '',
  address_street: '',
  address_kelurahan: '',
  address_kecamatan: '',
  address_city: '',
})

const deleteOpen = shallowRef(false)
const deleteLoading = shallowRef(false)
const deleteError = shallowRef<string | null>(null)

function openCreate() {
  formMode.value = 'create'
  selectedRow.value = null
  formError.value = null
  form.value = {
    name: '',
    phone_number: '',
    address_street: '',
    address_kelurahan: '',
    address_kecamatan: '',
    address_city: '',
  }
  formOpen.value = true
}

function openEdit(row: ContactRow) {
  formMode.value = 'edit'
  selectedRow.value = row
  formError.value = null
  form.value = {
    name: row.name ?? '',
    phone_number: row.phone_number ?? '',
    address_street: row.address_street ?? '',
    address_kelurahan: row.address_kelurahan ?? '',
    address_kecamatan: row.address_kecamatan ?? '',
    address_city: row.address_city ?? '',
  }
  formOpen.value = true
}

function openDelete(row: ContactRow) {
  selectedRow.value = row
  deleteError.value = null
  deleteOpen.value = true
}

async function saveContact() {
  const name = form.value.name.trim()
  if (!name) {
    formError.value = `Nama ${props.contactLabel.toLowerCase()} wajib diisi`
    return
  }

  const payload = {
    name,
    phone_number: form.value.phone_number.trim() || null,
    address_street: form.value.address_street.trim() || null,
    address_kelurahan: form.value.address_kelurahan.trim() || null,
    address_kecamatan: form.value.address_kecamatan.trim() || null,
    address_city: form.value.address_city.trim() || null,
  }

  formLoading.value = true
  formError.value = null
  try {
    if (formMode.value === 'create') {
      await api.post(props.endpoint, payload)
      toast.success(`${props.contactLabel} berhasil ditambahkan`)
    } else if (selectedRow.value) {
      await api.put(`${props.endpoint}/${contactIdOf(selectedRow.value)}`, payload)
      toast.success(`${props.contactLabel} berhasil diperbarui`)
    }
    formOpen.value = false
    await loadContacts()
    emit('changed')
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
    await api.delete(`${props.endpoint}/${contactIdOf(selectedRow.value)}`)
    toast.success(`${props.contactLabel} berhasil dihapus`)
    deleteOpen.value = false
    await loadContacts()
    emit('changed')
  } catch (e) {
    deleteError.value = e instanceof ApiError ? e.message : 'Gagal menghapus data'
    toast.error(deleteError.value)
  } finally {
    deleteLoading.value = false
  }
}
</script>

<template>
  <div v-if="open" class="fixed inset-0 z-50 flex justify-end bg-black/40">
    <div
      role="dialog"
      aria-modal="true"
      :aria-labelledby="titleId"
      class="flex h-full w-full max-w-3xl flex-col border-l border-border bg-background shadow-xl"
    >
      <!-- Header -->
      <div class="flex shrink-0 items-center justify-between border-b border-border bg-surface px-6 py-4">
        <div>
          <p class="text-2xs font-medium uppercase tracking-widest text-muted">{{ parentLabel }}</p>
          <h2 :id="titleId" class="text-base font-semibold text-foreground">{{ title }}</h2>
        </div>
        <button
          type="button"
          aria-label="Tutup panel kontak"
          title="Tutup"
          class="rounded p-1.5 text-muted hover:bg-surface-muted hover:text-foreground transition-colors"
          @click="emit('close')"
        >
          <X aria-hidden="true" class="w-4 h-4" />
        </button>
      </div>

      <!-- Content -->
      <div class="flex-1 overflow-y-auto p-6 space-y-4">
        <div
          v-if="errorMsg"
          class="rounded-lg border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-4 py-3 text-xs text-red-700 dark:text-red-300"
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
                placeholder="Cari nama, alamat, kota, HP..."
              />
            </div>
            <Button v-if="showAdd" size="sm" @click="openCreate">
              <Plus aria-hidden="true" class="w-3.5 h-3.5" />
              Tambah {{ contactLabel }}
            </Button>
          </div>

          <!-- Pagination (di atas tabel) -->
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
                  <th class="px-4 py-2 text-left font-medium">Nama</th>
                  <th class="px-4 py-2 text-left font-medium">Alamat</th>
                  <th class="px-4 py-2 text-left font-medium">Kota</th>
                  <th class="px-4 py-2 text-left font-medium">No. HP/Telp</th>
                  <th v-if="showEdit || showDelete" class="px-4 py-2 text-right font-medium w-24">Aksi</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-border">
                <tr v-if="loading">
                  <td :colspan="showEdit || showDelete ? 5 : 4" class="px-4 py-8 text-center text-muted text-xs">
                    Memuat...
                  </td>
                </tr>
                <tr v-else-if="!rows.length">
                  <td :colspan="showEdit || showDelete ? 5 : 4" class="px-4 py-8 text-center text-muted text-xs italic">
                    Belum ada {{ contactLabel.toLowerCase() }}.
                  </td>
                </tr>
                <tr v-for="row in rows" :key="contactIdOf(row)" class="hover:bg-surface-muted/60 transition-colors">
                  <td class="px-4 py-1 text-xs font-medium text-foreground">{{ row.name }}</td>
                  <td class="px-4 py-1 text-xs text-secondary">{{ formatAddress(row) }}</td>
                  <td class="px-4 py-1 text-xs text-secondary">{{ row.address_city || '—' }}</td>
                  <td class="px-4 py-1 text-xs text-secondary tabular-nums">{{ row.phone_number || '—' }}</td>
                  <td v-if="showEdit || showDelete" class="px-4 py-1 text-right">
                    <div class="flex items-center justify-end gap-1">
                      <button
                        v-if="showEdit"
                        type="button"
                        aria-label="Edit kontak"
                        title="Edit"
                        class="rounded p-1.5 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                        @click="openEdit(row)"
                      >
                        <Pencil aria-hidden="true" class="w-4 h-4" />
                      </button>
                      <button
                        v-if="showDelete"
                        type="button"
                        aria-label="Hapus kontak"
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
      </div>
    </div>

    <!-- Modal Tambah/Edit Kontak -->
    <Modal
      v-model:open="formOpen"
      :title="`${formMode === 'create' ? 'Tambah' : 'Edit'} ${contactLabel}`"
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
            <label for="contact-name" class="text-xs font-semibold text-muted uppercase tracking-wide">
              Nama <span class="text-red-500">*</span>
            </label>
            <Input
              id="contact-name"
              v-model="form.name"
              maxlength="50"
              placeholder="Nama lengkap"
            />
          </div>
          <div class="flex flex-col gap-1">
            <label for="contact-phone" class="text-xs font-semibold text-muted uppercase tracking-wide">
              No. HP / Telp
            </label>
            <Input
              id="contact-phone"
              v-model="form.phone_number"
              maxlength="20"
              placeholder="Contoh: 08123456789"
            />
          </div>
          <div class="flex flex-col gap-1 sm:col-span-2">
            <label for="contact-street" class="text-xs font-semibold text-muted uppercase tracking-wide">
              Alamat Jalan
            </label>
            <Input
              id="contact-street"
              v-model="form.address_street"
              maxlength="200"
              placeholder="Jalan, nomor rumah, RT/RW"
            />
          </div>
          <div class="flex flex-col gap-1">
            <label for="contact-kelurahan" class="text-xs font-semibold text-muted uppercase tracking-wide">
              Kelurahan
            </label>
            <Input
              id="contact-kelurahan"
              v-model="form.address_kelurahan"
              maxlength="50"
              placeholder="Kelurahan"
            />
          </div>
          <div class="flex flex-col gap-1">
            <label for="contact-kecamatan" class="text-xs font-semibold text-muted uppercase tracking-wide">
              Kecamatan
            </label>
            <Input
              id="contact-kecamatan"
              v-model="form.address_kecamatan"
              maxlength="50"
              placeholder="Kecamatan"
            />
          </div>
          <div class="flex flex-col gap-1 sm:col-span-2">
            <label for="contact-city" class="text-xs font-semibold text-muted uppercase tracking-wide">
              Kota / Kabupaten
            </label>
            <Input
              id="contact-city"
              v-model="form.address_city"
              maxlength="50"
              placeholder="Kota / Kabupaten"
            />
          </div>
        </div>
      </div>

      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="formOpen = false">Batal</Button>
          <Button size="sm" :disabled="formLoading" @click="saveContact">
            {{ formLoading ? 'Menyimpan...' : 'Simpan' }}
          </Button>
        </div>
      </template>
    </Modal>

    <!-- Modal Konfirmasi Hapus Kontak -->
    <Modal
      v-model:open="deleteOpen"
      :title="`Hapus ${contactLabel}`"
      size="sm"
    >
      <div class="space-y-3">
        <div
          v-if="deleteError"
          class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300"
        >
          {{ deleteError }}
        </div>
        <p class="text-sm text-secondary">Apakah Anda yakin ingin menghapus data kontak berikut?</p>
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
  </div>
</template>
