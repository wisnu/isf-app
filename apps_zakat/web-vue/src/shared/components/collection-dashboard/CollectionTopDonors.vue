<script setup lang="ts">
import { AlertTriangle, Loader2, Users } from 'lucide-vue-next'

import Card from '@/shared/components/Card.vue'
import CardContent from '@/shared/components/CardContent.vue'
import CardDescription from '@/shared/components/CardDescription.vue'
import CardHeader from '@/shared/components/CardHeader.vue'
import CardTitle from '@/shared/components/CardTitle.vue'
import { formatIdr, formatNumber } from '@/shared/utils/format'

import type { DonorTrend, TopDonorsData } from './types'

defineProps<{
  data: TopDonorsData | null
  loading: boolean
  error: string | null
}>()

defineEmits<{ retry: [] }>()

const TREND_LABEL: Record<DonorTrend, string> = { new: 'Baru', up: 'Naik', down: 'Turun', same: 'Tetap' }
const TREND_CLASS: Record<DonorTrend, string> = {
  new: 'bg-blue-100 dark:bg-blue-500/20 text-blue-700 dark:text-blue-300',
  up: 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300',
  down: 'bg-red-100 dark:bg-red-500/20 text-red-700 dark:text-red-300',
  same: 'bg-surface-muted text-muted',
}
const TREND_ICON: Record<DonorTrend, string> = { new: '', up: '▲ ', down: '▼ ', same: '— ' }
</script>

<template>
  <Card>
    <CardHeader class="pb-2">
      <CardTitle>Top 10 Donatur</CardTitle>
      <CardDescription>Periode terpilih · pembanding bulan sebelumnya</CardDescription>
    </CardHeader>
    <CardContent class="p-5 pt-0">
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border">
            <tr>
              <th class="px-2 py-2 text-left font-medium w-10">#</th>
              <th class="px-2 py-2 text-left font-medium">Donatur</th>
              <th class="px-2 py-2 text-left font-medium">Jenis</th>
              <th class="px-2 py-2 text-right font-medium">Transaksi</th>
              <th class="px-2 py-2 text-right font-medium">Jumlah</th>
              <th class="px-2 py-2 text-left font-medium">Tren</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading">
              <td colspan="6" class="px-2 py-8 text-center text-muted text-xs">
                <Loader2 class="inline w-4 h-4 animate-spin mr-1" aria-hidden="true" />Memuat...
              </td>
            </tr>
            <tr v-else-if="error">
              <td colspan="6" class="px-2 py-8 text-center text-xs">
                <span class="inline-flex items-center gap-1 text-destructive">
                  <AlertTriangle class="w-4 h-4" aria-hidden="true" />Gagal memuat top donatur
                </span>
                <span class="block text-muted mt-0.5">{{ error }}</span>
                <button
                  type="button"
                  class="mt-1 text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                  @click="$emit('retry')"
                >
                  Coba lagi
                </button>
              </td>
            </tr>
            <tr v-else-if="!data || !data.items.length">
              <td colspan="6" class="px-2 py-8 text-center text-muted text-xs italic">
                <Users class="inline w-4 h-4 mr-1" aria-hidden="true" />Belum ada penghimpunan pada periode ini
              </td>
            </tr>
            <tr
              v-for="d in data?.items ?? []"
              v-else
              :key="d.donor_id"
              class="hover:bg-surface-muted transition-colors"
            >
              <td class="px-2 py-1 text-xs tabular-nums text-muted">{{ d.rank }}</td>
              <td class="px-2 py-1 text-xs font-medium text-foreground">{{ d.donor_name }}</td>
              <td class="px-2 py-1">
                <span
                  class="inline-flex items-center px-1.5 py-px text-2xs font-semibold rounded"
                  :class="d.donor_type === 'I'
                    ? 'bg-blue-100 dark:bg-blue-500/20 text-blue-700 dark:text-blue-300'
                    : 'bg-purple-100 dark:bg-purple-500/20 text-purple-700 dark:text-purple-300'"
                >{{ d.donor_type === 'I' ? 'Individu' : 'Korporat' }}</span>
              </td>
              <td class="px-2 py-1 text-xs text-right tabular-nums">{{ formatNumber(d.transaction_count) }}</td>
              <td class="px-2 py-1 text-xs text-right tabular-nums font-medium">{{ formatIdr(d.amount) }}</td>
              <td class="px-2 py-1">
                <span
                  class="inline-flex items-center px-1.5 py-px text-2xs font-semibold rounded"
                  :class="TREND_CLASS[d.trend]"
                  :title="`Bulan lalu: ${formatIdr(d.prev_amount)}`"
                >{{ TREND_ICON[d.trend] }}{{ TREND_LABEL[d.trend] }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </CardContent>
  </Card>
</template>
