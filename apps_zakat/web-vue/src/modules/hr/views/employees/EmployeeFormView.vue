<script setup lang="ts">
import { ChevronLeft } from 'lucide-vue-next'
import { computed, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api, ApiError } from '@/shared/api/client'
import AmountInput from '@/shared/components/AmountInput.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import Select from '@/shared/components/Select.vue'
import { useToast } from '@/shared/composables/useToast'

import EmployeeChildRows, { type ChildColumn } from '../../components/EmployeeChildRows.vue'
import EmployeePhoto from '../../components/EmployeePhoto.vue'
import { useEmployeeLookups } from '../../composables/useEmployeeLookups'
import {
  EDUCATION_OPTIONS, EMPLOYMENT_STATUS_OPTIONS, GENDER_OPTIONS, IDENTITY_TYPE_OPTIONS, MARITAL_OPTIONS,
  RELATIONSHIP_OPTIONS, RELIGION_OPTIONS, type EmployeeProfile, type SubmitResult,
} from '../../types/employee'

const route = useRoute()
const router = useRouter()
const toast = useToast()
const lookups = useEmployeeLookups()

const isEdit = computed(() => route.name === 'hr-employees-edit')
const employeeId = computed(() => String(route.params.id ?? ''))

const TABS = [
  { id: 'personal', label: 'Pribadi & Kepegawaian' },
  { id: 'family', label: 'Keluarga' },
  { id: 'education', label: 'Pendidikan' },
  { id: 'experience', label: 'Riwayat Kerja & Organisasi' },
  { id: 'seminar', label: 'Training & Seminar' },
  { id: 'photo', label: 'Foto' },
] as const
const tab = shallowRef<(typeof TABS)[number]['id']>('personal')

const PHOTO_TYPES = [
  { type: 'profile', label: 'Foto Profil' },
  { type: 'signature', label: 'Tanda Tangan' },
  { type: 'initial_paraf', label: 'Paraf' },
] as const

const FAMILY_COLUMNS: ChildColumn[] = [
  { key: 'relationship', label: 'Hubungan', type: 'select', options: RELATIONSHIP_OPTIONS, required: true },
  { key: 'family_name', label: 'Nama', maxlength: 100, required: true },
  { key: 'gender', label: 'Jenis Kelamin', type: 'select', options: GENDER_OPTIONS },
  { key: 'birth_place', label: 'Tempat Lahir', maxlength: 60 },
  { key: 'birth_date', label: 'Tanggal Lahir', type: 'date' },
  { key: 'education', label: 'Pendidikan', type: 'select', options: EDUCATION_OPTIONS },
  { key: 'work_sector', label: 'Pekerjaan', maxlength: 100 },
]
const FORMAL_COLUMNS: ChildColumn[] = [
  { key: 'edu_year', label: 'Tahun', maxlength: 4, placeholder: 'YYYY' },
  { key: 'institution', label: 'Institusi', maxlength: 100 },
  { key: 'education_level', label: 'Jenjang', type: 'select', options: EDUCATION_OPTIONS, required: true },
]
const NONFORMAL_COLUMNS: ChildColumn[] = [
  { key: 'edu_year', label: 'Tahun', maxlength: 4, placeholder: 'YYYY' },
  { key: 'institution', label: 'Institusi', maxlength: 100 },
  { key: 'name', label: 'Nama Pendidikan', maxlength: 100, required: true },
]
const EXPERIENCE_COLUMNS: ChildColumn[] = [
  { key: 'year', label: 'Tahun', maxlength: 4, placeholder: 'YYYY' },
  { key: 'institution', label: 'Instansi / Organisasi', maxlength: 100, required: true },
  { key: 'position', label: 'Jabatan', maxlength: 100 },
  { key: 'job_desk', label: 'Uraian Tugas', maxlength: 200 },
]
const SEMINAR_COLUMNS: ChildColumn[] = [
  { key: 'year', label: 'Tahun', maxlength: 4, placeholder: 'YYYY' },
  { key: 'topic', label: 'Materi', maxlength: 100, required: true },
  { key: 'institution', label: 'Penyelenggara', maxlength: 100 },
  { key: 'status', label: 'Status', maxlength: 100 },
]

type ChildRow = Record<string, string | number | null>
const NUMERIC_CHILD_KEYS = new Set(['relationship', 'education', 'education_level'])
const CHILD_COLUMNS: Record<string, ChildColumn[]> = {
  families: FAMILY_COLUMNS,
  formal_educations: FORMAL_COLUMNS,
  nonformal_educations: NONFORMAL_COLUMNS,
  work_experiences: EXPERIENCE_COLUMNS,
  organization_experiences: EXPERIENCE_COLUMNS,
  training_seminars: SEMINAR_COLUMNS,
}

// Field terkunci pada edit (rank, unit, jabatan, tanggalnya) tidak dikirim.
const SCALAR_TEXT_KEYS = [
  'full_name', 'initial_name', 'gender', 'birth_place', 'birth_date', 'identity_type', 'identity_number',
  'supervisor_id', 'employment_status', 'entry_date', 'personal_phone', 'mobile_personal', 'mobile_corporate',
  'personal_email', 'corporate_email', 'marital', 'address_street', 'address_kelurahan', 'address_kecamatan',
  'address_city', 'address_postal_code', 'account_no', 'attendance_id',
] as const
const SCALAR_NUMERIC_KEYS = ['dependent', 'formal_education', 'religion'] as const
const CREATE_ONLY_KEYS = ['work_unit_id', 'position_id', 'placement_date', 'rank_effective_date'] as const

const form = reactive({
  employee_id: '', full_name: '', initial_name: '', gender: '', birth_place: '', birth_date: '',
  identity_type: '', identity_number: '', dependent: '', supervisor_id: '', employment_status: '',
  entry_date: '', rank: '', rank_effective_date: '', work_unit_id: '', position_id: '', placement_date: '',
  personal_phone: '', mobile_personal: '', mobile_corporate: '', personal_email: '', corporate_email: '',
  formal_education: '', marital: '', religion: '', address_street: '', address_kelurahan: '',
  address_kecamatan: '', address_city: '', address_postal_code: '', account_no: '',
  basic_salary: null as number | null, attendance_id: '',
})
const children = reactive<Record<string, ChildRow[]>>({
  families: [], formal_educations: [], nonformal_educations: [],
  work_experiences: [], organization_experiences: [], training_seminars: [],
})

const original = ref<EmployeeProfile | null>(null)
const loading = shallowRef(false)
const saving = shallowRef(false)
const loadError = shallowRef<string | null>(null)
const formError = shallowRef<string | null>(null)
const nipStatus = shallowRef<'idle' | 'free' | 'taken'>('idle')
const attStatus = shallowRef<'idle' | 'free' | 'taken'>('idle')
const uploading = shallowRef<string | null>(null)
const photoVersion = shallowRef(0)
const supervisorKeep = ref<{ value: string; label: string } | null>(null)

watch(() => form.work_unit_id, (v) => {
  if (!isEdit.value) {
    form.position_id = ''
    void lookups.loadPositions(v)
  }
})

const str = (v: string | null | undefined) => v ?? ''

async function checkNip() {
  const id = form.employee_id.trim().toUpperCase()
  if (isEdit.value || !id) return void (nipStatus.value = 'idle')
  try {
    const res = await api.get<{ available: boolean }>('/api/hr/employees/check-availability', { employee_id: id })
    nipStatus.value = res.available ? 'free' : 'taken'
  } catch (e) {
    nipStatus.value = 'idle'
    toast.error(e instanceof ApiError ? e.message : 'Gagal memeriksa NIP')
  }
}
async function checkAttendance() {
  const id = form.attendance_id.trim().toUpperCase()
  if (!id) return void (attStatus.value = 'idle')
  try {
    const res = await api.get<{ available: boolean }>('/api/hr/employees/check-availability', {
      attendance_id: id,
      exclude_employee_id: isEdit.value ? employeeId.value : undefined,
    })
    attStatus.value = res.available ? 'free' : 'taken'
  } catch (e) {
    attStatus.value = 'idle'
    toast.error(e instanceof ApiError ? e.message : 'Gagal memeriksa ID absensi')
  }
}

function fillFromProfile(p: EmployeeProfile) {
  form.employee_id = p.employee_id
  for (const k of SCALAR_TEXT_KEYS) form[k] = str((p as unknown as Record<string, string | null | undefined>)[k])
  for (const k of SCALAR_NUMERIC_KEYS) form[k] = p[k] === null || p[k] === undefined ? '' : String(p[k])
  form.basic_salary = p.basic_salary ?? null
  for (const key of Object.keys(children)) {
    const src = ((p as unknown as Record<string, ChildRow[] | undefined>)[key] ?? []) as ChildRow[]
    children[key] = src.map((r) => {
      const row: ChildRow = { id: (r.id as number | null) ?? null }
      for (const c of CHILD_COLUMNS[key]) row[c.key] = r[c.key] === null || r[c.key] === undefined ? '' : String(r[c.key])
      return row
    })
  }
  if (p.supervisor_id) {
    supervisorKeep.value = { value: p.supervisor_id, label: `${p.supervisor_id} — ${p.supervisor_name ?? ''}` }
  }
}

async function loadExisting() {
  loading.value = true
  loadError.value = null
  try {
    const p = await api.get<EmployeeProfile>(`/api/hr/employees/${encodeURIComponent(employeeId.value)}`)
    if (p.access_level !== 'full') {
      loadError.value = 'Anda tidak memiliki akses penuh untuk mengubah data karyawan ini.'
      return
    }
    if (p.is_active === 'F') {
      loadError.value = 'Karyawan nonaktif tidak dapat diubah. Aktifkan terlebih dahulu.'
      return
    }
    original.value = p
    fillFromProfile(p)
    await lookups.searchEmployees('', employeeId.value, supervisorKeep.value)
  } catch (e) {
    loadError.value = e instanceof ApiError ? e.message : 'Gagal memuat data karyawan'
    toast.error(loadError.value)
  } finally {
    loading.value = false
  }
}

const orNull = (v: string) => (v.trim() === '' ? null : v.trim())
const toInt = (v: string) => (v.trim() === '' ? null : Number(v))

function buildChildren(): Record<string, Record<string, string | number | null>[]> {
  const out: Record<string, Record<string, string | number | null>[]> = {}
  for (const key of Object.keys(children)) {
    out[key] = children[key].map((r) => {
      const row: Record<string, string | number | null> = {}
      if (r.id !== null && r.id !== undefined && r.id !== '') row.id = Number(r.id)
      for (const c of CHILD_COLUMNS[key]) {
        const raw = String(r[c.key] ?? '')
        row[c.key] = NUMERIC_CHILD_KEYS.has(c.key) ? toInt(raw) : orNull(raw)
      }
      return row
    })
  }
  return out
}

function validate(): string | null {
  if (!isEdit.value) {
    if (!/^[A-Za-z0-9][A-Za-z0-9_-]{0,19}$/.test(form.employee_id.trim())) return 'NIP wajib diisi (huruf/angka/-/_, maks 20 karakter)'
    if (nipStatus.value === 'taken') return 'NIP sudah dipakai'
    if (!form.work_unit_id || !form.position_id) return 'Bidang kerja dan jabatan wajib dipilih'
  }
  if (!form.full_name.trim()) return 'Nama lengkap wajib diisi'
  if (!form.initial_name.trim()) return 'Inisial wajib diisi'
  if (!form.employment_status) return 'Status karyawan wajib dipilih'
  if (!form.entry_date) return 'Tanggal masuk wajib diisi'
  if (!form.mobile_personal.trim()) return 'HP pribadi wajib diisi'
  if (form.basic_salary === null || form.basic_salary <= 0) return 'Gaji pokok wajib diisi'
  if (attStatus.value === 'taken') return 'ID absensi sudah dipakai'
  for (const key of Object.keys(children)) {
    for (const [i, r] of children[key].entries()) {
      for (const c of CHILD_COLUMNS[key]) {
        const v = String(r[c.key] ?? '').trim()
        if (c.required && !v) return `${c.label} wajib diisi (baris ${i + 1})`
        if ((c.key === 'year' || c.key === 'edu_year') && v && !/^[0-9]{4}$/.test(v)) return `Tahun harus 4 digit (baris ${i + 1})`
      }
    }
  }
  return null
}

function buildPayload(): Record<string, unknown> {
  const payload: Record<string, unknown> = {
    action: isEdit.value ? 'edit' : 'create',
    employee_id: (isEdit.value ? employeeId.value : form.employee_id).trim().toUpperCase(),
  }
  for (const k of SCALAR_TEXT_KEYS) payload[k] = orNull(form[k])
  for (const k of SCALAR_NUMERIC_KEYS) payload[k] = toInt(form[k])
  for (const k of ['address_street', 'address_kelurahan', 'address_kecamatan', 'address_city', 'address_postal_code'] as const) {
    payload[k] = orNull(form[k])
  }
  payload.basic_salary = form.basic_salary
  if (!isEdit.value) {
    for (const k of CREATE_ONLY_KEYS) payload[k] = orNull(form[k])
    payload.rank = toInt(form.rank)
  }
  return { ...payload, ...buildChildren() }
}

async function submit() {
  formError.value = validate()
  if (formError.value) {
    toast.error(formError.value)
    return
  }
  saving.value = true
  try {
    const payload = buildPayload()
    if (isEdit.value) {
      await api.put<SubmitResult>(`/api/hr/employees/${encodeURIComponent(employeeId.value)}`, payload)
    } else {
      await api.post<SubmitResult>('/api/hr/employees', payload)
    }
    toast.success('Diajukan, menunggu otorisasi SPVGA')
    await router.push({ name: 'hr-employees' })
  } catch (e) {
    formError.value = e instanceof ApiError ? e.message : 'Gagal mengajukan data karyawan'
    toast.error(formError.value)
  } finally {
    saving.value = false
  }
}

async function uploadPhoto(type: string, ev: Event) {
  const input = ev.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if (!['image/jpeg', 'image/png'].includes(file.type)) return void toast.error('Foto harus berformat JPEG atau PNG')
  if (file.size > 2 * 1024 * 1024) return void toast.error('Ukuran foto maksimal 2 MB')
  uploading.value = type
  try {
    const fd = new FormData()
    fd.append('photo_type', type)
    fd.append('file', file)
    await api.upload(`/api/hr/employees/${encodeURIComponent(employeeId.value)}/photos`, fd)
    toast.success('Foto berhasil diunggah')
    photoVersion.value++
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengunggah foto')
  } finally {
    uploading.value = null
  }
}

onMounted(() => {
  void lookups.loadWorkUnits()
  if (isEdit.value) void loadExisting()
  else void lookups.searchEmployees('')
})
</script>

<template>
  <div class="space-y-4">
    <button type="button" class="inline-flex items-center gap-1 text-xs text-muted hover:text-foreground" @click="router.push({ name: 'hr-employees' })">
      <ChevronLeft aria-hidden="true" class="w-3.5 h-3.5" /> Kembali ke daftar
    </button>
    <h2 class="text-base font-semibold text-foreground">{{ isEdit ? 'Edit Karyawan' : 'Tambah Karyawan' }}</h2>

    <div v-if="loading" class="py-12 text-center text-xs text-muted">Memuat...</div>
    <div v-else-if="loadError" role="alert" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ loadError }}</div>

    <template v-else>
      <p class="text-xs text-muted">Perubahan data karyawan diajukan sebagai otorisasi dan baru berlaku setelah disetujui SPVGA.</p>
      <div role="tablist" class="flex flex-wrap gap-1 border-b border-border">
        <button v-for="t in TABS" :key="t.id" type="button" role="tab" :aria-selected="tab === t.id"
          :class="tab === t.id ? 'border-indigo-500 text-foreground' : 'border-transparent text-muted hover:text-foreground'"
          class="px-3 py-1.5 text-xs font-medium border-b-2 -mb-px transition-colors" @click="tab = t.id">{{ t.label }}</button>
      </div>
      <div v-if="formError" role="alert" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ formError }}</div>

      <div v-show="tab === 'personal'" class="space-y-4"><div class="rounded-xl border border-border bg-surface overflow-hidden"><div class="px-4 py-2 border-b border-border"><h3 class="text-xs font-semibold text-muted uppercase tracking-wide">Data Pribadi</h3></div><div class="grid grid-cols-1 sm:grid-cols-2 gap-4 p-4"><div class="flex flex-col gap-1"><label for="f-full_name" class="text-xs font-semibold text-muted uppercase tracking-wide">Nama Lengkap <span class="text-red-500">*</span></label><Input id="f-full_name" v-model="form.full_name" maxlength="50" /></div><div class="flex flex-col gap-1"><label for="f-initial_name" class="text-xs font-semibold text-muted uppercase tracking-wide">Inisial (3 huruf) <span class="text-red-500">*</span></label><Input id="f-initial_name" v-model="form.initial_name" maxlength="3" /></div><div class="flex flex-col gap-1"><label for="f-gender" class="text-xs font-semibold text-muted uppercase tracking-wide">Jenis Kelamin</label><Select id="f-gender" v-model="form.gender"><option value="">— Pilih —</option><option v-for="o in GENDER_OPTIONS" :key="o.value" :value="String(o.value)">{{ o.label }}</option></Select></div><div class="flex flex-col gap-1"><label for="f-marital" class="text-xs font-semibold text-muted uppercase tracking-wide">Status Pernikahan</label><Select id="f-marital" v-model="form.marital"><option value="">— Pilih —</option><option v-for="o in MARITAL_OPTIONS" :key="o.value" :value="String(o.value)">{{ o.label }}</option></Select></div><div class="flex flex-col gap-1"><label for="f-birth_place" class="text-xs font-semibold text-muted uppercase tracking-wide">Tempat Lahir</label><Input id="f-birth_place" v-model="form.birth_place" maxlength="50" /></div><div class="flex flex-col gap-1"><span class="text-xs font-semibold text-muted uppercase tracking-wide">Tanggal Lahir</span><DateField v-model="form.birth_date" /></div><div class="flex flex-col gap-1"><label for="f-religion" class="text-xs font-semibold text-muted uppercase tracking-wide">Agama</label><Select id="f-religion" v-model="form.religion"><option value="">— Pilih —</option><option v-for="o in RELIGION_OPTIONS" :key="o.value" :value="String(o.value)">{{ o.label }}</option></Select></div><div class="flex flex-col gap-1"><label for="f-dependent" class="text-xs font-semibold text-muted uppercase tracking-wide">Jumlah Tanggungan</label><Input id="f-dependent" v-model="form.dependent" maxlength="2" type="number" /></div><div class="flex flex-col gap-1"><label for="f-formal_education" class="text-xs font-semibold text-muted uppercase tracking-wide">Pendidikan Terakhir</label><Select id="f-formal_education" v-model="form.formal_education"><option value="">— Pilih —</option><option v-for="o in EDUCATION_OPTIONS" :key="o.value" :value="String(o.value)">{{ o.label }}</option></Select></div><div class="flex flex-col gap-1"><label for="f-identity_type" class="text-xs font-semibold text-muted uppercase tracking-wide">Tipe Identitas</label><Select id="f-identity_type" v-model="form.identity_type"><option value="">— Pilih —</option><option v-for="o in IDENTITY_TYPE_OPTIONS" :key="o.value" :value="String(o.value)">{{ o.label }}</option></Select></div><div class="flex flex-col gap-1"><label for="f-identity_number" class="text-xs font-semibold text-muted uppercase tracking-wide">No. Identitas</label><Input id="f-identity_number" v-model="form.identity_number" maxlength="30" /></div><div class="flex flex-col gap-1"><label for="f-account_no" class="text-xs font-semibold text-muted uppercase tracking-wide">No. Rekening</label><Input id="f-account_no" v-model="form.account_no" maxlength="20" /></div><div class="flex flex-col gap-1"><label for="f-personal_phone" class="text-xs font-semibold text-muted uppercase tracking-wide">Telepon</label><Input id="f-personal_phone" v-model="form.personal_phone" maxlength="20" /></div><div class="flex flex-col gap-1"><label for="f-mobile_personal" class="text-xs font-semibold text-muted uppercase tracking-wide">HP Pribadi <span class="text-red-500">*</span></label><Input id="f-mobile_personal" v-model="form.mobile_personal" maxlength="40" /></div><div class="flex flex-col gap-1"><label for="f-mobile_corporate" class="text-xs font-semibold text-muted uppercase tracking-wide">HP Kantor</label><Input id="f-mobile_corporate" v-model="form.mobile_corporate" maxlength="40" /></div><div class="flex flex-col gap-1"><label for="f-personal_email" class="text-xs font-semibold text-muted uppercase tracking-wide">Email Pribadi</label><Input id="f-personal_email" v-model="form.personal_email" maxlength="60" type="email" /></div><div class="flex flex-col gap-1"><label for="f-corporate_email" class="text-xs font-semibold text-muted uppercase tracking-wide">Email Kantor</label><Input id="f-corporate_email" v-model="form.corporate_email" maxlength="60" type="email" /></div></div></div><div class="rounded-xl border border-border bg-surface overflow-hidden"><div class="px-4 py-2 border-b border-border"><h3 class="text-xs font-semibold text-muted uppercase tracking-wide">Alamat</h3></div><div class="grid grid-cols-1 sm:grid-cols-2 gap-4 p-4"><div class="flex flex-col gap-1 sm:col-span-2"><label for="f-address_street" class="text-xs font-semibold text-muted uppercase tracking-wide">Alamat</label><Input id="f-address_street" v-model="form.address_street" maxlength="200" /></div><div class="flex flex-col gap-1"><label for="f-address_kelurahan" class="text-xs font-semibold text-muted uppercase tracking-wide">Kelurahan</label><Input id="f-address_kelurahan" v-model="form.address_kelurahan" maxlength="50" /></div><div class="flex flex-col gap-1"><label for="f-address_kecamatan" class="text-xs font-semibold text-muted uppercase tracking-wide">Kecamatan</label><Input id="f-address_kecamatan" v-model="form.address_kecamatan" maxlength="50" /></div><div class="flex flex-col gap-1"><label for="f-address_city" class="text-xs font-semibold text-muted uppercase tracking-wide">Kota</label><Input id="f-address_city" v-model="form.address_city" maxlength="50" /></div><div class="flex flex-col gap-1"><label for="f-address_postal_code" class="text-xs font-semibold text-muted uppercase tracking-wide">Kode Pos</label><Input id="f-address_postal_code" v-model="form.address_postal_code" maxlength="10" /></div></div></div><div class="rounded-xl border border-border bg-surface overflow-hidden"><div class="px-4 py-2 border-b border-border"><h3 class="text-xs font-semibold text-muted uppercase tracking-wide">Kepegawaian</h3></div><div class="grid grid-cols-1 sm:grid-cols-2 gap-4 p-4"><div class="flex flex-col gap-1"><label for="f-employee_id" class="text-xs font-semibold text-muted uppercase tracking-wide">NIP <span class="text-red-500">*</span></label>
  <Input id="f-employee_id" v-model="form.employee_id" maxlength="20" class="uppercase" :disabled="isEdit" @blur="checkNip" />
  <p v-if="nipStatus === 'taken'" class="text-2xs text-red-600 dark:text-red-400">NIP sudah dipakai.</p>
  <p v-else-if="nipStatus === 'free'" class="text-2xs text-emerald-700 dark:text-emerald-300">NIP tersedia.</p></div><div class="flex flex-col gap-1"><label for="f-employment_status" class="text-xs font-semibold text-muted uppercase tracking-wide">Status Karyawan <span class="text-red-500">*</span></label><Select id="f-employment_status" v-model="form.employment_status"><option value="">— Pilih —</option><option v-for="o in EMPLOYMENT_STATUS_OPTIONS" :key="o.value" :value="String(o.value)">{{ o.label }}</option></Select></div><div class="flex flex-col gap-1"><span class="text-xs font-semibold text-muted uppercase tracking-wide">Tanggal Masuk <span class="text-red-500">*</span></span><DateField v-model="form.entry_date" /></div><div v-if="!isEdit" class="flex flex-col gap-1"><span class="text-xs font-semibold text-muted uppercase tracking-wide">Bidang Kerja <span class="text-red-500">*</span></span><SearchSelect v-model="form.work_unit_id" :options="lookups.workUnits.value" placeholder="Pilih bidang kerja" /></div>
<div v-if="!isEdit" class="flex flex-col gap-1"><span class="text-xs font-semibold text-muted uppercase tracking-wide">Jabatan <span class="text-red-500">*</span></span><SearchSelect v-model="form.position_id" :options="lookups.positions.value" placeholder="Pilih jabatan" /></div>
<div v-if="isEdit" class="flex flex-col gap-1"><span class="text-xs font-semibold text-muted uppercase tracking-wide">Bidang Kerja / Jabatan</span><p class="h-9 flex items-center rounded border border-border bg-surface-muted px-3 text-sm text-muted">{{ original?.work_unit_name ?? '—' }} / {{ original?.position_name ?? '—' }} (terkunci; ubah lewat menu Penempatan)</p></div><div v-if="!isEdit" class="flex flex-col gap-1"><label for="f-rank" class="text-xs font-semibold text-muted uppercase tracking-wide">Grade Awal</label><Input id="f-rank" v-model="form.rank" type="number" placeholder="0–99" /></div>
<div v-if="!isEdit" class="flex flex-col gap-1"><span class="text-xs font-semibold text-muted uppercase tracking-wide">Tgl Efektif Grade</span><DateField v-model="form.rank_effective_date" /></div>
<div v-if="!isEdit" class="flex flex-col gap-1"><span class="text-xs font-semibold text-muted uppercase tracking-wide">Tgl Penempatan</span><DateField v-model="form.placement_date" /></div>
<div v-if="isEdit" class="flex flex-col gap-1"><span class="text-xs font-semibold text-muted uppercase tracking-wide">Grade</span><p class="h-9 flex items-center rounded border border-border bg-surface-muted px-3 text-sm text-muted">{{ original?.rank ?? '—' }} (terkunci; ubah lewat menu Detail → Grade)</p></div><div class="flex flex-col gap-1"><span class="text-xs font-semibold text-muted uppercase tracking-wide">Atasan</span><SearchSelect v-model="form.supervisor_id" :options="lookups.employees.value" remote :loading="lookups.loadingEmployees.value" all-label="— Tanpa atasan —" placeholder="Cari NIP / nama atasan" @search="(q: string) => lookups.searchEmployees(q, isEdit ? employeeId : undefined, supervisorKeep)" /></div><div class="flex flex-col gap-1"><label for="f-attendance_id" class="text-xs font-semibold text-muted uppercase tracking-wide">ID Absensi</label>
  <Input id="f-attendance_id" v-model="form.attendance_id" maxlength="20" class="uppercase" @blur="checkAttendance" />
  <p v-if="attStatus === 'taken'" class="text-2xs text-red-600 dark:text-red-400">ID absensi sudah dipakai.</p></div><div class="flex flex-col gap-1"><span class="text-xs font-semibold text-muted uppercase tracking-wide">Gaji Pokok (Rp) <span class="text-red-500">*</span></span><AmountInput v-model="form.basic_salary" placeholder="0" /></div></div></div></div>
      <div v-show="tab === 'family'" class="space-y-4"><EmployeeChildRows v-model="children.families" title="Keluarga" :columns="FAMILY_COLUMNS" :max="20" /></div>
      <div v-show="tab === 'education'" class="space-y-4"><EmployeeChildRows v-model="children.formal_educations" title="Pendidikan Formal" :columns="FORMAL_COLUMNS" :max="20" /><EmployeeChildRows v-model="children.nonformal_educations" title="Pendidikan Non-Formal" :columns="NONFORMAL_COLUMNS" :max="30" /></div>
      <div v-show="tab === 'experience'" class="space-y-4"><EmployeeChildRows v-model="children.work_experiences" title="Riwayat Pekerjaan" :columns="EXPERIENCE_COLUMNS" :max="30" /><EmployeeChildRows v-model="children.organization_experiences" title="Riwayat Organisasi" :columns="EXPERIENCE_COLUMNS" :max="30" /></div>
      <div v-show="tab === 'seminar'" class="space-y-4"><EmployeeChildRows v-model="children.training_seminars" title="Training & Seminar" :columns="SEMINAR_COLUMNS" :max="50" /></div>
      <div v-if="tab === 'photo'" class="space-y-4">
        <div v-if="!isEdit" class="rounded-xl border border-border bg-surface p-6 text-center text-xs text-muted">
          Foto dapat diunggah setelah karyawan dibuat dan disetujui. Simpan data karyawan terlebih dahulu, lalu buka menu Edit untuk mengunggah foto.
        </div>
        <div v-else class="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div v-for="p in PHOTO_TYPES" :key="p.type" class="rounded-xl border border-border bg-surface p-4 flex flex-col items-center gap-3">
            <h3 class="text-xs font-semibold text-muted uppercase tracking-wide">{{ p.label }}</h3>
            <EmployeePhoto :employee-id="employeeId" :type="p.type" :version="photoVersion" class="h-32 w-28" />
            <label class="w-full text-center">
              <span class="sr-only">Pilih file {{ p.label }}</span>
              <input type="file" accept="image/jpeg,image/png" :disabled="uploading === p.type" class="block w-full text-xs text-muted file:mr-2 file:rounded file:border file:border-border file:bg-surface-muted file:px-2 file:py-1 file:text-xs" @change="(e: Event) => uploadPhoto(p.type, e)" />
            </label>
            <p v-if="uploading === p.type" class="text-2xs text-muted">Mengunggah...</p>
          </div>
          <p class="sm:col-span-3 text-2xs text-muted">JPEG/PNG, maksimal 2 MB. Unggahan foto langsung tersimpan (tidak melalui otorisasi).</p>
        </div>
      </div>
      <div class="flex justify-end gap-2">
        <Button variant="outline" :disabled="saving" @click="router.push({ name: 'hr-employees' })">Batal</Button>
        <Button :disabled="saving" @click="submit">{{ saving ? 'Mengajukan...' : 'Ajukan' }}</Button>
      </div>
    </template>
  </div>
</template>
