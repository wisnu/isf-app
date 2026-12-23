<script setup lang="ts">
import { AlertCircle, CheckCircle2, Info, X, AlertTriangle } from 'lucide-vue-next'
import { computed } from 'vue'

import { useToast } from '@/shared/composables/useToast'
import type { ToastType } from '@/shared/composables/useToast'

const { toasts, dismiss } = useToast()

const typeIcon = {
  success: CheckCircle2,
  error: AlertCircle,
  warning: AlertTriangle,
  info: Info,
} as const

const typeStyles = computed(() => ({
  success: {
    border: 'border-l-emerald-500',
    iconBox: 'bg-emerald-50 dark:bg-emerald-500/15 text-emerald-600 dark:text-emerald-400',
  },
  error: {
    border: 'border-l-red-500',
    iconBox: 'bg-red-50 dark:bg-red-500/15 text-red-600 dark:text-red-400',
  },
  warning: {
    border: 'border-l-amber-500',
    iconBox: 'bg-amber-50 dark:bg-amber-500/15 text-amber-600 dark:text-amber-400',
  },
  info: {
    border: 'border-l-sky-500',
    iconBox: 'bg-sky-50 dark:bg-sky-500/15 text-sky-600 dark:text-sky-400',
  },
} as Record<ToastType, { border: string; iconBox: string }>))
</script>

<template>
  <div class="fixed top-4 right-4 z-[9999] flex flex-col gap-2 max-w-sm" role="status" aria-live="polite">
    <transition-group name="toast">
      <div
        v-for="t in toasts"
        :key="t.id"
        :role="t.type === 'error' ? 'alert' : undefined"
        :class="[
          'flex items-start gap-3 rounded-md bg-surface shadow-lg border border-border border-l-4 p-3',
          typeStyles[t.type].border,
        ]"
      >
        <div
          :class="[
            'flex h-8 w-8 items-center justify-center rounded-md shrink-0',
            typeStyles[t.type].iconBox,
          ]"
        >
          <component :is="typeIcon[t.type]" class="h-5 w-5" aria-hidden="true" />
        </div>
        <div class="flex-1 pt-1 min-w-0">
          <p class="text-sm text-foreground whitespace-pre-line break-words">
            {{ t.message }}
          </p>
          <button
            v-if="t.action"
            type="button"
            class="mt-1 text-xs font-semibold text-primary hover:underline"
            @click="t.action.onClick(); dismiss(t.id)"
          >
            {{ t.action.label }}
          </button>
        </div>
        <button
          type="button"
          class="text-subtle hover:text-secondary transition-colors"
          aria-label="Tutup notifikasi"
          @click="dismiss(t.id)"
        >
          <X aria-hidden="true" class="h-4 w-4" />
        </button>
      </div>
    </transition-group>
  </div>
</template>

<style scoped>
.toast-enter-active,
.toast-leave-active {
  transition: all 200ms ease-out;
}
.toast-enter-from {
  opacity: 0;
  transform: translateX(20px);
}
.toast-leave-to {
  opacity: 0;
  transform: translateX(20px);
}
</style>
