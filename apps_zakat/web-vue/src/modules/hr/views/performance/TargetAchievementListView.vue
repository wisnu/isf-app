<script setup lang="ts">
import { Search, Upload } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef, watch } from 'vue'

import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { useAuthStore } from '@/app/stores/auth.store'
import { usePermission } from '@/shared/composables/usePermission'
import { dmy } from '@/shared/utils/date'

import FileSlotLinks from '../../components/FileSlotLinks.vue'
import PerformanceUploadModal from '../../components/PerformanceUploadModal.vue'
import { usePagedList } from '../../composables/usePagedList'
import { TARGET_SLOTS, uploadableSlots, type TargetRow } from '../../types/performance'

const auth = useAuthStore()
const uploadSlots = computed(() => uploadableSlots(TARGET_SLOTS, auth.user?.roles))

const BASE = '/api/hr/performance/targets'
const { canAdd, canEdit } = usePermission('hr.performance.targets')

const year = shallowRef('')
const list = usePagedList<TargetRow>(BASE, () => ({ period_year: /^\d{4}$/.test(year.value) ? year.value : undefined }), 'sasaran kerja')
watch(year, (v) => {
  if (v === '' || /^\d{4}$/.test(v)) list.reset()
})

const uploading = shallowRef(false)
const preset = ref<TargetRow | null>(null)

function openUpload(row: TargetRow | null) {
  preset.value = row
  uploading.value = true
}
function onSaved() {
  uploading.value = false
  void list.load()
}

function slots(row: TargetRow) {
  const has: Record<string, boolean> = {
    target: row.has_target_file,
    target_legal: row.has_target_legal_file,
    achievement: row.has_achievement_file,
    achievement_legal: row.has_achievement_legal_file,
  }
  return TARGET_SLOTS.map((s) => ({ slot: s.slot, label: s.label, has: has[s.slot] ?? false }))
}

onMounted(() => void list.load())
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Sasaran Kerja" subtitle="Sasaran dan capaian kerja karyawan per tahun.">
      <template #actions>
        <Button v-if="canAdd || canEdit" size="sm" data-guide="target.upload" @click="openUpload(null)">
          <Upload aria-hidden="true" class="w-3.5 h-3.5" />
          Unggah File
        </Button>
      </template>
    </PageHeader>
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div data-guide="target.filters" class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-2">
        <div class="relative flex-1 min-w-[180px] max-w-xs">
          <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input v-model="list.search.value" class="w-full pl-8" placeholder="Cari NIP atau nama..." />
        </div>
        <Input v-model="year" class="w-28" maxlength="4" placeholder="Tahun" aria-label="Filter tahun" />
      </div>

      <div data-guide="target.pagination" class="px-4 py-2 border-b border-border flex flex-wrap items-center justify-between gap-2 gap-y-2">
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
        <table data-guide="target.table" v-stack-mobile class="data-table">
          <thead>
            <tr>
              <th class="w-28">NIP</th>
              <th>Nama</th>
              <th class="w-20">Tahun</th>
              <th class="w-28">Tgl Sasaran</th>
              <th class="w-28">Tgl Capaian</th>
              <th>File</th>
              <th v-if="canAdd || canEdit" class="text-right w-20">Aksi</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="list.loading.value">
              <td colspan="7" class="py-8 text-center text-muted">Memuat...</td>
            </tr>
            <tr v-else-if="!list.rows.value.length">
              <td colspan="7" class="py-8 text-center text-muted italic">Tidak ada data yang ditemukan.</td>
            </tr>
            <tr v-for="(row, idx) in list.rows.value" :key="row.target_id">
              <td class="font-mono text-secondary">{{ row.employee_id }}</td>
              <td class="font-medium text-foreground">{{ row.full_name ?? '—' }}</td>
              <td class="tabular-nums">{{ row.period_year }}</td>
              <td class="tabular-nums">{{ dmy(row.target_date) }}</td>
              <td class="tabular-nums">{{ dmy(row.achievement_date) }}</td>
              <td :data-guide="idx === 0 ? 'target.files' : undefined"><FileSlotLinks :base-path="BASE" :id="row.target_id" :items="slots(row)" /></td>
              <td v-if="canAdd || canEdit" class="text-right">
                <button
                  type="button"
                  aria-label="Unggah file"
                  title="Unggah file"
                  class="rounded p-1.5 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                  @click="openUpload(row)"
                >
                  <Upload aria-hidden="true" class="w-4 h-4" />
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <PerformanceUploadModal
      v-if="uploading"
      title="Unggah File Sasaran Kerja"
      :base-path="BASE"
      :slots="uploadSlots"
      :employee-id="preset?.employee_id"
      :period-year="preset?.period_year"
      @close="uploading = false"
      @saved="onSaved"
    />
  </div>
</template>
