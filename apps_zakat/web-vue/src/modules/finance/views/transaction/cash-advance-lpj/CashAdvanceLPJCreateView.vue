<script setup lang="ts">
import { AlertTriangle, ArrowLeft, Pencil, Plus, Trash2 } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { useAuthStore } from '@/app/stores/auth.store'
import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import AmountInput from '@/shared/components/AmountInput.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import { useToast } from '@/shared/composables/useToast'
import { dmy, todayIso } from '@/shared/utils/date'
import { findSelected, toSelectOptions } from '@/shared/utils/select-options'
import SettlementItemModal from '@/modules/finance/components/cash-advance-lpj/SettlementItemModal.vue'
import {
  SETTLEMENT_ASHNAF,
  SETTLEMENT_FUND_ENTITY,
  toPayloadItem,
  useSettlementItems,
  type SettlementItem,
  type SettlementItemType,
} from '@/modules/finance/composables/useSettlementItems'

interface EmployeeLookup {
  employee_id: string
  employee_name: string
  employee_number: string
}

interface OpenUangMuka {
  transactionid: number
  transaction_no: string
  actual_date: string
  description: string | null
  amount: number
  transactionitemid: number
}

interface CashAccountLookup {
  cash_account_no: string
  cash_account_name: string
  fund_category: string | null
  is_amil_account: boolean
  fund_account_no: string | null
  fund_account_name: string | null
}

interface FundAccountLookup {
  account_no: string
  account_name: string
  product_code: string
  fund_category: string | null
}

const BASE = '/api/finance/transaction/cash-advance-settlement'
const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0, maximumFractionDigits: 2 })
const fmt = (n: number) => idr.format(n)

const router = useRouter()
const route = useRoute()
const toast = useToast()
const auth = useAuthStore()

// Header — Transaksi Pengembalian
const actualDate = shallowRef(todayIso())
const referenceNo = shallowRef('')
const description = shallowRef('')
const paidTo = shallowRef((auth.user?.username ?? '').slice(0, 30))

// Header — Ref. Transaksi Penyerahan
const selectedEmployee = ref<EmployeeLookup | null>(null)
const selectedOpenCA = ref<OpenUangMuka | null>(null)
const employeeOptions = ref<EmployeeLookup[]>([])
const openCAOptions = ref<OpenUangMuka[]>([])

// Kas & sumber dana
const selectedCash = ref<CashAccountLookup | null>(null)
const cashOptions = ref<CashAccountLookup[]>([])
const selectedFund = ref<FundAccountLookup | null>(null)
const fundOptions = ref<FundAccountLookup[]>([])

const loading = shallowRef(false)
const loadingCA = shallowRef(false)
const loadingCash = shallowRef(false)
const loadingFund = shallowRef(false)

const refAmount = computed(() => selectedOpenCA.value?.amount ?? 0)
const isAmilCash = computed(() => selectedCash.value?.is_amil_account ?? false)
const refSelected = computed(() => selectedOpenCA.value !== null)

const {
  items, totalItems, cashAmount, exceedsRef, hasDistribution, amilConflict, canAddD, canAddG, add, update, remove,
} = useSettlementItems(refAmount, isAmilCash, refSelected)

// Modal item & hapus
const itemModalType = shallowRef<SettlementItemType | null>(null)
const editingItem = ref<SettlementItem | null>(null)
const deleting = ref<SettlementItem | null>(null)

function openAddItem(t: SettlementItemType) { editingItem.value = null; itemModalType.value = t }
function openEditItem(it: SettlementItem) { editingItem.value = it; itemModalType.value = it.item_type }
function closeItemModal() { itemModalType.value = null; editingItem.value = null }
function onItemSaved(it: Omit<SettlementItem, 'key'>) {
  if (editingItem.value) update(editingItem.value.key, it)
  else add(it)
  closeItemModal()
}
function confirmDelete() {
  if (deleting.value) remove(deleting.value.key)
  deleting.value = null
}

const ashnafLabel = (v?: string) => (v === 'L' ? 'Lainnya' : SETTLEMENT_ASHNAF.find((a) => a.value === v)?.label ?? '—')
const fundEntityLabel = (v?: number) => SETTLEMENT_FUND_ENTITY.find((f) => f.value === v)?.label ?? '—'

// ── Lookup ──────────────────────────────────────────────────────────────
async function searchEmployees(query: string) {
  if (!query.trim()) { employeeOptions.value = []; return }
  try {
    const res = await api.get<{ rows: EmployeeLookup[] }>(
      `/api/finance/transaction/cash-advance/lookup/employee?search=${encodeURIComponent(query.trim())}&active_only=false`,
    )
    employeeOptions.value = res.rows ?? []
  } catch { employeeOptions.value = [] }
}

async function loadOpenCA(emp: EmployeeLookup, preselectTransactionNo?: string) {
  loadingCA.value = true
  openCAOptions.value = []
  selectedOpenCA.value = null
  try {
    const res = await api.get<{ rows: OpenUangMuka[] }>(`${BASE}/lookup/open-cash-advance`, { employee_id: emp.employee_id })
    openCAOptions.value = res.rows ?? []
    if (!openCAOptions.value.length) toast.error('Tidak ada uang muka yang belum di-LPJ untuk karyawan ini')
    else if (preselectTransactionNo) {
      selectedOpenCA.value = openCAOptions.value.find((o) => o.transaction_no === preselectTransactionNo) ?? null
    }
  } catch { toast.error('Gagal memuat daftar uang muka') }
  finally { loadingCA.value = false }
}

async function searchCash(q: string) {
  loadingCash.value = true
  try {
    const res = await api.get<{ rows: CashAccountLookup[] }>(`${BASE}/lookup/cash-account`, { search: q.trim() })
    cashOptions.value = res.rows ?? []
  } catch {
    cashOptions.value = []
    toast.error('Gagal memuat daftar kas/bank')
  } finally { loadingCash.value = false }
}

async function loadFundAccounts(cash: CashAccountLookup) {
  loadingFund.value = true
  fundOptions.value = []
  try {
    const res = await api.get<{ rows: FundAccountLookup[] }>(`${BASE}/lookup/fund-product-account`, {
      cash_account_no: cash.cash_account_no,
    })
    fundOptions.value = res.rows ?? []
    // auto-isi dari sumber dana bawaan kas
    selectedFund.value = fundOptions.value.find((f) => f.account_no === cash.fund_account_no) ?? null
  } catch {
    toast.error('Gagal memuat daftar sumber dana')
  } finally { loadingFund.value = false }
}

// Query deep-link (dari Monitoring Uang Muka) hanya prefill UI; validasi tetap di server saat submit.
let pendingPreselect: string | undefined

watch(selectedEmployee, (emp) => {
  const preselect = pendingPreselect
  pendingPreselect = undefined
  if (emp) void loadOpenCA(emp, preselect)
  else { openCAOptions.value = []; selectedOpenCA.value = null }
})

watch(selectedOpenCA, (ca) => {
  if (ca && !description.value) description.value = (ca.description ?? '').slice(0, 100)
})

watch(selectedCash, (cash) => {
  selectedFund.value = null
  fundOptions.value = []
  if (cash) void loadFundAccounts(cash)
})

// ── Submit ──────────────────────────────────────────────────────────────
const blockers = computed<string[]>(() => {
  const b: string[] = []
  if (amilConflict.value) b.push('Kas amil tidak boleh dipakai bersama item penyaluran. Hapus item penyaluran atau ganti kas.')
  if (exceedsRef.value) b.push('Nilai transaksi melebihi outstanding pemberian.')
  return b
})

function validate(): boolean {
  if (!actualDate.value) { toast.error('Tanggal harus diisi'); return false }
  if (!selectedEmployee.value) { toast.error('Karyawan harus dipilih'); return false }
  if (!selectedOpenCA.value) { toast.error('Pilih transaksi uang muka yang akan di-LPJ'); return false }
  if (!selectedCash.value) { toast.error('Kas/Bank harus dipilih'); return false }
  if (hasDistribution.value && !selectedFund.value) { toast.error('Sumber Dana harus dipilih bila ada item penyaluran'); return false }
  if (blockers.value.length) { toast.error(blockers.value[0]); return false }
  return true
}

async function submit() {
  if (!validate()) return
  loading.value = true
  try {
    const ca = selectedOpenCA.value!
    const emp = selectedEmployee.value!
    await api.post(BASE, {
      actual_date: actualDate.value,
      employee_id: emp.employee_id,
      employee_name: emp.employee_name,
      ref_transaction_no: ca.transaction_no,
      ref_transaction_item_id: ca.transactionitemid,
      cash_account_no: selectedCash.value!.cash_account_no,
      fund_account_no: selectedFund.value?.account_no ?? null,
      reference_no: referenceNo.value.trim(),
      description: description.value.trim(),
      paid_to: paidTo.value.trim(),
      items: items.value.map(toPayloadItem),
    })
    toast.success('Pengajuan LPJ berhasil dikirim, menunggu otorisasi')
    void router.push({ name: 'finance-transactions-cash-advance-lpj' })
  } catch (e: unknown) {
    toast.error(e instanceof ApiError || e instanceof Error ? e.message : 'Gagal mengirim pengajuan LPJ')
  } finally {
    loading.value = false
  }
}

async function prefillFromQuery() {
  const str = (v: unknown) => (typeof v === 'string' ? v : '')
  const empId = str(route.query.employee_id)
  const empName = str(route.query.employee_name)
  if (!empId || !empName) return
  await searchEmployees(empName)
  const emp = employeeOptions.value.find((e) => String(e.employee_id) === empId)
  if (!emp) {
    toast.info('Karyawan dari tautan tidak ditemukan; pilih manual.')
    return
  }
  pendingPreselect = str(route.query.ref_transaction_no) || undefined
  selectedEmployee.value = emp
}

onMounted(() => {
  void searchCash('')
  void prefillFromQuery()
})
</script>

<template>
  <div class="space-y-4">
    <div class="flex items-center gap-2">
      <button
        type="button"
        class="flex items-center gap-1 rounded px-2 py-1 text-xs text-muted hover:bg-surface-muted hover:text-foreground"
        @click="router.push({ name: 'finance-transactions-cash-advance-lpj' })"
      >
        <ArrowLeft class="h-3.5 w-3.5" aria-hidden="true" />
        Kembali
      </button>
      <span class="text-xs text-subtle">Catat LPJ / pengembalian uang muka karyawan</span>
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <!-- Ref. Transaksi Penyerahan -->
      <section data-guide="cash-advance-lpj.reference" class="rounded-xl border border-border bg-surface overflow-hidden">
        <h2 class="border-b border-border px-4 py-2 text-2xs font-semibold uppercase tracking-widest text-muted">
          Ref. Transaksi Penyerahan
        </h2>
        <div class="p-4 space-y-3">
          <div>
            <label class="mb-1 block text-xs font-medium text-muted">Karyawan <span class="text-red-500">*</span></label>
            <SearchSelect
              :model-value="selectedEmployee?.employee_id ?? null"
              :options="toSelectOptions(employeeOptions, selectedEmployee, (e) => e.employee_id, (e) => e.employee_name)"
              placeholder="Ketik nama atau nomor karyawan..."
              remote
              @update:model-value="(v) => (selectedEmployee = findSelected(employeeOptions, selectedEmployee, v, (e) => e.employee_id))"
              @search="searchEmployees"
            />
          </div>
          <div>
            <label class="mb-1 block text-xs font-medium text-muted">No. Transaksi Penyerahan <span class="text-red-500">*</span></label>
            <SearchSelect
              :model-value="selectedOpenCA?.transactionitemid ?? null"
              :options="toSelectOptions(openCAOptions, selectedOpenCA, (c) => c.transactionitemid, (c) => c.transaction_no)"
              :loading="loadingCA"
              placeholder="Pilih transaksi uang muka..."
              @update:model-value="(v) => (selectedOpenCA = findSelected(openCAOptions, selectedOpenCA, v, (c) => c.transactionitemid))"
            />
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">Tanggal Penyerahan</label>
              <Input :model-value="selectedOpenCA ? dmy(selectedOpenCA.actual_date) : ''" disabled />
            </div>
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">Nilai Penyerahan</label>
              <Input :model-value="selectedOpenCA ? fmt(selectedOpenCA.amount) : ''" disabled class="text-right" />
            </div>
          </div>
          <div>
            <label class="mb-1 block text-xs font-medium text-muted">Keterangan Penyerahan</label>
            <Input :model-value="selectedOpenCA?.description ?? ''" disabled />
          </div>
        </div>
      </section>

      <!-- Transaksi Pengembalian -->
      <section data-guide="cash-advance-lpj.return" class="rounded-xl border border-border bg-surface overflow-hidden">
        <h2 class="border-b border-border px-4 py-2 text-2xs font-semibold uppercase tracking-widest text-muted">
          Transaksi Pengembalian
        </h2>
        <div class="p-4 space-y-3">
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">Tanggal <span class="text-red-500">*</span></label>
              <DateField v-model="actualDate" />
            </div>
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">No. Referensi</label>
              <Input v-model="referenceNo" maxlength="30" placeholder="No. kwitansi / bukti..." />
            </div>
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">Kas / Bank <span class="text-red-500">*</span></label>
              <SearchSelect
                :model-value="selectedCash?.cash_account_no ?? null"
                :options="toSelectOptions(cashOptions, selectedCash, (a) => a.cash_account_no, (a) => `${a.cash_account_no} — ${a.cash_account_name}`)"
                :loading="loadingCash"
                placeholder="Pilih kas / bank..."
                remote
                @update:model-value="(v) => (selectedCash = findSelected(cashOptions, selectedCash, v, (a) => a.cash_account_no))"
                @search="searchCash"
              />
              <p v-if="selectedCash?.is_amil_account" class="mt-1 text-2xs text-amber-700 dark:text-amber-300">Kas amil</p>
            </div>
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">
                Sumber Dana <span v-if="hasDistribution" class="text-red-500">*</span>
              </label>
              <SearchSelect
                :model-value="selectedFund?.account_no ?? null"
                :options="toSelectOptions(fundOptions, selectedFund, (f) => f.account_no, (f) => `${f.account_no} — ${f.account_name}`)"
                :loading="loadingFund"
                placeholder="Pilih sumber dana..."
                @update:model-value="(v) => (selectedFund = findSelected(fundOptions, selectedFund, v, (f) => f.account_no))"
              />
            </div>
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">Diterima Oleh</label>
              <Input v-model="paidTo" maxlength="30" placeholder="Default: user login" />
            </div>
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">Keterangan</label>
              <Input v-model="description" maxlength="100" placeholder="Deskripsi singkat..." />
            </div>
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">Nilai Dikembalikan</label>
              <AmountInput :model-value="refSelected && cashAmount > 0 ? cashAmount : null" disabled placeholder="0" class="text-right" />
              <p class="mt-1 text-2xs text-subtle">Nilai penyerahan − total penyaluran. Bila 0, kas tidak didebit.</p>
            </div>
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">Nilai Penyaluran</label>
              <AmountInput :model-value="totalItems > 0 ? totalItems : null" disabled placeholder="0" class="text-right" />
            </div>
          </div>
        </div>
      </section>
    </div>

    <!-- Detail Transaksi Penyaluran / Amil -->
    <section data-guide="cash-advance-lpj.items" class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-2.5">
        <h2 class="text-2xs font-semibold uppercase tracking-widest text-muted">Detail Transaksi Penyaluran / Amil</h2>
        <div class="flex items-center gap-2">
          <Button data-guide="cash-advance-lpj.add-distribution" size="sm" variant="outline" :disabled="!canAddD" @click="openAddItem('D')">
            <Plus class="w-3.5 h-3.5 mr-1" aria-hidden="true" /> Tambah Penyaluran
          </Button>
          <Button data-guide="cash-advance-lpj.add-amil" size="sm" variant="outline" :disabled="!canAddG" @click="openAddItem('G')">
            <Plus class="w-3.5 h-3.5 mr-1" aria-hidden="true" /> Tambah Amil
          </Button>
        </div>
      </div>

      <p v-if="!refSelected" class="border-b border-border px-4 py-2 text-2xs text-subtle">
        Pilih transaksi penyerahan terlebih dahulu untuk menambah detail.
      </p>
      <p v-else-if="isAmilCash" class="border-b border-border px-4 py-2 text-2xs text-amber-700 dark:text-amber-300">
        Kas amil dipilih — penyaluran tidak dapat ditambahkan; gunakan "Tambah Amil".
      </p>

      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border">
            <tr>
              <th class="px-4 py-2 text-left font-medium">Tipe</th>
              <th class="px-4 py-2 text-left font-medium">Produk / Kode GL</th>
              <th class="px-4 py-2 text-left font-medium">Ashnaf</th>
              <th class="px-4 py-2 text-left font-medium">Jenis Dana</th>
              <th class="px-4 py-2 text-right font-medium">Nilai</th>
              <th class="px-4 py-2 text-left font-medium">Keterangan</th>
              <th class="px-4 py-2 text-right font-medium w-24">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="!items.length">
              <td colspan="7" class="px-4 py-8 text-center text-muted text-xs italic">
                Belum ada detail. Sisa nilai penyerahan akan dikembalikan ke kas.
              </td>
            </tr>
            <tr v-for="it in items" :key="it.key" class="hover:bg-surface-muted transition-colors">
              <td class="px-4 py-1 text-xs">{{ it.item_type === 'D' ? 'Penyaluran' : 'Amil' }}</td>
              <td class="px-4 py-1 text-xs">
                <template v-if="it.item_type === 'D'">{{ it.product_account_no }} — {{ it.product_account_name }}</template>
                <template v-else>{{ it.gl_code }} — {{ it.gl_name }}</template>
              </td>
              <td class="px-4 py-1 text-xs">{{ it.item_type === 'D' ? ashnafLabel(it.fund_entity === 1 ? it.ashnaf : 'L') : '—' }}</td>
              <td class="px-4 py-1 text-xs">{{ it.item_type === 'D' ? fundEntityLabel(it.fund_entity) : '—' }}</td>
              <td class="px-4 py-1 text-xs text-right tabular-nums">{{ fmt(it.amount) }}</td>
              <td class="px-4 py-1 text-xs">{{ it.description || '—' }}</td>
              <td class="px-4 py-1 text-right">
                <div class="flex items-center justify-end gap-1">
                  <button
                    type="button"
                    aria-label="Koreksi"
                    title="Koreksi"
                    class="p-1.5 rounded text-indigo-500 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                    @click="openEditItem(it)"
                  >
                    <Pencil class="w-3.5 h-3.5" aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    aria-label="Hapus"
                    title="Hapus"
                    class="p-1.5 rounded text-red-500 hover:bg-red-50 dark:hover:bg-red-500/15 transition-colors"
                    @click="deleting = it"
                  >
                    <Trash2 class="w-3.5 h-3.5" aria-hidden="true" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
          <tfoot v-if="items.length" class="border-t border-border">
            <tr class="text-xs font-semibold">
              <td colspan="4" class="px-4 py-2 text-right">Total Penyaluran</td>
              <td class="px-4 py-2 text-right tabular-nums">{{ fmt(totalItems) }}</td>
              <td colspan="2"></td>
            </tr>
          </tfoot>
        </table>
      </div>
    </section>

    <Alert v-for="msg in blockers" :key="msg" variant="destructive">
      <span class="inline-flex items-center gap-1.5"><AlertTriangle class="w-3.5 h-3.5" aria-hidden="true" />{{ msg }}</span>
    </Alert>

    <div class="flex justify-end gap-2">
      <Button variant="outline" :disabled="loading" @click="router.push({ name: 'finance-transactions-cash-advance-lpj' })">Batal</Button>
      <Button data-guide="cash-advance-lpj.submit" :disabled="loading || blockers.length > 0" @click="submit">
        {{ loading ? 'Mengirim...' : 'Kirim Pengajuan' }}
      </Button>
    </div>

    <SettlementItemModal
      v-if="itemModalType"
      :item-type="itemModalType"
      :item="editingItem"
      @close="closeItemModal"
      @save="onItemSaved"
    />

    <Modal v-if="deleting" title="Hapus Detail" size="sm" @close="deleting = null">
      <p class="text-sm">Hapus baris detail senilai <strong>{{ fmt(deleting.amount) }}</strong>?</p>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="deleting = null">Batal</Button>
          <Button variant="destructive" size="sm" @click="confirmDelete">Hapus</Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
