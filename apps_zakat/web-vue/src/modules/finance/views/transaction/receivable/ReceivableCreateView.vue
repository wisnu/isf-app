<script setup lang="ts">
import { ArrowLeft } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import Alert from '@/shared/components/Alert.vue'
import DateField from '@/shared/components/DateField.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import { api } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { todayIso } from '@/shared/utils/date'

// ── Types ─────────────────────────────────────────────────────────────────────
interface DebtorOption {
  debtor_id: number
  debtor_code: string
  debtor_name: string
  debtor_type: string
  branch_code: string
}

interface CashAccountOption {
  account_no: string
  cash_account_no: string
  account_name: string
  cash_code: string
  currency_code: string
  branch_code: string
  cash_account_type: string
}

interface GlAccountOption {
  account_code: string
  account_name: string
  account_type: string
  parent_account_code: string
}

interface ReceivableDetail {
  id: number
  transaction_no: string | null
  transaction_code: string
  transaction_type: 'P' | 'B'
  channel_type: 'C' | 'G'
  cash_account_no: string
  gl_account_code: string
  gl_account_name: string
  debtor_id: number | null
  debtor_code: string
  debtor_name: string
  debtor_type: string
  account_no: string
  account_name: string
  amount: number | string
  reference_no: string
  description: string
  casher: string
  actual_date: string
  auth_status: string
  status: string
  branch_code: string
  inputer: string
  currency_code: string
}

interface SubmitResponse {
  submission_id: number
  status: string
  transaction_id: number | null
  transaction_no?: string | null
}

// ── State ─────────────────────────────────────────────────────────────────────
const route = useRoute()
const router = useRouter()
const toast = useToast()
const today = todayIso()

const editId = computed<number | null>(() => {
  const raw = route.params.id
  if (!raw) return null
  const n = Number(Array.isArray(raw) ? raw[0] : raw)
  return Number.isInteger(n) && n > 0 ? n : null
})
const isEdit = computed(() => editId.value !== null)

const saving = shallowRef(false)
const loadingLookups = shallowRef(false)
const loadingDetail = shallowRef(false)
const isCancelled = shallowRef(false)
const editTransactionNo = shallowRef<string | null>(null)
const errorMsg = shallowRef<string | null>(null)

const transactionType = shallowRef<'P' | 'B'>('P')
const channelType = shallowRef<'C' | 'G'>('C')
const txDate = shallowRef(today)
const amount = shallowRef<number | null>(null)
const refNo = shallowRef('')
const description = shallowRef('')
const casher = shallowRef('')

const debtorList = ref<DebtorOption[]>([])
const cashAccountList = ref<CashAccountOption[]>([])
const glAccountList = ref<GlAccountOption[]>([])

const debtorKey = shallowRef('')
const cashAccountNo = shallowRef('')
const glAccountCode = shallowRef('')

// ── Computed Options & Selected ───────────────────────────────────────────────
const debtorSelectOptions = computed(() =>
  debtorList.value.map((d) => ({
    value: `${d.debtor_type}:${d.debtor_id}`,
    label: `${d.debtor_code ? `${d.debtor_code} — ` : ''}${d.debtor_name} (${d.debtor_type === 'E' ? 'Karyawan' : 'Non-Karyawan'})`,
  })),
)

const cashAccountSelectOptions = computed(() =>
  cashAccountList.value.map((c) => {
    const code = c.cash_account_no || c.account_no
    return {
      value: code,
      label: `${code} — ${c.account_name}`,
    }
  }),
)

const glAccountSelectOptions = computed(() =>
  glAccountList.value.map((g) => ({
    value: g.account_code,
    label: `${g.account_code} — ${g.account_name}`,
  })),
)

const selectedDebtor = computed<DebtorOption | null>(() => {
  if (!debtorKey.value) return null
  return debtorList.value.find((d) => `${d.debtor_type}:${d.debtor_id}` === debtorKey.value) ?? null
})

const debtorTypeLabel = computed(() => {
  const dt = selectedDebtor.value?.debtor_type
  if (!dt) return ''
  return dt === 'E' ? 'Karyawan' : dt === 'X' ? 'Non-Karyawan' : dt
})

const selectedCashAccount = computed<CashAccountOption | null>(() => {
  if (!cashAccountNo.value) return null
  return cashAccountList.value.find((c) => (c.cash_account_no || c.account_no) === cashAccountNo.value) ?? null
})

const selectedGlAccount = computed<GlAccountOption | null>(() => {
  if (!glAccountCode.value) return null
  return glAccountList.value.find((g) => g.account_code === glAccountCode.value) ?? null
})

// ── Lookups & Edit Prefill ────────────────────────────────────────────────────
async function loadLookups() {
  loadingLookups.value = true
  try {
    const [debtorRes, cashRes, glRes] = await Promise.all([
      api.get<{ rows: DebtorOption[] }>('/api/finance/transaction/receivable/debtors?limit=200'),
      api.get<{ rows: CashAccountOption[] }>('/api/finance/transaction/receivable/cash-accounts'),
      api.get<{ rows: GlAccountOption[] }>('/api/finance/transaction/receivable/gl-accounts'),
    ])
    debtorList.value = debtorRes.rows ?? []
    cashAccountList.value = cashRes.rows ?? []
    glAccountList.value = glRes.rows ?? []
  } catch (e: unknown) {
    const msg = e instanceof Error ? e.message : 'Gagal memuat data referensi piutang'
    errorMsg.value = msg
    toast.error(msg)
  } finally {
    loadingLookups.value = false
  }
}

async function loadDetail(id: number) {
  loadingDetail.value = true
  try {
    const detail = await api.get<ReceivableDetail>(`/api/finance/transaction/receivable/${id}`)
    editTransactionNo.value = detail.transaction_no
    txDate.value = detail.actual_date || today
    transactionType.value = detail.transaction_type === 'B' ? 'B' : 'P'
    channelType.value = detail.channel_type === 'G' ? 'G' : 'C'
    amount.value = detail.amount !== null && detail.amount !== '' ? Number(detail.amount) : null
    refNo.value = detail.reference_no ?? ''
    description.value = detail.description ?? ''
    casher.value = detail.casher ?? ''

    if (detail.debtor_id !== null && detail.debtor_type) {
      const key = `${detail.debtor_type}:${detail.debtor_id}`
      if (!debtorList.value.some((d) => `${d.debtor_type}:${d.debtor_id}` === key)) {
        debtorList.value.unshift({
          debtor_id: detail.debtor_id,
          debtor_code: detail.debtor_code ?? '',
          debtor_name: detail.debtor_name ?? '',
          debtor_type: detail.debtor_type,
          branch_code: detail.branch_code ?? '',
        })
      }
      debtorKey.value = key
    }

    if (detail.channel_type === 'C' && detail.cash_account_no) {
      if (!cashAccountList.value.some((c) => (c.cash_account_no || c.account_no) === detail.cash_account_no)) {
        cashAccountList.value.unshift({
          account_no: detail.cash_account_no,
          cash_account_no: detail.cash_account_no,
          account_name: detail.cash_account_no,
          cash_code: detail.cash_account_no,
          currency_code: detail.currency_code ?? 'IDR',
          branch_code: detail.branch_code ?? '',
          cash_account_type: '',
        })
      }
      cashAccountNo.value = detail.cash_account_no
    } else if (detail.channel_type === 'G' && detail.gl_account_code) {
      if (!glAccountList.value.some((g) => g.account_code === detail.gl_account_code)) {
        glAccountList.value.unshift({
          account_code: detail.gl_account_code,
          account_name: detail.gl_account_name || detail.gl_account_code,
          account_type: '',
          parent_account_code: '',
        })
      }
      glAccountCode.value = detail.gl_account_code
    }

    if (detail.status === 'CANCELLED' || detail.auth_status === 'C') {
      isCancelled.value = true
      errorMsg.value = 'Transaksi piutang ini sudah dibatalkan dan tidak dapat diubah.'
    }
  } catch (e: unknown) {
    const msg = e instanceof Error ? e.message : 'Gagal memuat detail transaksi piutang'
    errorMsg.value = msg
    toast.error(msg)
  } finally {
    loadingDetail.value = false
  }
}

onMounted(async () => {
  await loadLookups()
  if (editId.value !== null) {
    await loadDetail(editId.value)
  }
})

// ── Submit ────────────────────────────────────────────────────────────────────
async function submit() {
  if (isCancelled.value) return
  if (!txDate.value) { errorMsg.value = 'Tanggal transaksi wajib dipilih'; return }
  if (!debtorKey.value) { errorMsg.value = 'Debitur wajib dipilih'; return }

  const [parsedType, rawId] = debtorKey.value.split(':')
  const parsedId = Number(rawId)
  if (!['E', 'X'].includes(parsedType) || !Number.isInteger(parsedId) || parsedId <= 0) {
    errorMsg.value = 'Data debitur tidak valid'
    return
  }

  if (!amount.value || amount.value <= 0) { errorMsg.value = 'Nominal harus lebih dari 0'; return }
  if (channelType.value === 'C' && !cashAccountNo.value) { errorMsg.value = 'Rekening Kas/Bank wajib dipilih'; return }
  if (channelType.value === 'G' && !glAccountCode.value) { errorMsg.value = 'GL Account wajib dipilih'; return }

  saving.value = true
  errorMsg.value = null
  try {
    const payload: Record<string, unknown> = {
      actual_date: txDate.value,
      transaction_type: transactionType.value,
      channel_type: channelType.value,
      debtor_id: parsedId,
      debtor_type: parsedType,
      amount: Number(amount.value),
      reference_no: refNo.value.trim(),
      description: description.value.trim(),
      casher: casher.value.trim(),
    }
    if (channelType.value === 'C') {
      payload.cash_account_no = cashAccountNo.value
    } else {
      payload.gl_account_code = glAccountCode.value
    }

    const result = editId.value !== null
      ? await api.put<SubmitResponse>(`/api/finance/transaction/receivable/${editId.value}`, payload)
      : await api.post<SubmitResponse>('/api/finance/transaction/receivable', payload)

    const txSuffix = result.transaction_no ? ` (${result.transaction_no})` : ''
    if (result.status === 'AUTHORIZED') {
      toast.success(
        isEdit.value
          ? `Piutang${txSuffix} berhasil diperbarui dan disetujui.`
          : `Piutang${txSuffix} berhasil disimpan dan disetujui.`,
      )
    } else {
      toast.info(
        isEdit.value
          ? `Perubahan piutang${txSuffix} dikirim untuk otorisasi. Status: ${result.status}`
          : `Piutang${txSuffix} dikirim untuk otorisasi. Status: ${result.status}`,
      )
    }

    void router.push({ name: 'finance-transactions-receivable' })
  } catch (e: unknown) {
    const msg = e instanceof Error ? e.message : 'Gagal menyimpan piutang'
    errorMsg.value = msg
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
        type="button"
        class="flex items-center gap-1 rounded px-2 py-1 text-xs text-slate-500 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-zinc-800"
        @click="router.push({ name: 'finance-transactions-receivable' })"
      >
        <ArrowLeft class="h-3.5 w-3.5" />
        Kembali
      </button>
      <span class="text-xs text-slate-400">
        {{ isEdit ? 'Ubah transaksi pinjam atau bayar piutang' : 'Buat transaksi pinjam atau bayar piutang' }}
      </span>
    </div>

    <Alert v-if="errorMsg" variant="destructive">{{ errorMsg }}</Alert>

    <!-- Form card -->
    <div class="max-w-2xl rounded-lg border border-slate-200 bg-white dark:bg-zinc-900 overflow-hidden">
      <!-- Card header bar -->
      <div class="flex items-center justify-between bg-slate-800 px-4 py-2">
        <h2 class="font-bold text-xs tracking-widest text-white uppercase">
          {{ isEdit ? 'Edit Piutang (Pinjam / Bayar)' : 'Input Piutang (Pinjam / Bayar)' }}
        </h2>
        <span v-if="isEdit && editTransactionNo" class="bg-slate-600 text-white text-xs px-2 py-0.5 rounded font-mono">
          {{ editTransactionNo }}
        </span>
      </div>

      <!-- Loading detail banner -->
      <div v-if="loadingDetail" class="px-4 py-8 text-center text-xs text-slate-500">
        Memuat detail transaksi piutang...
      </div>

      <!-- Card body -->
      <div v-else class="p-4 space-y-3">
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="mb-1 block text-xs font-semibold text-slate-500 uppercase tracking-wide">
              Jenis Transaksi <span class="text-red-500">*</span>
            </label>
            <select
              v-model="transactionType"
              :disabled="isCancelled"
              class="w-full rounded border border-slate-200 px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:bg-slate-100 disabled:cursor-not-allowed"
            >
              <option value="P">Pinjam (EAR)</option>
              <option value="B">Bayar (PEAR)</option>
            </select>
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-slate-500 uppercase tracking-wide">
              Tanggal Transaksi <span class="text-red-500">*</span>
            </label>
            <DateField v-model="txDate" :disabled="isCancelled" />
          </div>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="mb-1 block text-xs font-semibold text-slate-500 uppercase tracking-wide">
              Channel <span class="text-red-500">*</span>
            </label>
            <select
              v-model="channelType"
              :disabled="isCancelled"
              class="w-full rounded border border-slate-200 px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:bg-slate-100 disabled:cursor-not-allowed"
            >
              <option value="C">Kas/Bank</option>
              <option value="G">Rekening Ledger</option>
            </select>
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-slate-500 uppercase tracking-wide">
              <template v-if="channelType === 'C'">Rekening Kas/Bank <span class="text-red-500">*</span></template>
              <template v-else>GL Account Code <span class="text-red-500">*</span></template>
            </label>
            <div v-show="channelType === 'C'">
              <SearchSelect
                v-model="cashAccountNo"
                :options="cashAccountSelectOptions"
                :placeholder="loadingLookups ? 'Memuat rekening kas/bank...' : 'Cari rekening kas/bank...'"
              />
              <p v-if="selectedCashAccount" class="mt-1 text-[10px] text-slate-400 font-mono">
                {{ selectedCashAccount.cash_account_no || selectedCashAccount.account_no }}
                <span v-if="selectedCashAccount.account_name && selectedCashAccount.account_name !== (selectedCashAccount.cash_account_no || selectedCashAccount.account_no)">
                  · {{ selectedCashAccount.account_name }}
                </span>
              </p>
            </div>
            <div v-show="channelType === 'G'">
              <SearchSelect
                v-model="glAccountCode"
                :options="glAccountSelectOptions"
                :placeholder="loadingLookups ? 'Memuat kode GL account...' : 'Cari kode GL account...'"
              />
              <p v-if="selectedGlAccount" class="mt-1 text-[10px] text-slate-400 font-mono">
                {{ selectedGlAccount.account_code }}
                <span v-if="selectedGlAccount.account_name && selectedGlAccount.account_name !== selectedGlAccount.account_code">
                  · {{ selectedGlAccount.account_name }}
                </span>
              </p>
            </div>
          </div>
        </div>

        <div>
          <label class="mb-1 block text-xs font-semibold text-slate-500 uppercase tracking-wide">
            Nama Debitur <span class="text-red-500">*</span>
          </label>
          <SearchSelect
            v-model="debtorKey"
            :options="debtorSelectOptions"
            :placeholder="loadingLookups ? 'Memuat daftar debitur...' : 'Cari nama debtor atau kode...'"
          />
          <p v-if="selectedDebtor" class="mt-1 text-[10px] text-slate-400 font-mono">
            {{ selectedDebtor.debtor_code || `ID #${selectedDebtor.debtor_id}` }}
          </p>
        </div>

        <div>
          <label class="mb-1 block text-xs font-semibold text-slate-500 uppercase tracking-wide">Tipe Debitur</label>
          <input
            :value="debtorTypeLabel"
            type="text"
            readonly
            class="w-full cursor-not-allowed rounded border border-slate-200 bg-slate-100 px-3 py-1.5 text-sm text-slate-500 dark:bg-zinc-800"
          />
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="mb-1 block text-xs font-semibold text-slate-500 uppercase tracking-wide">
              Nominal (Rp) <span class="text-red-500">*</span>
            </label>
            <input
              v-model.number="amount"
              type="number"
              min="1"
              step="1"
              :disabled="isCancelled"
              placeholder="Masukkan jumlah"
              class="w-full rounded border border-slate-200 px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:bg-slate-100 disabled:cursor-not-allowed"
            />
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-slate-500 uppercase tracking-wide">No. Referensi</label>
            <input
              v-model="refNo"
              type="text"
              maxlength="30"
              :disabled="isCancelled"
              placeholder="Nomor referensi (opsional)"
              class="w-full rounded border border-slate-200 px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:bg-slate-100 disabled:cursor-not-allowed"
            />
          </div>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="mb-1 block text-xs font-semibold text-slate-500 uppercase tracking-wide">Kasir</label>
            <input
              v-model="casher"
              type="text"
              maxlength="50"
              :disabled="isCancelled"
              placeholder="Nama kasir (opsional)"
              class="w-full rounded border border-slate-200 px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:bg-slate-100 disabled:cursor-not-allowed"
            />
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-slate-500 uppercase tracking-wide">Keterangan</label>
            <input
              v-model="description"
              type="text"
              maxlength="100"
              :disabled="isCancelled"
              placeholder="Deskripsi (opsional)"
              class="w-full rounded border border-slate-200 px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:bg-slate-100 disabled:cursor-not-allowed"
            />
          </div>
        </div>

        <div class="flex gap-2 pt-1">
          <button
            type="button"
            class="flex-1 border-2 border-slate-300 text-slate-600 font-semibold hover:bg-slate-50 px-4 py-2 rounded text-sm"
            @click="router.push({ name: 'finance-transactions-receivable' })"
          >
            Batal
          </button>
          <button
            type="button"
            class="flex-1 bg-emerald-600 hover:bg-emerald-700 text-white font-bold px-6 py-2 rounded text-sm shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
            :disabled="saving || loadingDetail || isCancelled"
            @click="submit"
          >
            {{ saving ? 'Menyimpan...' : isEdit ? 'Simpan Perubahan' : 'Simpan Piutang' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
