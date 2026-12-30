<script setup lang="ts">
import { ArrowLeft } from 'lucide-vue-next'
import { computed, onMounted, reactive, ref, shallowRef } from 'vue'
import { useRouter } from 'vue-router'

import Alert from '@/shared/components/Alert.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import { api, ApiError } from '@/shared/api/client'
import { useAuthStore } from '@/app/stores/auth.store'
import { useToast } from '@/shared/composables/useToast'
import { FUND_CATEGORY_OPTIONS } from '@/modules/finance/components/cash/cash-options'

// Form tambah/ubah rekening kas lewat otorisasi (save-and-submit). Dipakai Kas Besar (`cash_branch`)
// dan Kas Kecil (`petty_cash`). Edit: cabang & valuta dikunci (No. Rekening memuatnya).
const props = defineProps<{
  kind: 'cash_branch' | 'petty_cash'
  accountNo?: string
  listRoute: string
}>()

interface SelectOption { value: string; label: string }
interface Detail {
  account_no: string
  account_name: string | null
  cash_code: string | null
  account_interface: string | null
  currency_code: string | null
  branch_code: string | null
  holder_username: string | null
  fund_category: string | null
}

const router = useRouter()
const toast = useToast()
const auth = useAuthStore()

const isPetty = computed(() => props.kind === 'petty_cash')
const isEdit = computed(() => Boolean(props.accountNo))
const base = computed(() => (isPetty.value ? '/api/finance/master/petty-cash' : '/api/finance/master/cash-branch'))
const title = computed(() => {
  const noun = isPetty.value ? 'Kas Kecil' : 'Kas Besar'
  return isEdit.value ? `Ubah Rekening ${noun}` : `Tambah Rekening ${noun}`
})

const lookupBranches = ref<SelectOption[]>([])
const lookupCurrencies = ref<SelectOption[]>([])
const lookupGlAccounts = ref<SelectOption[]>([])
const lookupHolders = ref<SelectOption[]>([])
const loading = shallowRef(true)
const submitting = shallowRef(false)
const formError = shallowRef<string | null>(null)

const form = reactive({
  account_name: '',
  branch_code: '',
  currency_code: '',
  account_interface: '',
  cash_code: '',
  opening_date: '',
  holder_username: '',
  fund_category: '',
})

async function loadHolders(search = '') {
  if (!isPetty.value) return
  const q = search ? `?search=${encodeURIComponent(search)}` : ''
  const res = await api.get<{ data: { username: string; name: string | null }[] }>(`${base.value}/lookup/users${q}`)
  const opts = (res.data ?? []).map((u) => ({ value: u.username, label: `${u.username}${u.name ? ' — ' + u.name : ''}` }))
  // pertahankan pemegang terpilih agar labelnya tetap tampil
  if (form.holder_username && !opts.some((o) => o.value === form.holder_username)) {
    opts.unshift({ value: form.holder_username, label: form.holder_username })
  }
  lookupHolders.value = opts
}

async function loadAll() {
  loading.value = true
  try {
    const [branches, currencies, gl] = await Promise.all([
      api.get<{ data: { branch_code: string; branch_name: string | null }[] }>(`${base.value}/lookup/branches`),
      api.get<{ data: { currency_code: string; short_name: string | null }[] }>(`${base.value}/lookup/currencies`),
      api.get<{ data: { account_code: string; account_name: string | null }[] }>(`${base.value}/lookup/gl_accounts`),
    ])
    lookupBranches.value = (branches.data ?? []).map((b) => ({ value: b.branch_code, label: `${b.branch_code} — ${b.branch_name ?? ''}` }))
    lookupCurrencies.value = (currencies.data ?? []).map((c) => ({
      value: c.currency_code,
      label: `${c.currency_code}${c.short_name && c.short_name !== c.currency_code ? ' — ' + c.short_name : ''}`,
    }))
    lookupGlAccounts.value = (gl.data ?? []).map((a) => ({ value: a.account_code, label: `${a.account_code} — ${a.account_name ?? ''}` }))

    if (isEdit.value) {
      const d = await api.get<Detail>(`${base.value}/accounts/${encodeURIComponent(props.accountNo as string)}`)
      form.account_name = d.account_name ?? ''
      form.branch_code = d.branch_code ?? ''
      form.currency_code = d.currency_code ?? ''
      form.account_interface = d.account_interface ?? ''
      form.cash_code = d.cash_code ?? ''
      form.holder_username = d.holder_username ?? ''
      form.fund_category = d.fund_category ?? ''
      // opsi GL terpilih bisa di luar 50 teratas lookup
      if (d.account_interface && !lookupGlAccounts.value.some((o) => o.value === d.account_interface)) {
        lookupGlAccounts.value.unshift({ value: d.account_interface, label: d.account_interface })
      }
    } else if (auth.user?.primary_branch && auth.user.branch_access !== 'all') {
      form.branch_code = auth.user.primary_branch
    }
    await loadHolders()
  } catch (e: unknown) {
    const msg = e instanceof ApiError ? e.message : 'Gagal memuat data'
    formError.value = msg
    toast.error(msg)
  } finally {
    loading.value = false
  }
}

function validate(): string | null {
  if (!form.account_name.trim()) return 'Nama Rekening wajib diisi'
  if (form.account_name.trim().length > 50) return 'Nama Rekening maksimal 50 karakter'
  if (!isEdit.value && !form.branch_code) return 'Cabang wajib dipilih'
  if (!isEdit.value && !form.currency_code) return 'Valuta wajib dipilih'
  if (!form.account_interface) return 'GL Interface wajib dipilih'
  if (form.cash_code.trim().length > 10) return 'Kode Kas maksimal 10 karakter'
  return null
}

async function submit() {
  formError.value = null
  const err = validate()
  if (err) { formError.value = err; toast.error(err); return }

  const payload: Record<string, unknown> = {
    action: isEdit.value ? 'edit' : 'create',
    account_name: form.account_name.trim(),
    branch_code: form.branch_code,
    account_interface: form.account_interface,
    cash_code: form.cash_code.trim() || null,
  }
  if (isEdit.value) payload.account_no = props.accountNo
  else {
    payload.currency_code = form.currency_code
    payload.opening_date = form.opening_date || null
  }
  if (isPetty.value) {
    payload.holder_username = form.holder_username || null
    payload.fund_category = form.fund_category || null
  }

  submitting.value = true
  try {
    await api.post('/api/finance/monitoring/authorization/save-and-submit/', {
      entity_type: props.kind,
      module: 'keuangan',
      payload,
    })
    toast.success(isEdit.value ? 'Perubahan rekening dikirim untuk otorisasi' : 'Permintaan tambah rekening dikirim untuk otorisasi')
    void router.push(props.listRoute)
  } catch (e: unknown) {
    const msg = e instanceof ApiError ? e.message : 'Gagal mengirim pengajuan'
    formError.value = msg
    toast.error(msg)
  } finally {
    submitting.value = false
  }
}

onMounted(loadAll)
</script>

<template>
  <div class="space-y-4">
    <div class="flex items-center gap-2">
      <button
        class="flex items-center gap-1 rounded px-2 py-1 text-xs text-muted hover:bg-surface-muted hover:text-foreground"
        @click="router.push(listRoute)"
      >
        <ArrowLeft class="h-3.5 w-3.5" />
        Kembali
      </button>
    </div>
    <p class="text-xs text-subtle">Permintaan akan diproses melalui otorisasi supervisor</p>

    <Alert v-if="formError" variant="destructive">{{ formError }}</Alert>

    <div class="rounded-lg border border-border bg-surface overflow-hidden max-w-xl">
      <div class="flex items-center justify-between bg-slate-800 px-4 py-2">
        <h2 class="font-bold text-xs tracking-widest text-white uppercase">{{ title }}</h2>
      </div>
      <div class="p-4 space-y-3">
        <div v-if="loading" class="space-y-4">
          <div v-for="i in 4" :key="i" class="space-y-1.5">
            <div class="h-3 w-24 rounded bg-slate-200/60 animate-pulse" />
            <div class="h-9 w-full rounded bg-surface-muted animate-pulse" />
          </div>
        </div>

        <template v-else>
          <div>
            <label class="mb-1 block text-xs font-medium text-muted">No. Rekening</label>
            <input
              :value="accountNo ?? '<AUTOGENERATED>'"
              disabled
              class="w-full rounded border border-border bg-surface-muted px-3 py-1.5 text-sm font-mono text-subtle cursor-not-allowed"
            />
          </div>

          <div data-guide="cash-account-form.name">
            <label class="mb-1 block text-xs font-medium text-muted">
              Nama Rekening <span class="text-red-500">*</span>
            </label>
            <Input v-model="form.account_name" :placeholder="isPetty ? 'mis. Petty Cash Operasional' : 'mis. Rekening Kas Besar Cabang Pusat'" />
          </div>

          <div data-guide="cash-account-form.branch" class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">
                Cabang <span v-if="!isEdit" class="text-red-500">*</span>
                <span v-else class="text-2xs text-subtle">(tidak bisa diubah)</span>
              </label>
              <SearchSelect v-model="form.branch_code" :options="lookupBranches" placeholder="Pilih cabang..." :class="isEdit ? 'pointer-events-none opacity-60' : ''" />
            </div>
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">
                Valuta <span v-if="!isEdit" class="text-red-500">*</span>
                <span v-else class="text-2xs text-subtle">(tidak bisa diubah)</span>
              </label>
              <SearchSelect v-model="form.currency_code" :options="lookupCurrencies" placeholder="Pilih valuta..." :class="isEdit ? 'pointer-events-none opacity-60' : ''" />
            </div>
          </div>

          <div data-guide="cash-account-form.gl" class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">
                GL Interface <span class="text-red-500">*</span>
              </label>
              <SearchSelect v-model="form.account_interface" :options="lookupGlAccounts" placeholder="Cari akun GL..." />
            </div>
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">
                Kode Kas <span class="text-subtle normal-case">(opsional)</span>
              </label>
              <Input v-model="form.cash_code" placeholder="Kode kas unik (opsional)" class="font-mono" />
            </div>
          </div>

          <div v-if="isPetty" data-guide="cash-account-form.holder" class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">
                Pemegang Kas <span class="text-subtle normal-case">(opsional)</span>
              </label>
              <SearchSelect
                v-model="form.holder_username"
                :options="lookupHolders"
                remote
                all-label="— Tanpa pemegang —"
                placeholder="Cari user..."
                @search="loadHolders"
              />
            </div>
            <div>
              <label class="mb-1 block text-xs font-medium text-muted">
                Jenis Dana Default <span class="text-subtle normal-case">(opsional)</span>
              </label>
              <SearchSelect
                v-model="form.fund_category"
                :options="FUND_CATEGORY_OPTIONS"
                all-label="— Tidak ditentukan —"
                placeholder="Pilih jenis dana..."
              />
            </div>
          </div>

          <div v-if="!isEdit">
            <label class="mb-1 block text-xs font-medium text-muted">Tgl Buka <span class="text-subtle normal-case">(default hari ini)</span></label>
            <DateField v-model="form.opening_date" />
          </div>

          <div data-guide="cash-account-form.submit" class="flex gap-2 pt-1">
            <button
              class="flex-1 border-2 border-border-strong text-secondary font-semibold hover:bg-surface-muted px-4 py-2 rounded text-sm disabled:opacity-50 disabled:cursor-not-allowed"
              :disabled="submitting"
              @click="router.push(listRoute)"
            >
              Batal
            </button>
            <button
              class="flex-1 bg-emerald-600 hover:bg-emerald-700 text-white font-bold px-6 py-2 rounded text-sm shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
              :disabled="submitting"
              @click="submit"
            >
              {{ submitting ? 'Mengirim...' : isEdit ? 'Ajukan Perubahan' : 'Ajukan Penambahan' }}
            </button>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>
