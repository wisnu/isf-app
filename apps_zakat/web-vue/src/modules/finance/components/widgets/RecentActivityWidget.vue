<script setup lang="ts">
import Card from '@/shared/components/Card.vue'
import CardContent from '@/shared/components/CardContent.vue'
import CardDescription from '@/shared/components/CardDescription.vue'
import CardHeader from '@/shared/components/CardHeader.vue'
import CardTitle from '@/shared/components/CardTitle.vue'
import { dmy } from '@/shared/utils/date'
import { formatIdr } from '@/shared/utils/format'

interface Transaction {
  id: string
  date: string
  type: string
  channel: string
  amount: number
  donor: string
}

defineProps<{ items: Transaction[] }>()
</script>

<template>
  <Card class="h-full max-lg:min-w-0">
    <CardHeader>
      <CardTitle>Transaksi Terbaru</CardTitle>
      <CardDescription>10 transaksi terakhir</CardDescription>
    </CardHeader>
    <CardContent class="p-0">
      <div class="overflow-x-auto max-lg:max-w-full">
        <table class="data-table">
          <thead>
            <tr>
              <th>Tanggal</th>
              <th>Jenis</th>
              <th class="max-md:hidden">Channel</th>
              <th>Donatur</th>
              <th class="text-right">Nominal</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="tx in items"
              :key="tx.id"
            >
              <td class="text-muted tabular-nums whitespace-nowrap">
                {{ dmy(tx.date) }}
              </td>
              <td class="whitespace-nowrap">{{ tx.type }}</td>
              <td class="max-md:hidden text-muted whitespace-nowrap">
                {{ tx.channel }}
              </td>
              <td class="truncate max-w-[180px]">{{ tx.donor }}</td>
              <td class="text-right font-medium tabular-nums whitespace-nowrap">
                {{ formatIdr(tx.amount) }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </CardContent>
  </Card>
</template>
