<script setup lang="ts">
import { Search, Upload } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef, watch } from 'vue'

import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { useAuthStore } from '@/app/stores/auth.store'
import { usePermission } from '@/shared/composables/usePermission'
import { dmy } from '@/shared/utils/date'

import FileSlotLinks from '../../components/FileSlotLinks.vue'
import PerformanceUploadModal from '../../components/PerformanceUploadModal.vue'
import { usePagedList } from '../../composables/usePagedList'
import { EDP_SLOTS, uploadableSlots, type PlanRow } from '../../types/performance'

const auth = useAuthStore()
const uploadSlots = computed(() => uploadableSlots(EDP_SLOTS, auth.user?.roles))

const BASE = '/api/hr/development/plans'
const { canAdd, canEdit } = usePermission('hr.development.plans')

const year = shallowRef('')
const list = usePagedList<PlanRow>(BASE, () => ({ period_year: /^\d{4}$/.test(year.value) ? year.value : undefined }), 'program pengembangan')
watch(year, (v) => {
  if (v === '' || /^\d{4}$/.test(v)) list.reset()
})

const uploading = shallowRef(false)
const preset = ref<PlanRow | null>(null)

function openUpload(row: PlanRow | null) {
  preset.value = row
  uploading.value = true
}
function onSaved() {
  uploading.value = false
  void list.load()
}

function slots(row: PlanRow) {
  const has: Record<string, boolean> = {
    edp: row.has_edp_file,
    edp_legal: row.has_edp_legal_file,
  }
  return EDP_SLOTS.map((s) => ({ slot: s.slot, label: s.label, has: has[s.slot] ?? false }))
}

onMounted(() => void list.load())
</script>

<template>
  <div class="space-y-4">
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-2">
        <div class="relative flex-1 min-w-[180px] max-w-xs">
          <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input v-model="list.search.value" class="w-full pl-8" placeholder="Cari NIP atau nama..." />
        </div>
        <Input v-model="year" class="w-28" maxlength="4" placeholder="Tahun" aria-label="Filter tahun" />
        <Button v-if="canAdd || canEdit" size="sm" class="ml-auto" @click="openUpload(null)">
          <Upload aria-hidden="true" class="w-3.5 h-3.5" />
          Unggah File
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
              <th class="px-4 py-2 text-left font-medium w-20">Tahun</th>
              <th class="px-4 py-2 text-left font-medium w-28">Tgl Dokumen</th>
              <th class="px-4 py-2 text-left font-medium">File</th>
              <th v-if="canAdd || canEdit" class="px-4 py-2 text-right font-medium w-20">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="list.loading.value">
              <td colspan="6" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!list.rows.value.length">
              <td colspan="6" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada data yang ditemukan.</td>
            </tr>
            <tr v-for="row in list.rows.value" :key="row.edp_id" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs font-mono text-secondary">{{ row.employee_id }}</td>
              <td class="px-4 py-1 text-xs font-medium text-foreground">{{ row.full_name ?? '—' }}</td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ row.period_year }}</td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ dmy(row.edp_date) }}</td>
              <td class="px-4 py-1"><FileSlotLinks :base-path="BASE" :id="row.edp_id" :items="slots(row)" /></td>
              <td v-if="canAdd || canEdit" class="px-4 py-1 text-right">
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
      title="Unggah File Program Pengembangan"
      :base-path="BASE"
      :slots="uploadSlots"
      :employee-id="preset?.employee_id"
      :period-year="preset?.period_year"
      @close="uploading = false"
      @saved="onSaved"
    />
  </div>
</template>
