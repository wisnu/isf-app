<script setup lang="ts">
import { ArrowLeft, Trash2 } from 'lucide-vue-next'
import { onMounted, onUnmounted, ref, shallowRef, computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'

import Alert from '@/shared/components/Alert.vue'
import AmountInput from '@/shared/components/AmountInput.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import Select from '@/shared/components/Select.vue'
import { api } from '@/shared/api/client'
import { useAuthStore } from '@/app/stores/auth.store'
import { useToast } from '@/shared/composables/useToast'
import { todayIso } from '@/shared/utils/date'

interface RekeningOption {
  account_no: string
  account_name: string
  cash_code: string | null
  product_id: number | null
  account_interface: string | null
}

interface ProductOption {
  product_id: number
  product_name: string
  fund_category: string
  account_no: string
  fund_entity: number
}

interface AshnafOption {
  code: string
  name: string
}

interface FundAccountOption {
  account_no: string
  account_name: string
}

interface ItemRow {
  _id: number
  product_id: number | null
  product_name: string
  account_no: string
  fund_entity: number
  ashnaf: string
  amount: number | null
  description: string
  dist_item_account: string | null
  distribution_category: string | null
}

const router = useRouter()
const route = useRoute()
const toast = useToast()
const auth = useAuthStore()

const editId = computed(() => {
  const p = route.params.id
  return p ? Number(p) : null
})
const isEditMode = computed(() => editId.value !== null)

// ── Form header ──────────────────────────────────────────────────────────────
const actualDate = shallowRef(todayIso())
const referenceNo = shallowRef('')
const description = shallowRef('')
const paidTo = shallowRef('')
const receivedFrom = shallowRef(auth.user?.username ?? '')
const paymentType = shallowRef<'B' | 'C' | 'K' | 'A'>('B')
const paymentAccountNo = shallowRef<string | null>(null)
const fundAccountNo = shallowRef<string | null>(null)
const productBranchCode = shallowRef('001')
const rate = shallowRef(1.0)
const currencyCode = shallowRef('IDR')

// ── Items ────────────────────────────────────────────────────────────────────
let _idCtr = 1
const items = ref<ItemRow[]>([])

const totalAmount = computed(() => items.value.reduce((s, i) => s + (i.amount ?? 0), 0))
const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0 })
const fmt = (n: number) => idr.format(n)

// ── Lookup data ───────────────────────────────────────────────────────────────
const rekeningOptions = ref<RekeningOption[]>([])
const productOptions = ref<ProductOption[]>([])
const ashnafOptions = ref<AshnafOption[]>([])
const fundAccountOptions = ref<FundAccountOption[]>([])

// Limit info
const nilaiLimit = shallowRef<number>(0)
const hasLimit = shallowRef<boolean>(false)
const limitLoading = shallowRef<boolean>(false)

const willBypass = computed(
  () => hasLimit.value && totalAmount.value > 0 && totalAmount.value <= nilaiLimit.value,
)
const fmtRp = (n: number) => 'Rp ' + idr.format(n)

const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)

const paymentTabs = [
  { v: 'B', label: 'Bank' },
  { v: 'C', label: 'Kas Cabang' },
  { v: 'K', label: 'Kas Kecil' },
  { v: 'A', label: 'Aset/GL' },
] as const

async function loadLookups() {
  const [ashnaf, products] = await Promise.all([
    api.get<AshnafOption[]>('/api/finance/transaction/fund-distribution/lookup/ashnaf').catch(() => []),
    api.get<ProductOption[]>('/api/finance/transaction/fund-distribution/lookup/product').catch(() => []),
  ])
  ashnafOptions.value = ashnaf
  productOptions.value = products
}

async function loadRekening() {
  const typeMap: Record<string, string> = { B: 'bank', K: 'petty', C: 'cabang', A: 'bank' }
  const rows = await api
    .get<RekeningOption[]>(`/api/finance/transaction/fund-distribution/lookup/account?type=${typeMap[paymentType.value]}`)
    .catch(() => [])
  rekeningOptions.value = rows
}

async function onBankSelected(accountNo: string) {
  paymentAccountNo.value = accountNo || null
  fundAccountNo.value = null
  fundAccountOptions.value = []
  if (!accountNo) return
  const rows = await api
    .get<FundAccountOption[]>(`/api/finance/transaction/fund-distribution/lookup/fund-product-account?bank_account_no=${accountNo}`)
    .catch(() => [])
  fundAccountOptions.value = rows
  if (rows.length === 1) fundAccountNo.value = rows[0].account_no
}

function onPaymentTypeChange(type: 'B' | 'C' | 'K' | 'A') {
  paymentType.value = type
  paymentAccountNo.value = null
  fundAccountNo.value = null
  fundAccountOptions.value = []
  loadRekening()
}

function addItem() {
  if (loading.value) return
  items.value.push({
    _id: _idCtr++,
    product_id: null,
    product_name: '',
    account_no: '',
    fund_entity: 2,
    ashnaf: 'L',
    amount: null,
    description: '',
    dist_item_account: null,
    distribution_category: null,
  })
}

function removeItem(id: number) {
  items.value = items.value.filter((i) => i._id !== id)
}

function onProductSelected(item: ItemRow, productId: string | number) {
  const p = productOptions.value.find((x) => x.product_id === Number(productId))
  if (!p) return
  item.product_id = p.product_id
  item.product_name = p.product_name
  item.account_no = p.account_no
  item.fund_entity = p.fund_entity
  item.ashnaf = p.fund_entity === 1 ? '' : 'L'
  item.description = p.product_name
}

function validate(): string | null {
  if (!actualDate.value) return 'Tanggal transaksi wajib diisi'
  if (items.value.length === 0) return 'Minimal satu item distribusi harus diisi'
  for (const item of items.value) {
    if (!item.product_id) return 'Semua item harus memiliki produk yang dipilih'
    if (!item.amount || item.amount <= 0) return 'Jumlah item harus lebih dari 0'
    if (item.fund_entity === 1 && (!item.ashnaf || item.ashnaf === 'L'))
      return 'Ashnaf wajib diisi untuk produk Zakat'
  }
  if (paymentType.value !== 'C' && !paymentAccountNo.value)
    return 'Rekening pembayaran wajib dipilih'
  if (!fundAccountNo.value) return 'Sumber dana penghimpunan wajib dipilih'
  return null
}

async function loadSubmission(id: number) {
  try {
    const res = await api.get<{ id: number; payload: Record<string, any> }>(
      `/api/finance/monitoring/authorization/submission/${id}`,
    )
    const p = res.payload
    if (p.actual_date) actualDate.value = p.actual_date
    if (p.reference_no != null) referenceNo.value = p.reference_no ?? ''
    if (p.description != null) description.value = p.description ?? ''
    if (p.paid_to != null) paidTo.value = p.paid_to ?? ''
    if (p.payment_type) {
      paymentType.value = p.payment_type
      await loadRekening()
    }
    if (p.payment_account_no != null) {
      paymentAccountNo.value = p.payment_account_no
      if (p.payment_account_no) await onBankSelected(p.payment_account_no)
    }
    if (p.fund_account_no != null) fundAccountNo.value = p.fund_account_no
    if (p.product_branch_code) productBranchCode.value = p.product_branch_code
    if (p.rate != null) rate.value = p.rate
    if (p.currency_code) currencyCode.value = p.currency_code
    if (Array.isArray(p.items)) {
      items.value = p.items.map((i: any) => ({
        _id: _idCtr++,
        product_id: i.product_id,
        product_name: '',
        account_no: i.account_no ?? '',
        fund_entity: i.fund_entity ?? 2,
        ashnaf: i.ashnaf ?? 'L',
        amount: i.amount,
        description: i.description ?? '',
        dist_item_account: i.dist_item_account ?? null,
        distribution_category: i.distribution_category ?? null,
      }))
    }
  } catch (e: unknown) {
    errorMsg.value = e instanceof Error ? e.message : String(e)
    toast.error('Gagal memuat data submission')
  }
}

async function submit() {
  const validErr = validate()
  if (validErr) { toast.error(validErr); return }
  loading.value = true
  errorMsg.value = null
  try {
    const innerPayload = {
      actual_date: actualDate.value,
      reference_no: referenceNo.value || null,
      description: description.value,
      paid_to: paidTo.value || null,
      payment_type: paymentType.value,
      payment_account_no: paymentAccountNo.value,
      fund_account_no: fundAccountNo.value,
      product_branch_code: productBranchCode.value,
      rate: rate.value,
      currency_code: currencyCode.value,
      items: items.value.map((i) => ({
        product_id: i.product_id,
        account_no: i.account_no,
        amount: i.amount,
        description: i.description || description.value,
        fund_entity: i.fund_entity,
        ashnaf: i.fund_entity === 1 ? i.ashnaf : 'L',
        dist_item_account: i.dist_item_account,
        distribution_category: i.distribution_category,
      })),
    }

    let res: { status: string; bypassed_auth: boolean }

    if (isEditMode.value && editId.value !== null) {
      res = await api.put<{ status: string; bypassed_auth: boolean }>(
        `/api/finance/monitoring/authorization/save-and-submit/${editId.value}`,
        { payload: innerPayload },
      )
    } else {
      res = await api.post<{ status: string; bypassed_auth: boolean }>(
        '/api/finance/monitoring/authorization/save-and-submit/',
        { entity_type: 'penyaluran', module: 'keuangan', payload: innerPayload },
      )
    }

    if (res.status === 'AUTHORIZED') {
      toast.success('Transaksi berhasil — langsung efektif')
    } else {
      toast.success('Transaksi dikirim — menunggu otorisasi')
    }
    router.push({ name: 'finance-transactions-fund-distribution' })
  } catch (e: unknown) {
    errorMsg.value = e instanceof Error ? e.message : String(e)
    toast.error('Gagal menyimpan transaksi')
  } finally {
    loading.value = false
  }
}

async function fetchUserLimit() {
  if (isEditMode.value) return
  limitLoading.value = true
  try {
    const res = await api.get<{ nilai_limit: number; has_limit: boolean }>(
      '/api/finance/monitoring/authorization/user-limit/?entity_type=penyaluran',
    )
    nilaiLimit.value = res.nilai_limit
    hasLimit.value = res.has_limit
  } catch {
    // silent fail — limit info not critical for UX
  } finally {
    limitLoading.value = false
  }
}

function onKeydown(e: KeyboardEvent) {
  // Alt+N — tambah item baru (N = New item)
  if (e.altKey && e.key.toLowerCase() === 'n') {
    e.preventDefault()
    addItem()
  }
}

onMounted(async () => {
  await loadLookups()
  await loadRekening()
  if (isEditMode.value && editId.value !== null) {
    await loadSubmission(editId.value)
  }
  fetchUserLimit()
  window.addEventListener('keydown', onKeydown)
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <div class="space-y-4">

    <!-- Back button -->
    <div class="flex items-center gap-2">
      <button
        class="flex items-center gap-1 rounded px-2 py-1 text-xs text-muted hover:bg-surface-muted hover:text-foreground"
        @click="router.push({ name: 'finance-transactions-fund-distribution' })"
      >
        <ArrowLeft class="h-3.5 w-3.5" />
        Kembali
      </button>
      <span class="text-xs text-subtle">
        {{ isEditMode ? 'Edit Draft Penyaluran Dana' : 'Input Penyaluran Dana' }}
      </span>
    </div>

    <Alert v-if="errorMsg" variant="destructive">{{ errorMsg }}</Alert>

    <!-- 2-panel body -->
    <div class="flex w-full flex-col gap-3 xl:flex-row xl:items-start">

      <!-- ── LEFT PANEL: sticky header + payment ────────────────────────── -->
      <div class="max-xl:contents flex w-full shrink-0 flex-col gap-3 xl:w-[420px] xl:sticky xl:top-[64px]">

        <!-- Informasi Transaksi -->
        <section data-guide="fund-distribution.info" class="rounded-lg border border-border bg-surface overflow-hidden">
          <div class="flex items-center justify-between bg-slate-800 px-4 py-2">
            <h2 class="font-bold text-xs tracking-widest text-white uppercase">Informasi Transaksi</h2>
            <span class="bg-slate-600 text-white text-xs px-2 py-0.5 rounded">DRAFT</span>
          </div>
          <div class="p-4 space-y-3">
            <div class="grid grid-cols-2 gap-3">
              <div>
                <label class="mb-1 block text-xs font-medium text-muted">
                  Tanggal <span class="text-red-500">*</span>
                </label>
                <DateField v-model="actualDate" />
              </div>
              <div>
                <label class="mb-1 block text-xs font-medium text-muted">No. Referensi</label>
                <Input
                  v-model="referenceNo"
                  placeholder="Opsional"
                />
              </div>
              <div class="col-span-2">
                <label class="mb-1 block text-xs font-medium text-muted">
                  Keterangan <span class="text-red-500">*</span>
                </label>
                <textarea
                  v-model="description"
                  rows="3"
                  placeholder="Keterangan transaksi"
                  class="w-full rounded-md border border-border-strong bg-surface px-3 py-2 text-sm text-foreground placeholder:text-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary resize-y min-h-[72px]"
                />
              </div>
              <div>
                <label class="mb-1 block text-xs font-medium text-muted">Dibayarkan Kepada</label>
                <Input
                  v-model="paidTo"
                />
              </div>
              <div>
                <label class="mb-1 block text-xs font-medium text-muted">Diterima Dari</label>
                <Input
                  v-model="receivedFrom"
                />
              </div>
            </div>
          </div>
        </section>

        <!-- Jenis Pembayaran -->
        <section data-guide="fund-distribution.payment" class="rounded-lg border border-border bg-surface overflow-hidden">
          <div class="flex items-center justify-between bg-slate-700 px-4 py-2">
            <h2 class="font-bold text-xs tracking-widest text-white uppercase">Jenis Pembayaran</h2>
          </div>
          <div class="p-4 space-y-3">
            <!-- Tabs -->
            <div class="flex gap-1.5">
              <button
                v-for="tab in paymentTabs"
                :key="tab.v"
                :class="[
                  'flex-1 rounded border py-1.5 text-xs font-medium transition',
                  paymentType === tab.v
                    ? 'border-indigo-500 bg-indigo-600 text-white'
                    : 'border-border hover:bg-surface-muted',
                ]"
                @click="onPaymentTypeChange(tab.v)"
              >{{ tab.label }}</button>
            </div>

            <!-- Rekening Bank / Kas Kecil -->
            <div v-if="paymentType !== 'C' && paymentType !== 'A'">
              <label class="mb-1 block text-xs font-medium text-muted">
                {{ paymentType === 'B' ? 'Rekening Bank' : 'Rekening Kas Kecil' }}
                <span class="text-red-500">*</span>
              </label>
              <SearchSelect
                :options="rekeningOptions.map((r) => ({ value: r.account_no, label: `${r.account_name} (${r.account_no})` }))"
                :model-value="paymentAccountNo ?? ''"
                placeholder="Pilih rekening..."
                @update:model-value="onBankSelected($event as string)"
              />
            </div>
            <!-- Aset / GL -->
            <div v-if="paymentType === 'A'">
              <label class="mb-1 block text-xs font-medium text-muted">Kode Aset <span class="text-red-500">*</span></label>
              <input
                :value="paymentAccountNo ?? ''"
                placeholder="Kode akun GL aset"
                class="w-full rounded border border-border px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                @input="paymentAccountNo = ($event.target as HTMLInputElement).value"
              />
            </div>
            <!-- Kas Cabang -->
            <div v-if="paymentType === 'C'" class="rounded border border-dashed border-border p-3 text-xs text-muted">
              Kas cabang dipilih otomatis berdasarkan cabang pengguna.
            </div>

            <!-- Sumber Dana -->
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">
                Sumber Dana <span class="text-red-500">*</span>
              </label>
              <SearchSelect
                :options="fundAccountOptions.map((f) => ({ value: f.account_no, label: `${f.account_name} (${f.account_no})` }))"
                :model-value="fundAccountNo ?? ''"
                placeholder="Pilih sumber dana..."
                @update:model-value="fundAccountNo = $event as string || null"
              />
              <p v-if="paymentType === 'B' && !paymentAccountNo" class="mt-1 text-xs text-subtle">
                Pilih rekening bank terlebih dahulu.
              </p>
            </div>

            <!-- Cabang Produk -->
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">Cabang Produk</label>
              <Input
                v-model="productBranchCode"
              />
            </div>
          </div>
        </section>

        <!-- Limit info -->
        <div v-if="!isEditMode && items.length > 0" data-guide="fund-distribution.limit" class="max-xl:order-last rounded-lg border border-border px-4 py-3 text-sm space-y-1">
          <div class="flex justify-between font-medium">
            <span class="text-muted">Total transaksi</span>
            <span>{{ fmtRp(totalAmount) }}</span>
          </div>
          <template v-if="!limitLoading">
            <div v-if="hasLimit" class="flex justify-between text-xs text-subtle">
              <span>Limit Anda</span>
              <span>{{ fmtRp(nilaiLimit) }}</span>
            </div>
            <div :class="['flex items-center gap-1.5 text-xs font-medium mt-1',
                          willBypass ? 'text-emerald-600 dark:text-emerald-400' : 'text-amber-600 dark:text-amber-400']">
              <span>{{ willBypass ? '✓' : 'ⓘ' }}</span>
              <span>{{
                willBypass
                  ? 'Transaksi ini akan langsung efektif'
                  : hasLimit
                    ? 'Transaksi ini memerlukan otorisasi'
                    : 'Semua transaksi memerlukan otorisasi'
              }}</span>
            </div>
          </template>
        </div>

        <!-- Action buttons (kiri bawah) -->
        <div class="max-xl:order-last max-xl:sticky max-xl:bottom-0 max-xl:z-10 max-xl:-mx-1 max-xl:border-t max-xl:border-border max-xl:bg-background max-xl:px-1 max-xl:py-2 flex gap-2">
          <button
            class="flex-1 border-2 border-border-strong text-secondary font-semibold hover:bg-surface-muted px-4 py-2 rounded text-sm"
            :disabled="loading"
            @click="router.push({ name: 'finance-transactions-fund-distribution' })"
          >Batal</button>
          <button
            data-guide="fund-distribution.submit"
            class="flex-1 bg-emerald-600 hover:bg-emerald-700 text-white font-bold px-6 py-2 rounded text-sm shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
            :disabled="loading || items.length === 0"
            @click="submit"
          >{{ loading ? 'Menyimpan...' : isEditMode ? 'Update & Submit' : 'Simpan & Submit' }}</button>
        </div>
      </div>

      <!-- ── RIGHT PANEL: Detail Distribusi (scrollable) ────────────────── -->
      <div class="min-w-0 flex-1">
        <section data-guide="fund-distribution.items" class="rounded-lg border border-border bg-surface overflow-hidden">
          <!-- Header distribusi -->
          <div class="flex items-center justify-between bg-slate-800 px-4 py-2">
            <h2 class="font-bold text-xs tracking-widest text-white uppercase">Detail Distribusi</h2>
            <span class="bg-slate-600 text-white text-xs px-2 py-0.5 rounded">{{ items.length }} item</span>
          </div>

          <!-- Toolbar -->
          <div class="flex items-center justify-between border-b border-border bg-surface-muted px-3 py-2 dark:bg-surface-muted/50">
            <p class="text-xs text-muted">Total:
              <span class="font-semibold text-foreground">Rp {{ fmt(totalAmount) }}</span>
            </p>
            <Button data-guide="fund-distribution.add-item" variant="outline" size="sm" @click="addItem">+ Tambah Item</Button>
          </div>

          <!-- Empty state — klikable -->
          <button
            v-if="items.length === 0"
            class="w-full py-16 text-center text-sm text-subtle hover:text-indigo-600 dark:hover:text-indigo-400 hover:bg-surface-muted/60 dark:hover:bg-surface-muted/40 transition rounded"
            @click="addItem"
          >
            <span>Klik "+ Tambah Item" untuk menambah produk penyaluran.</span>
            <kbd class="ml-2 rounded border border-border bg-surface-muted px-1.5 py-0.5 text-xs text-muted">Alt+N</kbd>
          </button>

          <!-- Items table -->
          <div v-if="items.length > 0" class="divide-y divide-border">
            <!-- Table header -->
            <div class="max-sm:hidden grid grid-cols-[2fr_1fr_1fr_2fr_1.5fr_auto] gap-3 border-b border-border bg-surface-muted px-4 py-2 text-xs font-semibold uppercase tracking-wide text-muted">
              <span>Produk <span class="text-red-500">*</span></span>
              <span>Ashnaf</span>
              <span>Jumlah (Rp) <span class="text-red-500">*</span></span>
              <span>Keterangan</span>
              <span>Kode Anggaran</span>
              <span></span>
            </div>

            <!-- Item rows -->
            <div
              v-for="item in items"
              :key="item._id"
              class="grid grid-cols-[2fr_1fr_1fr_2fr_1.5fr_auto] max-sm:grid-cols-[minmax(0,1fr)_auto] gap-3 max-sm:gap-y-2 px-4 py-3 items-start hover:bg-indigo-50/40 dark:hover:bg-surface-muted/30"
            >
              <!-- Produk -->
              <div>
                <span class="mb-1 block text-2xs font-semibold uppercase tracking-wide text-muted sm:hidden">Produk *</span>
                <SearchSelect
                  :options="productOptions.map((p) => ({ value: p.product_id, label: `[${p.fund_category}] ${p.product_name}` }))"
                  :model-value="item.product_id ?? ''"
                  placeholder="Pilih produk..."
                  @update:model-value="onProductSelected(item, $event as string)"
                />
              </div>

              <!-- Ashnaf (hanya untuk Zakat) -->
              <div class="max-sm:col-span-2" :class="{ 'max-sm:hidden': item.fund_entity !== 1 }">
                <span class="mb-1 block text-2xs font-semibold uppercase tracking-wide text-muted sm:hidden">Ashnaf</span>
                <Select
                  v-if="item.fund_entity === 1"
                  v-model="item.ashnaf"
                >
                  <option value="">-- Pilih --</option>
                  <option v-for="a in ashnafOptions" :key="a.code" :value="a.code">{{ a.name }}</option>
                </Select>
                <span v-else class="flex h-9 items-center text-xs text-subtle">—</span>
              </div>

              <!-- Jumlah -->
              <div class="max-sm:col-span-2">
                <span class="mb-1 block text-2xs font-semibold uppercase tracking-wide text-muted sm:hidden">Jumlah (Rp) *</span>
                <AmountInput
                  :model-value="item.amount"
                  @update:model-value="item.amount = $event"
                />
              </div>

              <!-- Keterangan -->
              <div class="max-sm:col-span-2">
                <span class="mb-1 block text-2xs font-semibold uppercase tracking-wide text-muted sm:hidden">Keterangan</span>
                <Input
                  v-model="item.description"
                  placeholder="Opsional"
                />
              </div>

              <!-- Kode Anggaran -->
              <div class="max-sm:col-span-2">
                <span class="mb-1 block text-2xs font-semibold uppercase tracking-wide text-muted sm:hidden">Kode Anggaran</span>
                <input
                  v-model="item.dist_item_account"
                  placeholder="Opsional"
                  class="w-full rounded border border-border px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>

              <!-- Hapus -->
              <div class="flex h-9 items-center max-sm:col-start-2 max-sm:row-start-1 max-sm:self-end pointer-coarse:h-11">
                <button aria-label="Hapus"
                  class="rounded p-1.5 text-red-500 hover:bg-red-50 dark:hover:bg-red-500/15 hover:text-red-700 dark:hover:text-red-300"
                  title="Hapus"
                  @click="removeItem(item._id)"
                >
                  <Trash2 aria-hidden="true" class="h-4 w-4" />
                </button>
              </div>
            </div>
          </div>

          <!-- Hint klikable: selalu tampil saat ada items -->
          <button
            v-if="items.length > 0"
            class="flex w-full items-center gap-2 border-t border-border px-4 py-2.5 text-left text-xs italic text-subtle hover:text-indigo-600 dark:hover:text-indigo-400 hover:bg-surface-muted/60 dark:hover:bg-surface-muted/40 transition"
            @click="addItem"
          >
            <span>Klik "+ Tambah Item" untuk menambah produk penyaluran.</span>
            <kbd class="rounded border border-border bg-surface-muted px-1.5 py-0.5 not-italic text-muted">Alt+N</kbd>
          </button>

          <!-- Footer total -->
          <div v-if="items.length > 0" class="flex items-center justify-end gap-3 border-t border-border bg-surface-muted px-4 py-3">
            <span class="text-sm text-muted">Total Penyaluran:</span>
            <span class="text-xl font-bold text-foreground">Rp {{ fmt(totalAmount) }}</span>
          </div>
        </section>
      </div>

    </div>
  </div>
</template>
