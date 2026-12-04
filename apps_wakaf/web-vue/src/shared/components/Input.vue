<script setup lang="ts" generic="T extends string | number | null | undefined">
import { cn } from '@/shared/utils/utils'

// Generik: tipe model mengikuti field yang di-bind (string | null, number | null, …).
// Modifier .number/.trim dideklarasikan agar bertipe; konversinya dilakukan Vue saat emit.
const [model] = defineModel<T, 'number' | 'trim'>({ required: true })

const props = defineProps<{
  type?: string
  placeholder?: string
  autocomplete?: string
  required?: boolean
  class?: string
  id?: string
  /** Semua kontrol form h-9 (= SearchSelect, DateField, AmountInput); `size` dipertahankan untuk kompatibilitas. */
  size?: 'default' | 'sm'
}>()
</script>

<template>
  <input
    :id="id"
    :type="type ?? 'text'"
    v-model="model"
    :placeholder="placeholder"
    :autocomplete="autocomplete"
    :required="required"
    :class="
      cn(
        'flex w-full rounded-md border border-border-strong bg-surface px-3 text-sm text-foreground placeholder:text-subtle',
        'h-9 py-1.5',
        'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 focus-visible:ring-offset-background',
        'disabled:cursor-not-allowed disabled:bg-surface-muted disabled:text-muted',
        props.class,
      )
    "
  />
</template>
