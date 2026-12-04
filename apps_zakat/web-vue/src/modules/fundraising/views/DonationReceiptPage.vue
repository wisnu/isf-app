<script setup lang="ts">
import { ArrowLeft, Printer } from 'lucide-vue-next'
import { onMounted, ref, shallowRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import Button from '@/shared/components/Button.vue'
import { api, ApiError } from '@/shared/api/client'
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
  donor_no: string | null
  address_lines: string[]
  amount: number
  amount_in_words: string
  organization_name: string
  printed_by: string | null
  printed_at: string
  paid_date: string
  description: string | null
  currency_symbol: string
  auth_status: string
  cash_account: { name: string | null; code: string | null }
  lines: ReceiptLine[]
  total: number
}

const route = useRoute()
const router = useRouter()
const toast = useToast()

const receipt = ref<Receipt | null>(null)
const loading = shallowRef(true)
const errorMsg = shallowRef<string | null>(null)

const idr = new Intl.NumberFormat('id-ID')
const fmt = (n: number) => idr.format(n)

async function load() {
  loading.value = true
  errorMsg.value = null
  try {
    receipt.value = await api.get<Receipt>(`/api/fundraising/donation-confirm/${route.params.id}/receipt`)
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
    <!-- Toolbar layar — disembunyikan saat cetak -->
    <div class="print:hidden flex items-center justify-between mb-4 gap-3">
      <Button variant="outline" @click="router.push({ name: 'fundraising-donation-confirm' })">
        <ArrowLeft class="w-4 h-4 mr-1" /> Kembali
      </Button>
      <Button v-if="receipt" @click="printPage">
        <Printer class="w-4 h-4 mr-1" /> Cetak Kwitansi
      </Button>
    </div>

    <div v-if="loading" class="p-8 text-center text-sm text-muted print:hidden">Memuat data...</div>
    <div v-else-if="errorMsg" class="p-4 text-sm text-red-600 dark:text-red-400 bg-red-50 dark:bg-red-500/15 rounded-lg print:hidden">{{ errorMsg }}</div>

    <div v-else-if="receipt" class="bg-surface rounded-lg border border-border shadow-sm p-8 print:border-0 print:shadow-none print:p-0 max-w-3xl mx-auto text-sm">
      <div class="text-center mb-6">
        <p v-if="receipt.organization_name" class="text-sm font-semibold uppercase tracking-wide">{{ receipt.organization_name }}</p>
        <h1 class="text-xl font-bold uppercase tracking-widest">KWITANSI</h1>
        <p class="text-xs text-muted mt-1">
          No. {{ receipt.transaction_no }}
          <span v-if="receipt.auth_status !== 'T'" class="ml-2 font-semibold text-amber-600 dark:text-amber-400">(Belum diotorisasi)</span>
        </p>
      </div>

      <div class="space-y-2 mb-4">
        <div class="flex gap-2"><span class="w-36 text-muted">Telah terima dari</span><span class="font-semibold">: {{ receipt.received_from || '—' }}</span></div>
        <div v-if="receipt.address_lines.some((l) => l)" class="flex gap-2">
          <span class="w-36 text-muted">Alamat</span>
          <span>: <template v-for="(l, i) in receipt.address_lines" :key="i"><span v-if="l">{{ l }}<br v-if="i < receipt.address_lines.length - 1 && receipt.address_lines[i + 1]" /></span></template></span>
        </div>
        <div class="flex gap-2"><span class="w-36 text-muted">Terbilang</span><span class="italic">: {{ receipt.amount_in_words }}</span></div>
        <div class="flex gap-2"><span class="w-36 text-muted">Tanggal bayar</span><span>: {{ dmy(receipt.paid_date) }}</span></div>
        <div class="flex gap-2"><span class="w-36 text-muted">Kas / Bank</span><span>: {{ receipt.cash_account.name || '—' }} {{ receipt.cash_account.code ? `(${receipt.cash_account.code})` : '' }}</span></div>
        <div class="flex gap-2"><span class="w-36 text-muted">Keterangan</span><span>: {{ receipt.description || '—' }}</span></div>
      </div>

      <table class="w-full border border-border text-xs mb-4">
        <thead class="bg-muted/30">
          <tr>
            <th class="px-2 py-1 text-left w-10">No</th>
            <th class="px-2 py-1 text-left">Kode Akun</th>
            <th class="px-2 py-1 text-left">Keterangan</th>
            <th class="px-2 py-1 text-right">Jumlah</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-border">
          <tr v-for="l in receipt.lines" :key="l.line">
            <td class="px-2 py-1">{{ l.line }}</td>
            <td class="px-2 py-1 font-mono">{{ l.account_code }}</td>
            <td class="px-2 py-1">{{ l.description || l.account_name || '—' }}</td>
            <td class="px-2 py-1 text-right font-mono">{{ fmt(l.amount) }}</td>
          </tr>
        </tbody>
        <tfoot>
          <tr class="font-semibold border-t border-border">
            <td colspan="3" class="px-2 py-1 text-right">Total</td>
            <td class="px-2 py-1 text-right font-mono">{{ receipt.currency_symbol }} {{ fmt(receipt.total) }}</td>
          </tr>
        </tfoot>
      </table>

      <p class="text-2xs text-muted">Dicetak oleh {{ receipt.printed_by || '—' }} · {{ dmyt(receipt.printed_at) }}</p>
    </div>
  </div>
</template>
