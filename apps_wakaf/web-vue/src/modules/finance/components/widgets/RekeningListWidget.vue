<script setup lang="ts">
import { computed } from 'vue'
import { AlertTriangle, Loader2 } from 'lucide-vue-next'
import Card from '@/shared/components/Card.vue'
import CardHeader from '@/shared/components/CardHeader.vue'
import CardTitle from '@/shared/components/CardTitle.vue'
import CardContent from '@/shared/components/CardContent.vue'

interface RekeningItem {
  account_no: string
  account_name: string
  account_type: string
  bank_name: string | null
  balance: number
}

const props = withDefaults(
  defineProps<{
    items: RekeningItem[]
    loading?: boolean
    error?: boolean
    errorMessage?: string
  }>(),
  {
    loading: false,
    error: false,
  },
)

function typeBadgeClass(type: string): string {
  if (type === 'Bank') return 'bg-blue-100 dark:bg-blue-500/20 text-blue-700 dark:text-blue-300'
  if (type === 'Kas Besar') return 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'
  if (type === 'Kas Kecil') return 'bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300'
  return 'bg-surface-muted text-secondary'
}

function formatIdr(v: number): string {
  return new Intl.NumberFormat('id-ID', {
    style: 'currency',
    currency: 'IDR',
    maximumFractionDigits: 0,
  }).format(v)
}

const totalSaldo = computed(() =>
  props.items.reduce((sum, r) => sum + r.balance, 0),
)
</script>

<template>
  <Card class="max-lg:min-w-0">
    <CardHeader>
      <CardTitle>Saldo Kas/Bank</CardTitle>
    </CardHeader>
    <CardContent>
      <div v-if="loading" class="flex items-center justify-center gap-2 text-muted text-sm py-8">
        <Loader2 class="w-4 h-4 animate-spin" />
        Memuat account...
      </div>
      <div v-else-if="error" class="flex flex-col items-center gap-1 text-destructive text-sm py-8 text-center px-4">
        <AlertTriangle class="w-5 h-5 mb-1" />
        <span class="font-medium">Gagal memuat account</span>
        <span v-if="errorMessage" class="text-xs text-muted">{{ errorMessage }}</span>
      </div>
      <div v-else-if="items.length === 0" class="text-sm text-muted text-center py-8 italic">
        Tidak ada account aktif.
      </div>
      <div v-else class="overflow-x-auto max-lg:max-w-full">
        <table class="w-full text-sm">
          <tbody class="divide-y divide-border">
            <tr v-for="item in items" :key="item.account_no">
              <td class="py-2 pr-3">
                <div class="font-medium text-foreground truncate">{{ item.account_name }}</div>
                <div v-if="item.bank_name" class="text-xs text-muted">{{ item.bank_name }}</div>
              </td>
              <td class="py-2 pr-3">
                <span
                  class="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium"
                  :class="typeBadgeClass(item.account_type)"
                >
                  {{ item.account_type }}
                </span>
              </td>
              <td class="py-2 text-right tabular-nums font-medium">{{ formatIdr(item.balance) }}</td>
            </tr>
          </tbody>
          <tfoot>
            <tr class="border-t-2 border-border">
              <td class="pt-2 font-bold text-foreground">Total</td>
              <td></td>
              <td class="pt-2 text-right tabular-nums font-bold">{{ formatIdr(totalSaldo) }}</td>
            </tr>
          </tfoot>
        </table>
      </div>
    </CardContent>
  </Card>
</template>
