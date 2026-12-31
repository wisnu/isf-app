<script setup lang="ts">
import { X } from 'lucide-vue-next'
import { computed, useId } from 'vue'

// Dua pola pemakaian (keduanya didukung):
// 1. Lama — pemanggil mengontrol dengan v-if, menutup lewat @close; header lewat slot #header.
// 2. v-model:open + title + size — modal hanya tampil saat open=true; tombol tutup men-set open=false
//    (dan tetap memancarkan close).
const open = defineModel<boolean | undefined>('open', { default: undefined })

const props = defineProps<{
  maxWidth?: string
  title?: string
  size?: 'sm' | 'md' | 'lg' | 'xl' | '2xl' | '3xl'
  /** false → tombol tutup (X) disembunyikan; modal hanya bisa ditutup lewat aksi di dalamnya. Default true. */
  closable?: boolean
}>()

const emit = defineEmits<{ close: [] }>()

const SIZE_CLASS: Record<NonNullable<typeof props.size>, string> = {
  sm: 'max-w-md',
  md: 'max-w-lg',
  lg: 'max-w-2xl',
  xl: 'max-w-4xl',
  '2xl': 'max-w-5xl',
  '3xl': 'max-w-6xl',
}

const visible = computed(() => open.value !== false)
const widthClass = computed(() => props.maxWidth || (props.size ? SIZE_CLASS[props.size] : 'max-w-2xl'))
// HP (< sm): modal lebar (≥ max-w-2xl, biasanya form/detail) menjadi layar penuh; dialog kecil tetap di tengah (#42).
const fullOnMobile = computed(() => /max-w-(2xl|[3-7]xl|full|screen)/.test(widthClass.value))

function close() {
  emit('close')
  if (open.value !== undefined) open.value = false
}

const titleId = useId()
</script>

<template>
  <div
    v-if="visible"
    :class="['fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4', fullOnMobile && 'max-sm:p-0']"
  >
    <div
      role="dialog"
      aria-modal="true"
      :aria-labelledby="titleId"
      :class="[
        'flex max-h-[90vh] w-full flex-col overflow-hidden rounded-xl border border-border bg-surface shadow-xl',
        widthClass,
        fullOnMobile && 'max-sm:h-dvh max-sm:max-h-dvh max-sm:rounded-none max-sm:border-0',
      ]"
    >
      <!-- Header -->
      <div class="flex shrink-0 items-center justify-between border-b border-border px-6 py-4 max-sm:px-4">
        <div :id="titleId" class="flex-1">
          <slot name="header">
            <h2 v-if="title" class="text-base font-semibold text-foreground">{{ title }}</h2>
          </slot>
        </div>
        <button v-if="closable !== false" aria-label="Tutup"
          type="button"
          class="ml-4 text-muted-foreground transition-colors hover:text-foreground"
          @click="close"
        >
          <X aria-hidden="true" class="w-4 h-4" />
        </button>
      </div>

      <!-- Body -->
      <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5 max-sm:px-4">
        <slot />
      </div>

      <!-- Footer -->
      <div v-if="$slots.footer" class="shrink-0 border-t border-border bg-surface-muted px-6 py-3 max-sm:px-4">
        <slot name="footer" />
      </div>
    </div>
  </div>
</template>
