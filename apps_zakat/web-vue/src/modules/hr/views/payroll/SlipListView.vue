<script setup lang="ts">
import { Eye, Plus, Search } from 'lucide-vue-next'
import { computed, onMounted, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'

import { useAuthStore } from '@/app/stores/auth.store'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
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
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-2">
        <div class="relative flex-1 min-w-[180px] max-w-xs">
          <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input v-model="list.search.value" size="sm" class="w-full pl-8" placeholder="Cari NIP atau nama..." aria-label="Cari slip gaji" />
        </div>
        <Select v-model="month" size="sm" aria-label="Bulan">
          <option value="">Semua Bulan</option>
          <option v-for="(n, i) in MONTH_NAMES" :key="n" :value="String(i + 1)">{{ n }}</option>
        </Select>
        <Input v-model="year" size="sm" class="w-24" inputmode="numeric" maxlength="4" placeholder="Tahun" aria-label="Tahun" />
        <Select v-if="canPickBranch" v-model="branch" size="sm" aria-label="Cabang">
          <option value="">Semua Cabang</option>
          <option v-for="b in auth.user?.branches ?? []" :key="b" :value="b">{{ b }}</option>
        </Select>
        <Button v-if="canAdd" size="sm" class="ml-auto" @click="router.push({ name: 'hr-payroll-slips-new' })">
          <Plus aria-hidden="true" class="w-3.5 h-3.5" />
          Buat Slip Gaji
        </Button>
      </div>

      <div class="px-4 py-2 border-b border-border flex items-center justify-between gap-2">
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
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border">
            <tr>
              <th class="px-4 py-2 text-left font-medium w-28">NIP</th>
              <th class="px-4 py-2 text-left font-medium">Nama</th>
              <th class="px-4 py-2 text-left font-medium">Bidang Kerja</th>
              <th class="px-4 py-2 text-left font-medium">Jabatan</th>
              <th class="px-4 py-2 text-left font-medium w-36">Periode</th>
              <th class="px-4 py-2 text-left font-medium">Rencana</th>
              <th class="px-4 py-2 text-right font-medium w-36">Gaji Bersih</th>
              <th class="px-4 py-2 text-left font-medium w-28">Tgl Diterima</th>
              <th class="px-4 py-2 text-right font-medium w-16">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="list.loading.value">
              <td colspan="9" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!list.rows.value.length">
              <td colspan="9" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada data yang ditemukan.</td>
            </tr>
            <tr v-for="row in list.rows.value" :key="row.salary_history_id" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs font-mono text-secondary">{{ row.employee_id }}</td>
              <td class="px-4 py-1 text-xs font-medium text-foreground">{{ row.employee_name ?? '—' }}</td>
              <td class="px-4 py-1 text-xs text-secondary">{{ row.work_unit ?? '—' }}</td>
              <td class="px-4 py-1 text-xs text-secondary">{{ row.position ?? '—' }}</td>
              <td class="px-4 py-1 text-xs">{{ monthName(row.month_period) }} {{ row.year_period }}</td>
              <td class="px-4 py-1 text-xs text-secondary">{{ row.scheme_name ?? '—' }}</td>
              <td class="px-4 py-1 text-xs text-right tabular-nums font-medium">{{ rupiah(row.net_salary) }}</td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ dmy(row.received_date) || '—' }}</td>
              <td class="px-4 py-1 text-right">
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
