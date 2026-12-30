<script setup lang="ts">
import { Info } from 'lucide-vue-next'
import { PopoverArrow, PopoverContent, PopoverPortal, PopoverRoot, PopoverTrigger } from 'reka-ui'
import { computed } from 'vue'

import { getGuide } from '@/shared/guide/registry'

/**
 * Petunjuk ditempat: ikon ⓘ di samping label yang membuka popover (klik/Enter — HP tidak punya hover).
 * Konten dari `GuideDef.hints[hint]` milik panduan `guide`; bila tidak ada, ikon tidak dirender.
 */
const props = defineProps<{
  guide: string
  hint: string
  side?: 'top' | 'bottom' | 'left' | 'right'
}>()

const content = computed(() => getGuide(props.guide)?.hints?.[props.hint])
</script>

<template>
  <PopoverRoot v-if="content">
    <PopoverTrigger as-child>
      <button
        type="button"
        class="relative -my-1 inline-grid size-5 place-items-center rounded-full align-middle text-subtle hover:text-primary
               focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary
               after:absolute after:-inset-2.5 after:content-[''] pointer-coarse:after:-inset-3"
        :aria-label="`Bantuan: ${content.title ?? content.body.slice(0, 40)}`"
      >
        <Info class="size-3.5" aria-hidden="true" />
      </button>
    </PopoverTrigger>
    <PopoverPortal>
      <PopoverContent
        :side="side ?? 'top'"
        :side-offset="6"
        :collision-padding="8"
        class="z-50 w-72 max-w-[calc(100vw-1rem)] rounded-lg border border-border bg-surface px-3 py-2.5 text-foreground shadow-lg
               data-[state=open]:animate-in data-[state=closed]:animate-out"
      >
        <p v-if="content.title" class="text-xs font-semibold">{{ content.title }}</p>
        <p class="whitespace-pre-line text-xs leading-relaxed text-secondary" :class="{ 'mt-0.5': content.title }">{{ content.body }}</p>
        <PopoverArrow class="fill-surface stroke-border" />
      </PopoverContent>
    </PopoverPortal>
  </PopoverRoot>
</template>
