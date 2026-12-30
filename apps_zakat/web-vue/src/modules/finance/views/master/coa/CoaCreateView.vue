<script setup lang="ts">
import { ArrowLeft } from 'lucide-vue-next'
import { computed, onMounted, reactive, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'

import {
  COA_CODE_MAX, COA_CODE_PATTERN, COA_CPA_TYPES, COA_NAME_MAX, COA_TYPE_OPTIONS,
} from '@/modules/finance/views/master/coa/coa-types'
import Alert from '@/shared/components/Alert.vue'
import Input from '@/shared/components/Input.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import HelpHint from '@/shared/components/guide/HelpHint.vue'
import Select from '@/shared/components/Select.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

interface CoaOption { code: string; name: string | null; type_code: string | null; is_detail: boolean }
interface CoaList { rows: CoaOption[]; pagination: { total_pages: number } }

const router = useRouter()
const toast = useToast()

const form = reactive({
  account_code: '',
  account_name: '',
  account_type: 'A',
  parent_account_code: '',
  is_detail: false,
  cpa_account_code: '',
})
const submitting = shallowRef(false)
const loadingLookup = shallowRef(false)
const formError = shallowRef<string | null>(null)

// Daftar akun untuk lookup induk (non-detail) & CPA (detail bertipe Hutang/Saldo Dana) — satu kali muat.
const headerAccounts = shallowRef<CoaOption[]>([])
const cpaAccounts = shallowRef<CoaOption[]>([])

async function fetchAll(query: string): Promise<CoaOption[]> {
  const first = await api.get<CoaList>(`/api/finance/master/coa/accounts?${query}&page=1&page_size=500`)
  const rest = await Promise.all(
    Array.from({ length: Math.max(0, first.pagination.total_pages - 1) }, (_, i) =>
      api.get<CoaList>(`/api/finance/master/coa/accounts?${query}&page=${i + 2}&page_size=500`)),
  )
  return [...first.rows, ...rest.flatMap(r => r.rows)]
}

async function loadLookups() {
  loadingLookup.value = true
  try {
    const [headers, cpa] = await Promise.all([
      fetchAll('is_detail=F'),
      fetchAll('is_detail=T&type=L,E'),
    ])
    headerAccounts.value = headers
    cpaAccounts.value = cpa
  } catch (e: unknown) {
    formError.value = e instanceof ApiError ? e.message : 'Gagal memuat daftar akun'
  } finally {
    loadingLookup.value = false
  }
}

const label = (a: CoaOption) => `${a.code} — ${a.name ?? ''}`
// Induk harus non-detail dan satu tipe dengan akun baru
const parentOptions = computed(() =>
  headerAccounts.value
    .filter(a => a.type_code === form.account_type)
    .map(a => ({ value: a.code, label: label(a) })))
const cpaOptions = computed(() => cpaAccounts.value.map(a => ({ value: a.code, label: label(a) })))

const needsCpa = computed(() => form.is_detail && COA_CPA_TYPES.includes(form.account_type))

// Ganti tipe → induk di-clear (parity legacy); CPA hanya relevan untuk Pendapatan/Biaya detail
watch(() => form.account_type, () => { form.parent_account_code = '' })
watch(needsCpa, (v) => { if (!v) form.cpa_account_code = '' })

function validate(): string | null {
  const code = form.account_code.trim()
  if (!form.parent_account_code) return 'Rekening induk wajib dipilih'
  if (!code) return 'Kode rekening wajib diisi'
  if (code.length > COA_CODE_MAX) return `Kode rekening maksimal ${COA_CODE_MAX} karakter`
  if (!COA_CODE_PATTERN.test(code)) return 'Kode rekening hanya boleh huruf, angka, titik, atau strip'
  if (!form.account_name.trim()) return 'Nama rekening wajib diisi'
  if (form.account_name.trim().length > COA_NAME_MAX) return `Nama rekening maksimal ${COA_NAME_MAX} karakter`
  if (needsCpa.value && !form.cpa_account_code) return 'Keterhubungan CPA wajib untuk akun detail Pendapatan/Biaya'
  return null
}

async function submit() {
  const problem = validate()
  if (problem) {
    formError.value = problem
    return
  }
  formError.value = null
  submitting.value = true
  try {
    await api.post('/api/finance/monitoring/authorization/save-and-submit/', {
      entity_type: 'coa',
      module: 'keuangan',
      payload: {
        action: 'create',
        account_code: form.account_code.trim(),
        account_name: form.account_name.trim(),
        account_type: form.account_type,
        parent_account_code: form.parent_account_code,
        is_detail: form.is_detail,
        cpa_account_code: needsCpa.value ? form.cpa_account_code : null,
      },
    })
    toast.success('Permintaan tambah rekening dikirim untuk otorisasi')
    void router.push({ name: 'finance-coa' })
  } catch (e: unknown) {
    formError.value = e instanceof Error ? e.message : 'Gagal mengirim pengajuan'
    toast.error(formError.value)
  } finally {
    submitting.value = false
  }
}

onMounted(() => { void loadLookups() })
</script>

<template>
  <div class="space-y-4">
    <div class="flex items-center gap-2">
      <button
        class="flex items-center gap-1 rounded px-2 py-1 text-xs text-muted hover:bg-surface-muted hover:text-foreground"
        @click="router.push({ name: 'finance-coa' })"
      >
        <ArrowLeft class="h-3.5 w-3.5" />
        Kembali
      </button>
    </div>
    <p class="text-xs text-subtle">Permintaan akan diproses melalui otorisasi supervisor</p>

    <Alert v-if="formError" variant="destructive">{{ formError }}</Alert>

    <div class="max-w-lg overflow-hidden rounded-lg border border-border bg-surface">
      <div class="flex items-center justify-between bg-slate-800 px-4 py-2">
        <h2 class="text-xs font-bold uppercase tracking-widest text-white">Tambah Rekening COA</h2>
      </div>
      <div class="space-y-3 p-4">
        <div data-guide="coa.type" class="grid grid-cols-2 gap-3">
          <div>
            <label class="mb-1 block text-xs font-medium text-muted">Tipe Rekening <span class="text-red-500">*</span></label>
            <Select v-model="form.account_type">
              <option v-for="t in COA_TYPE_OPTIONS" :key="t.code" :value="t.code">{{ t.label }}</option>
            </Select>
          </div>
          <div class="flex items-end pb-1.5">
            <label class="flex cursor-pointer items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted">
              <input v-model="form.is_detail" type="checkbox" class="rounded" />
              Rekening Detail
              <HelpHint guide="finance-coa-create" hint="detail" />
            </label>
          </div>
        </div>

        <div data-guide="coa.parent">
          <label class="mb-1 block text-xs font-medium text-muted">Rekening Induk <span class="text-red-500">*</span></label>
          <SearchSelect
            v-model="form.parent_account_code"
            :options="parentOptions"
            :loading="loadingLookup"
            placeholder="Pilih rekening induk (grup, tipe sama)"
          />
        </div>

        <div data-guide="coa.code-name" class="grid grid-cols-2 gap-3">
          <div>
            <label class="mb-1 block text-xs font-medium text-muted">Kode Rekening <span class="text-red-500">*</span></label>
            <Input v-model="form.account_code" placeholder="mis. 510101" :maxlength="COA_CODE_MAX" />
          </div>
          <div>
            <label class="mb-1 block text-xs font-medium text-muted">Nama Rekening <span class="text-red-500">*</span></label>
            <Input v-model="form.account_name" placeholder="Nama rekening" :maxlength="COA_NAME_MAX" />
          </div>
        </div>

        <div v-if="needsCpa">
          <label class="mb-1 block text-xs font-medium text-muted">Keterhubungan CPA <span class="text-red-500">*</span></label>
          <SearchSelect
            v-model="form.cpa_account_code"
            :options="cpaOptions"
            :loading="loadingLookup"
            placeholder="Pilih rekening detail Hutang/Saldo Dana"
          />
        </div>

        <p class="text-2xs text-subtle">
          Rekening baru aktif setelah disetujui supervisor. Rekening detail otomatis dibuatkan instance untuk
          seluruh cabang.
        </p>

        <div class="flex gap-2 pt-1">
          <button
            class="flex-1 rounded border-2 border-border-strong px-4 py-2 text-sm font-semibold text-secondary hover:bg-surface-muted disabled:cursor-not-allowed disabled:opacity-50"
            :disabled="submitting"
            @click="router.push({ name: 'finance-coa' })"
          >
            Batal
          </button>
          <button
            class="flex-1 rounded bg-emerald-600 px-6 py-2 text-sm font-bold text-white shadow-sm hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-50"
            data-guide="coa.submit"
            :disabled="submitting"
            @click="submit"
          >
            {{ submitting ? 'Mengirim...' : 'Submit Otorisasi' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
