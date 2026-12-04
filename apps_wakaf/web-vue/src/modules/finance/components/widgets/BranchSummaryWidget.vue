<script setup lang="ts">
import { AlertTriangle, ArrowDown, ArrowUp, Loader2 } from 'lucide-vue-next'
import { computed, shallowRef } from 'vue'

import Card from '@/shared/components/Card.vue'
import CardContent from '@/shared/components/CardContent.vue'
import CardHeader from '@/shared/components/CardHeader.vue'
import CardTitle from '@/shared/components/CardTitle.vue'
import { formatIdr, formatNumber } from '@/shared/utils/format'

export interface BranchSummaryItem {
  branch_code: string
  branch_name: string | null
  collection: number
  distribution: number
  balance: number
  authorization_pending: number
}

type SortKey = 'branch_code' | 'collection' | 'distribution' | 'balance' | 'authorization_pending'

const props = withDefaults(
  defineProps<{
    items: BranchSummaryItem[]
    loading?: boolean
    error?: boolean
    errorMessage?: string
  }>(),
  { loading: false, error: false },
)

const sortKey = shallowRef<SortKey>('branch_code')
const sortDesc = shallowRef(false)

const columns: { key: SortKey; label: string; numeric: boolean }[] = [
  { key: 'branch_code', label: 'Cabang', numeric: false },
  { key: 'collection', label: 'Penerimaan', numeric: true },
  { key: 'distribution', label: 'Penyaluran', numeric: true },
  { key: 'balance', label: 'Saldo Kas/Bank', numeric: true },
  { key: 'authorization_pending', label: 'Pending Otorisasi', numeric: true },
]

function toggleSort(key: SortKey) {
  if (sortKey.value === key) {
    sortDesc.value = !sortDesc.value
  } else {
    sortKey.value = key
    sortDesc.value = key !== 'branch_code'
  }
}

const sorted = computed(() => {
  const key = sortKey.value
  const dir = sortDesc.value ? -1 : 1
  return [...props.items].sort((a, b) => {
    const va = a[key]
    const vb = b[key]
    if (typeof va === 'number' && typeof vb === 'number') return (va - vb) * dir
    return String(va).localeCompare(String(vb)) * dir
  })
})

const totals = computed(() =>
  props.items.reduce(
    (acc, r) => ({
      collection: acc.collection + r.collection,
      distribution: acc.distribution + r.distribution,
      balance: acc.balance + r.balance,
      authorization_pending: acc.authorization_pending + r.authorization_pending,
    }),
    { collection: 0, distribution: 0, balance: 0, authorization_pending: 0 },
  ),
)
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle>Ringkasan per Cabang</CardTitle>
    </CardHeader>
    <CardContent>
      <div v-if="loading" class="flex items-center justify-center gap-2 py-8 text-sm text-muted">
        <Loader2 class="h-4 w-4 animate-spin" />
        Memuat ringkasan cabang...
      </div>
      <div v-else-if="error" class="flex flex-col items-center gap-1 px-4 py-8 text-center text-sm text-destructive">
        <AlertTriangle class="mb-1 h-5 w-5" />
        <span class="font-medium">Gagal memuat ringkasan cabang</span>
        <span v-if="errorMessage" class="text-xs text-muted">{{ errorMessage }}</span>
      </div>
      <div v-else-if="items.length === 0" class="py-8 text-center text-sm italic text-muted">
        Tidak ada data cabang.
      </div>
      <div v-else class="max-h-[28rem] overflow-auto">
        <table class="w-full text-sm">
          <thead class="sticky top-0 bg-surface">
            <tr class="border-b border-border">
              <th
                v-for="col in columns"
                :key="col.key"
                class="cursor-pointer select-none py-2 pr-3 font-medium text-muted"
                :class="col.numeric ? 'text-right' : 'text-left'"
                @click="toggleSort(col.key)"
              >
                <span class="inline-flex items-center gap-1">
                  {{ col.label }}
                  <template v-if="sortKey === col.key">
                    <ArrowDown v-if="sortDesc" class="h-3 w-3" />
                    <ArrowUp v-else class="h-3 w-3" />
                  </template>
                </span>
              </th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-for="row in sorted" :key="row.branch_code">
              <td class="py-2 pr-3">
                <div class="font-medium text-foreground">{{ row.branch_code }}</div>
                <div v-if="row.branch_name" class="text-xs text-muted">{{ row.branch_name }}</div>
              </td>
              <td class="py-2 pr-3 text-right tabular-nums">{{ formatIdr(row.collection) }}</td>
              <td class="py-2 pr-3 text-right tabular-nums">{{ formatIdr(row.distribution) }}</td>
              <td class="py-2 pr-3 text-right tabular-nums">{{ formatIdr(row.balance) }}</td>
              <td class="py-2 text-right tabular-nums">{{ formatNumber(row.authorization_pending) }}</td>
            </tr>
          </tbody>
          <tfoot>
            <tr class="border-t-2 border-border font-bold">
              <td class="pt-2 text-foreground">Total</td>
              <td class="pt-2 pr-3 text-right tabular-nums">{{ formatIdr(totals.collection) }}</td>
              <td class="pt-2 pr-3 text-right tabular-nums">{{ formatIdr(totals.distribution) }}</td>
              <td class="pt-2 pr-3 text-right tabular-nums">{{ formatIdr(totals.balance) }}</td>
              <td class="pt-2 text-right tabular-nums">{{ formatNumber(totals.authorization_pending) }}</td>
            </tr>
          </tfoot>
        </table>
      </div>
    </CardContent>
  </Card>
</template>
