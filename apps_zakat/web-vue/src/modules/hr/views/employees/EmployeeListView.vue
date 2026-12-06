<script setup lang="ts">
import { Eye, IdCard, Pencil, Plus, Search } from 'lucide-vue-next'
import { computed, onMounted, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'

import { useAuthStore } from '@/app/stores/auth.store'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { dmy } from '@/shared/utils/date'

import { useEmployeeLookups } from '../../composables/useEmployeeLookups'
import { usePagedList } from '../../composables/usePagedList'
import { employmentStatusLabel, type EmployeeRow } from '../../types/employee'

const router = useRouter()
const auth = useAuthStore()
const { canAdd, canEdit, canDetail } = usePermission('hr.employees')
const lookups = useEmployeeLookups()

const workUnit = shallowRef('')
const status = shallowRef('')
const active = shallowRef('')
const branch = shallowRef('')
const canPickBranch = computed(() => auth.user?.branch_access === 'all' && (auth.user?.branches.length ?? 0) > 1)

const list = usePagedList<EmployeeRow>(
  '/api/hr/employees',
  () => ({
    work_unit_id: workUnit.value || undefined,
    employment_status: status.value || undefined,
    is_active: active.value || undefined,
    branch: branch.value || undefined,
  }),
  'data karyawan',
)
watch([workUnit, status, active, branch], () => list.reset())

onMounted(() => {
  void list.load()
  void lookups.loadWorkUnits()
})
</script>

<template>
  <div class="space-y-4">
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-2">
        <div class="relative flex-1 min-w-[180px] max-w-xs">
          <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input v-model="list.search.value" size="sm" class="w-full pl-8" placeholder="Cari NIP atau nama..." />
        </div>
        <div class="w-52">
          <SearchSelect v-model="workUnit" :options="lookups.workUnits.value" all-label="Semua Bidang Kerja" placeholder="Bidang kerja" />
        </div>
        <Select v-model="status" size="sm" aria-label="Status karyawan">
          <option value="">Semua Status</option>
          <option value="T">Tetap</option>
          <option value="K">Kontrak</option>
          <option value="M">Magang</option>
          <option value="S">Staff Ahli</option>
        </Select>
        <Select v-model="active" size="sm" aria-label="Aktif">
          <option value="">Aktif &amp; Nonaktif</option>
          <option value="T">Aktif</option>
          <option value="F">Nonaktif</option>
        </Select>
        <Select v-if="canPickBranch" v-model="branch" size="sm" aria-label="Cabang">
          <option value="">Semua Cabang</option>
          <option v-for="b in auth.user?.branches ?? []" :key="b" :value="b">{{ b }}</option>
        </Select>
        <Button v-if="canAdd" size="sm" class="ml-auto" @click="router.push({ name: 'hr-employees-new' })">
          <Plus aria-hidden="true" class="w-3.5 h-3.5" />
          Tambah Karyawan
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
              <th class="px-4 py-2 text-left font-medium w-16">Grade</th>
              <th class="px-4 py-2 text-left font-medium w-28">Status</th>
              <th class="px-4 py-2 text-left font-medium w-28">Tgl Masuk</th>
              <th class="px-4 py-2 text-left font-medium w-24">Aktif</th>
              <th class="px-4 py-2 text-right font-medium w-32">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="list.loading.value">
              <td colspan="9" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!list.rows.value.length">
              <td colspan="9" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada data yang ditemukan.</td>
            </tr>
            <tr v-for="row in list.rows.value" :key="row.employee_id" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs font-mono text-secondary">{{ row.employee_id }}</td>
              <td class="px-4 py-1 text-xs font-medium text-foreground">{{ row.full_name }}</td>
              <td class="px-4 py-1 text-xs text-secondary">{{ row.work_unit_name ?? '—' }}</td>
              <td class="px-4 py-1 text-xs text-secondary">{{ row.position_name ?? '—' }}</td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ row.rank ?? '—' }}</td>
              <td class="px-4 py-1 text-xs">{{ employmentStatusLabel(row.employment_status) }}</td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ dmy(row.entry_date) }}</td>
              <td class="px-4 py-1">
                <span
                  :class="row.is_active === 'T'
                    ? 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'
                    : 'bg-surface-muted text-muted'"
                  class="inline-flex items-center rounded-full px-1.5 py-px text-2xs font-semibold"
                >{{ row.is_active === 'T' ? 'Aktif' : 'Nonaktif' }}</span>
              </td>
              <td class="px-4 py-1 text-right">
                <div class="flex items-center justify-end gap-1">
                  <button
                    v-if="canDetail"
                    type="button"
                    aria-label="Lihat detail karyawan"
                    title="Detail"
                    class="rounded p-1.5 text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-500/15 transition-colors"
                    @click="router.push({ name: 'hr-employees-detail', params: { id: row.employee_id } })"
                  >
                    <Eye aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button
                    v-if="canEdit && row.is_active === 'T'"
                    type="button"
                    aria-label="Edit karyawan"
                    title="Edit"
                    class="rounded p-1.5 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                    @click="router.push({ name: 'hr-employees-edit', params: { id: row.employee_id } })"
                  >
                    <Pencil aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button
                    v-if="canDetail"
                    type="button"
                    aria-label="Cetak kartu karyawan"
                    title="Kartu Karyawan"
                    class="rounded p-1.5 text-secondary hover:bg-surface-muted transition-colors"
                    @click="router.push({ name: 'hr-employees-card', params: { id: row.employee_id } })"
                  >
                    <IdCard aria-hidden="true" class="w-4 h-4" />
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
