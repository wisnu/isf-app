<script setup lang="ts">
import { Eye, Plus, Search } from 'lucide-vue-next'
import { computed, onMounted, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'

import { useAuthStore } from '@/app/stores/auth.store'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import type { MenuKey } from '@/shared/constants/menu-keys'

import { usePagedList } from '../../composables/usePagedList'
import { MONTH_NAMES, monthName, rupiah, type SlipRow } from '../../types/payroll'
import { dmy } from '@/shared/utils/date'

const MENU_KEY: MenuKey = 'hr.payroll.slips'

const router = useRouter()
const auth = useAuthStore()
const { canAdd, canDetail } = usePermission(MENU_KEY)

const month = shallowRef('')
const year = shallowRef('')
const branch = shallowRef('')
const canPickBranch = computed(() => auth.user?.branch_access === 'all' && (auth.user?.branches.length ?? 0) > 1)

const list = usePagedList<SlipRow>(
  '/api/hr/payroll/slips',
  () => ({ month: month.value || undefined, year: year.value.trim() || undefined, branch_code: branch.value || undefined }),
  'slip gaji',
)
let yearTimer: ReturnType<typeof setTimeout> | null = null
watch([month, branch], () => list.reset())
watch(year, (v) => {
  if (yearTimer) clearTimeout(yearTimer)
  if (v && !/^\d{4}$/.test(v)) return
  yearTimer = setTimeout(() => list.reset(), 300)
})

onMounted(() => void list.load())
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Slip & Riwayat Penggajian" subtitle="Slip gaji dan riwayat penggajian karyawan.">
      <template #actions>
        <Button v-if="canAdd" size="sm" data-guide="slip-list.add" @click="router.push({ name: 'hr-payroll-slips-new' })">
          <Plus aria-hidden="true" class="w-3.5 h-3.5" />
          Buat Slip Gaji
        </Button>
      </template>
    </PageHeader>
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-2" data-guide="slip-list.filters">
        <div class="relative flex-1 min-w-[180px] max-w-xs">
          <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input v-model="list.search.value" size="sm" class="w-full pl-8" placeholder="Cari NIP atau nama..." aria-label="Cari slip gaji" />
        </div>
        <Select v-model="month" size="sm" class="w-44" aria-label="Bulan">
          <option value="">Semua Bulan</option>
          <option v-for="(n, i) in MONTH_NAMES" :key="n" :value="String(i + 1)">{{ n }}</option>
        </Select>
        <Input v-model="year" size="sm" class="w-24" inputmode="numeric" maxlength="4" placeholder="Tahun" aria-label="Tahun" />
        <Select v-if="canPickBranch" v-model="branch" size="sm" class="w-44" aria-label="Cabang">
          <option value="">Semua Cabang</option>
          <option v-for="b in auth.user?.branches ?? []" :key="b" :value="b">{{ b }}</option>
        </Select>
      </div>

      <div class="px-4 py-2 border-b border-border flex flex-wrap items-center justify-between gap-2 gap-y-2">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="list.loading.value">Memuat...</template>
          <template v-else-if="list.total.value > 0">
            {{ (list.page.value - 1) * list.pageSize.value + 1 }}–{{ Math.min(list.page.value * list.pageSize.value, list.total.value) }} dari {{ list.total.value }} data
          </template>
          <template v-else>Tidak ada data</template>
        </span>
        <TablePagination
          :page="list.page.value"
          :total-pages="list.totalPages.value"
          :total="list.total.value"
          :page-size="list.pageSize.value"
          :loading="list.loading.value"
          @prev="list.prev"
          @next="list.next"
          @update:page-size="list.changePageSize"
        />
      </div>

      <div class="overflow-x-auto">
        <table v-stack-mobile class="data-table" data-guide="slip-list.table">
          <thead>
            <tr>
              <th class="w-28">NIP</th>
              <th>Nama</th>
              <th>Bidang Kerja</th>
              <th>Jabatan</th>
              <th class="w-36">Periode</th>
              <th>Rencana</th>
              <th class="text-right w-36">Gaji Bersih</th>
              <th class="w-28">Tgl Diterima</th>
              <th class="text-right w-16 col-actions">Aksi</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="list.loading.value">
              <td colspan="9" class="py-8 text-center text-muted">Memuat...</td>
            </tr>
            <tr v-else-if="!list.rows.value.length">
              <td colspan="9" class="py-8 text-center text-muted italic">Tidak ada data yang ditemukan.</td>
            </tr>
            <tr v-for="row in list.rows.value" :key="row.salary_history_id">
              <td class="font-mono text-secondary">{{ row.employee_id }}</td>
              <td class="font-medium text-foreground">{{ row.employee_name ?? '—' }}</td>
              <td class="text-secondary">{{ row.work_unit ?? '—' }}</td>
              <td class="text-secondary">{{ row.position ?? '—' }}</td>
              <td>{{ monthName(row.month_period) }} {{ row.year_period }}</td>
              <td class="text-secondary">{{ row.scheme_name ?? '—' }}</td>
              <td class="text-right tabular-nums font-medium">{{ rupiah(row.net_salary) }}</td>
              <td class="tabular-nums">{{ dmy(row.received_date) || '—' }}</td>
              <td class="text-right">
                <button
                  v-if="canDetail"
                  type="button"
                  aria-label="Lihat slip gaji"
                  title="Detail"
                  class="rounded p-1.5 text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-500/15 transition-colors"
                  @click="router.push({ name: 'hr-payroll-slips-detail', params: { id: row.salary_history_id } })"
                >
                  <Eye aria-hidden="true" class="w-4 h-4" />
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
