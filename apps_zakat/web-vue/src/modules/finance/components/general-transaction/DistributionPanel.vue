<script setup lang="ts">
import { shallowRef } from 'vue'

import SearchSelect from '@/shared/components/SearchSelect.vue'
import Select from '@/shared/components/Select.vue'
import { useToast } from '@/shared/composables/useToast'

import { ASHNAF_OPTIONS, FUND_ENTITY_ALL } from './constants'
import type { AnyItem, DistributionItem, ItemBase } from './types'
import { useAccountLookup } from './useAccountLookup'

const props = defineProps<{ item: DistributionItem | null }>()

const toast = useToast()
const editing = props.item

const program = useAccountLookup(() => `/api/finance/transaction/general/lookup/distribution?search=`)
const source = useAccountLookup(() => `/api/finance/transaction/general/lookup/product?search=`)
const ashnaf = shallowRef(editing?.ashnaf ?? 'F')
const fundEntity = shallowRef(editing?.fund_entity ?? 1)

if (editing) {
  program.no.value = editing.dist_account_no
  program.name.value = editing.dist_account_name
  source.no.value = editing.fund_account_no
  source.name.value = editing.fund_account_name
  // load options then restore selections
  program.load().then(() => { program.selected.value = editing.dist_account_no })
  source.load().then(() => { source.selected.value = editing.fund_account_no })
} else {
  program.load()
  source.load()
}

function build(base: ItemBase): AnyItem | null {
  if (!program.no.value) { toast.error('Pilih program penyaluran'); return null }
  return {
    ...base,
    item_type: 'D',
    dist_account_no: program.no.value,
    dist_account_name: program.name.value,
    fund_account_no: source.no.value,
    fund_account_name: source.name.value,
    ashnaf: ashnaf.value,
    fund_entity: fundEntity.value,
    is_correction: base.mutation_type === 'C',
  }
}
defineExpose({ build })
</script>

<template>
  <!-- Program Penyaluran -->
  <div>
    <label class="mb-1 block text-xs font-medium text-muted uppercase tracking-wide">
      Nama Program <span class="text-red-500">*</span>
    </label>
    <div v-if="program.loading.value" class="flex items-center gap-2 text-xs text-subtle py-1.5">
      <span class="animate-spin inline-block w-3.5 h-3.5 border-2 border-border-strong border-t-indigo-500 rounded-full"></span>
      Memuat daftar program...
    </div>
    <SearchSelect
      v-else
      v-model="program.selected.value"
      :options="program.options.value"
      placeholder="Cari kode / nama program..."
    />
  </div>

  <!-- Sumber Dana -->
  <div>
    <label class="mb-1 block text-xs font-medium text-muted uppercase tracking-wide">Sumber Dana</label>
    <div v-if="source.loading.value" class="flex items-center gap-2 text-xs text-subtle py-1.5">
      <span class="animate-spin inline-block w-3.5 h-3.5 border-2 border-border-strong border-t-indigo-500 rounded-full"></span>
      Memuat daftar sumber dana...
    </div>
    <SearchSelect
      v-else
      v-model="source.selected.value"
      :options="source.options.value"
      placeholder="Cari rekening sumber dana..."
    />
  </div>

  <div class="grid grid-cols-2 gap-3">
    <div>
      <label class="mb-1 block text-xs font-medium text-muted uppercase tracking-wide">Jenis Dana</label>
      <Select v-model="fundEntity">
        <option v-for="o in FUND_ENTITY_ALL" :key="o.value" :value="o.value">{{ o.label }}</option>
      </Select>
    </div>
    <div>
      <label class="mb-1 block text-xs font-medium text-muted uppercase tracking-wide">Ashnaf</label>
      <Select v-model="ashnaf">
        <option v-for="o in ASHNAF_OPTIONS" :key="o.value" :value="o.value">{{ o.label }}</option>
      </Select>
    </div>
  </div>
</template>
