<script setup lang="ts">
import { cn } from '@/shared/utils/utils'

const props = defineProps<{
  modelValue?: string | number
  type?: string
  placeholder?: string
  autocomplete?: string
  required?: boolean
  class?: string
  id?: string
  /** `sm` = h-9 untuk toolbar/filter; default h-10 untuk form. */
  size?: 'default' | 'sm'
}>()

const emit = defineEmits<{ 'update:modelValue': [string] }>()
</script>

<template>
  <input
    :id="id"
    :type="type ?? 'text'"
    :value="modelValue"
    :placeholder="placeholder"
    :autocomplete="autocomplete"
    :required="required"
    :class="
      cn(
        'flex w-full rounded-md border border-border-strong bg-surface px-3 text-sm text-foreground placeholder:text-subtle',
        props.size === 'sm' ? 'h-9 py-1.5' : 'h-10 py-2',
        'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 focus-visible:ring-offset-background',
        'disabled:cursor-not-allowed disabled:bg-surface-muted disabled:text-muted',
        props.class,
      )
    "
    @input="emit('update:modelValue', ($event.target as HTMLInputElement).value)"
  />
</template>
