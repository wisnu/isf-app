<script setup lang="ts">
import { Compass, HelpCircle, Map as MapIcon, RotateCcw, Sparkles } from 'lucide-vue-next'
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import { useGuideStore } from '@/app/stores/guide.store'
import DropdownMenu from '@/shared/components/DropdownMenu.vue'
import DropdownMenuItem from '@/shared/components/DropdownMenuItem.vue'
import { useBreakpoint } from '@/shared/composables/useBreakpoint'
import { useToast } from '@/shared/composables/useToast'
import { SHELL_GUIDE_ID } from '@/shared/guide/registry'

/** Tombol "?" di header: tur halaman ini, tur pengenalan, saklar tawaran, atur ulang. */
const guide = useGuideStore()
const route = useRoute()
const toast = useToast()
const { isDesktop } = useBreakpoint()

const pageGuide = computed(() => guide.available(String(route.name ?? ''), isDesktop.value))
const pageUnseen = computed(() => Boolean(pageGuide.value && !guide.seen(pageGuide.value)))

// Ditunda satu frame: menu dropdown mengembalikan fokus ke tombol saat menutup,
// sehingga tur yang langsung dimulai akan kehilangan fokus kartunya.
function startLater(id: string) {
  requestAnimationFrame(() => {
    if (!guide.start(id, isDesktop.value)) toast.info('Panduan ini belum bisa ditampilkan di layar ini.')
  })
}

function toggleOffers() {
  guide.setOffersEnabled(!guide.offersEnabled)
  toast.success(guide.offersEnabled ? 'Tawaran panduan dinyalakan.' : 'Tawaran panduan dimatikan.')
}

function resetAll() {
  guide.reset()
  toast.success('Panduan diatur ulang — tur akan ditawarkan lagi.')
}
</script>

<template>
  <DropdownMenu content-class="w-64">
    <template #trigger>
      <button
        type="button"
        data-guide="shell.help"
        class="relative h-8 w-8 grid place-items-center rounded-[9px] border border-border bg-surface text-muted
               hover:bg-surface-muted hover:border-border-strong transition-all"
        title="Bantuan & panduan"
        :aria-label="pageUnseen ? 'Bantuan & panduan, ada panduan baru untuk halaman ini' : 'Bantuan & panduan'"
      >
        <HelpCircle class="w-4 h-4" aria-hidden="true" />
        <span v-if="pageUnseen" class="absolute -top-0.5 -right-0.5 size-2.5 rounded-full bg-primary ring-2 ring-background" aria-hidden="true" />
      </button>
    </template>
    <div class="px-2 py-1.5 text-2xs font-semibold uppercase tracking-wide text-muted">Bantuan</div>
    <DropdownMenuItem :disabled="!pageGuide" @select="pageGuide && startLater(pageGuide.id)">
      <Compass class="size-4 text-subtle" aria-hidden="true" />
      <span class="flex-1">Tur halaman ini</span>
      <span v-if="pageUnseen" class="rounded-full bg-primary/10 px-1.5 text-2xs font-semibold text-primary">Baru</span>
    </DropdownMenuItem>
    <p v-if="!pageGuide" class="px-2 pb-1 pl-8 text-2xs text-subtle">Belum ada panduan untuk halaman ini.</p>
    <DropdownMenuItem @select="startLater(SHELL_GUIDE_ID)">
      <MapIcon class="size-4 text-subtle" aria-hidden="true" />
      <span>Tur pengenalan aplikasi</span>
    </DropdownMenuItem>
    <div class="my-1 border-t border-border" aria-hidden="true" />
    <DropdownMenuItem @select="toggleOffers">
      <Sparkles class="size-4 text-subtle" aria-hidden="true" />
      <span>{{ guide.offersEnabled ? 'Matikan tawaran panduan' : 'Nyalakan tawaran panduan' }}</span>
    </DropdownMenuItem>
    <DropdownMenuItem @select="resetAll">
      <RotateCcw class="size-4 text-subtle" aria-hidden="true" />
      <span>Atur ulang panduan</span>
    </DropdownMenuItem>
  </DropdownMenu>
</template>
