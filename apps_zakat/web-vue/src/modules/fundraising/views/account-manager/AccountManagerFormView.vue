<script setup lang="ts">
import { AlertTriangle, ArrowLeft, Pencil, Plus, Trash2 } from 'lucide-vue-next'
import { computed, onMounted, reactive, ref, shallowRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import Select from '@/shared/components/Select.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { useAuthStore } from '@/app/stores/auth.store'
import { dmy } from '@/shared/utils/date'
import { KIND_META } from '@/modules/fundraising/types/account-manager'
import type {
  AccountManagerDetail,
  AccountManagerKind,
  AccountManagerMode,
  AccountManagerPendingItem,
  AccountManagerSubmitResult,
  EmployeeLookup,
  MarketerKind,
  SupervisorLookup,
} from '@/modules/fundraising/types/account-manager'
import { accountManagerSubmitMessage } from '@/modules/fundraising/utils/account-manager-submission'

const props = defineProps<{ kind: AccountManagerKind; mode: AccountManagerMode }>()

const route = useRoute()
const router = useRouter()
const toast = useToast()
const auth = useAuthStore()

const meta = computed(() => KIND_META[props.kind])
const isExternal = computed(() => props.kind === 'external')
const amId = computed(() => (route.params.id ? Number(route.params.id) : null))
const isView = computed(() => props.mode === 'view')
const isEdit = computed(() => props.mode === 'edit')
const isCreate = computed(() => props.mode === 'create')
const apiBase = computed(() => `/api/fundraising/account-managers/${props.kind}`)
const lookupBase = '/api/fundraising/account-managers/lookup'

const pageTitle = computed(() => {
  const verb = isCreate.value ? 'Tambah' : isEdit.value ? 'Ubah' : 'Detail'
  return `${verb} ${meta.value.title}`
})
const canEdit = computed(() => (auth.menuActions[meta.value.menuKey] ?? []).includes('edit'))

// ── Form state ────────────────────────────────────────────────────────────────
interface TargetRow {
  target_id: number | null
  year: string
  target_amount: string
  realization_amount: number | string | null
}

const form = reactive({
  employee_id: '' as string,
  name: '',
  address: '',
  mobile_phone: '',
  marketer_kind: 'P' as MarketerKind,
  cp_name: '',
  cp_phone: '',
  supervisor_id: '' as string,
  join_date: '' as string,
  targets: [] as TargetRow[],
})

const submitting = shallowRef(false)
const dataLoading = shallowRef(false)
const formError = shallowRef<string | null>(null)
const pendingItem = shallowRef<AccountManagerPendingItem | null>(null)
const accountManagerCode = shallowRef<string | null>(null)
const currentStatus = shallowRef<string | null>(null)

// ── Lookup karyawan (Internal) ────────────────────────────────────────────────
const employees = ref<EmployeeLookup[]>([])
const employeeLoading = shallowRef(false)
const employeeOptions = computed(() =>
  employees.value.map(e => ({ value: String(e.employee_id), label: `${e.employee_id} — ${e.name ?? ''}` })),
)
const selectedEmployee = computed(() => employees.value.find(e => String(e.employee_id) === form.employee_id) ?? null)
const phoneInvalid = computed(() => !isExternal.value && selectedEmployee.value !== null && selectedEmployee.value.mobile_phone_valid === false)

async function searchEmployees(q: string) {
  employeeLoading.value = true
  try {
    const res = await api.get<{ data: EmployeeLookup[] }>(`${lookupBase}/employees`, {
      search: q,
      limit: 20,
      exclude_marketer_id: amId.value ?? undefined,
    })
    const found = res?.data ?? []
    // pertahankan karyawan terpilih agar labelnya tetap tampil
    const keep = selectedEmployee.value && !found.some(e => String(e.employee_id) === form.employee_id)
      ? [selectedEmployee.value] : []
    employees.value = [...keep, ...found]
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat daftar karyawan.')
  } finally {
    employeeLoading.value = false
  }
}

function onEmployeeChange(v: string) {
  form.employee_id = v
  const e = employees.value.find(x => String(x.employee_id) === v)
  form.name = e?.name ?? ''
  // Alamat/HP pribadi karyawan tidak dikirim lookup (minimisasi PII); server mengisinya saat guard/dispatch.
  form.address = ''
  form.mobile_phone = ''
}

// ── Lookup supervisor ─────────────────────────────────────────────────────────
const supervisors = ref<SupervisorLookup[]>([])
const supervisorOptions = computed(() =>
  supervisors.value.map(s => ({ value: String(s.account_manager_id), label: `${s.code ?? ''} — ${s.name ?? ''}` })),
)
const supervisorLabel = computed(() => supervisorOptions.value.find(o => o.value === form.supervisor_id)?.label ?? '—')

async function loadSupervisors() {
  try {
    const res = await api.get<{ data: SupervisorLookup[] }>(`${lookupBase}/supervisors`, {
      exclude_id: amId.value ?? undefined,
    })
    supervisors.value = res?.data ?? []
  } catch {
    supervisors.value = [] // non-kritis; supervisor bersifat opsional
  }
}

// ── Target ────────────────────────────────────────────────────────────────────
function addTarget() {
  form.targets.push({ target_id: null, year: String(new Date().getFullYear()), target_amount: '', realization_amount: null })
}
function removeTarget(i: number) { form.targets.splice(i, 1) }

const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0 })
const rp = (n: unknown) => (n === null || n === undefined || n === '' ? '—' : 'Rp ' + idr.format(Number(n) || 0))

// ── Load data ─────────────────────────────────────────────────────────────────
async function loadData() {
  if (isCreate.value || !amId.value) return
  dataLoading.value = true
  try {
    const res = await api.get<{ data: AccountManagerDetail }>(`${apiBase.value}/${amId.value}`)
    const d = res.data
    accountManagerCode.value = d.account_manager_code
    currentStatus.value = d.status
    form.employee_id = d.employee_id != null ? String(d.employee_id) : ''
    form.name = d.name ?? ''
    form.address = d.address ?? ''
    form.mobile_phone = d.mobile_phone ?? ''
    form.marketer_kind = d.marketer_kind === 'C' ? 'C' : 'P'
    form.cp_name = d.cp_name ?? ''
    form.cp_phone = d.cp_phone ?? ''
    form.supervisor_id = d.supervisor_id != null ? String(d.supervisor_id) : ''
    form.join_date = d.join_date ?? ''
    form.targets = (d.targets ?? []).map(t => ({
      target_id: t.target_id,
      year: String(t.year),
      target_amount: String(t.target_amount ?? ''),
      realization_amount: t.realization_amount ?? null,
    }))
    if (!isExternal.value && form.employee_id) {
      // Sertakan karyawan saat ini sebagai opsi agar SearchSelect menampilkan labelnya.
      employees.value = [{
        employee_id: form.employee_id, name: form.name, mobile_phone_valid: true,
      }]
    }
  } catch (e) {
    formError.value = e instanceof ApiError ? e.message : 'Gagal memuat data'
  } finally {
    dataLoading.value = false
  }
}

async function loadPendingHold() {
  if (!isEdit.value || !amId.value) return
  try {
    const res = await api.get<{ data: AccountManagerPendingItem[] }>(`${apiBase.value}/pending`)
    pendingItem.value = (res?.data ?? []).find(p => p.account_manager_id === amId.value) ?? null
  } catch {
    pendingItem.value = null
  }
}

// ── Validasi & submit ─────────────────────────────────────────────────────────
function validate(): string | null {
  if (isExternal.value) {
    if (!form.name.trim()) return 'Nama wajib diisi.'
    if (!form.address.trim()) return 'Alamat wajib diisi.'
    if (!form.mobile_phone.trim()) return 'No HP wajib diisi.'
    if (form.marketer_kind === 'C' && !form.cp_name.trim()) return 'Nama narahubung wajib diisi untuk jenis Korporat.'
  } else {
    if (!form.employee_id) return 'Karyawan wajib dipilih.'
    if (phoneInvalid.value) return 'No HP karyawan tidak valid (maks. 14 karakter). Perbaiki data karyawan terlebih dahulu.'
  }
  const years = new Set<string>()
  for (const t of form.targets) {
    const y = Number(t.year)
    if (!Number.isInteger(y) || y < 1900 || y > 2100) return 'Tahun target tidak valid.'
    if (years.has(t.year)) return `Tahun target ${t.year} duplikat.`
    years.add(t.year)
    if (t.target_amount === '' || !(Number(t.target_amount) >= 0)) return `Nilai target tahun ${t.year} tidak valid.`
  }
  return null
}

function buildPayload() {
  const targets = form.targets.map(t => ({
    ...(t.target_id != null ? { target_id: t.target_id } : {}),
    year: Number(t.year),
    target_amount: Number(t.target_amount),
  }))
  const common = {
    supervisor_id: form.supervisor_id ? Number(form.supervisor_id) : null,
    join_date: form.join_date || null,
    targets,
  }
  if (isExternal.value) {
    return {
      name: form.name.trim(),
      address: form.address.trim(),
      mobile_phone: form.mobile_phone.trim(),
      marketer_kind: form.marketer_kind,
      cp_name: form.marketer_kind === 'C' ? form.cp_name.trim() : '',
      cp_phone: form.marketer_kind === 'C' ? form.cp_phone.trim() : '',
      ...common,
    }
  }
  return { employee_id: form.employee_id, ...common }
}

async function submit() {
  const err = validate()
  if (err) { formError.value = err; return }
  submitting.value = true; formError.value = null
  try {
    const payload = buildPayload()
    const subject = 'ZIS Account Manager'
    if (isEdit.value) {
      const res = await api.put<AccountManagerSubmitResult>(`${apiBase.value}/${amId.value}`, payload)
      toast.success(accountManagerSubmitMessage(res, `perubahan ${subject}`))
    } else {
      const res = await api.post<AccountManagerSubmitResult>(apiBase.value, payload)
      toast.success(accountManagerSubmitMessage(res, `${subject} baru`))
    }
    router.push({ name: meta.value.routePrefix })
  } catch (e) {
    // 409 (hold/duplikat) dan 422 (validasi) membawa pesan jelas dari BFF.
    const msg = e instanceof ApiError ? e.message : 'Gagal menyimpan data.'
    formError.value = msg
    toast.error(msg)
    if (e instanceof ApiError && e.status === 409) loadPendingHold()
  } finally {
    submitting.value = false
  }
}

function goBack() { router.push({ name: meta.value.routePrefix }) }
function goEdit() { router.push({ name: `${meta.value.routePrefix}-edit`, params: { id: amId.value } }) }

onMounted(() => {
  loadSupervisors()
  if (!isExternal.value && !isView.value) searchEmployees('')
  loadData()
  loadPendingHold()
})
</script>

<template>
  <div class="space-y-4 max-w-4xl">
    <PageHeader :title="pageTitle" subtitle="Penghimpunan / ZIS Account Manager">
      <template #actions>
        <Button variant="outline" size="sm" class="gap-1.5 h-8 text-xs" @click="goBack">
          <ArrowLeft class="w-3.5 h-3.5" /> Kembali
        </Button>
        <Button v-if="isView && canEdit" size="sm" class="gap-1.5 h-8 text-xs" @click="goEdit">
          <Pencil class="w-3.5 h-3.5" /> Ubah
        </Button>
      </template>
    </PageHeader>

    <div v-if="dataLoading" class="text-center py-10 text-muted-foreground text-sm">Memuat data...</div>

    <div v-else class="space-y-4">
      <div v-if="formError" class="rounded-lg border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-4 py-3 text-sm text-red-700 dark:text-red-300">{{ formError }}</div>

      <div v-if="pendingItem" class="flex items-center gap-2 rounded-lg border border-amber-200 dark:border-amber-500/30 bg-amber-50 dark:bg-amber-500/15 px-4 py-3 text-xs text-amber-800 dark:text-amber-200">
        <AlertTriangle class="w-4 h-4 shrink-0" />
        Data ini masih memiliki perubahan yang menunggu otorisasi (Submission #{{ pendingItem.submission_id }}). Perubahan baru tidak dapat diajukan sampai diputuskan.
      </div>

      <div v-if="!isView" class="rounded-lg border border-blue-200 dark:border-blue-500/30 bg-blue-50 dark:bg-blue-500/15 px-4 py-3 text-xs text-blue-800 dark:text-blue-200">
        Data tidak langsung tersimpan: pengajuan akan menunggu otorisasi supervisor.
        <template v-if="isCreate"> Kode diberikan setelah disetujui.</template>
      </div>

      <!-- Data utama -->
      <div class="rounded-xl border border-border bg-surface p-4 space-y-3">
        <h3 class="text-sm font-semibold text-foreground border-b border-border pb-2">
          Data {{ isExternal ? 'Independen' : 'Karyawan' }}
          <span v-if="accountManagerCode" class="ml-2 font-mono text-xs font-normal text-muted-foreground">{{ accountManagerCode }}</span>
          <span v-if="isView && currentStatus" class="ml-2 inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold"
            :class="currentStatus === 'A' ? 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300' : 'bg-surface-muted text-muted'">
            {{ currentStatus === 'A' ? 'Aktif' : 'NonAktif' }}
          </span>
        </h3>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <!-- Internal: pilih karyawan -->
          <template v-if="!isExternal">
            <div class="sm:col-span-2">
              <label class="text-xs font-medium text-muted-foreground mb-1 block">Karyawan <span v-if="!isView" class="text-red-500">*</span></label>
              <p v-if="isView" class="text-sm">{{ form.employee_id ? `${form.employee_id} — ${form.name}` : '—' }}</p>
              <SearchSelect v-else :model-value="form.employee_id" :options="employeeOptions" remote
                :loading="employeeLoading" placeholder="Cari NIP / nama karyawan..."
                @search="searchEmployees" @update:model-value="onEmployeeChange" />
            </div>
            <div>
              <label class="text-xs font-medium text-muted-foreground mb-1 block">Nama</label>
              <Input :model-value="form.name" size="sm" class="w-full" disabled @update:model-value="() => {}" />
            </div>
            <div v-if="form.mobile_phone">
              <label class="text-xs font-medium text-muted-foreground mb-1 block">No HP</label>
              <Input :model-value="form.mobile_phone" size="sm" class="w-full" disabled @update:model-value="() => {}" />
            </div>
            <div v-if="form.address" class="sm:col-span-2">
              <label class="text-xs font-medium text-muted-foreground mb-1 block">Alamat</label>
              <Input :model-value="form.address" size="sm" class="w-full" disabled @update:model-value="() => {}" />
            </div>
            <div v-if="phoneInvalid" class="sm:col-span-2 flex items-center gap-2 rounded-lg border border-amber-200 dark:border-amber-500/30 bg-amber-50 dark:bg-amber-500/15 px-3 py-2 text-xs text-amber-800 dark:text-amber-200">
              <AlertTriangle class="w-4 h-4 shrink-0" />
              No HP karyawan ini tidak valid (lebih dari 14 karakter). Perbaiki data karyawan terlebih dahulu; pengajuan tidak dapat disimpan.
            </div>
          </template>

          <!-- Independen -->
          <template v-else>
            <div>
              <label class="text-xs font-medium text-muted-foreground mb-1 block">Jenis</label>
              <Select v-model="form.marketer_kind" size="sm" class="w-full" :disabled="isView">
                <option value="P">Personal</option>
                <option value="C">Korporat</option>
              </Select>
            </div>
            <div>
              <label class="text-xs font-medium text-muted-foreground mb-1 block">Nama <span v-if="!isView" class="text-red-500">*</span></label>
              <Input v-model="form.name" size="sm" class="w-full uppercase" maxlength="40" :disabled="isView" />
            </div>
            <div>
              <label class="text-xs font-medium text-muted-foreground mb-1 block">No HP <span v-if="!isView" class="text-red-500">*</span></label>
              <Input v-model="form.mobile_phone" size="sm" class="w-full" maxlength="14" :disabled="isView" />
            </div>
            <div class="sm:col-span-2">
              <label class="text-xs font-medium text-muted-foreground mb-1 block">Alamat <span v-if="!isView" class="text-red-500">*</span></label>
              <Input v-model="form.address" size="sm" class="w-full" :disabled="isView" />
            </div>
            <template v-if="form.marketer_kind === 'C'">
              <div>
                <label class="text-xs font-medium text-muted-foreground mb-1 block">Nama Narahubung <span v-if="!isView" class="text-red-500">*</span></label>
                <Input v-model="form.cp_name" size="sm" class="w-full" :disabled="isView" />
              </div>
              <div>
                <label class="text-xs font-medium text-muted-foreground mb-1 block">Telepon Narahubung</label>
                <Input v-model="form.cp_phone" size="sm" class="w-full" :disabled="isView" />
              </div>
            </template>
          </template>

          <!-- Umum -->
          <div>
            <label class="text-xs font-medium text-muted-foreground mb-1 block">Supervisor</label>
            <p v-if="isView" class="text-sm">{{ supervisorLabel }}</p>
            <SearchSelect v-else v-model="form.supervisor_id" :options="supervisorOptions" all-label="— Tanpa supervisor —" placeholder="Pilih supervisor..." />
          </div>
          <div>
            <label class="text-xs font-medium text-muted-foreground mb-1 block">Tanggal Bergabung</label>
            <p v-if="isView" class="text-sm">{{ form.join_date ? dmy(form.join_date) : '—' }}</p>
            <DateField v-else v-model="form.join_date" class="w-full" />
          </div>
        </div>
      </div>

      <!-- Target -->
      <div class="rounded-xl border border-border bg-surface p-4 space-y-3">
        <div class="flex items-center justify-between border-b border-border pb-2">
          <h3 class="text-sm font-semibold text-foreground">Target Tahunan</h3>
          <Button v-if="!isView" variant="outline" size="sm" class="gap-1.5 h-8 text-xs" @click="addTarget">
            <Plus class="w-3.5 h-3.5" /> Tambah Target
          </Button>
        </div>
        <div class="overflow-x-auto rounded-lg border border-border">
          <table class="w-full text-xs">
            <thead class="bg-surface-muted text-subtle font-semibold">
              <tr>
                <th class="px-3 py-2 text-left w-32">Tahun</th>
                <th class="px-3 py-2 text-right">Target</th>
                <th v-if="!isCreate" class="px-3 py-2 text-right">Realisasi</th>
                <th v-if="!isView" class="px-3 py-2 w-12"></th>
              </tr>
            </thead>
            <tbody class="divide-y divide-border">
              <tr v-if="form.targets.length === 0">
                <td :colspan="isView ? 3 : (isCreate ? 3 : 4)" class="px-3 py-6 text-center text-muted-foreground italic">Belum ada target.</td>
              </tr>
              <tr v-for="(t, i) in form.targets" :key="i">
                <td class="px-3 py-1.5">
                  <template v-if="isView">{{ t.year }}</template>
                  <Input v-else v-model="t.year" size="sm" class="w-full" type="number" />
                </td>
                <td class="px-3 py-1.5 text-right">
                  <template v-if="isView">{{ rp(t.target_amount) }}</template>
                  <Input v-else v-model="t.target_amount" size="sm" class="w-full text-right" type="number" />
                </td>
                <td v-if="!isCreate" class="px-3 py-1.5 text-right text-muted-foreground">
                  {{ t.target_id != null ? rp(t.realization_amount) : '—' }}
                </td>
                <td v-if="!isView" class="px-3 py-1.5 text-right">
                  <button aria-label="Hapus target" class="p-1 rounded hover:bg-red-50 dark:hover:bg-red-500/15 text-muted-foreground hover:text-red-600" @click="removeTarget(i)">
                    <Trash2 aria-hidden="true" class="w-3.5 h-3.5" />
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div v-if="!isView" class="flex justify-end gap-2">
        <Button variant="outline" size="sm" @click="goBack">Batal</Button>
        <Button size="sm" :disabled="submitting || !!pendingItem || phoneInvalid" @click="submit">
          {{ submitting ? 'Memproses...' : 'Simpan & Ajukan' }}
        </Button>
      </div>
    </div>
  </div>
</template>
