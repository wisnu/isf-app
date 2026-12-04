<script setup lang="ts">
import { ArrowLeftRight } from 'lucide-vue-next'
import { computed, onMounted, shallowRef } from 'vue'
import { useRouter } from 'vue-router'

import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import { api } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { todayIso } from '@/shared/utils/date'

// ── Types ─────────────────────────────────────────────────────────────────────
interface CashAccountOption {
  cash_account_no: string
  accountno: string
  account_name: string
  branch_code: string
  balance: number | null
  cash_account_type: string
}

interface SelectOption {
  value: string
  label: string
}

// ── State ─────────────────────────────────────────────────────────────────────
const router = useRouter()
const toast = useToast()
const today = todayIso()

const saving = shallowRef(false)
const formError = shallowRef<string | null>(null)

const formDate = shallowRef(today)
const formAmount = shallowRef<number | null>(null)
const formDescription = shallowRef('')
const formRefNo = shallowRef('')

// Raw account data (used for balance display and submit payload)
const allAccounts = shallowRef<CashAccountOption[]>([])

// SearchSelect v-model: plain cash_account_no string
const sourceSelectedValue = shallowRef('')
const destSelectedValue = shallowRef('')

const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0 })
const fmt = (n: number) => idr.format(n)

// ── Options ───────────────────────────────────────────────────────────────────
const accountOptions = computed<SelectOption[]>(() =>
  allAccounts.value.map((a) => ({
    value: a.cash_account_no,
    label: `${a.cash_account_no}  ${a.account_name}`,
  }))
)

// ── Derived selected objects (for metadata display & submit) ──────────────────
const sourceAccount = computed<CashAccountOption | null>(
  () => allAccounts.value.find((a) => a.cash_account_no === sourceSelectedValue.value) ?? null
)

const destAccount = computed<CashAccountOption | null>(
  () => allAccounts.value.find((a) => a.cash_account_no === destSelectedValue.value) ?? null
)

// ── Load accounts on mount ────────────────────────────────────────────────────
async function loadAccounts() {
  try {
    const res = await api.get<{ rows: CashAccountOption[] }>(
      '/api/finance/transaction/inter-account-transfer/lookup/cash-accounts?search='
    )
    allAccounts.value = res.rows ?? []
  } catch {
    allAccounts.value = []
  }
}

onMounted(loadAccounts)

// ── Submit ────────────────────────────────────────────────────────────────────
async function submit() {
  if (!sourceAccount.value) { formError.value = 'Rekening Sumber wajib dipilih'; return }
  if (!destAccount.value) { formError.value = 'Rekening Tujuan wajib dipilih'; return }
  if (sourceAccount.value.cash_account_no === destAccount.value.cash_account_no) {
    formError.value = 'Rekening Sumber dan Tujuan tidak boleh sama'
    return
  }
  if (!formAmount.value || formAmount.value <= 0) {
    formError.value = 'Nominal transfer harus lebih dari 0'
    return
  }

  saving.value = true
  formError.value = null
  try {
    const result = await api.post<{ submission_id: number; status: string; transaction_id: number | null }>(
      '/api/finance/transaction/inter-account-transfer/',
      {
        actual_date: formDate.value,
        source_account_no: sourceAccount.value.cash_account_no,
        dest_account_no: destAccount.value.cash_account_no,
        amount: formAmount.value,
        description: formDescription.value,
        reference_no: formRefNo.value,
      }
    )
    if (result.status === 'AUTHORIZED') toast.success('Transfer berhasil. No. Transaksi tersimpan.')
    else toast.info(`Transfer dikirim untuk otorisasi. Status: ${result.status}`)
    void router.push({ name: 'finance-transactions-fund-transfer' })
  } catch (e: unknown) {
    formError.value = e instanceof Error ? e.message : 'Gagal menyimpan transfer'
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Input Transfer Antar Rekening" subtitle="Transfer dana antara rekening kas dan bank" />

    <div class="rounded-xl border border-border bg-surface p-6 space-y-4 max-w-xl">
      <Alert v-if="formError" variant="destructive">{{ formError }}</Alert>

      <!-- Tanggal -->
      <div>
        <label class="mb-1 block text-xs font-medium text-muted-foreground">Tanggal Transaksi <span class="text-red-500">*</span></label>
        <DateField v-model="formDate" />
      </div>

      <!-- Rekening Sumber -->
      <div>
        <label class="mb-1 block text-xs font-medium text-muted-foreground">Rekening Sumber <span class="text-red-500">*</span></label>
        <SearchSelect
          v-model="sourceSelectedValue"
          :options="accountOptions"
          placeholder="Cari nama rekening atau nomor..."
        />
        <p v-if="sourceAccount" class="mt-1 text-[10px] text-muted-foreground font-mono">
          {{ sourceAccount.cash_account_no }}
          <span v-if="sourceAccount.balance !== null"> · Saldo: {{ fmt(sourceAccount.balance) }}</span>
        </p>
      </div>

      <!-- Rekening Tujuan -->
      <div>
        <label class="mb-1 block text-xs font-medium text-muted-foreground">Rekening Tujuan <span class="text-red-500">*</span></label>
        <SearchSelect
          v-model="destSelectedValue"
          :options="accountOptions"
          placeholder="Cari nama rekening atau nomor..."
        />
        <p v-if="destAccount" class="mt-1 text-[10px] text-muted-foreground font-mono">
          {{ destAccount.cash_account_no }}
          <span v-if="destAccount.balance !== null"> · Saldo: {{ fmt(destAccount.balance) }}</span>
        </p>
      </div>

      <!-- Nominal -->
      <div>
        <label class="mb-1 block text-xs font-medium text-muted-foreground">Nominal (Rp) <span class="text-red-500">*</span></label>
        <input
          v-model.number="formAmount"
          type="number"
          min="1"
          step="1"
          placeholder="Masukkan jumlah transfer"
          class="w-full rounded-md border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
        />
      </div>

      <!-- Keterangan -->
      <div>
        <label class="mb-1 block text-xs font-medium text-muted-foreground">Keterangan</label>
        <input
          v-model="formDescription"
          type="text"
          maxlength="100"
          placeholder="Deskripsi transfer (opsional)"
          class="w-full rounded-md border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
        />
      </div>

      <!-- No. Referensi -->
      <div>
        <label class="mb-1 block text-xs font-medium text-muted-foreground">No. Referensi</label>
        <input
          v-model="formRefNo"
          type="text"
          maxlength="30"
          placeholder="Nomor referensi (opsional)"
          class="w-full rounded-md border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
        />
      </div>

      <div class="flex justify-end gap-2 pt-2">
        <Button variant="ghost" :disabled="saving" @click="router.push({ name: 'finance-transactions-fund-transfer' })">
          Batal
        </Button>
        <Button :disabled="saving" @click="submit">
          <ArrowLeftRight class="mr-1.5 h-4 w-4" />
          {{ saving ? 'Menyimpan...' : 'Simpan Transfer' }}
        </Button>
      </div>
    </div>
  </div>
</template>
