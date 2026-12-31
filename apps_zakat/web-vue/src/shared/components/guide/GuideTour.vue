<script setup lang="ts">
import { autoUpdate, flip, offset, shift, useFloating } from '@floating-ui/vue'
import { X } from 'lucide-vue-next'
import { computed, nextTick, onBeforeUnmount, shallowRef, useId, watch } from 'vue'

import { useGuideStore } from '@/app/stores/guide.store'
import Button from '@/shared/components/Button.vue'
import { useBreakpoint } from '@/shared/composables/useBreakpoint'
import { findTarget, prefersReducedMotion } from '@/shared/guide/dom'

/**
 * Tur halaman: overlay yang menyorot elemen `data-guide` + kartu langkah.
 * Desktop: kartu menempel pada elemen (floating-ui). HP (< lg): kartu jadi bottom sheet.
 * Selama tur, halaman di bawah tidak bisa diklik (mencegah aksi tak sengaja seperti Submit).
 */
const guide = useGuideStore()
const { isDesktop } = useBreakpoint()
const titleId = useId()

const targetEl = shallowRef<HTMLElement | null>(null)
const cardEl = shallowRef<HTMLElement | null>(null)
const rect = shallowRef<DOMRect | null>(null)

const total = computed(() => guide.active?.steps.length ?? 0)
const isLast = computed(() => guide.index === total.value - 1)
const anchored = computed(() => isDesktop.value && targetEl.value !== null)

const { floatingStyles } = useFloating(targetEl, cardEl, {
  placement: computed(() => guide.step?.placement ?? 'bottom'),
  strategy: 'fixed',
  // `crossAxis`: elemen yang lebih tinggi dari layar (tabel laporan) tidak menyisakan ruang di
  // atas/bawahnya; kartu digeser masuk layar (menimpa elemen) daripada keluar dan tidak terlihat.
  middleware: [offset(12), flip({ padding: 8 }), shift({ padding: 8, crossAxis: true })],
  whileElementsMounted: autoUpdate,
})

// HP: kartu di bawah menutupi elemen yang tidak bisa digulir ke tengah (mis. tombol di dasar form)
// → pindahkan kartu ke atas.
const sheetOnTop = computed(() => {
  const r = rect.value
  const card = cardEl.value
  if (isDesktop.value || !r || !card) return false
  return r.top > window.innerHeight / 3 && r.bottom > window.innerHeight - card.offsetHeight - 72
})

// Sorotan mengikuti elemen saat scroll/resize/layout berubah.
let stopRect: (() => void) | null = null
function trackRect(el: HTMLElement | null) {
  stopRect?.()
  stopRect = null
  rect.value = null
  if (!el || !cardEl.value) return
  stopRect = autoUpdate(el, cardEl.value, () => { rect.value = el.getBoundingClientRect() })
}

const PAD = 6
const highlightStyle = computed(() => {
  const r = rect.value
  if (!r) return undefined
  return { left: `${r.left - PAD}px`, top: `${r.top - PAD}px`, width: `${r.width + PAD * 2}px`, height: `${r.height + PAD * 2}px` }
})

watch(() => guide.step, async (step) => {
  const el = step?.target ? findTarget(step.target) : null
  if (el) el.scrollIntoView({ block: 'center', inline: 'nearest', behavior: prefersReducedMotion() ? 'auto' : 'smooth' })
  targetEl.value = el
  await nextTick()
  trackRect(el)
  cardEl.value?.focus()
}, { flush: 'post' })

// Keyboard di level window (capture) selama tur aktif: tur yang dibuka dari menu "?" tidak boleh
// bergantung pada fokus, karena menu dropdown mengembalikan fokus ke tombolnya saat menutup.
watch(() => guide.active !== null, (on) => {
  if (on) window.addEventListener('keydown', onKeydown, true)
  else window.removeEventListener('keydown', onKeydown, true)
}, { immediate: true })

onBeforeUnmount(() => {
  stopRect?.()
  window.removeEventListener('keydown', onKeydown, true)
})

function onKeydown(e: KeyboardEvent) {
  const handled = (fn: () => void) => { e.preventDefault(); e.stopPropagation(); fn() }
  if (e.key === 'Escape') handled(() => guide.finish('dismissed'))
  else if (e.key === 'ArrowRight') handled(() => guide.next())
  else if (e.key === 'ArrowLeft') handled(() => guide.prev())
  else if (e.key === 'Tab') trapFocus(e)
}

// Fokus tetap di dalam kartu selama tur (dialog modal).
function trapFocus(e: KeyboardEvent) {
  const items = cardEl.value?.querySelectorAll<HTMLElement>('button:not([disabled])')
  if (!items?.length) return
  const first = items[0]
  const last = items[items.length - 1]
  if (!cardEl.value?.contains(document.activeElement)) {
    e.preventDefault(); (e.shiftKey ? last : first).focus()
  } else if (e.shiftKey && (document.activeElement === first || document.activeElement === cardEl.value)) {
    e.preventDefault(); last.focus()
  } else if (!e.shiftKey && document.activeElement === last) {
    e.preventDefault(); first.focus()
  }
}
</script>

<template>
  <Teleport to="body">
    <template v-if="guide.active && guide.step">
      <!-- Penghalang klik + gelap. Bila ada target, gelapnya dibuat oleh bayangan sorotan. -->
      <div
        class="fixed inset-0 z-[200]"
        :class="highlightStyle ? 'bg-transparent' : 'bg-black/45'"
        aria-hidden="true"
      />
      <div
        v-if="highlightStyle"
        class="pointer-events-none fixed z-[200] rounded-lg ring-2 ring-primary shadow-[0_0_0_9999px_rgba(0,0,0,0.45)] motion-safe:transition-all motion-safe:duration-200"
        :style="highlightStyle"
        aria-hidden="true"
      />

      <div
        ref="cardEl"
        role="dialog"
        aria-modal="true"
        :aria-labelledby="titleId"
        tabindex="-1"
        :style="anchored ? floatingStyles : undefined"
        :class="[
          'z-[201] rounded-xl border border-border bg-surface text-foreground shadow-xl focus:outline-none',
          anchored
            ? 'w-80 max-w-[calc(100vw-1rem)]'
            : guide.step.target && !isDesktop
              ? ['fixed inset-x-2', sheetOnTop ? 'top-[calc(0.5rem+env(safe-area-inset-top))]' : 'bottom-[calc(4rem+env(safe-area-inset-bottom))]']
              : 'fixed left-1/2 top-1/2 w-[22rem] max-w-[calc(100vw-1rem)] -translate-x-1/2 -translate-y-1/2',
        ]"
      >
        <div class="flex items-start justify-between gap-2 px-4 pt-3.5">
          <div class="min-w-0">
            <p class="text-2xs font-semibold uppercase tracking-wide text-muted">
              {{ guide.active.def.title }} · {{ guide.index + 1 }} dari {{ total }}
            </p>
            <h2 :id="titleId" class="mt-0.5 text-sm font-bold">{{ guide.step.title }}</h2>
          </div>
          <button
            type="button"
            class="-mr-1 grid size-7 shrink-0 place-items-center rounded-md text-muted hover:bg-surface-muted hover:text-foreground pointer-coarse:size-10"
            aria-label="Tutup panduan"
            @click="guide.finish('dismissed')"
          >
            <X class="size-4" aria-hidden="true" />
          </button>
        </div>
        <p class="whitespace-pre-line px-4 pt-1.5 text-xs leading-relaxed text-secondary" aria-live="polite">{{ guide.step.body }}</p>
        <div class="flex items-center justify-between gap-2 px-4 pb-3.5 pt-3">
          <div class="flex gap-1" aria-hidden="true">
            <span
              v-for="n in total"
              :key="n"
              :class="['h-1.5 rounded-full transition-all', n - 1 === guide.index ? 'w-4 bg-primary' : 'w-1.5 bg-border-strong']"
            />
          </div>
          <div class="flex gap-1.5">
            <Button v-if="guide.index > 0" variant="outline" size="sm" class="h-8 text-xs" @click="guide.prev()">Kembali</Button>
            <Button size="sm" class="h-8 text-xs" @click="guide.next()">{{ isLast ? 'Selesai' : 'Lanjut' }}</Button>
          </div>
        </div>
      </div>
    </template>
  </Teleport>
</template>
