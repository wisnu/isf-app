<script setup lang="ts">
import SearchSelect from '@/shared/components/SearchSelect.vue'
import { useToast } from '@/shared/composables/useToast'

import type { AnyItem, CashBankItem, ItemBase } from './types'
import { useAccountLookup } from './useAccountLookup'

const props = defineProps<{ item: CashBankItem | null }>()

const toast = useToast()
const account = useAccountLookup(() => `/api/finance/transaction/general/lookup/cash-bank?search=`)

const editing = props.item
if (editing) {
  account.no.value = editing.account_no
  account.name.value = editing.account_name
  // restore selection once options are loaded
  account.load().then(() => { account.selected.value = editing.account_no })
} else {
  account.load()
}

function build(base: ItemBase): AnyItem | null {
  if (!account.no.value) { toast.error('Pilih rekening kas/bank'); return null }
  return {
    ...base,
    item_type: 'B',
    account_no: account.no.value,
    account_name: account.name.value,
  }
}
defineExpose({ build })
</script>

<template>
  <div>
    <label class="mb-1 block text-xs font-medium text-muted uppercase tracking-wide">
      Rekening Kas / Bank <span class="text-red-500">*</span>
    </label>
    <div v-if="account.loading.value" class="flex items-center gap-2 text-xs text-subtle py-1.5">
      <span class="animate-spin inline-block w-3.5 h-3.5 border-2 border-border-strong border-t-indigo-500 rounded-full"></span>
      Memuat daftar rekening...
    </div>
    <SearchSelect
      v-else
      v-model="account.selected.value"
      :options="account.options.value"
      placeholder="Cari kode / nama rekening..."
    />
  </div>
</template>
