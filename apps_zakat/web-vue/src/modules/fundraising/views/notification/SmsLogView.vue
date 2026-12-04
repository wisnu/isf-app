<script setup lang="ts">
import { MessageSquare, Search } from 'lucide-vue-next'
import { computed, reactive, shallowRef } from 'vue'

import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'
import type { SmsLogResponse, SmsLogRow } from '@/modules/fundraising/types/notification'

// Read-only: log pengiriman SMS legacy (SMS Log) atau arsip log dihapus (SMS Log Dihapus).
const props = defineProps<{ deleted?: boolean }>()

const toast = useToast()
const LIMIT = 25

function today(): string {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

const filters = reactive({ date_from: today(), date_to: today(), message_type: '' as string })
const rows = shallowRef<SmsLogRow[]>([])
const loaded = shallowRef(false) // laporan: tidak auto-load, tampilkan prompt sampai "Tampilkan"
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const totalPages = shallowRef(1)
const total = shallowRef(0)

const title = computed(() => (props.deleted ? 'SMS Log Dihapus' : 'SMS Log'))
const endpoint = computed(() => `/api/fundraising/notification/sms/logs${props.deleted ? '/deleted' : ''}`)

async function load() {
  if (!filters.date_from || !filters.date_to) {
    toast.warning('Tanggal awal dan akhir wajib diisi')
    return
  }
  if (filters.date_from > filters.date_to) {
    toast.warning('Tanggal awal tidak boleh lebih besar dari tanggal akhir')
    return
  }
  loading.value = true
  errorMsg.value = null
  try {
    const params: Record<string, string | number> = {
      date_from: filters.date_from,
      date_to: filters.date_to,
      page: page.value,
      limit: LIMIT,
    }
    if (filters.message_type) params.message_type = Number(filters.message_type)
    const res = await api.get<SmsLogResponse>(endpoint.value, params)
    rows.value = res.rows
    totalPages.value = res.pagination.total_pages || 1
    total.value = res.pagination.total
    loaded.value = true
  } catch (e) {
    const msg = e instanceof ApiError ? e.message : 'Gagal memuat log'
    errorMsg.value = msg
    toast.error(msg)
    rows.value = []
  } finally {
    loading.value = false
  }
}

function show() {
  page.value = 1
  load()
}
function prev() {
  if (page.value > 1) { page.value--; load() }
}
function next() {
  if (page.value < totalPages.value) { page.value++; load() }
}

const rangeLabel = computed(() => {
  if (!total.value) return ''
  const from = (page.value - 1) * LIMIT + 1
  const to = Math.min(page.value * LIMIT, total.value)
  return `Menampilkan ${from}–${to} dari ${total.value.toLocaleString('id-ID')} catatan`
})
</script>

<template>
  <div class="flex flex-col gap-4">
    <PageHeader :title="title" :subtitle="deleted ? 'Arsip log SMS yang dihapus (hanya lihat)' : 'Riwayat pengiriman SMS (hanya lihat)'" />

    <div class="flex flex-wrap gap-3 items-end rounded-lg border border-border bg-surface p-4 shadow-sm">
      <div>
        <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tanggal Awal</label>
        <DateField v-model="filters.date_from" />
      </div>
      <div>
        <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tanggal Akhir</label>
        <DateField v-model="filters.date_to" />
      </div>
      <div class="min-w-[220px]">
        <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Jenis SMS</label>
        <Select v-model="filters.message_type" aria-label="Jenis SMS">
          <option value="">Semua</option>
          <option value="1">SMS Notifikasi Donasi</option>
          <option value="2">SMS Notifikasi Ulang Tahun</option>
          <option value="3">SMS Bebas (Massal)</option>
          <option value="4">SMS Bebas (Tunggal)</option>
          <option value="5">SMS Balasan</option>
        </Select>
      </div>
      <Button :disabled="loading" @click="show">
        <Search class="w-4 h-4 mr-1" /> Tampilkan
      </Button>
    </div>

    <div class="rounded-lg border border-border bg-surface shadow-sm overflow-hidden">
      <div class="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-2">
        <TablePagination :page="page" :total-pages="totalPages" :total="total" :loading="loading" unit="catatan" @prev="prev" @next="next" />
        <span class="text-xs text-muted tabular-nums">{{ rangeLabel }}</span>
      </div>

      <div v-if="errorMsg" class="p-4 text-sm text-red-600 dark:text-red-400 bg-red-50 dark:bg-red-500/15">{{ errorMsg }}</div>
      <div v-else-if="loading" class="p-8 text-center text-sm text-muted">Memuat data...</div>
      <div v-else-if="!loaded" class="p-10 text-center text-subtle">
        <MessageSquare class="w-10 h-10 mx-auto mb-3 opacity-30" />
        <p class="text-sm">Pilih rentang tanggal lalu klik "Tampilkan"</p>
      </div>
      <div v-else-if="!rows.length" class="p-10 text-center text-subtle">
        <p class="text-sm">Tidak ada data pada rentang tanggal ini</p>
      </div>
      <div v-else class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="bg-surface-muted text-xs font-semibold text-muted uppercase tracking-wide">
            <tr>
              <th class="px-4 py-3 text-left">Tanggal</th>
              <th class="px-4 py-3 text-left">Donatur</th>
              <th class="px-4 py-3 text-left">Telepon</th>
              <th class="px-4 py-3 text-left">Jenis</th>
              <th class="px-4 py-3 text-left">Pesan</th>
              <th v-if="!deleted" class="px-4 py-3 text-left">Status</th>
              <th v-if="!deleted" class="px-4 py-3 text-left">ID Pesan</th>
              <th v-if="deleted" class="px-4 py-3 text-left">Dihapus</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-for="r in rows" :key="r.log_id" class="hover:bg-surface-muted align-top">
              <td class="px-4 py-3 whitespace-nowrap">{{ dmy(r.log_date) }} <span class="text-xs text-muted">{{ r.log_time }}</span></td>
              <td class="px-4 py-3">{{ r.donor_name ?? '—' }}</td>
              <td class="px-4 py-3 font-mono text-xs">{{ r.phone_number }}</td>
              <td class="px-4 py-3 text-xs">{{ r.message_type_label ?? r.message_type }}</td>
              <td class="px-4 py-3 max-w-md whitespace-pre-wrap break-words">{{ r.message }}</td>
              <td v-if="!deleted" class="px-4 py-3 text-xs">{{ r.status ?? '—' }}</td>
              <td v-if="!deleted" class="px-4 py-3 font-mono text-xs">{{ r.message_id ?? '—' }}</td>
              <td v-if="deleted" class="px-4 py-3 text-xs whitespace-nowrap">
                {{ r.deleted_at ? `${dmy(r.deleted_at)} ${r.deleted_at.slice(11, 16)}` : '—' }}
                <span v-if="r.deleted_by" class="text-muted"> oleh {{ r.deleted_by }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
