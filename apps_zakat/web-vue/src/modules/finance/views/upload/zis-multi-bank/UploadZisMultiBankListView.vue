<script setup lang="ts">
import { Eye, Search, Trash2 } from 'lucide-vue-next'
import { computed, ref, shallowRef } from 'vue'
import { useRouter } from 'vue-router'

import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Modal from '@/shared/components/Modal.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import { dmy, todayIso, toIsoDate } from '@/shared/utils/date'

interface BatchSummary {
  batch_id: number
  filename: string
  description: string
  upload_date: string
  upload_user: string
  branch_code: string
  total_record: number
  total_amount: number
  auth_status: string
  authorized_user: string | null
}

interface PaginationMeta {
  page: number
  limit: number
  total: number
  total_pages: number
}

interface BatchListResponse {
  rows: BatchSummary[]
  pagination: PaginationMeta
}

const router = useRouter()
const toast = useToast()
const { canDelete } = usePermission('finance.upload.zis_multi_bank_list')

function defaultBeginIso(): string {
  const d = new Date()
  d.setDate(d.getDate() - 60)
  return toIsoDate(d)
}

const begin = shallowRef(defaultBeginIso())
const end = shallowRef(todayIso())
const search = ref('')
const page = shallowRef(1)
const pageSize = shallowRef(25)
const total = shallowRef(0)
const totalPages = shallowRef(1)

const rows = ref<BatchSummary[]>([])
const loading = shallowRef(false)
const hasLoaded = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)

const deleteTarget = ref<BatchSummary | null>(null)
const deleting = shallowRef(false)

const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0 })
const fmt = (n: number) => idr.format(n)

const rangeLabel = computed(() => {
  if (loading.value) return 'Memuat...'
  if (!hasLoaded.value) return 'Klik "Tampilkan" untuk memuat data'
  if (total.value <= 0) return 'Tidak ada data'
  const from = (page.value - 1) * pageSize.value + 1
  const to = Math.min(page.value * pageSize.value, total.value)
  return `${from}–${to} dari ${total.value} batch`
})

function statusClass(s: string) {
  if (s === 'A') return 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'
  if (s === 'Q') return 'bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300'
  if (s === 'F') return 'bg-red-100 dark:bg-red-500/20 text-red-700 dark:text-red-300'
  return 'bg-yellow-100 dark:bg-yellow-500/20 text-yellow-700 dark:text-yellow-300'
}

function statusLabel(s: string) {
  if (s === 'A') return 'Approved'
  if (s === 'Q') return 'Diproses'
  if (s === 'F') return 'Gagal'
  return 'Pending'
}

async function loadData() {
  loading.value = true
  errorMsg.value = null
  try {
    const params = new URLSearchParams({
      page: String(page.value),
      limit: String(pageSize.value),
    })
    if (begin.value) params.set('begin', begin.value)
    if (end.value) params.set('end', end.value)
    if (search.value.trim()) params.set('search', search.value.trim())

    const res = await api.get<BatchListResponse>(
      `/api/finance/upload/zis-multi-bank/batches?${params}`,
    )
    rows.value = res.rows ?? []
    total.value = res.pagination?.total ?? 0
    totalPages.value = Math.max(1, res.pagination?.total_pages ?? 1)
    hasLoaded.value = true
  } catch (e: unknown) {
    const msg = e instanceof ApiError ? e.message : String(e)
    errorMsg.value = msg
    toast.error(msg)
  } finally {
    loading.value = false
  }
}

function applyFilter() {
  page.value = 1
  loadData()
}

function openDetail(batchId: number) {
  router.push({ name: 'finance-upload-zis-multi-bank-detail', params: { id: batchId } })
}

async function confirmDelete() {
  if (!deleteTarget.value) return
  deleting.value = true
  try {
    await api.delete(
      `/api/finance/upload/zis-multi-bank/batches/${deleteTarget.value.batch_id}`,
    )
    toast.success('Permohonan hapus batch disubmit untuk otorisasi SPVKEU')
    deleteTarget.value = null
    await loadData()
  } catch (e: unknown) {
    const msg = e instanceof ApiError ? e.message : String(e)
    toast.error(msg)
  } finally {
    deleting.value = false
  }
}
</script>

<template>
  <div class="p-3 sm:p-4 space-y-3">
    <Alert v-if="errorMsg" variant="destructive">{{ errorMsg }}</Alert>

    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <!-- Toolbar Filter -->
      <div class="px-4 py-3 border-b border-border flex flex-wrap items-end gap-3">
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Dari</label>
          <DateField v-model="begin" />
        </div>
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Sampai</label>
          <DateField v-model="end" />
        </div>
        <div class="flex flex-col gap-1 flex-1 min-w-[180px] max-w-xs">
          <label class="text-xs font-medium text-muted">Cari File / Keterangan</label>
          <div class="relative">
            <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted-foreground" />
            <input
              v-model="search"
              type="text"
              placeholder="Cari filename / keterangan..."
              class="h-8 w-full rounded pl-8 pr-3 text-xs border border-border bg-background focus:outline-none focus:ring-1 focus:ring-ring"
              @keyup.enter="applyFilter"
            />
          </div>
        </div>
        <Button size="sm" :disabled="loading" @click="applyFilter">
          {{ loading ? 'Memuat...' : 'Tampilkan' }}
        </Button>
      </div>

      <!-- Pagination di Atas Tabel -->
      <div class="px-4 py-2 border-b border-border flex items-center justify-between">
        <span class="text-xs text-muted tabular-nums">{{ rangeLabel }}</span>
        <TablePagination
          :page="page"
          :total-pages="totalPages"
          :total="total"
          :page-size="pageSize"
          :page-size-options="[25, 50, 100]"
          :loading="loading"
          @prev="page > 1 && (page--, loadData())"
          @next="page < totalPages && (page++, loadData())"
          @update:page-size="(s) => { pageSize = s; page = 1; loadData() }"
        />
      </div>

      <!-- Tabel Daftar Batch -->
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border">
            <tr>
              <th class="px-4 py-2 text-left font-medium">ID</th>
              <th class="px-4 py-2 text-left font-medium">Tgl Upload</th>
              <th class="px-4 py-2 text-left font-medium">User Upload</th>
              <th class="px-4 py-2 text-left font-medium">File</th>
              <th class="px-4 py-2 text-left font-medium">Keterangan</th>
              <th class="px-4 py-2 text-right font-medium">Jumlah Item</th>
              <th class="px-4 py-2 text-right font-medium">Total Nominal</th>
              <th class="px-4 py-2 text-left font-medium">Status</th>
              <th class="px-4 py-2 text-right font-medium w-24">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="!hasLoaded">
              <td colspan="9" class="px-4 py-8 text-center text-muted-foreground text-xs italic">
                Pilih rentang tanggal dan klik "Tampilkan" untuk melihat daftar batch Upload ZIS Multi Bank.
              </td>
            </tr>
            <tr v-else-if="loading">
              <td colspan="9" class="px-4 py-8 text-center text-muted-foreground text-xs">
                Memuat data...
              </td>
            </tr>
            <tr v-else-if="!rows.length">
              <td colspan="9" class="px-4 py-8 text-center text-muted-foreground text-xs italic">
                Tidak ada data batch pada rentang tanggal yang dipilih.
              </td>
            </tr>
            <tr
              v-for="row in rows"
              :key="row.batch_id"
              class="hover:bg-muted/30 transition-colors"
            >
              <td class="px-4 py-1 text-xs tabular-nums font-mono">#{{ row.batch_id }}</td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ row.upload_date ? dmy(row.upload_date) : '—' }}</td>
              <td class="px-4 py-1 text-xs">{{ row.upload_user || '—' }}</td>
              <td class="px-4 py-1 text-xs">{{ row.filename || '—' }}</td>
              <td class="px-4 py-1 text-xs max-w-[260px] truncate" :title="row.description">
                {{ row.description || '—' }}
              </td>
              <td class="px-4 py-1 text-xs text-right tabular-nums">{{ row.total_record }}</td>
              <td class="px-4 py-1 text-xs text-right tabular-nums font-medium">
                Rp {{ fmt(row.total_amount) }}
              </td>
              <td class="px-4 py-1 text-xs">
                <span
                  class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold"
                  :class="statusClass(row.auth_status)"
                >
                  {{ statusLabel(row.auth_status) }}
                </span>
              </td>
              <td class="px-4 py-1 text-right">
                <div class="inline-flex items-center gap-1">
                  <button aria-label="Lihat Detail"
                    type="button"
                    class="rounded p-1.5 text-indigo-500 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 hover:text-indigo-700 dark:hover:text-indigo-300"
                    title="Lihat Detail"
                    @click="openDetail(row.batch_id)"
                  >
                    <Eye aria-hidden="true" class="h-4 w-4" />
                  </button>
                  <button aria-label="Hapus & Rollback Batch"
                    v-if="canDelete"
                    type="button"
                    class="rounded p-1.5 text-red-500 hover:bg-red-50 dark:hover:bg-red-500/15 hover:text-red-700 dark:hover:text-red-300"
                    title="Hapus & Rollback Batch"
                    @click="deleteTarget = row"
                  >
                    <Trash2 aria-hidden="true" class="h-4 w-4" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Modal Konfirmasi Hapus -->
    <Modal v-if="deleteTarget" max-width="max-w-sm" @close="deleteTarget = null">
      <template #header>
        <h3 class="text-sm font-semibold">Konfirmasi Hapus Batch</h3>
      </template>
      <div class="text-xs space-y-2 text-secondary">
        <p>
          Anda yakin ingin mengajukan penghapusan &amp; rollback transaksi untuk batch
          <span class="font-mono font-bold">#{{ deleteTarget.batch_id }}</span>?
        </p>
        <p class="rounded bg-amber-50 dark:bg-amber-500/15 border border-amber-200 dark:border-amber-500/30 p-2 text-amber-800 dark:text-amber-300">
          Permohonan ini akan dikirim ke SPVKEU untuk diotorisasi sebelum transaksi &amp; jurnal dihapus.
        </p>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" :disabled="deleting" @click="deleteTarget = null">
            Batal
          </Button>
          <Button variant="destructive" size="sm" :disabled="deleting" @click="confirmDelete">
            {{ deleting ? 'Mengirim...' : 'Ajukan Hapus' }}
          </Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
