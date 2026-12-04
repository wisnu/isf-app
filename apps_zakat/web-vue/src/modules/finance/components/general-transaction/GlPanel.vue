<script setup lang="ts">
import { computed, shallowRef } from 'vue'

import Input from '@/shared/components/Input.vue'
import { api } from '@/shared/api/client'

import type { AnyItem, CoaOption, GlItem, ItemBase } from './types'
import { useToast } from '@/shared/composables/useToast'

const props = defineProps<{ item: GlItem | null }>()
// Cache COA dimiliki ItemDrawer (sekali muat per halaman).
const coaOptions = defineModel<CoaOption[]>('options', { required: true })

const toast = useToast()

const coaLoading = shallowRef(false)
const accountCode = shallowRef(props.item?.account_code ?? '')
const accountName = shallowRef(props.item?.account_name ?? '')
const budgetCode = shallowRef(props.item?.kode_anggaran ?? '')
const budgetNote = shallowRef(props.item?.ket_anggaran ?? '')

const coaSelectOptions = computed(() =>
  coaOptions.value.map(o => ({ value: o.code, label: `${o.code} — ${o.name}` }))
)

async function loadCoa() {
  if (coaOptions.value.length) return
  coaLoading.value = true
  try {
    const res = await api.get<{ rows: CoaOption[] }>('/api/finance/master/coa/accounts?is_detail=T&page_size=500')
    coaOptions.value = res?.rows ?? []
  } finally {
    coaLoading.value = false
  }
}

function onCoaSelect(code: string) {
  accountCode.value = code
  accountName.value = coaOptions.value.find(o => o.code === code)?.name ?? ''
}

loadCoa()

function build(base: ItemBase): AnyItem | null {
  if (!accountCode.value) { toast.error('Pilih akun COA'); return null }
  return {
    ...base,
    item_type: 'G',
    account_code: accountCode.value,
    account_name: accountName.value,
    kode_anggaran: budgetCode.value,
    ket_anggaran: budgetNote.value,
  }
}
defineExpose({ build })
</script>

<template>
  <div>
    <label class="mb-1 block text-xs font-medium text-muted uppercase tracking-wide">
      Rekening Ledger (COA) <span class="text-red-500">*</span>
    </label>
    <select
      :value="accountCode"
      :disabled="coaLoading"
      class="w-full rounded border border-border px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
      @change="onCoaSelect(($event.target as HTMLSelectElement).value)"
    >
      <option value="">{{ coaLoading ? 'Memuat...' : '— Pilih akun —' }}</option>
      <option v-for="opt in coaSelectOptions" :key="opt.value" :value="opt.value">
        {{ opt.label }}
      </option>
    </select>
  </div>
  <div class="grid grid-cols-2 gap-3">
    <div>
      <label class="mb-1 block text-xs font-medium text-muted uppercase tracking-wide">Kode Anggaran</label>
      <Input
        v-model="budgetCode"
        placeholder="Opsional"
      />
    </div>
    <div>
      <label class="mb-1 block text-xs font-medium text-muted uppercase tracking-wide">Ket. Anggaran</label>
      <Input
        v-model="budgetNote"
        placeholder="Opsional"
      />
    </div>
  </div>
</template>
