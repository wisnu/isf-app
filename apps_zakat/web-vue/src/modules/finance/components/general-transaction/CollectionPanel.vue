<script setup lang="ts">
import { Search, X } from 'lucide-vue-next'
import { ref, shallowRef, watch } from 'vue'

import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import Select from '@/shared/components/Select.vue'
import { api } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

import { FUND_ENTITY_PENGHIMPUNAN } from './constants'
import type { AnyItem, CollectionItem, DonorRow, ItemBase } from './types'
import { useAccountLookup } from './useAccountLookup'

const props = defineProps<{ item: CollectionItem | null }>()

const toast = useToast()
const editing = props.item

// Donor
const donorNo = shallowRef(editing?.donor_no ?? '')
const donorSearch = shallowRef('')
const donorResults = ref<DonorRow[]>([])
const donorLoading = shallowRef(false)
const donorId = shallowRef(editing?.donor_id ?? 0)
const donorName = shallowRef(editing?.donor_name ?? 'HAMBA ALLAH')
const showDonorResults = shallowRef(false)

// Product + fund entity
const fundEntity = shallowRef(editing?.fund_entity ?? 1)
const product = useAccountLookup(
  () => `/api/finance/transaction/general/lookup/product?search=&fund_entity=${fundEntity.value}`
)

async function searchDonor() {
  if (!donorSearch.value.trim()) return
  donorLoading.value = true
  showDonorResults.value = false
  try {
    const res = await api.get<{ rows: DonorRow[] }>(
      `/api/finance/transaction/general/lookup/donor?search=${encodeURIComponent(donorSearch.value)}`
    )
    donorResults.value = res?.rows ?? []
    showDonorResults.value = true
  } finally {
    donorLoading.value = false
  }
}

function selectDonor(r: DonorRow) {
  donorId.value = r.donor_id
  donorName.value = r.donor_name
  donorNo.value = r.donor_no ?? ''
  showDonorResults.value = false
  donorSearch.value = ''
}

function clearDonor() {
  donorId.value = 0; donorName.value = 'HAMBA ALLAH'
  donorNo.value = ''; donorResults.value = []; donorSearch.value = ''
}

// Reload produk list when fund entity changes
watch(fundEntity, () => {
  product.clear()
  product.load()
})

if (editing) {
  product.no.value = editing.product_account_no
  product.name.value = editing.product_name
  // load produk options then restore selection
  product.load().then(() => { product.selected.value = editing.product_account_no })
} else {
  product.load()
}

function build(base: ItemBase): AnyItem | null {
  if (!product.no.value) { toast.error('Pilih produk penghimpunan'); return null }
  return {
    ...base,
    item_type: 'C',
    product_account_no: product.no.value,
    product_name: product.name.value,
    donor_id: donorId.value,
    donor_name: donorName.value,
    donor_no: donorNo.value,
    fund_entity: fundEntity.value,
    is_reversal: base.mutation_type === 'D',
  }
}
defineExpose({ build })
</script>

<template>
  <!-- Donatur -->
  <div>
    <label class="mb-1 block text-xs font-medium text-muted uppercase tracking-wide">Donatur</label>
    <div class="flex gap-2">
      <Input
        v-model="donorSearch"
        placeholder="Cari nama donatur..."
        class="flex-1"
        @keyup.enter="searchDonor"
      />
      <Button size="sm" variant="outline" :disabled="donorLoading" @click="searchDonor">
        <Search class="h-3.5 w-3.5" />
        {{ donorLoading ? '...' : 'Cari' }}
      </Button>
    </div>
    <div v-if="showDonorResults && donorResults.length" class="mt-1 max-h-40 overflow-y-auto rounded border border-border bg-surface shadow-sm">
      <button
        v-for="r in donorResults" :key="r.donor_id"
        class="flex w-full items-center gap-3 border-b border-border px-3 py-1.5 text-left text-sm last:border-0 hover:bg-indigo-50/40 dark:hover:bg-surface-muted"
        @click="selectDonor(r)"
      >
        <span class="font-mono text-xs text-subtle">{{ r.donor_no || '—' }}</span>
        <span>{{ r.donor_name }}</span>
      </button>
    </div>
    <div class="mt-1.5 grid grid-cols-[100px_1fr] gap-2">
      <div>
        <label class="mb-0.5 block text-2xs text-subtle uppercase tracking-wide">Kode Donatur</label>
        <Input
          size="sm"
          v-model="donorNo"
          placeholder="—"
        />
      </div>
      <div>
        <label class="mb-0.5 block text-2xs text-subtle uppercase tracking-wide">Nama Donatur</label>
        <div class="flex items-center gap-2 rounded-lg bg-violet-50 border border-violet-100 dark:border-violet-500/30 px-3 py-1.5 dark:bg-violet-900/20">
          <span class="flex-1 text-sm font-medium text-violet-800 dark:text-violet-300">{{ donorName }}</span>
          <button aria-label="Hapus donatur" v-if="donorId" class="text-subtle hover:text-red-500" @click="clearDonor">
            <X aria-hidden="true" class="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </div>
  </div>

  <!-- Produk Penghimpunan -->
  <div>
    <label class="mb-1 block text-xs font-medium text-muted uppercase tracking-wide">
      Produk Penghimpunan <span class="text-red-500">*</span>
    </label>
    <div v-if="product.loading.value" class="flex items-center gap-2 text-xs text-subtle py-1.5">
      <span class="animate-spin inline-block w-3.5 h-3.5 border-2 border-border-strong border-t-indigo-500 rounded-full"></span>
      Memuat daftar produk...
    </div>
    <SearchSelect
      v-else
      v-model="product.selected.value"
      :options="product.options.value"
      placeholder="Cari kode / nama produk..."
    />
  </div>

  <div>
    <label class="mb-1 block text-xs font-medium text-muted uppercase tracking-wide">Jenis Dana</label>
    <Select v-model="fundEntity">
      <option v-for="o in FUND_ENTITY_PENGHIMPUNAN" :key="o.value" :value="o.value">{{ o.label }}</option>
    </Select>
  </div>
</template>
