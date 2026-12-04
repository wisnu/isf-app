<script setup lang="ts">
import { ArrowLeft, Trash2 } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import Modal from '@/shared/components/Modal.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'

interface BatchItemDetail {
  batch_item_id: number
  row_no: number
  bank_account_no: string
  transaction_date: string
  description: string
  reference_no: string
  amount: number
  transaction_no: string | null
  donor_name_from_desc: string
  donor_status: string
  zakat_profesi: number
  zakat_maal: number
  zakat_fitrah: number
  zakat_perusahaan: number
  infaq: number
  infaq_terikat: number
  dpu: number
  anak_yatim: number
  anak_asuh: number
  titipan_wakaf: number
  titipan_qurban: number
  qurban: number
  non_halal: number
  fidyah: number
}

interface BatchDetail {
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
  items: BatchItemDetail[]
}

const route = useRoute()
const router = useRouter()
const toast = useToast()
const { canDelete } = usePermission('finance.upload.zis_multi_bank_list')

const batchId = Number(route.params.id)
const detail = ref<BatchDetail | null>(null)
const loading = shallowRef(true)
const errorMsg = shallowRef<string | null>(null)

const showDeleteModal = shallowRef(false)
const deleting = shallowRef(false)

const page = shallowRef(1)
const pageSize = shallowRef(25)

const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0 })
const fmt = (n: number) => idr.format(n)

const items = computed(() => detail.value?.items ?? [])
const totalPages = computed(() => Math.max(1, Math.ceil(items.value.length / pageSize.value)))
const pagedItems = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return items.value.slice(start, start + pageSize.value)
})

function donorStatusLabel(code: string) {
  if (code === '1') return 'Terdaftar'
  if (code === '2') return 'Donatur Baru'
  return 'Default'
}

function donorStatusClass(code: string) {
  if (code === '1') return 'bg-blue-100 dark:bg-blue-500/20 text-blue-700 dark:text-blue-300'
  if (code === '2') return 'bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300'
  return 'bg-surface-muted text-secondary'
}

onMounted(async () => {
  loading.value = true
  try {
    detail.value = await api.get<BatchDetail>(
      `/api/finance/upload/zis-multi-bank/batches/${batchId}`,
    )
  } catch (e: unknown) {
    errorMsg.value = e instanceof ApiError ? e.message : String(e)
  } finally {
    loading.value = false
  }
})

async function confirmDelete() {
  deleting.value = true
  try {
    await api.delete(`/api/finance/upload/zis-multi-bank/batches/${batchId}`)
    toast.success('Permohonan hapus batch disubmit untuk otorisasi SPVKEU')
    showDeleteModal.value = false
    router.push({ name: 'finance-upload-zis-multi-bank-list' })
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
    <div class="flex items-center justify-between gap-2">
      <button
        type="button"
        class="flex items-center gap-1 rounded px-2 py-1 text-xs text-muted hover:bg-surface-muted hover:text-foreground"
        @click="router.push({ name: 'finance-upload-zis-multi-bank-list' })"
      >
        <ArrowLeft class="h-3.5 w-3.5" /> Kembali
      </button>

      <Button
        v-if="detail && canDelete"
        variant="destructive"
        size="sm"
        @click="showDeleteModal = true"
      >
        <Trash2 class="h-3.5 w-3.5 mr-1" /> Hapus Batch
      </Button>
    </div>

    <div v-if="loading" class="text-xs text-muted p-4">Memuat detail batch...</div>
    <Alert v-else-if="errorMsg" variant="destructive">{{ errorMsg }}</Alert>

    <template v-else-if="detail">
      <!-- Info Header -->
      <div class="rounded-lg border border-border bg-surface overflow-hidden">
        <div class="flex items-center justify-between bg-slate-800 px-4 py-2">
          <h2 class="font-bold text-xs tracking-widest text-white uppercase">
            Batch Upload ZIS Multi Bank #{{ detail.batch_id }}
          </h2>
          <span
            class="px-2 py-0.5 rounded text-2xs font-semibold"
            :class="detail.auth_status === 'A'
              ? 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'
              : 'bg-yellow-100 dark:bg-yellow-500/20 text-yellow-700 dark:text-yellow-300'"
          >
            {{ detail.auth_status === 'A' ? 'APPROVED' : detail.auth_status }}
          </span>
        </div>

        <div class="p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
          <div>
            <div class="text-muted">Nama File</div>
            <div class="font-medium">{{ detail.filename || '—' }}</div>
          </div>
          <div>
            <div class="text-muted">Tanggal Upload</div>
            <div class="font-medium tabular-nums">{{ detail.upload_date ? dmy(detail.upload_date) : '—' }}</div>
          </div>
          <div>
            <div class="text-muted">User Upload</div>
            <div class="font-medium">{{ detail.upload_user || '—' }}</div>
          </div>
          <div>
            <div class="text-muted">Diotorisasi Oleh</div>
            <div class="font-medium">{{ detail.authorized_user || '—' }}</div>
          </div>
          <div class="sm:col-span-2">
            <div class="text-muted">Keterangan</div>
            <div class="font-medium">{{ detail.description || '—' }}</div>
          </div>
          <div>
            <div class="text-muted">Total Data</div>
            <div class="font-bold tabular-nums">{{ detail.total_record }} transaksi</div>
          </div>
          <div>
            <div class="text-muted">Total Nominal</div>
            <div class="font-bold tabular-nums">Rp {{ fmt(detail.total_amount) }}</div>
          </div>
        </div>
      </div>

      <!-- Tabel Detail Items (Pagination di atas) -->
      <div class="rounded-xl border border-border bg-surface overflow-hidden">
        <div class="px-4 py-2 border-b border-border flex items-center justify-between">
          <span class="text-xs text-muted tabular-nums">
            <template v-if="items.length > 0">
              {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, items.length) }} dari {{ items.length }} item
            </template>
            <template v-else>Tidak ada item</template>
          </span>
          <TablePagination
            :page="page"
            :total-pages="totalPages"
            :total="items.length"
            :page-size="pageSize"
            :page-size-options="[25, 50, 100]"
            @prev="page > 1 && page--"
            @next="page < totalPages && page++"
            @update:page-size="(s) => { pageSize = s; page = 1 }"
          />
        </div>

        <div class="overflow-x-auto">
          <table class="w-full text-sm whitespace-nowrap">
            <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border">
              <tr>
                <th class="px-3 py-2 text-left font-medium">No</th>
                <th class="px-3 py-2 text-left font-medium">No. Transaksi</th>
                <th class="px-3 py-2 text-left font-medium">No. Rekening</th>
                <th class="px-3 py-2 text-left font-medium">Tgl Transaksi</th>
                <th class="px-3 py-2 text-left font-medium">Keterangan</th>
                <th class="px-3 py-2 text-right font-medium">Nominal</th>
                <th class="px-3 py-2 text-left font-medium">Nama Donatur</th>
                <th class="px-3 py-2 text-left font-medium">Status Donatur</th>
                <th class="px-3 py-2 text-right font-medium">Z. Profesi</th>
                <th class="px-3 py-2 text-right font-medium">Z. Maal</th>
                <th class="px-3 py-2 text-right font-medium">Z. Fitrah</th>
                <th class="px-3 py-2 text-right font-medium">Z. Perusahaan</th>
                <th class="px-3 py-2 text-right font-medium">Infaq</th>
                <th class="px-3 py-2 text-right font-medium">Infaq Terikat</th>
                <th class="px-3 py-2 text-right font-medium">DPU</th>
                <th class="px-3 py-2 text-right font-medium">Anak Yatim</th>
                <th class="px-3 py-2 text-right font-medium">Anak Asuh</th>
                <th class="px-3 py-2 text-right font-medium">T. Wakaf</th>
                <th class="px-3 py-2 text-right font-medium">T. Qurban</th>
                <th class="px-3 py-2 text-right font-medium">Qurban</th>
                <th class="px-3 py-2 text-right font-medium">Non Halal</th>
                <th class="px-3 py-2 text-right font-medium">Fidyah</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-border">
              <tr v-if="!pagedItems.length">
                <td colspan="22" class="px-4 py-8 text-center text-muted-foreground text-xs italic">
                  Tidak ada item pada batch ini.
                </td>
              </tr>
              <tr
                v-for="it in pagedItems"
                :key="it.batch_item_id"
                class="hover:bg-muted/30 transition-colors"
              >
                <td class="px-3 py-1 text-xs tabular-nums">{{ it.row_no }}</td>
                <td class="px-3 py-1 text-xs font-mono">{{ it.transaction_no || '—' }}</td>
                <td class="px-3 py-1 text-xs font-mono">{{ it.bank_account_no || '—' }}</td>
                <td class="px-3 py-1 text-xs tabular-nums">{{ it.transaction_date ? dmy(it.transaction_date) : '—' }}</td>
                <td class="px-3 py-1 text-xs max-w-[220px] truncate" :title="it.description">{{ it.description }}</td>
                <td class="px-3 py-1 text-xs text-right tabular-nums font-medium">{{ fmt(it.amount) }}</td>
                <td class="px-3 py-1 text-xs">{{ it.donor_name_from_desc || '—' }}</td>
                <td class="px-3 py-1 text-xs">
                  <span
                    class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold"
                    :class="donorStatusClass(it.donor_status)"
                  >
                    {{ donorStatusLabel(it.donor_status) }}
                  </span>
                </td>
                <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(it.zakat_profesi) }}</td>
                <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(it.zakat_maal) }}</td>
                <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(it.zakat_fitrah) }}</td>
                <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(it.zakat_perusahaan) }}</td>
                <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(it.infaq) }}</td>
                <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(it.infaq_terikat) }}</td>
                <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(it.dpu) }}</td>
                <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(it.anak_yatim) }}</td>
                <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(it.anak_asuh) }}</td>
                <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(it.titipan_wakaf) }}</td>
                <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(it.titipan_qurban) }}</td>
                <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(it.qurban) }}</td>
                <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(it.non_halal) }}</td>
                <td class="px-3 py-1 text-xs text-right tabular-nums">{{ fmt(it.fidyah) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>

    <!-- Modal Konfirmasi Hapus -->
    <Modal v-if="showDeleteModal" max-width="max-w-sm" @close="showDeleteModal = false">
      <template #header>
        <h3 class="text-sm font-semibold">Konfirmasi Hapus Batch</h3>
      </template>
      <div class="text-xs space-y-2 text-secondary">
        <p>
          Ajukan penghapusan &amp; rollback semua transaksi pada batch
          <span class="font-mono font-bold">#{{ batchId }}</span>?
        </p>
        <p class="rounded bg-amber-50 dark:bg-amber-500/15 border border-amber-200 dark:border-amber-500/30 p-2 text-amber-800 dark:text-amber-300">
          Permohonan ini akan dikirim ke SPVKEU untuk diotorisasi sebelum transaksi &amp; jurnal dihapus.
        </p>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" :disabled="deleting" @click="showDeleteModal = false">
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
