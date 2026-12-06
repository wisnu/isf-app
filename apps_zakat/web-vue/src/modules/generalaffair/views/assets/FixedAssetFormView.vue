<script setup lang="ts">
import { ArrowLeft } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { useAuthStore } from '@/app/stores/auth.store'
import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import AmountInput from '@/shared/components/AmountInput.vue'
import BranchSelect from '@/shared/components/BranchSelect.vue'
import DateField from '@/shared/components/DateField.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import { useToast } from '@/shared/composables/useToast'
import { todayIso } from '@/shared/utils/date'

interface AssetTypeLookup {
  asset_type_id: number
  code: string | null
  name: string
  parent_type_code: string | null
  parent_type_name: string | null
  depreciation_months: number
  is_depreciable: 'T' | 'F'
}

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const toast = useToast()

const isEdit = computed(() => Boolean(route.params.id))
const assetId = computed(() => (route.params.id ? Number(route.params.id) : null))
const isAllBranch = computed(() => auth.user?.branch_access === 'all')

const loading = shallowRef(false)
const saving = shallowRef(false)
const formError = shallowRef<string | null>(null)
const assetTypes = ref<AssetTypeLookup[]>([])

const form = ref({
  register_number: '',
  asset_type_id: '' as string | number,
  name: '',
  model: '',
  category: 'T' as 'T' | 'K',
  fund_entity: '' as string | number,
  description: '',
  register_date: todayIso(),
  init_value: null as number | null,
  is_insured: 'F' as 'T' | 'F',
  insurance_due_date: '',
  stnk_due_date: '',
  branch_code: auth.user?.primary_branch ?? '001',
  status: '1' as '1' | '2',
  retire_date: '',
  retire_reason: '',
  retire_description: '',
})

const initialInitValue = shallowRef<number | null>(null)

const typeOptions = computed(() =>
  assetTypes.value.map(t => ({
    value: t.asset_type_id,
    label: t.parent_type_name ? `${t.name} (${t.parent_type_name})` : t.name,
  })),
)

const selectedType = computed(() =>
  assetTypes.value.find(t => t.asset_type_id === Number(form.value.asset_type_id)) ?? null,
)
const isVehicle = computed(() => selectedType.value?.parent_type_code === '03')

const needsAuthorization = computed(() => {
  if (!isEdit.value) return false
  if (form.value.status === '2') return true
  if (initialInitValue.value !== null && Number(form.value.init_value ?? 0) !== initialInitValue.value) {
    return true
  }
  return false
})

async function loadTypes() {
  try {
    const res = await api.get<{ rows: AssetTypeLookup[] }>('/api/generalaffair/assets/lookup/types')
    assetTypes.value = res.rows ?? []
  } catch {
    toast.error('Gagal memuat lookup jenis aset')
  }
}

async function loadExisting() {
  if (!isEdit.value || !assetId.value) return
  loading.value = true
  try {
    const d = await api.get<Record<string, any>>(`/api/generalaffair/assets/${assetId.value}`)
    form.value = {
      register_number: d.register_number ?? '',
      asset_type_id: d.asset_type_id ?? '',
      name: d.name ?? '',
      model: d.model ?? '',
      category: d.category === 'K' ? 'K' : 'T',
      fund_entity: d.fund_entity ?? '',
      description: d.description ?? '',
      register_date: d.register_date ?? todayIso(),
      init_value: d.init_value != null ? Number(d.init_value) : null,
      is_insured: d.is_insured === 'T' ? 'T' : 'F',
      insurance_due_date: d.insurance_due_date ?? '',
      stnk_due_date: d.stnk_due_date ?? '',
      branch_code: d.branch_code ?? '001',
      status: d.status === '2' ? '2' : '1',
      retire_date: d.retire_date ?? '',
      retire_reason: d.retire_reason ?? '',
      retire_description: d.retire_description ?? '',
    }
    initialInitValue.value = d.init_value != null ? Number(d.init_value) : null
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat data aset')
    router.push({ name: 'generalaffair-asset-list' })
  } finally {
    loading.value = false
  }
}

function validate(): string | null {
  if (!form.value.register_number.trim()) return 'Nomor register aset wajib diisi'
  if (!form.value.asset_type_id) return 'Jenis aset wajib dipilih'
  if (!form.value.name.trim()) return 'Nama aset wajib diisi'
  if (form.value.category === 'K' && !form.value.fund_entity) {
    return 'Jenis dana wajib dipilih untuk Aset Kelolaan'
  }
  if (!form.value.register_date) return 'Tanggal perolehan wajib diisi'
  if (!form.value.init_value || form.value.init_value <= 0) return 'Nilai perolehan harus lebih dari 0'
  if (form.value.is_insured === 'T' && !form.value.insurance_due_date) {
    return 'Tanggal jatuh tempo asuransi wajib diisi'
  }
  if (isEdit.value && form.value.status === '2') {
    if (!form.value.retire_date) return 'Tanggal penghapusan wajib diisi'
    if (!form.value.retire_reason) return 'Alasan penghapusan wajib dipilih'
  }
  return null
}

async function submitForm() {
  formError.value = null
  const errMsg = validate()
  if (errMsg) {
    formError.value = errMsg
    return
  }

  saving.value = true
  try {
    const payload: Record<string, unknown> = {
      register_number: form.value.register_number.trim(),
      asset_type_id: Number(form.value.asset_type_id),
      name: form.value.name.trim(),
      model: form.value.model.trim() || null,
      category: form.value.category,
      fund_entity: form.value.category === 'K' ? Number(form.value.fund_entity) : null,
      description: form.value.description.trim() || null,
      register_date: form.value.register_date,
      init_value: form.value.init_value,
      is_insured: form.value.is_insured,
      insurance_due_date: form.value.is_insured === 'T' ? form.value.insurance_due_date : null,
      stnk_due_date: isVehicle.value && form.value.stnk_due_date ? form.value.stnk_due_date : null,
    }
    if (!isEdit.value) {
      if (isAllBranch.value && form.value.branch_code) {
        payload.branch_code = form.value.branch_code
      }
      await api.post('/api/generalaffair/assets', payload)
      toast.success('Aset tetap berhasil ditambahkan')
    } else if (assetId.value) {
      payload.status = form.value.status
      payload.retire_date = form.value.status === '2' ? form.value.retire_date : null
      payload.retire_reason = form.value.status === '2' ? form.value.retire_reason : null
      payload.retire_description =
        form.value.status === '2' ? (form.value.retire_description.trim() || null) : null
      const res = await api.put<{ requires_approval?: boolean }>(
        `/api/generalaffair/assets/${assetId.value}`,
        payload,
      )
      if (res?.requires_approval) {
        toast.success('Perubahan nilai/penghapusan aset diajukan untuk otorisasi SPVGA')
      } else {
        toast.success('Data aset berhasil diperbarui')
      }
    }
    router.push({ name: 'generalaffair-asset-list' })
  } catch (e) {
    const msg = e instanceof ApiError ? e.message : 'Gagal menyimpan data aset'
    formError.value = msg
    toast.error(msg)
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  await loadTypes()
  await loadExisting()
})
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
      <span class="text-xs text-subtle">{{ isEdit ? 'Ubah Data Asset' : 'Registrasi Asset Baru' }}</span>
    </div>

    <Alert v-if="formError" variant="destructive">{{ formError }}</Alert>
    <Alert v-if="needsAuthorization">
      Perubahan nilai perolehan atau penghapusan aset akan dikirim ke antrean otorisasi SPVGA (maker-checker).
    </Alert>

    <div v-if="loading" class="rounded-lg border border-border bg-surface p-8 text-center text-xs text-muted">
      Memuat data aset...
    </div>

    <template v-else>
      <!-- Card 1: Data Aset -->
      <div class="rounded-lg border border-border bg-surface overflow-hidden">
        <div class="flex items-center justify-between bg-surface-muted border-b border-border px-4 py-2">
          <h2 class="font-bold text-xs tracking-widest text-foreground uppercase">Data Aset</h2>
          <span v-if="selectedType" class="text-2xs text-muted">
            Masa Manfaat: {{ selectedType.depreciation_months }} bulan
          </span>
        </div>
        <div class="p-4 grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
              Nomor Register <span class="text-red-500">*</span>
            </label>
            <input
              v-model="form.register_number"
              maxlength="20"
              placeholder="Contoh: INV-2026-001"
              class="h-9 w-full rounded border border-border bg-surface px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>

          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
              Jenis Asset <span class="text-red-500">*</span>
            </label>
            <SearchSelect v-model="form.asset_type_id" :options="typeOptions" placeholder="Pilih jenis asset..." />
          </div>

          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
              Nama Asset <span class="text-red-500">*</span>
            </label>
            <input
              v-model="form.name"
              maxlength="100"
              placeholder="Nama aset tetap"
              class="h-9 w-full rounded border border-border bg-surface px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>

          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Model / Merk</label>
            <input
              v-model="form.model"
              maxlength="100"
              placeholder="Opsional"
              class="h-9 w-full rounded border border-border bg-surface px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>

          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
              Kategori Asset <span class="text-red-500">*</span>
            </label>
            <select
              v-model="form.category"
              class="h-9 w-full rounded border border-border bg-surface px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              <option value="T">Aset Tetap</option>
              <option value="K">Aset Kelolaan</option>
            </select>
          </div>

          <div v-if="form.category === 'K'">
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
              Jenis Dana <span class="text-red-500">*</span>
            </label>
            <select
              v-model="form.fund_entity"
              class="h-9 w-full rounded border border-border bg-surface px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              <option value="" disabled>Pilih jenis dana...</option>
              <option :value="1">Zakat</option>
              <option :value="2">Infaq Terikat</option>
              <option :value="3">Infaq Tidak Terikat</option>
              <option :value="4">Wakaf</option>
            </select>
          </div>

          <div v-if="!isEdit && isAllBranch">
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Cabang</label>
            <BranchSelect
              v-model="form.branch_code"
              endpoint="/api/generalaffair/assets/lookup/branches"
              placeholder="Pilih cabang..."
            />
          </div>

          <div class="sm:col-span-2">
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Deskripsi</label>
            <textarea
              v-model="form.description"
              rows="2"
              maxlength="300"
              class="w-full rounded border border-border bg-surface px-3 py-1.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-indigo-500 resize-y min-h-[72px]"
            />
          </div>
        </div>
      </div>

      <!-- Card 2: Informasi Perolehan & Asuransi -->
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-3">
        <div class="rounded-lg border border-border bg-surface overflow-hidden">
          <div class="bg-surface-muted border-b border-border px-4 py-2">
            <h2 class="font-bold text-xs tracking-widest text-foreground uppercase">Informasi Perolehan</h2>
          </div>
          <div class="p-4 space-y-3">
            <div>
              <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
                Tgl Perolehan / Pembelian <span class="text-red-500">*</span>
              </label>
              <DateField v-model="form.register_date" />
            </div>
            <div>
              <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
                Nilai Perolehan <span class="text-red-500">*</span>
              </label>
              <AmountInput v-model="form.init_value" placeholder="0" />
            </div>
          </div>
        </div>

        <div class="rounded-lg border border-border bg-surface overflow-hidden">
          <div class="bg-surface-muted border-b border-border px-4 py-2">
            <h2 class="font-bold text-xs tracking-widest text-foreground uppercase">Asuransi & Kendaraan</h2>
          </div>
          <div class="p-4 space-y-3">
            <div>
              <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Status Asuransi</label>
              <select
                v-model="form.is_insured"
                class="h-9 w-full rounded border border-border bg-surface px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="F">Tidak Berasuransi</option>
                <option value="T">Berasuransi</option>
              </select>
            </div>
            <div v-if="form.is_insured === 'T'">
              <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
                Tgl Jatuh Tempo Asuransi <span class="text-red-500">*</span>
              </label>
              <DateField v-model="form.insurance_due_date" />
            </div>
            <div v-if="isVehicle">
              <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
                Tgl Perpanjangan STNK
              </label>
              <DateField v-model="form.stnk_due_date" />
            </div>
          </div>
        </div>
      </div>

      <!-- Card 3: Status / Penghapusan (hanya mode Edit) -->
      <div v-if="isEdit" class="rounded-lg border border-border bg-surface overflow-hidden">
        <div class="bg-surface-muted border-b border-border px-4 py-2">
          <h2 class="font-bold text-xs tracking-widest text-foreground uppercase">Status Aset</h2>
        </div>
        <div class="p-4 grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Status Asset</label>
            <select
              v-model="form.status"
              class="h-9 w-full rounded border border-border bg-surface px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              <option value="1">Tersedia</option>
              <option value="2">Dihapuskan</option>
            </select>
          </div>
          <template v-if="form.status === '2'">
            <div>
              <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
                Tanggal Penghapusan <span class="text-red-500">*</span>
              </label>
              <DateField v-model="form.retire_date" />
            </div>
            <div>
              <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
                Alasan Penghapusan <span class="text-red-500">*</span>
              </label>
              <select
                v-model="form.retire_reason"
                class="h-9 w-full rounded border border-border bg-surface px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="" disabled>Pilih alasan...</option>
                <option value="1">Dijual</option>
                <option value="2">Dihibahkan</option>
                <option value="3">Rusak</option>
                <option value="4">Hilang</option>
              </select>
            </div>
            <div>
              <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
                Keterangan Penghapusan
              </label>
              <input
                v-model="form.retire_description"
                maxlength="200"
                class="h-9 w-full rounded border border-border bg-surface px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
          </template>
        </div>
      </div>

      <!-- Actions -->
      <div class="flex gap-2 pt-1">
        <button
          type="button"
          class="flex-1 rounded border-2 border-border-strong px-4 py-2 text-sm font-semibold text-secondary hover:bg-surface-muted"
          @click="router.push({ name: 'generalaffair-asset-list' })"
        >
          Batal
        </button>
        <button
          type="button"
          class="flex-1 rounded bg-emerald-600 px-6 py-2 text-sm font-bold text-white shadow-sm hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-50"
          :disabled="saving"
          @click="submitForm"
        >
          {{ saving ? 'Menyimpan...' : (needsAuthorization ? 'Ajukan Otorisasi' : 'Simpan') }}
        </button>
      </div>
    </template>
  </div>
</template>
