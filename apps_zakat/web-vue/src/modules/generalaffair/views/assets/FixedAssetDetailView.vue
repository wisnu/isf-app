<script setup lang="ts">
import { ArrowLeft, Pencil } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'

interface DeprHistoryItem {
  transaction_item_id: number
  depr_periode: string
  depr_sequence: number
  depr_cost_account: string
  depr_account: string
  description: string | null
  amount: number
  transaction_no: string | null
}

const route = useRoute()
const router = useRouter()
const toast = useToast()
const { canEdit } = usePermission('generalaffair.asset.list')

const assetId = computed(() => Number(route.params.id))
const activeTab = shallowRef<'data' | 'depreciation'>('data')
const loading = shallowRef(false)
const asset = ref<Record<string, any> | null>(null)

const FUND_LABELS: Record<number, string> = {
  1: 'Zakat',
  2: 'Infaq Terikat',
  3: 'Infaq Tidak Terikat',
  4: 'Wakaf',
}
const RETIRE_LABELS: Record<string, string> = {
  '1': 'Dijual',
  '2': 'Dihibahkan',
  '3': 'Rusak',
  '4': 'Hilang',
}

const fmtIdr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0, maximumFractionDigits: 2 })
const rp = (n: unknown) => 'Rp ' + fmtIdr.format(Number(n) || 0)

const history = computed<DeprHistoryItem[]>(() => asset.value?.depreciation_history ?? [])

async function loadDetail() {
  loading.value = true
  try {
    asset.value = await api.get<Record<string, any>>(`/api/generalaffair/assets/${assetId.value}`)
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Aset tidak ditemukan')
    router.push({ name: 'generalaffair-asset-list' })
  } finally {
    loading.value = false
  }
}

onMounted(loadDetail)
</script>

<template>
  <div class="p-3 sm:p-4 space-y-3">
    <div class="flex items-center justify-between gap-2">
      <button
        type="button"
        class="flex items-center gap-1 rounded px-2 py-1 text-xs text-muted hover:bg-surface-muted hover:text-foreground"
        @click="router.push({ name: 'generalaffair-asset-list' })"
      >
        <ArrowLeft class="h-3.5 w-3.5" aria-hidden="true" /> Kembali
      </button>

      <Button
        v-if="canEdit && asset"
        size="sm"
        @click="router.push({ name: 'generalaffair-asset-edit', params: { id: assetId } })"
      >
        <Pencil class="h-3.5 w-3.5 mr-1" aria-hidden="true" /> Ubah Asset
      </Button>
    </div>

    <div v-if="loading" class="rounded-lg border border-border bg-surface p-8 text-center text-xs text-muted">
      Memuat detail aset...
    </div>

    <template v-else-if="asset">
      <!-- Tabs -->
      <div class="flex gap-1 border-b border-border">
        <button
          type="button"
          class="px-4 py-2 text-xs font-semibold border-b-2 transition-colors"
          :class="activeTab === 'data' ? 'border-primary text-primary' : 'border-transparent text-muted hover:text-foreground'"
          @click="activeTab = 'data'"
        >
          Data Aset
        </button>
        <button
          type="button"
          class="px-4 py-2 text-xs font-semibold border-b-2 transition-colors"
          :class="activeTab === 'depreciation' ? 'border-primary text-primary' : 'border-transparent text-muted hover:text-foreground'"
          @click="activeTab = 'depreciation'"
        >
          Info Penyusutan ({{ history.length }})
        </button>
      </div>

      <!-- Tab 1: Data -->
      <div v-if="activeTab === 'data'" class="space-y-3">
        <div class="rounded-lg border border-border bg-surface p-4">
          <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 text-xs">
            <div>
              <p class="text-muted mb-0.5">Nomor Register</p>
              <p class="font-mono font-semibold text-foreground">{{ asset.register_number }}</p>
            </div>
            <div>
              <p class="text-muted mb-0.5">Nama Asset</p>
              <p class="font-semibold text-foreground">{{ asset.name }}</p>
            </div>
            <div>
              <p class="text-muted mb-0.5">Jenis Asset</p>
              <p class="font-medium text-foreground">{{ asset.asset_type_name || '—' }}</p>
            </div>
            <div>
              <p class="text-muted mb-0.5">Kategori</p>
              <p class="font-medium text-foreground">
                {{ asset.category === 'K' ? 'Aset Kelolaan' : 'Aset Tetap' }}
                <span v-if="asset.category === 'K' && asset.fund_entity" class="text-muted">
                  ({{ FUND_LABELS[asset.fund_entity] ?? asset.fund_entity }})
                </span>
              </p>
            </div>
            <div>
              <p class="text-muted mb-0.5">Model / Merk</p>
              <p class="font-medium text-foreground">{{ asset.model || '—' }}</p>
            </div>
            <div>
              <p class="text-muted mb-0.5">Cabang</p>
              <p class="font-medium text-foreground">{{ asset.branch_name || asset.branch_code }}</p>
            </div>
            <div>
              <p class="text-muted mb-0.5">Tgl Perolehan</p>
              <p class="font-medium text-foreground">{{ dmy(asset.register_date) }}</p>
            </div>
            <div>
              <p class="text-muted mb-0.5">Nilai Perolehan</p>
              <p class="font-semibold text-foreground tabular-nums">{{ rp(asset.init_value) }}</p>
            </div>
            <div>
              <p class="text-muted mb-0.5">Nilai Buku</p>
              <p class="font-bold text-foreground tabular-nums">{{ rp(asset.book_value) }}</p>
            </div>
            <div>
              <p class="text-muted mb-0.5">Status Asuransi</p>
              <p class="font-medium text-foreground">
                {{ asset.is_insured === 'T' ? `Berasuransi (Jatuh Tempo: ${dmy(asset.insurance_due_date)})` : 'Tidak Berasuransi' }}
              </p>
            </div>
            <div v-if="asset.parent_type_code === '03'">
              <p class="text-muted mb-0.5">Tgl Perpanjangan STNK</p>
              <p class="font-medium text-foreground">{{ asset.stnk_due_date ? dmy(asset.stnk_due_date) : '—' }}</p>
            </div>
            <div>
              <p class="text-muted mb-0.5">Status Aset</p>
              <span
                class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold"
                :class="asset.status === '1'
                  ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300'
                  : 'bg-red-100 text-red-700 dark:bg-red-500/20 dark:text-red-300'"
              >
                {{ asset.status === '1' ? 'Tersedia' : 'Dihapuskan' }}
              </span>
            </div>
            <div class="sm:col-span-2 lg:col-span-3">
              <p class="text-muted mb-0.5">Deskripsi</p>
              <p class="text-foreground">{{ asset.description || '—' }}</p>
            </div>
          </div>
        </div>

        <div v-if="asset.status === '2'" class="rounded-lg border border-border bg-surface p-4">
          <p class="text-xs font-semibold text-muted uppercase tracking-wide mb-3">Informasi Penghapusan</p>
          <div class="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
            <div>
              <p class="text-muted mb-0.5">Tanggal Penghapusan</p>
              <p class="font-medium text-foreground">{{ dmy(asset.retire_date) }}</p>
            </div>
            <div>
              <p class="text-muted mb-0.5">Alasan Penghapusan</p>
              <p class="font-medium text-foreground">{{ RETIRE_LABELS[asset.retire_reason] ?? asset.retire_reason }}</p>
            </div>
            <div>
              <p class="text-muted mb-0.5">Keterangan</p>
              <p class="text-foreground">{{ asset.retire_description || '—' }}</p>
            </div>
          </div>
        </div>
      </div>

      <!-- Tab 2: Info Penyusutan -->
      <div v-else class="space-y-3">
        <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div class="rounded-lg border border-border bg-surface p-3">
            <p class="text-2xs text-muted uppercase">Tgl Proses Terakhir</p>
            <p class="mt-1 text-sm font-semibold text-foreground">
              {{ asset.last_depr_date ? dmy(asset.last_depr_date) : '—' }}
            </p>
          </div>
          <div class="rounded-lg border border-border bg-surface p-3">
            <p class="text-2xs text-muted uppercase">Tgl Proses Berikut</p>
            <p class="mt-1 text-sm font-semibold text-foreground">
              {{ asset.next_depr_date ? dmy(asset.next_depr_date) : '—' }}
            </p>
          </div>
          <div class="rounded-lg border border-border bg-surface p-3">
            <p class="text-2xs text-muted uppercase">Jumlah Proses</p>
            <p class="mt-1 text-sm font-semibold text-foreground tabular-nums">
              {{ asset.depreciation_sequence }} / {{ asset.depreciation_months }} bln
            </p>
          </div>
          <div class="rounded-lg border border-border bg-surface p-3">
            <p class="text-2xs text-muted uppercase">Akumulasi Penyusutan</p>
            <p class="mt-1 text-sm font-bold text-foreground tabular-nums">{{ rp(asset.depreciation_accum_value) }}</p>
          </div>
        </div>

        <div class="rounded-xl border border-border bg-surface overflow-hidden">
          <div class="overflow-x-auto">
            <table class="w-full text-sm">
              <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border bg-surface-muted">
                <tr>
                  <th class="px-4 py-2 text-left font-medium">Periode</th>
                  <th class="px-4 py-2 text-center font-medium">Ke-</th>
                  <th class="px-4 py-2 text-left font-medium">No. Transaksi</th>
                  <th class="px-4 py-2 text-left font-medium">Keterangan</th>
                  <th class="px-4 py-2 text-right font-medium">Nominal Penyusutan</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-border">
                <tr v-if="!history.length">
                  <td colspan="5" class="px-4 py-8 text-center text-muted text-xs italic">
                    Belum ada riwayat penyusutan untuk aset ini.
                  </td>
                </tr>
                <tr v-for="h in history" :key="h.transaction_item_id" class="hover:bg-surface-muted/60 transition-colors">
                  <td class="px-4 py-1 text-xs whitespace-nowrap">{{ dmy(h.depr_periode) }}</td>
                  <td class="px-4 py-1 text-xs text-center tabular-nums">{{ h.depr_sequence }}</td>
                  <td class="px-4 py-1 text-xs font-mono text-secondary">{{ h.transaction_no || '—' }}</td>
                  <td class="px-4 py-1 text-xs text-foreground">{{ h.description || '—' }}</td>
                  <td class="px-4 py-1 text-xs text-right font-semibold tabular-nums">{{ rp(h.amount) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>
