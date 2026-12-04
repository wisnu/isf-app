<script setup lang="ts">
import { Eye, Pencil } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'
import { useRouter } from 'vue-router'

import { api, ApiError } from '@/shared/api/client'
import PageHeader from '@/shared/components/PageHeader.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { useToast } from '@/shared/composables/useToast'
import { usePermission } from '@/shared/composables/usePermission'
import { MENU_KEYS } from '@/shared/constants/menu-keys'
import { formatIdr } from '@/shared/utils/format'

// Daftar periode Target Penghimpunan (legacy FUND011). Ubah target hanya lewat otorisasi
// (halaman detail → "Ajukan"); tombol Ubah hanya untuk pemegang aksi edit.
const MENU_KEY = 'fundraising.target.collection' satisfies (typeof MENU_KEYS)[number]

interface PeriodRow {
  period_id: number
  period_year: number | null
  period_code: string | null
  total_target: number
}

const router = useRouter()
const toast = useToast()
const { canEdit } = usePermission(MENU_KEY)

const rows = ref<PeriodRow[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const pageSize = shallowRef(25)

const totalRec = computed(() => rows.value.length)
const totalPages = computed(() => Math.max(1, Math.ceil(totalRec.value / pageSize.value)))
const pageRows = computed(() => rows.value.slice((page.value - 1) * pageSize.value, page.value * pageSize.value))

async function loadData() {
  loading.value = true
  errorMsg.value = null
  try {
    const res = await api.get<{ data: PeriodRow[] }>('/api/fundraising/collection-targets/periods')
    rows.value = res.data ?? []
    page.value = 1
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data periode target.'
    rows.value = []
    toast.error(errorMsg.value)
  } finally {
    loading.value = false
  }
}

function prevPage() { if (page.value > 1) page.value-- }
function nextPage() { if (page.value < totalPages.value) page.value++ }
function changePageSize(s: number) { pageSize.value = s; page.value = 1 }

function openDetail(row: PeriodRow, edit: boolean) {
  void router.push({
    name: 'fundraising-collection-target-detail',
    params: { periodId: String(row.period_id) },
    query: edit ? { mode: 'edit' } : {},
  })
}

onMounted(() => { void loadData() })
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Target Penghimpunan" subtitle="Target penghimpunan per produk untuk setiap tahun" />

    <div v-if="errorMsg" class="rounded-lg border border-red-200 bg-red-50 dark:bg-red-900/10 dark:border-red-800 px-4 py-3 text-sm text-red-700 dark:text-red-400">
      {{ errorMsg }}
    </div>

    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <!-- Pagination (di atas tabel) -->
      <div class="px-4 py-2 border-b border-border flex items-center justify-between">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="totalRec > 0">
            Showing {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, totalRec) }} of {{ totalRec }} records
          </template>
          <template v-else>Tidak ada data</template>
        </span>
        <TablePagination
          :page="page" :total-pages="totalPages" :page-size="pageSize"
          @prev="prevPage" @next="nextPage" @update:page-size="changePageSize"
        />
      </div>

      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-xs font-semibold text-secondary dark:text-muted bg-surface-muted dark:bg-surface-muted/50 border-b border-border">
            <tr>
              <th class="px-4 py-2 text-left font-medium w-32">Tahun Target</th>
              <th class="px-4 py-2 text-right font-medium">Target Penghimpunan</th>
              <th class="px-4 py-2 text-right font-medium w-28">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading">
              <td colspan="3" class="px-4 py-8 text-center text-muted-foreground text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="pageRows.length === 0">
              <td colspan="3" class="px-4 py-8 text-center text-muted-foreground text-xs italic">Belum ada periode target penghimpunan.</td>
            </tr>
            <tr v-for="row in pageRows" :key="row.period_id" class="hover:bg-background/60">
              <td class="px-4 py-1.5 font-medium tabular-nums">{{ row.period_code ?? row.period_year ?? '—' }}</td>
              <td class="px-4 py-1.5 text-right tabular-nums">{{ formatIdr(row.total_target) }}</td>
              <td class="px-4 py-1.5">
                <div class="flex items-center justify-end gap-0.5">
                  <button aria-label="Lihat detail" title="Lihat detail" class="p-1.5 rounded hover:bg-muted text-muted-foreground hover:text-primary transition-colors" @click="openDetail(row, false)">
                    <Eye aria-hidden="true" class="w-3.5 h-3.5" />
                  </button>
                  <button v-if="canEdit" aria-label="Ubah target" title="Ubah target" class="p-1.5 rounded hover:bg-muted text-muted-foreground hover:text-blue-600 dark:hover:text-blue-400 transition-colors" @click="openDetail(row, true)">
                    <Pencil aria-hidden="true" class="w-3.5 h-3.5" />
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
