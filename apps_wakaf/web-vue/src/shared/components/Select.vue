<script setup lang="ts">
// Dropdown pendek (≤ ±15 opsi, mis. Status, Bulan, Valuta). Opsi panjang (rekening, akun,
// mustahiq) → SearchSelect.vue. Membungkus <select> native: keyboard & screen reader
// tetap native, dan `<option :value="1">` mempertahankan tipe aslinya lewat v-model.
//
//   <Select v-model="status" size="sm" aria-label="Status">
//     <option value="">Semua</option>
//     <option v-for="s in statuses" :key="s.value" :value="s.value">{{ s.label }}</option>
//   </Select>
import { ChevronDown } from 'lucide-vue-next'

import { cn } from '@/shared/utils/utils'

defineOptions({ inheritAttrs: false })

const model = defineModel<unknown>()

const props = withDefaults(
  defineProps<{
    size?: 'default' | 'sm'
    disabled?: boolean
    class?: string
  }>(),
  { size: 'default', disabled: false },
)
</script>

<template>
  <div :class="cn('relative', props.class)">
    <select
      v-bind="$attrs"
      v-model="model"
      :disabled="disabled"
      :class="
        cn(
          'w-full appearance-none rounded-md border border-border-strong bg-surface pl-3 pr-8 text-foreground',
          'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-1 focus-visible:ring-offset-background',
          'disabled:cursor-not-allowed disabled:bg-surface-muted disabled:text-muted',
          size === 'sm' ? 'h-9 text-sm' : 'h-10 text-sm',
        )
      "
    >
      <slot />
    </select>
    <ChevronDown
      class="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-subtle"
      aria-hidden="true"
    />
  </div>
</template>
