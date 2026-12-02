<script setup lang="ts">
import { Search } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { useToast } from '@/shared/composables/useToast'

// ── Types ─────────────────────────────────────────────────────────────────────
interface ExternalDebtorRow {
  debtor_id: number
  debtor_code: string
  debtor_name: string
  debtor_phone: string | null
  debtor_address: string | null
  description: string | null
  branch_code: string
}

interface ListResponse {
  rows: ExternalDebtorRow[]
  pagination: { page: number; limit: number; total: number; total_pages: number }
}

// ── State ─────────────────────────────────────────────────────────────────────
const toast = useToast()

const rows = ref<ExternalDebtorRow[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const totalPages = shallowRef(1)
const totalRec = shallowRef(0)
const hasLoaded = shallowRef(false)
const searchQuery = shallowRef('')

const showCount = computed(() => {
  if (totalRec.value === 0) return 'Tidak ada data'
  const from = (page.value - 1) * pageSize.value + 1
  const to = Math.min(page.value * pageSize.value, totalRec.value)
  return `${from}–${to} dari ${totalRec.value} data`
})

function goto(target: number) {
  page.value = Math.min(Math.max(1, target), totalPages.value || 1)
  void load()
}

function onSearch() {
  page.value = 1
  void load()
}

// ── Load ──────────────────────────────────────────────────────────────────────
async function load() {
  loading.value = true
  errorMsg.value = null
  try {
    const params = new URLSearchParams({
      q: searchQuery.value.trim(),
      page: String(page.value),
      limit: String(pageSize.value),
    })

    const res = await api.get<ListResponse>(
      `/api/finance/transaction/receivable/external-debtors?${params}`,
    )

    rows.value = res.rows ?? []
    totalRec.value = res.pagination?.total ?? 0
    totalPages.value = Math.max(1, res.pagination?.total_pages || 1)
    hasLoaded.value = true
  } catch (e: unknown) {
    const msg = e instanceof ApiError || e instanceof Error ? e.message : 'Gagal memuat daftar debitur non karyawan'
    errorMsg.value = msg
    toast.error(msg)
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="space-y-4">
    <Alert v-if="errorMsg" variant="destructive">{{ errorMsg }}</Alert>

    <!-- Card: Toolbar + Pagination + Table -->
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <!-- Toolbar -->
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-3">
        <div class="relative flex-1 min-w-[220px] max-w-sm">
          <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <input
            v-model="searchQuery"
            type="text"
            placeholder="Cari kode atau nama debitur..."
            class="h-8 w-full rounded pl-8 pr-3 text-xs border border-border bg-background focus:outline-none focus:ring-1 focus:ring-primary"
            @keydown.enter="onSearch"
          />
        </div>
        <Button size="sm" class="gap-1.5 h-8 text-xs" :disabled="loading" @click="onSearch">
          <Search class="w-3.5 h-3.5" />
          {{ loading ? 'Memuat...' : 'Tampilkan' }}
        </Button>
      </div>

      <!-- Pagination TOP -->
      <div class="px-4 py-2 border-b border-border flex items-center justify-between gap-3">
        <span class="text-[11px] text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="hasLoaded">{{ showCount }}</template>
          <template v-else>Tidak ada data</template>
        </span>
        <TablePagination
          :page="page"
          :total-pages="totalPages"
          :total="totalRec"
          :page-size="pageSize"
          :page-size-options="[25, 50, 100]"
          :loading="loading"
          @prev="goto(page - 1)"
          @next="goto(page + 1)"
          @update:page-size="(s) => { pageSize = s; goto(1) }"
        />
      </div>

      <!-- Table -->
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-[10px] text-muted uppercase tracking-widest border-b border-border">
            <tr>
              <th class="px-4 py-2 text-left font-medium">Kode Debitur</th>
              <th class="px-4 py-2 text-left font-medium">Nama Debitur</th>
              <th class="px-4 py-2 text-left font-medium">Telepon</th>
              <th class="px-4 py-2 text-left font-medium">Alamat</th>
              <th class="px-4 py-2 text-left font-medium">Keterangan</th>
              <th class="px-4 py-2 text-left font-medium">Cabang</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading">
              <td colspan="6" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td colspan="6" class="px-4 py-8 text-center text-muted text-xs italic">
                Tidak ada data debitur non karyawan yang ditemukan.
              </td>
            </tr>
            <tr
              v-for="row in rows"
              :key="row.debtor_id"
              class="hover:bg-muted/30 transition-colors"
            >
              <td class="px-4 py-1 font-mono text-xs">{{ row.debtor_code || '-' }}</td>
              <td class="px-4 py-1 text-xs font-medium">{{ row.debtor_name || '-' }}</td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ row.debtor_phone || '-' }}</td>
              <td class="px-4 py-1 text-xs">{{ row.debtor_address || '-' }}</td>
              <td class="px-4 py-1 text-xs">{{ row.description || '-' }}</td>
              <td class="px-4 py-1 font-mono text-xs">{{ row.branch_code || '-' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
