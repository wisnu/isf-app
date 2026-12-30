<script setup lang="ts">
import { Compass, X } from 'lucide-vue-next'
import { computed, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'

import { useAuthStore } from '@/app/stores/auth.store'
import { useGuideStore } from '@/app/stores/guide.store'
import Button from '@/shared/components/Button.vue'
import GuideTour from '@/shared/components/guide/GuideTour.vue'
import { useBreakpoint } from '@/shared/composables/useBreakpoint'
import { useToast } from '@/shared/composables/useToast'
import { loadGuides, SHELL_GUIDE_ID } from '@/shared/guide/registry'
import type { GuideDef } from '@/shared/guide/types'

/**
 * Lapisan panduan di App.vue: tawaran non-modal (pojok kanan bawah) + tur aktif.
 * `ready` = alur dialog pasca-login (passkey → push → pengumuman) sudah selesai; tawaran
 * tidak pernah tampil bersamaan dengan dialog-dialog itu.
 */
const props = defineProps<{ ready: boolean }>()

const auth = useAuthStore()
const guide = useGuideStore()
const route = useRoute()
const toast = useToast()
const { isDesktop } = useBreakpoint()

watch(
  () => [auth.activeTenantId, auth.user?.username] as const,
  ([tenant, username]) => guide.bind(tenant ?? null, username ?? null),
  { immediate: true },
)

onMounted(() => { void loadGuides() })

// Tombol Back browser di tengah tur: hentikan tur tanpa mencatat.
watch(() => route.fullPath, () => guide.abort())

const offer = computed<GuideDef | undefined>(() =>
  props.ready ? guide.offerFor(String(route.name ?? ''), isDesktop.value) : undefined,
)
const offerText = computed(() =>
  offer.value?.id === SHELL_GUIDE_ID
    ? 'Baru di aplikasi ini? Lihat tur singkat cara berpindah modul, mencari menu, dan menyimpan favorit.'
    : `Ada panduan singkat untuk halaman ${offer.value?.title ?? ''}.`,
)

function startOffer(def: GuideDef) {
  if (!guide.start(def.id, isDesktop.value)) {
    guide.snoozeOffer(def)
    toast.info('Panduan ini belum bisa ditampilkan di layar ini.')
  }
}

function disableOffers() {
  guide.setOffersEnabled(false)
  toast.success('Tawaran panduan dimatikan. Panduan tetap bisa dibuka dari tombol "?" di atas.')
}
</script>

<template>
  <section
    v-if="offer"
    aria-label="Tawaran panduan"
    class="fixed right-2 z-40 w-[22rem] max-w-[calc(100vw-1rem)] rounded-xl border border-border bg-surface p-3.5 shadow-lg
           bottom-[calc(4rem+env(safe-area-inset-bottom))] lg:bottom-4 lg:right-4 print:hidden"
  >
    <div class="flex items-start gap-3">
      <div class="grid size-8 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary">
        <Compass class="size-4" aria-hidden="true" />
      </div>
      <div class="min-w-0 flex-1">
        <p class="text-sm font-semibold text-foreground">{{ offer.id === 'shell' ? 'Tur pengenalan' : 'Panduan halaman' }}</p>
        <p class="mt-0.5 text-xs text-muted">{{ offerText }}</p>
      </div>
      <button
        type="button"
        class="-mr-1 -mt-1 grid size-7 shrink-0 place-items-center rounded-md text-muted hover:bg-surface-muted hover:text-foreground pointer-coarse:size-10"
        aria-label="Tutup tawaran (tampil lagi nanti)"
        @click="guide.snoozeOffer(offer)"
      >
        <X class="size-4" aria-hidden="true" />
      </button>
    </div>
    <div class="mt-3 flex items-center justify-between gap-2">
      <button type="button" class="text-2xs text-subtle underline-offset-2 hover:text-foreground hover:underline" @click="disableOffers">
        Jangan tawarkan lagi
      </button>
      <div class="flex gap-1.5">
        <Button variant="outline" size="sm" class="h-8 text-xs" @click="guide.skipOffer(offer)">Lewati</Button>
        <Button size="sm" class="h-8 text-xs" @click="startOffer(offer)">Mulai tur</Button>
      </div>
    </div>
  </section>
  <GuideTour />
</template>
