<script setup lang="ts">
import { ClipboardCheck, FileUp, HandCoins } from 'lucide-vue-next'
import { computed, type FunctionalComponent } from 'vue'
import { useRouter } from 'vue-router'

import { useAuthStore } from '@/app/stores/auth.store'
import KpiCardWidget from '@/modules/finance/components/widgets/KpiCardWidget.vue'
import { formatNumber } from '@/shared/utils/format'

import type { QueueData } from './types'

const props = defineProps<{
  data: QueueData | null
  loading: boolean
  error: string | null
}>()

defineEmits<{ retry: [] }>()

const router = useRouter()
const auth = useAuthStore()

interface QueueCard {
  key: string
  label: string
  amount: number
  subtitle: string
  icon: FunctionalComponent
  routeName: string
  menuKey: string
  failed: boolean
}

// Nama route diverifikasi dari modules/finance/routes.ts & modules/fundraising/routes.ts.
const cards = computed<QueueCard[]>(() => {
  const d = props.data
  if (!d) return []
  const out: QueueCard[] = []
  if (d.submissions) {
    out.push({
      key: 'submissions',
      label: 'Otorisasi Penghimpunan',
      amount: d.submissions.pending,
      subtitle: `${formatNumber(d.submissions.processing)} sedang diproses`,
      icon: ClipboardCheck,
      routeName: 'finance-monitoring-authorization',
      menuKey: d.submissions.link_menu_key,
      failed: !!d.submissions.error,
    })
  }
  if (d.batches) {
    out.push({
      key: 'batches',
      label: 'Batch Upload',
      amount: d.batches.pending + d.batches.failed,
      subtitle: `${formatNumber(d.batches.pending)} menunggu · ${formatNumber(d.batches.processing)} diproses · ${formatNumber(d.batches.failed)} gagal`,
      icon: FileUp,
      routeName: 'finance-upload-collection-list',
      menuKey: d.batches.link_menu_key,
      failed: !!d.batches.error,
    })
  }
  if (d.donation_confirm) {
    out.push({
      key: 'donation_confirm',
      label: 'Konfirmasi Donasi',
      amount: d.donation_confirm.unconfirmed,
      subtitle: 'Belum diproses',
      icon: HandCoins,
      routeName: 'fundraising-donation-confirm',
      menuKey: d.donation_confirm.link_menu_key,
      failed: !!d.donation_confirm.error,
    })
  }
  return out
})

function canOpen(c: QueueCard): boolean {
  return auth.hasMenu(c.menuKey)
}

function open(c: QueueCard) {
  if (canOpen(c)) void router.push({ name: c.routeName })
}
</script>

<template>
  <!-- Tidak ada sumber yang boleh dilihat user → seluruh blok disembunyikan -->
  <section v-if="loading || error || cards.length" aria-label="Antrean kerja" class="space-y-2">
    <h2 class="text-sm font-semibold text-foreground">Antrean Kerja</h2>
    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      <KpiCardWidget
        v-if="loading || error"
        label="Antrean"
        :amount="0"
        format="count"
        :show-delta="false"
        :icon="ClipboardCheck"
        :loading="loading"
        :error="!!error"
        :error-message="error ?? undefined"
      />
      <template v-else>
        <component
          :is="canOpen(c) ? 'button' : 'div'"
          v-for="c in cards"
          :key="c.key"
          :type="canOpen(c) ? 'button' : undefined"
          :aria-label="canOpen(c) ? `Buka ${c.label}` : undefined"
          class="max-lg:min-w-0 text-left rounded-2xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          :class="canOpen(c) ? 'cursor-pointer' : ''"
          @click="open(c)"
        >
          <KpiCardWidget
            :label="c.label"
            :amount="c.amount"
            format="count"
            :show-delta="false"
            :subtitle="c.failed ? 'Gagal memuat sumber ini' : c.subtitle"
            :icon="c.icon"
            tone="warning"
          />
        </component>
      </template>
    </div>
    <div v-if="error && !loading" class="flex justify-end">
      <button
        type="button"
        class="text-xs text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
        @click="$emit('retry')"
      >
        Coba lagi
      </button>
    </div>
  </section>
</template>
