<script setup lang="ts">
import { ArrowLeft, Pencil, RefreshCw, Trash2 } from 'lucide-vue-next'
import { computed, ref, shallowRef } from 'vue'
import { useRouter } from 'vue-router'

import ItemDrawer from '@/modules/finance/components/general-transaction/ItemDrawer.vue'
import { ITEM_BADGES, ITEM_LABELS } from '@/modules/finance/components/general-transaction/constants'
import type { AnyItem, ItemType } from '@/modules/finance/components/general-transaction/types'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import { api } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { todayIso } from '@/shared/utils/date'

// ── State: Header form ─────────────────────────────────────────────────────────
const router = useRouter()
const toast = useToast()
const today = todayIso()

const saving = shallowRef(false)
const formError = shallowRef<string | null>(null)
const formDate = shallowRef(today)
const formDescription = shallowRef('')
const formReferenceNo = shallowRef('')
const formItems = ref<AnyItem[]>([])

// ── State: Drawer (isi form item ada di ItemDrawer; indeks edit dimiliki di sini) ──
const drawerOpen = shallowRef(false)
const drawerType = shallowRef<ItemType | null>(null)
const drawerEditIdx = shallowRef<number | null>(null)
const drawerItem = computed(() =>
  drawerEditIdx.value === null ? null : formItems.value[drawerEditIdx.value] ?? null
)

// ── Computed ──────────────────────────────────────────────────────────────────
const totalDebet = computed(() =>
  formItems.value.filter(i => i.mutation_type === 'D').reduce((s, i) => s + (i.amount ?? 0), 0)
)
const totalKredit = computed(() =>
  formItems.value.filter(i => i.mutation_type === 'C').reduce((s, i) => s + (i.amount ?? 0), 0)
)
const isBalanced = computed(() =>
  formItems.value.length >= 2 && Math.abs(totalDebet.value - totalKredit.value) < 0.01
)

// ── Drawer control ────────────────────────────────────────────────────────────
function openDrawer(type: ItemType, editIdx: number | null = null) {
  drawerType.value = type
  drawerEditIdx.value = editIdx
  drawerOpen.value = true
}

function closeDrawer() {
  drawerOpen.value = false
  drawerType.value = null
  drawerEditIdx.value = null
}

function onItemSaved(item: AnyItem) {
  if (drawerEditIdx.value !== null) formItems.value[drawerEditIdx.value] = item
  else formItems.value.push(item)
  closeDrawer()
}

function removeItem(idx: number) {
  formItems.value.splice(idx, 1)
}

function itemRef(item: AnyItem): string {
  if (item.item_type === 'G') return `${item.account_code} — ${item.account_name}`
  if (item.item_type === 'B') return `${item.account_no} — ${item.account_name}`
  if (item.item_type === 'C') return `${item.product_account_no} — ${item.product_name}`
  if (item.item_type === 'D') return `${item.dist_account_no} — ${item.dist_account_name}`
  return '—'
}

// ── Reset Detail ──────────────────────────────────────────────────────────────
function resetDetail() {
  formItems.value = []
}

// ── Submit ────────────────────────────────────────────────────────────────────
async function submitForm() {
  formError.value = null
  if (!formDescription.value.trim()) { formError.value = 'Deskripsi transaksi wajib diisi'; return }
  if (formItems.value.length < 2) { formError.value = 'Minimal 2 item mutasi'; return }
  if (!isBalanced.value) {
    formError.value = `Jurnal belum balance: Debet ${totalDebet.value.toLocaleString('id')} ≠ Kredit ${totalKredit.value.toLocaleString('id')}`
    return
  }

  saving.value = true
  try {
    await api.post('/api/finance/transaction/general/', {
      actual_date: formDate.value,
      description: formDescription.value.trim(),
      reference_no: formReferenceNo.value.trim(),
      items: formItems.value,
    })
    toast.success('Transaksi umum berhasil disubmit untuk otorisasi')
    router.push({ name: 'finance-transactions-general' })
  } catch (e: unknown) {
    const msg = (e as { message?: string })?.message ?? 'Gagal menyimpan transaksi'
    formError.value = msg
    toast.error(msg)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="p-3 sm:p-4 space-y-3">
    <!-- Back button -->
    <div class="flex items-center gap-2">
      <button
        class="flex items-center gap-1 rounded px-2 py-1 text-xs text-muted hover:bg-surface-muted hover:text-foreground"
        @click="router.push({ name: 'finance-transactions-general' })"
      >
        <ArrowLeft class="h-3.5 w-3.5" />
        Kembali
      </button>
    </div>

    <Alert v-if="formError" variant="destructive">{{ formError }}</Alert>

    <!-- Split layout -->
    <div class="flex flex-col gap-3 lg:flex-row lg:items-start">

      <!-- LEFT: sticky header + summary -->
      <div class="w-full space-y-3 lg:w-[340px] lg:flex-shrink-0 lg:sticky lg:top-[64px]">

        <!-- Header form card -->
        <div class="rounded-lg border border-border bg-surface overflow-hidden">
          <!-- Card header bar -->
          <div class="flex items-center justify-between bg-slate-800 px-4 py-2">
            <h2 class="font-bold text-xs tracking-widest text-white uppercase">Header Transaksi</h2>
            <span class="bg-slate-600 text-white text-xs px-2 py-0.5 rounded">DRAFT</span>
          </div>
          <!-- Card body -->
          <div class="p-4 space-y-3">
            <div>
              <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Tanggal Transaksi</label>
              <DateField v-model="formDate" />
            </div>
            <div>
              <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
                Keterangan Transaksi <span class="text-red-500">*</span>
              </label>
              <textarea
                v-model="formDescription"
                placeholder="Keterangan transaksi..."
                rows="3"
                class="w-full rounded-md border border-border-strong bg-surface px-3 py-2 text-sm text-foreground placeholder:text-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary resize-y min-h-[72px]"
              />
            </div>
            <div>
              <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">No. Referensi / Cek / Kwitansi</label>
              <Input
                v-model="formReferenceNo"
                placeholder="Opsional"
              />
            </div>
          </div>
        </div>

        <!-- Summary card + save -->
        <div class="rounded-lg border border-border bg-surface overflow-hidden">
          <!-- Card header bar -->
          <div class="flex items-center justify-between bg-slate-700 px-4 py-2">
            <h2 class="font-bold text-xs tracking-widest text-white uppercase">Ringkasan</h2>
            <span
              class="text-xs px-2 py-0.5 rounded font-semibold"
              :class="isBalanced && formItems.length ? 'bg-emerald-500 text-white' : 'bg-red-500 text-white'"
            >
              {{ isBalanced && formItems.length ? '• Balance' : '• Belum Balance' }}
            </span>
          </div>
          <!-- Card body -->
          <div class="p-4 space-y-3">
            <div class="grid grid-cols-2 gap-2">
              <div class="rounded-lg border border-border bg-surface-muted p-3">
                <div class="text-xs text-muted">Total Debet</div>
                <div class="mt-0.5 font-mono text-sm font-bold text-emerald-700 dark:text-emerald-300">
                  {{ totalDebet.toLocaleString('id-ID') }}
                </div>
              </div>
              <div class="rounded-lg border border-border bg-surface-muted p-3">
                <div class="text-xs text-muted">Total Kredit</div>
                <div class="mt-0.5 font-mono text-sm font-bold text-red-600 dark:text-red-400">
                  {{ totalKredit.toLocaleString('id-ID') }}
                </div>
              </div>
              <div class="rounded-lg border border-border bg-surface-muted p-3">
                <div class="text-xs text-muted">Selisih</div>
                <div class="mt-0.5 font-mono text-sm font-bold text-foreground">
                  {{ Math.abs(totalDebet - totalKredit).toLocaleString('id-ID') }}
                </div>
              </div>
              <div
                class="rounded-lg border p-3"
                :class="isBalanced && formItems.length ? 'bg-green-50 border-green-200 dark:border-green-500/30 dark:bg-green-900/20' : 'bg-surface-muted border-border'"
              >
                <div class="text-xs text-muted">Status</div>
                <div
                  class="mt-0.5 text-sm font-bold"
                  :class="isBalanced && formItems.length ? 'text-green-700 dark:text-green-300' : 'text-subtle'"
                >
                  {{ isBalanced && formItems.length ? '✓ Balance' : formItems.length ? '✗ Belum Balance' : '—' }}
                </div>
              </div>
            </div>

            <div class="flex gap-2 pt-1">
              <button
                class="flex-1 border-2 border-border-strong text-secondary font-semibold hover:bg-surface-muted px-4 py-2 rounded text-sm"
                @click="router.push({ name: 'finance-transactions-general' })"
              >
                Batal
              </button>
              <button
                class="flex-1 bg-emerald-600 hover:bg-emerald-700 text-white font-bold px-6 py-2 rounded text-sm shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
                :disabled="saving || !isBalanced || formItems.length < 2"
                @click="submitForm"
              >
                {{ saving ? 'Menyimpan...' : 'Simpan Transaksi' }}
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- RIGHT: detail table -->
      <div class="min-w-0 flex-1 space-y-0 rounded-lg border border-border overflow-hidden">
        <!-- Detail Transaksi header bar -->
        <div class="flex items-center justify-between bg-slate-800 px-4 py-2">
          <h2 class="font-bold text-xs tracking-widest text-white uppercase">Detail Transaksi</h2>
          <span class="bg-slate-600 text-white text-xs px-2 py-0.5 rounded">
            {{ formItems.length }} item
          </span>
        </div>
        <!-- Toolbar: add buttons -->
        <div class="flex flex-wrap items-center gap-2 border-b border-border bg-surface-muted px-3 py-2 dark:bg-surface-muted/50">
          <Button size="sm" variant="outline" @click="openDrawer('B')">+ Kas / Bank</Button>
          <Button size="sm" variant="outline" @click="openDrawer('D')">+ Penyaluran Dana</Button>
          <Button size="sm" variant="outline" @click="openDrawer('C')">+ Penghimpunan Dana</Button>
          <Button size="sm" variant="outline" @click="openDrawer('G')">+ GL Accounting</Button>
          <div class="ml-auto">
            <button
              v-if="formItems.length > 0"
              class="flex items-center gap-1.5 border border-red-300 dark:border-red-500/30 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 text-xs px-3 py-1.5 rounded"
              @click="resetDetail"
            >
              <RefreshCw class="h-3 w-3" />
              Reset Detail
            </button>
          </div>
        </div>

        <!-- Items table -->
        <div class="overflow-x-auto">
          <table class="w-full text-xs">
            <thead class="border-b border-border bg-surface-muted text-xs font-semibold uppercase tracking-wide text-muted dark:bg-surface-muted/50">
              <tr>
                <th class="px-3 py-1.5 text-left">Jenis</th>
                <th class="px-3 py-1.5 text-left">Referensi</th>
                <th class="px-3 py-1.5 text-center w-28">Mutasi</th>
                <th class="px-3 py-1.5 text-right w-36">Jumlah (IDR)</th>
                <th class="px-3 py-1.5 text-left">Keterangan</th>
                <th class="px-3 py-1.5 w-16"></th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="formItems.length === 0">
                <td colspan="6" class="px-3 py-6 text-center text-xs text-subtle">
                  Belum ada item — klik tombol tambah di atas
                </td>
              </tr>
              <tr v-for="(item, idx) in formItems" :key="idx" class="border-t border-border hover:bg-indigo-50/40 even:bg-surface-muted/50">
                <td class="px-3 py-1.5">
                  <span :class="['rounded-full px-2 py-0.5 text-2xs font-bold', ITEM_BADGES[item.item_type]]">
                    {{ ITEM_LABELS[item.item_type] }}
                  </span>
                </td>
                <td class="px-3 py-1.5 max-w-[200px] truncate text-secondary" :title="itemRef(item)">
                  {{ itemRef(item) }}
                </td>
                <td class="px-3 py-1.5 text-center">
                  <span
                    class="font-semibold text-2xs"
                    :class="item.mutation_type === 'D' ? 'text-emerald-700 dark:text-emerald-300' : 'text-red-600 dark:text-red-400'"
                  >
                    {{ item.mutation_type === 'D' ? 'Debet' : 'Kredit' }}
                  </span>
                  <span v-if="item.valuta !== 'IDR'" class="ml-1 rounded bg-surface-muted px-1 text-2xs text-muted">
                    {{ item.valuta }}
                  </span>
                </td>
                <td class="px-3 py-1.5 text-right font-mono font-semibold text-foreground">
                  {{ (item.amount ?? 0).toLocaleString('id-ID') }}
                </td>
                <td class="px-3 py-1.5 max-w-[120px] truncate text-muted">{{ item.description || '—' }}</td>
                <td class="px-3 py-1.5 text-center">
                  <div class="flex justify-center gap-1">
                    <button aria-label="Edit"
                      class="rounded p-1.5 text-indigo-500 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 hover:text-indigo-700 dark:hover:text-indigo-300"
                      title="Edit"
                      @click="openDrawer(item.item_type as 'G'|'B'|'C'|'D', idx)"
                    >
                      <Pencil aria-hidden="true" class="h-4 w-4" />
                    </button>
                    <button aria-label="Hapus"
                      class="rounded p-1.5 text-red-500 hover:bg-red-50 dark:hover:bg-red-500/15 hover:text-red-700 dark:hover:text-red-300"
                      title="Hapus"
                      @click="removeItem(idx)"
                    >
                      <Trash2 aria-hidden="true" class="h-4 w-4" />
                    </button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <ItemDrawer
      :open="drawerOpen"
      :type="drawerType"
      :item="drawerItem"
      @save="onItemSaved"
      @close="closeDrawer"
    />
  </div>
</template>
