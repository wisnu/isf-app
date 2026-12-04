<script setup lang="ts">
import { Search } from 'lucide-vue-next'
import { ref, shallowRef, watch } from 'vue'
import Dialog from 'primevue/dialog'

import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Select from '@/shared/components/Select.vue'
import { api } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'

import { API_PREFIX, formatAmount } from './helpers'
import type { RealizationLookup } from './types'

// Dialog "Pilih Data Realisasi": pencarian realisasi (memo/keterangan/tipe) + paging manual.
const visible = defineModel<boolean>('visible', { required: true })

const emit = defineEmits<{ select: [realization: RealizationLookup] }>()

const toast = useToast()

const searchQuery = ref('')
const typeFilter = ref('')
const rows = ref<RealizationLookup[]>([])
const searchPage = shallowRef(1)
const searchTotal = shallowRef(0)
const searchLoading = shallowRef(false)

// Reset + muat saat dialog dibuka.
watch(visible, (open) => {
  if (!open) return
  rows.value = []
  searchQuery.value = ''
  typeFilter.value = ''
  searchPage.value = 1
  searchTotal.value = 0
  searchRealizations()
})

async function searchRealizations() {
  searchLoading.value = true
  try {
    const params = new URLSearchParams({
      page: String(searchPage.value),
      page_size: '20',
    })
    if (searchQuery.value.trim())
      params.set('search', searchQuery.value.trim())
    if (typeFilter.value)
      params.set('realization_type', typeFilter.value)

    const res = await api.get<{
      rows: RealizationLookup[]
      pagination: { total: number }
    }>(`${API_PREFIX}/lookup/realizations?${params}`)
    rows.value = res.rows
    searchTotal.value = res.pagination.total
  } catch {
    toast.add({ severity: 'error', summary: 'Gagal', detail: 'Gagal memuat data realisasi', life: 3000 })
  } finally {
    searchLoading.value = false
  }
}

function searchFromFirstPage() {
  searchPage.value = 1
  searchRealizations()
}

function onTypeChange(value: unknown) {
  typeFilter.value = value as string
  searchFromFirstPage()
}
</script>

<template>
  <Dialog
    v-model:visible="visible"
    header="Pilih Data Realisasi"
    modal
    :style="{ width: '700px', maxWidth: '98vw' }"
  >
    <div class="flex flex-wrap gap-2 mb-3">
      <Input size="sm" class="flex-1 min-w-[200px]"
        v-model="searchQuery"
        type="text"
        placeholder="Cari nomor memo atau keterangan..."
        @keyup.enter="searchFromFirstPage"
      />
      <Select
        size="sm"
        aria-label="Tipe realisasi"
        :model-value="typeFilter"
        @update:model-value="onTypeChange"
      >
        <option value="">Semua Tipe</option>
        <option value="R">Rutin</option>
        <option value="N">Non Rutin</option>
      </Select>
      <Button variant="outline" :icon="Search" size="sm" @click="searchFromFirstPage">
        Cari
      </Button>
    </div>

    <div v-if="searchLoading" class="py-6 text-center text-sm text-subtle">Memuat...</div>
    <div v-else-if="rows.length === 0" class="py-6 text-center text-sm text-subtle">Tidak ada data</div>
    <div v-else class="overflow-x-auto">
      <table class="w-full text-sm border-collapse">
        <thead>
          <tr class="bg-surface-muted">
            <th class="border px-3 py-2 text-xs text-left">No Memo</th>
            <th class="border px-3 py-2 text-xs text-left">Tgl Realisasi</th>
            <th class="border px-3 py-2 text-xs text-left">Keterangan</th>
            <th class="border px-3 py-2 text-xs text-right">Nilai</th>
            <th class="border px-3 py-2 text-xs text-center">Tipe</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="r in rows"
            :key="r.realization_id"
            class="focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary cursor-pointer hover:bg-blue-50 dark:hover:bg-blue-900/30"
            tabindex="0" @keydown.enter.self="emit('select', r)" @click="emit('select', r)"
          >
            <td class="border px-3 py-2 font-medium text-blue-700 dark:text-blue-400">{{ r.memo_number || '-' }}</td>
            <td class="border px-3 py-2">{{ dmy(r.realization_date) }}</td>
            <td class="border px-3 py-2 max-w-[200px] truncate">{{ r.realization_description || '-' }}</td>
            <td class="border px-3 py-2 text-right font-mono">{{ formatAmount(r.realization_amount) }}</td>
            <td class="border px-3 py-2 text-center">
              <span
                class="rounded-full px-2 py-0.5 text-xs font-semibold"
                :class="r.realization_type === 'R' ? 'bg-blue-100 dark:bg-blue-500/20 text-blue-700 dark:text-blue-300' : 'bg-orange-100 dark:bg-orange-500/20 text-orange-700 dark:text-orange-300'"
              >
                {{ r.realization_type === 'R' ? 'Rutin' : 'Non Rutin' }}
              </span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="mt-2 flex items-center justify-between text-xs text-muted">
      <span>Total: {{ searchTotal }} data</span>
      <div class="flex gap-1">
        <button
          :disabled="searchPage <= 1"
          class="rounded border px-2 py-1 disabled:opacity-40 hover:bg-surface-muted"
          @click="() => { searchPage--; searchRealizations() }"
        >
          ←
        </button>
        <span class="px-2 py-1">Hal {{ searchPage }}</span>
        <button
          :disabled="rows.length < 20"
          class="rounded border px-2 py-1 disabled:opacity-40 hover:bg-surface-muted"
          @click="() => { searchPage++; searchRealizations() }"
        >
          →
        </button>
      </div>
    </div>

    <template #footer>
      <Button variant="outline" @click="visible = false">Tutup</Button>
    </template>
  </Dialog>
</template>
