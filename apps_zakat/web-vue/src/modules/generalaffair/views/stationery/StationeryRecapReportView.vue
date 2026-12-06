<script setup lang="ts">
import { Download, Info, Search } from 'lucide-vue-next'
import { computed, ref, shallowRef } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import { api, ApiError } from '@/shared/api/client'
import BranchSelect from '@/shared/components/BranchSelect.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'

import type { Pagination } from '@/modules/generalaffair/components/stationery/stationery'

interface RecapRow {
  inv_id: number
  inv_code: string
  inv_name: string
  unit_code: string | null
  opening_qty: number
  receipt_qty: number
  return_qty: number
  usage_qty: number
  disposal_qty: number
  closing_qty: number
}

interface RecapResponse {
  rows: RecapRow[]
  pagination: Pagination
  meta_note?: string | null
  effective_from?: string | null
}

const PATH = '/api/generalaffair/report/stationery-recap'
const auth = useAuthStore()
const toast = useToast()
const isAllBranch = computed(() => auth.user?.branch_access === 'all')

const dateFrom = shallowRef('')
const dateTo = shallowRef('')
const search = shallowRef('')
const branch = shallowRef('')

const hasData = shallowRef(false)
const loading = shallowRef(false)
const exporting = shallowRef(false)
const rows = ref<RecapRow[]>([])
const metaNote = shallowRef<string | null>(null)
const effectiveFrom = shallowRef<string | null>(null)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const total = shallowRef(0)
const totalPages = shallowRef(1)

function filterError(): string | null {
  if (!dateFrom.value || !dateTo.value) return 'Tanggal awal dan akhir wajib diisi'
  if (dateFrom.value > dateTo.value) return 'Tanggal awal tidak boleh melebihi tanggal akhir'
  return null
}

function baseParams() {
  return {
    date_from: dateFrom.value,
    date_to: dateTo.value,
    search: search.value.trim() || undefined,
    branch: isAllBranch.value ? (branch.value || undefined) : undefined,
  }
}

async function show(resetPage = true) {
  const err = filterError()
  if (err) { toast.error(err); return }
  if (resetPage) page.value = 1
  loading.value = true
  try {
    const res = await api.get<RecapResponse>(PATH, {
      ...baseParams(),
      page: page.value,
      page_size: pageSize.value,
    })
    rows.value = res.rows ?? []
    metaNote.value = res.meta_note ?? null
    effectiveFrom.value = res.effective_from ?? null
    total.value = res.pagination?.total ?? 0
    totalPages.value = Math.max(1, res.pagination?.total_pages ?? 1)
    hasData.value = true
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat laporan rekap ATK')
  } finally {
    loading.value = false
  }
}

async function exportXlsx() {
  const err = filterError()
  if (err) { toast.error(err); return }
  exporting.value = true
  try {
    const qs = new URLSearchParams()
    for (const [k, v] of Object.entries(baseParams())) {
      if (v !== undefined && v !== '') qs.set(k, String(v))
    }
    await api.downloadBlob(`${PATH}/export.xlsx`, 'laporan-rekap-atk.xlsx', qs)
    toast.success('File Excel laporan rekap ATK berhasil diunduh')
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengekspor Excel')
  } finally {
    exporting.value = false
  }
}
</script>

<template>
  <div class="p-3 sm:p-4 space-y-3">
    <div class="rounded-xl border border-border bg-surface p-4 space-y-3">
      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div>
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tanggal Awal *</label>
          <DateField v-model="dateFrom" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tanggal Akhir *</label>
          <DateField v-model="dateTo" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Cari ATK</label>
          <Input v-model="search" placeholder="Kode / nama ATK..." aria-label="Cari ATK" />
        </div>
        <div v-if="isAllBranch">
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Cabang</label>
          <BranchSelect v-model="branch" endpoint="/api/generalaffair/stationery/branches/lookup" placeholder="Semua Cabang" />
        </div>
      </div>
      <div class="flex flex-wrap items-center gap-2 pt-1">
        <Button size="sm" :disabled="loading" @click="show()">
          <Search aria-hidden="true" class="w-3.5 h-3.5 mr-1.5" />
          {{ loading ? 'Memuat...' : 'Tampilkan' }}
        </Button>
        <Button variant="outline" size="sm" :disabled="!hasData || exporting" @click="exportXlsx">
          <Download aria-hidden="true" class="w-3.5 h-3.5 mr-1.5" />
          {{ exporting ? 'Mengekspor...' : 'Export Excel' }}
        </Button>
      </div>
    </div>

    <div v-if="!hasData" class="rounded-xl border border-border bg-surface flex items-center justify-center h-48 text-xs text-muted">
      Pilih periode dan klik "Tampilkan" untuk melihat rekap ATK.
    </div>

    <template v-else>
      <!-- Banner periode efektif -->
      <div
        v-if="metaNote || effectiveFrom"
        role="status"
        class="flex items-start gap-2 rounded-lg border border-blue-200 dark:border-blue-500/30 bg-blue-50 dark:bg-blue-500/15 px-4 py-3 text-xs text-blue-800 dark:text-blue-200"
      >
        <Info aria-hidden="true" class="w-4 h-4 shrink-0 mt-px" />
        <div class="space-y-0.5">
          <p v-if="effectiveFrom">Periode efektif dihitung mulai <strong>{{ dmy(effectiveFrom) }}</strong>.</p>
          <p v-if="metaNote">{{ metaNote }}</p>
        </div>
      </div>

      <div class="rounded-xl border border-border bg-surface overflow-hidden">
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
            :total-pages="totalPages"
            :total="total"
            :page-size="pageSize"
            :loading="loading"
            @prev="page > 1 && (page--, show(false))"
            @next="page < totalPages && (page++, show(false))"
            @update:page-size="(s) => { pageSize = s; show() }"
          />
        </div>

        <div class="overflow-x-auto">
          <table class="w-full text-sm">
            <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border bg-surface-muted">
              <tr>
                <th class="px-4 py-2 text-left font-medium">Kode</th>
                <th class="px-4 py-2 text-left font-medium">Nama ATK</th>
                <th class="px-4 py-2 text-left font-medium">Satuan</th>
                <th class="px-4 py-2 text-right font-medium">Stok Awal</th>
                <th class="px-4 py-2 text-right font-medium">Penerimaan</th>
                <th class="px-4 py-2 text-right font-medium">Retur</th>
                <th class="px-4 py-2 text-right font-medium">Pemakaian</th>
                <th class="px-4 py-2 text-right font-medium">Hilang/Rusak</th>
                <th class="px-4 py-2 text-right font-medium">Stok Akhir</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-border">
              <tr v-if="loading">
                <td colspan="9" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
              </tr>
              <tr v-else-if="!rows.length">
                <td colspan="9" class="px-4 py-8 text-center text-muted text-xs italic">
                  Tidak ada data sesuai filter.
                </td>
              </tr>
              <tr v-for="r in rows" :key="r.inv_id" class="hover:bg-surface-muted/60 transition-colors">
                <td class="px-4 py-1 text-xs font-mono">{{ r.inv_code }}</td>
                <td class="px-4 py-1 text-xs font-medium text-foreground">{{ r.inv_name }}</td>
                <td class="px-4 py-1 text-xs text-secondary">{{ r.unit_code || '—' }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ r.opening_qty }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ r.receipt_qty }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ r.return_qty }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ r.usage_qty }}</td>
                <td class="px-4 py-1 text-xs text-right tabular-nums">{{ r.disposal_qty }}</td>
                <td class="px-4 py-1 text-xs text-right font-semibold tabular-nums">{{ r.closing_qty }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>
  </div>
</template>
