<script setup lang="ts">
import { ArrowLeft, Printer } from 'lucide-vue-next'
import { onMounted, ref, shallowRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import { useToast } from '@/shared/composables/useToast'
import { dmy, dmyt } from '@/shared/utils/date'

interface ReceiptLine {
  line: number
  account_code: string | null
  account_name: string | null
  description: string | null
  amount: number
}

interface Receipt {
  transaction_no: string
  received_from: string | null
  paid_to: string | null
  ref_transaction_no: string | null
  amount: number
  amount_in_words: string
  organization_name: string
  printed_by: string | null
  printed_at: string
  paid_date: string
  description: string | null
  currency_symbol: string
  lines: ReceiptLine[]
  cash_amount: number
  total: number
}

const route = useRoute()
const router = useRouter()
const toast = useToast()

const receipt = ref<Receipt | null>(null)
const loading = shallowRef(true)
const errorMsg = shallowRef<string | null>(null)

const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0, maximumFractionDigits: 2 })
const fmt = (n: number) => idr.format(n)

async function load() {
  loading.value = true
  errorMsg.value = null
  try {
    receipt.value = await api.get<Receipt>(
      `/api/finance/transaction/cash-advance-settlement/${encodeURIComponent(String(route.params.id))}/receipt`,
    )
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data kwitansi'
    toast.error(errorMsg.value)
  } finally {
    loading.value = false
  }
}

function printPage() {
  window.print()
}

onMounted(load)
</script>

<template>
  <div>
    <div class="print:hidden flex items-center justify-between mb-4 gap-3">
      <Button variant="outline" @click="router.push({ name: 'finance-transactions-cash-advance-lpj' })">
        <ArrowLeft class="w-4 h-4 mr-1" aria-hidden="true" /> Kembali
      </Button>
      <Button v-if="receipt" data-guide="cash-advance-lpj-receipt.print" @click="printPage">
        <Printer class="w-4 h-4 mr-1" aria-hidden="true" /> Cetak Kwitansi
      </Button>
    </div>

    <div v-if="loading" class="p-8 text-center text-sm text-muted print:hidden">Memuat data...</div>
    <div v-else-if="errorMsg" class="p-4 text-sm text-red-600 dark:text-red-400 bg-red-50 dark:bg-red-500/15 rounded-lg print:hidden">{{ errorMsg }}</div>

    <div v-else-if="receipt" data-guide="cash-advance-lpj-receipt.receipt" class="bg-surface rounded-lg border border-border shadow-sm p-8 print:border-0 print:shadow-none print:p-0 max-w-3xl mx-auto text-sm">
      <div class="text-center mb-6">
        <p v-if="receipt.organization_name" class="text-sm font-semibold uppercase tracking-wide">{{ receipt.organization_name }}</p>
        <h1 class="text-xl font-bold uppercase tracking-widest">KWITANSI PENGEMBALIAN UANG MUKA</h1>
        <p class="text-xs text-muted mt-1">No. {{ receipt.transaction_no }}</p>
      </div>

      <div class="space-y-2 mb-4">
        <div class="flex gap-2"><span class="w-40 text-muted">Telah terima dari</span><span class="font-semibold">: {{ receipt.received_from || '—' }}</span></div>
        <div class="flex gap-2"><span class="w-40 text-muted">Diterima oleh</span><span>: {{ receipt.paid_to || '—' }}</span></div>
        <div class="flex gap-2"><span class="w-40 text-muted">Ref. penyerahan</span><span>: {{ receipt.ref_transaction_no || '—' }}</span></div>
        <div class="flex gap-2"><span class="w-40 text-muted">Nilai penyerahan</span><span>: {{ receipt.currency_symbol }} {{ fmt(receipt.amount) }}</span></div>
        <div class="flex gap-2"><span class="w-40 text-muted">Terbilang</span><span class="italic">: {{ receipt.amount_in_words }}</span></div>
        <div class="flex gap-2"><span class="w-40 text-muted">Tanggal</span><span>: {{ dmy(receipt.paid_date) }}</span></div>
        <div class="flex gap-2"><span class="w-40 text-muted">Keterangan</span><span>: {{ receipt.description || '—' }}</span></div>
      </div>

      <table class="data-table border border-border mb-4">
        <thead>
          <tr>
            <th class="w-10">No</th>
            <th>Kode Akun</th>
            <th>Keterangan</th>
            <th class="text-right">Jumlah</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="l in receipt.lines" :key="l.line">
            <td>{{ l.line }}</td>
            <td class="font-mono">{{ l.account_code }}</td>
            <td class="cell-text">{{ l.description || l.account_name || '—' }}</td>
            <td class="text-right font-mono">{{ fmt(l.amount) }}</td>
          </tr>
        </tbody>
        <tfoot>
          <tr>
            <td colspan="3" class="text-right">Dikembalikan ke kas</td>
            <td class="text-right font-mono">{{ fmt(receipt.cash_amount) }}</td>
          </tr>
          <tr class="font-semibold">
            <td colspan="3" class="text-right">Total</td>
            <td class="text-right font-mono">{{ receipt.currency_symbol }} {{ fmt(receipt.total) }}</td>
          </tr>
        </tfoot>
      </table>

      <p class="text-2xs text-muted">Dicetak oleh {{ receipt.printed_by || '—' }} · {{ dmyt(receipt.printed_at) }}</p>
    </div>
  </div>
</template>
