<script setup lang="ts">
import { Coins, Info, Target, UserPlus, Users } from 'lucide-vue-next'
import { computed } from 'vue'

import Card from '@/shared/components/Card.vue'
import CardContent from '@/shared/components/CardContent.vue'
import KpiCardWidget from '@/modules/finance/components/widgets/KpiCardWidget.vue'
import { formatIdr, formatNumber } from '@/shared/utils/format'

import type { KpisData } from './types'

const props = defineProps<{
  data: KpisData | null
  loading: boolean
  error: string | null
}>()

defineEmits<{ retry: [] }>()

const hasError = computed(() => !!props.error)
const target = computed(() => props.data?.target ?? null)
const achievementWidth = computed(() => {
  const pct = target.value?.achievement_pct ?? 0
  return Math.min(100, Math.max(0, pct))
})
// Kelas literal (Tailwind memindai string utuh) — tanpa inline style; pembulatan per 5%.
const PROGRESS_WIDTHS = ['w-[0%]','w-[5%]','w-[10%]','w-[15%]','w-[20%]','w-[25%]','w-[30%]','w-[35%]','w-[40%]','w-[45%]','w-[50%]','w-[55%]','w-[60%]','w-[65%]','w-[70%]','w-[75%]','w-[80%]','w-[85%]','w-[90%]','w-[95%]','w-[100%]']
const progressClass = computed(() => PROGRESS_WIDTHS[Math.round(achievementWidth.value / 5)])
const txSubtitle = computed(() => {
  const t = props.data?.transactions
  if (!t) return ''
  return `${formatNumber(t.unique_donors)} donatur unik · rata-rata ${formatIdr(t.average_amount)}`
})
</script>

<template>
  <div class="space-y-2">
    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      <KpiCardWidget
        label="Realisasi Bulan Ini"
        :amount="data?.realized.amount ?? 0"
        :delta-pct="data?.realized.delta_pct ?? null"
        :icon="Coins"
        :loading="loading"
        :error="hasError"
        :error-message="error ?? undefined"
      />

      <!-- Capaian target: disembunyikan bila target tidak tersedia (D6) -->
      <Card v-if="!loading && !hasError && data && !target?.available">
        <CardContent class="p-5 flex flex-col gap-2 min-h-[7rem]">
          <div class="flex items-start justify-between gap-3">
            <div class="text-xs uppercase tracking-wide text-muted">Capaian Target Tahunan</div>
            <span class="w-9 h-9 rounded-xl grid place-items-center shrink-0 bg-surface-muted text-muted">
              <Info class="w-4.5 h-4.5" aria-hidden="true" />
            </span>
          </div>
          <p class="text-sm text-muted">
            {{
              data?.branch
                ? 'Target bersifat global (seluruh cabang) dan tidak ditampilkan per cabang.'
                : 'Target penghimpunan tahun ini belum diatur.'
            }}
          </p>
        </CardContent>
      </Card>
      <Card v-else-if="!loading && !hasError && data && target">
        <CardContent class="p-5 flex flex-col gap-2 min-h-[7rem]">
          <div class="flex items-start justify-between gap-3">
            <div class="text-xs uppercase tracking-wide text-muted">Capaian Target Tahunan</div>
            <span class="w-9 h-9 rounded-xl grid place-items-center shrink-0 bg-blue-50 text-blue-600 dark:bg-blue-500/15 dark:text-blue-300">
              <Target class="w-4.5 h-4.5" aria-hidden="true" />
            </span>
          </div>
          <div class="text-2xl 2xl:text-3xl font-bold tabular-nums">
            {{ (target.achievement_pct ?? 0).toFixed(1) }}%
          </div>
          <div
            class="h-2 w-full rounded-full bg-surface-muted overflow-hidden"
            role="progressbar"
            aria-label="Capaian target tahunan"
            :aria-valuenow="Math.round(achievementWidth)"
            aria-valuemin="0"
            aria-valuemax="100"
          >
            <div class="h-full rounded-full bg-primary" :class="progressClass" />
          </div>
          <div class="text-xs text-muted tabular-nums max-lg:wrap-anywhere">
            {{ formatIdr(target.ytd_realized) }} dari {{ formatIdr(target.year_target ?? 0) }}
          </div>
        </CardContent>
      </Card>
      <KpiCardWidget
        v-else
        label="Capaian Target Tahunan"
        :amount="0"
        :show-delta="false"
        :icon="Target"
        :loading="loading"
        :error="hasError"
        :error-message="error ?? undefined"
      />

      <KpiCardWidget
        label="Transaksi"
        :amount="data?.transactions.count ?? 0"
        format="count"
        :show-delta="false"
        :subtitle="txSubtitle"
        :icon="Users"
        :loading="loading"
        :error="hasError"
        :error-message="error ?? undefined"
      />

      <KpiCardWidget
        label="Donatur Baru"
        :amount="data?.new_donors.count ?? 0"
        format="count"
        :show-delta="false"
        subtitle="Bergabung pada periode terpilih"
        :icon="UserPlus"
        :loading="loading"
        :error="hasError"
        :error-message="error ?? undefined"
      />
    </div>
    <div v-if="hasError && !loading" class="flex justify-end">
      <button
        type="button"
        class="text-xs text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
        @click="$emit('retry')"
      >
        Coba lagi
      </button>
    </div>
  </div>
</template>
