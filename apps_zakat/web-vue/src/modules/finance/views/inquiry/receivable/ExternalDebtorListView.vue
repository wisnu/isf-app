<script setup lang="ts">
import { Search } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import Input from '@/shared/components/Input.vue'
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
    <PageHeader title="Daftar Debitur Non Karyawan" subtitle="Daftar debitur non karyawan beserta saldo piutangnya." />

    <Alert v-if="errorMsg" variant="destructive">{{ errorMsg }}</Alert>

    <!-- Card: Toolbar + Pagination + Table -->
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <!-- Toolbar -->
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-3">
        <div data-guide="external-debtor.search" class="relative flex-1 min-w-[220px] max-w-sm">
          <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input
            size="sm"
            v-model="searchQuery"
            type="text"
            placeholder="Cari kode atau nama debitur..."
            class="pl-8 pr-3"
            @keydown.enter="onSearch"
          />
        </div>
        <Button size="sm" data-guide="external-debtor.show" class="gap-1.5 h-8 text-xs" :disabled="loading" @click="onSearch">
          <Search class="w-3.5 h-3.5" />
          {{ loading ? 'Memuat...' : 'Tampilkan' }}
        </Button>
      </div>

      <!-- Pagination TOP -->
      <div class="px-4 py-2 border-b border-border flex flex-wrap items-center justify-between gap-3 gap-y-2">
        <span class="text-xs text-muted tabular-nums">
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
        <table data-guide="external-debtor.table" class="data-table">
          <thead>
            <tr>
              <th>Kode Debitur</th>
              <th>Nama Debitur</th>
              <th>Telepon</th>
              <th>Alamat</th>
              <th>Keterangan</th>
              <th>Cabang</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td colspan="6" class="py-8 text-center text-muted">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td colspan="6" class="py-8 text-center text-muted italic">
                Tidak ada data debitur non karyawan yang ditemukan.
              </td>
            </tr>
            <tr
              v-for="row in rows"
              :key="row.debtor_id"
            >
              <td class="font-mono">{{ row.debtor_code || '-' }}</td>
              <td class="font-medium">{{ row.debtor_name || '-' }}</td>
              <td class="tabular-nums">{{ row.debtor_phone || '-' }}</td>
              <td>{{ row.debtor_address || '-' }}</td>
              <td class="cell-text">{{ row.description || '-' }}</td>
              <td class="font-mono">{{ row.branch_code || '-' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
