<script setup lang="ts">
import { Ban, CheckCircle2, ChevronLeft, FileSpreadsheet, IdCard, Pencil, Plus, Trash2 } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import { useAuthStore } from '@/app/stores/auth.store'
import { dmy } from '@/shared/utils/date'

import AchievementModal from '../../components/AchievementModal.vue'
import ActivationModal from '../../components/ActivationModal.vue'
import ConfirmDeleteModal from '../../components/ConfirmDeleteModal.vue'
import ContractModal from '../../components/ContractModal.vue'
import EmployeePhoto from '../../components/EmployeePhoto.vue'
import GradeModal from '../../components/GradeModal.vue'
import PlacementModal from '../../components/PlacementModal.vue'
import TrainingModal from '../../components/TrainingModal.vue'
import {
  educationLabel, employmentStatusLabel, fieldText, genderLabel, identityTypeLabel, maritalLabel, maskTail,
  relationshipLabel, religionLabel, rupiah, type AchievementItem, type CareerHistoryItem, type EmployeeProfile,
  type EmployeeTrainingItem, type RankHistoryItem,
} from '../../types/employee'

const route = useRoute()
const router = useRouter()
const toast = useToast()
const auth = useAuthStore()
const emp = usePermission('hr.employees')
const plc = usePermission('hr.placements')
const trn = usePermission('hr.trainings')
const ach = usePermission('hr.achievements')

const employeeId = computed(() => String(route.params.id ?? ''))
const profile = ref<EmployeeProfile | null>(null)
const loading = shallowRef(false)
const loadError = shallowRef<string | null>(null)
const exporting = shallowRef(false)

const TABS = [
  { id: 'profile', label: 'Profil' },
  { id: 'career', label: 'Karier' },
  { id: 'grade', label: 'Grade' },
  { id: 'contract', label: 'Kontrak' },
  { id: 'training', label: 'Pelatihan' },
  { id: 'achievement', label: 'Prestasi' },
  { id: 'activation', label: 'Riwayat Aktivasi' },
] as const
const tab = shallowRef<(typeof TABS)[number]['id']>('profile')

const isActive = computed(() => profile.value?.is_active === 'T')
const canEditProfile = computed(() => emp.canEdit.value && isActive.value && profile.value?.access_level === 'full')
const canExportCard = computed(() => auth.hasMenu('hr.trainings') || auth.hasMenu('hr.employees'))
const addressText = computed(() => {
  const p = profile.value
  if (!p) return ''
  if (p.address_street === undefined) return 'Tidak tersedia'
  const parts = [p.address_street, p.address_kelurahan, p.address_kecamatan, p.address_city, p.address_postal_code]
  return parts.filter(Boolean).join(', ') || '—'
})

async function load() {
  loading.value = true
  loadError.value = null
  try {
    profile.value = await api.get<EmployeeProfile>(`/api/hr/employees/${encodeURIComponent(employeeId.value)}`)
  } catch (e) {
    loadError.value = e instanceof ApiError ? e.message : 'Gagal memuat data karyawan'
    toast.error(loadError.value)
  } finally {
    loading.value = false
  }
}

type ModalState =
  | { kind: 'placement'; mode: 'create' | 'edit'; row?: CareerHistoryItem }
  | { kind: 'grade'; mode: 'create' | 'edit'; row?: RankHistoryItem }
  | { kind: 'contract' }
  | { kind: 'training'; mode: 'create' | 'edit'; row?: EmployeeTrainingItem }
  | { kind: 'achievement'; mode: 'create' | 'edit'; row?: AchievementItem }
  | { kind: 'activation'; action: 'activate' | 'deactivate' }
interface DeleteState { title: string; description: string; path: string; success: string }

const modal = ref<ModalState | null>(null)
const del = ref<DeleteState | null>(null)

function onChanged() {
  modal.value = null
  del.value = null
  void load()
}

async function exportTrainingCard() {
  exporting.value = true
  try {
    await api.downloadBlob(
      `/api/hr/employees/${encodeURIComponent(employeeId.value)}/training-card/export.xlsx`,
      `kartu-pelatihan-${employeeId.value}.xlsx`,
    )
    toast.success('Kartu pelatihan berhasil diunduh')
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengekspor kartu pelatihan')
  } finally {
    exporting.value = false
  }
}

onMounted(() => void load())
</script>

<template>
  <div class="space-y-4">
    <button type="button" class="inline-flex items-center gap-1 text-xs text-muted hover:text-foreground" @click="router.push({ name: 'hr-employees' })">
      <ChevronLeft aria-hidden="true" class="w-3.5 h-3.5" /> Kembali ke daftar
    </button>

    <div v-if="loading && !profile" class="py-12 text-center text-xs text-muted">Memuat...</div>
    <div v-else-if="loadError && !profile" role="alert" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ loadError }}</div>

    <template v-else-if="profile">
      <div class="rounded-xl border border-border bg-surface p-4 flex flex-wrap items-center gap-4">
        <EmployeePhoto :employee-id="profile.employee_id" type="profile" class="h-24 w-20" />
        <div class="min-w-0 flex-1">
          <div class="flex items-center gap-2">
            <h2 class="text-base font-semibold text-foreground truncate">{{ profile.full_name }}</h2>
            <span :class="isActive ? 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300' : 'bg-surface-muted text-muted'" class="inline-flex items-center rounded-full px-1.5 py-px text-2xs font-semibold">{{ isActive ? 'Aktif' : 'Nonaktif' }}</span>
          </div>
          <p class="text-xs text-muted"><span class="font-mono">{{ profile.employee_id }}</span> · {{ profile.position_name ?? '—' }} · {{ profile.work_unit_name ?? '—' }}</p>
          <p v-if="profile.access_level === 'limited'" class="mt-1 text-2xs text-muted italic">Akses terbatas: data pribadi sensitif tidak ditampilkan.</p>
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <Button v-if="canEditProfile" size="sm" @click="router.push({ name: 'hr-employees-edit', params: { id: profile.employee_id } })">
            <Pencil aria-hidden="true" class="w-3.5 h-3.5 mr-1" /> Edit
          </Button>
          <Button v-if="emp.canEdit.value && isActive" variant="outline" size="sm" @click="modal = { kind: 'activation', action: 'deactivate' }">
            <Ban aria-hidden="true" class="w-3.5 h-3.5 mr-1" /> Nonaktifkan
          </Button>
          <Button v-if="emp.canEdit.value && !isActive" variant="outline" size="sm" @click="modal = { kind: 'activation', action: 'activate' }">
            <CheckCircle2 aria-hidden="true" class="w-3.5 h-3.5 mr-1" /> Aktifkan
          </Button>
          <Button v-if="canExportCard" variant="outline" size="sm" :disabled="exporting" @click="exportTrainingCard">
            <FileSpreadsheet aria-hidden="true" class="w-3.5 h-3.5 mr-1" /> {{ exporting ? 'Mengekspor...' : 'Kartu Pelatihan' }}
          </Button>
          <Button variant="outline" size="sm" @click="router.push({ name: 'hr-employees-card', params: { id: profile.employee_id } })">
            <IdCard aria-hidden="true" class="w-3.5 h-3.5 mr-1" /> Cetak Kartu
          </Button>
        </div>
      </div>

      <div role="tablist" class="flex flex-wrap gap-1 border-b border-border">
        <button v-for="t in TABS" :key="t.id" type="button" role="tab" :aria-selected="tab === t.id"
          :class="tab === t.id ? 'border-indigo-500 text-foreground' : 'border-transparent text-muted hover:text-foreground'"
          class="px-3 py-1.5 text-xs font-medium border-b-2 -mb-px transition-colors" @click="tab = t.id">{{ t.label }}</button>
      </div>

      <div v-if="tab === 'profile'" class="space-y-4">
        <div class="rounded-xl border border-border bg-surface overflow-hidden"><div class="px-4 py-2 border-b border-border"><h3 class="text-xs font-semibold text-muted uppercase tracking-wide">Data Pribadi</h3></div><dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-8 gap-y-1.5 p-4"><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">NIP</dt><dd class="text-xs text-foreground break-words"><span class="font-mono">{{ profile.employee_id }}</span></dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Nama Lengkap</dt><dd class="text-xs text-foreground break-words">{{ fieldText(profile.full_name) }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Inisial</dt><dd class="text-xs text-foreground break-words">{{ fieldText(profile.initial_name) }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Jenis Kelamin</dt><dd class="text-xs text-foreground break-words">{{ profile.gender === undefined ? fieldText(undefined) : genderLabel(profile.gender) }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Tempat Lahir</dt><dd class="text-xs text-foreground break-words">{{ fieldText(profile.birth_place) }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Tgl Lahir</dt><dd class="text-xs text-foreground break-words">{{ profile.birth_date === undefined ? fieldText(undefined) : dmy(profile.birth_date) || '—' }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Status Pernikahan</dt><dd class="text-xs text-foreground break-words">{{ profile.marital === undefined ? fieldText(undefined) : maritalLabel(profile.marital) }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Agama</dt><dd class="text-xs text-foreground break-words">{{ profile.religion === undefined ? fieldText(undefined) : religionLabel(profile.religion) }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Tanggungan</dt><dd class="text-xs text-foreground break-words">{{ fieldText(profile.dependent) }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Pendidikan Terakhir</dt><dd class="text-xs text-foreground break-words">{{ profile.formal_education === undefined ? fieldText(undefined) : educationLabel(profile.formal_education) }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Tipe Identitas</dt><dd class="text-xs text-foreground break-words">{{ profile.identity_type === undefined ? fieldText(undefined) : identityTypeLabel(profile.identity_type) }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">No. Identitas</dt><dd class="text-xs text-foreground break-words">{{ maskTail(profile.identity_number) }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">No. Rekening</dt><dd class="text-xs text-foreground break-words">{{ maskTail(profile.account_no) }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Gaji Pokok</dt><dd class="text-xs text-foreground break-words">{{ rupiah(profile.basic_salary) }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Telepon</dt><dd class="text-xs text-foreground break-words">{{ fieldText(profile.personal_phone) }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">HP Pribadi</dt><dd class="text-xs text-foreground break-words">{{ fieldText(profile.mobile_personal) }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">HP Kantor</dt><dd class="text-xs text-foreground break-words">{{ fieldText(profile.mobile_corporate) }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Email Pribadi</dt><dd class="text-xs text-foreground break-words">{{ fieldText(profile.personal_email) }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Email Kantor</dt><dd class="text-xs text-foreground break-words">{{ fieldText(profile.corporate_email) }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Alamat</dt><dd class="text-xs text-foreground break-words">{{ addressText }}</dd></div></dl></div>
        <div class="rounded-xl border border-border bg-surface overflow-hidden"><div class="px-4 py-2 border-b border-border"><h3 class="text-xs font-semibold text-muted uppercase tracking-wide">Kepegawaian</h3></div><dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-8 gap-y-1.5 p-4"><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Status Karyawan</dt><dd class="text-xs text-foreground break-words">{{ employmentStatusLabel(profile.employment_status) }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Tgl Masuk</dt><dd class="text-xs text-foreground break-words">{{ dmy(profile.entry_date) || '—' }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Bidang Kerja</dt><dd class="text-xs text-foreground break-words">{{ profile.work_unit_name ?? '—' }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Jabatan</dt><dd class="text-xs text-foreground break-words">{{ profile.position_name ?? '—' }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Grade</dt><dd class="text-xs text-foreground break-words">{{ fieldText(profile.rank) }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Atasan</dt><dd class="text-xs text-foreground break-words">{{ profile.supervisor_id ? profile.supervisor_id + ' — ' + (profile.supervisor_name ?? '') : '—' }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">ID Absensi</dt><dd class="text-xs text-foreground break-words">{{ fieldText(profile.attendance_id) }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Cabang</dt><dd class="text-xs text-foreground break-words">{{ fieldText(profile.branch_code) }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Status</dt><dd class="text-xs text-foreground break-words">{{ isActive ? 'Aktif' : 'Nonaktif' }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Tgl Nonaktif</dt><dd class="text-xs text-foreground break-words">{{ dmy(profile.nonactive_date) || '—' }}</dd></div><div class="grid grid-cols-[10rem_1fr] gap-2"><dt class="text-xs text-muted">Ket. Nonaktif</dt><dd class="text-xs text-foreground break-words">{{ fieldText(profile.nonactive_description) }}</dd></div></dl></div>
        <div class="rounded-xl border border-border bg-surface overflow-hidden">
          <div class="px-4 py-2 border-b border-border flex items-center justify-between"><h3 class="text-xs font-semibold text-muted uppercase tracking-wide">Keluarga</h3></div>
          <div class="overflow-x-auto"><table class="w-full text-sm">
            <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border"><tr><th class="px-4 py-2 text-left font-medium">Hubungan</th><th class="px-4 py-2 text-left font-medium">Nama</th><th class="px-4 py-2 text-left font-medium">Tempat Lahir</th><th class="px-4 py-2 text-left font-medium">Tgl Lahir</th><th class="px-4 py-2 text-left font-medium">Pendidikan</th><th class="px-4 py-2 text-left font-medium">Pekerjaan</th></tr></thead>
            <tbody class="divide-y divide-border">
              <tr v-if="profile.families === undefined"><td colspan="6" class="px-4 py-4 text-center text-muted text-xs italic">Tidak tersedia</td></tr><tr v-else-if="!profile.families.length"><td colspan="6" class="px-4 py-8 text-center text-muted text-xs italic">Belum ada data.</td></tr>
              <tr v-for="(r, idx) in profile.families ?? []" :key="r.id ?? idx" class="hover:bg-surface-muted/60 transition-colors">
                <td class="px-4 py-1 text-xs">{{ relationshipLabel(r.relationship) }}</td><td class="px-4 py-1 text-xs">{{ r.family_name }}</td><td class="px-4 py-1 text-xs">{{ r.birth_place ?? '—' }}</td><td class="px-4 py-1 text-xs"><span class="tabular-nums">{{ dmy(r.birth_date) }}</span></td><td class="px-4 py-1 text-xs">{{ educationLabel(r.education) }}</td><td class="px-4 py-1 text-xs">{{ r.work_sector ?? '—' }}</td>
                
              </tr>
            </tbody></table></div></div> <div class="rounded-xl border border-border bg-surface overflow-hidden">
          <div class="px-4 py-2 border-b border-border flex items-center justify-between"><h3 class="text-xs font-semibold text-muted uppercase tracking-wide">Pendidikan Formal</h3></div>
          <div class="overflow-x-auto"><table class="w-full text-sm">
            <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border"><tr><th class="px-4 py-2 text-left font-medium">Tahun</th><th class="px-4 py-2 text-left font-medium">Institusi</th><th class="px-4 py-2 text-left font-medium">Jenjang</th></tr></thead>
            <tbody class="divide-y divide-border">
              <tr v-if="!(profile.formal_educations ?? []).length"><td colspan="3" class="px-4 py-8 text-center text-muted text-xs italic">Belum ada data.</td></tr>
              <tr v-for="(r, idx) in profile.formal_educations ?? []" :key="r.id ?? idx" class="hover:bg-surface-muted/60 transition-colors">
                <td class="px-4 py-1 text-xs">{{ r.edu_year ?? '—' }}</td><td class="px-4 py-1 text-xs">{{ r.institution ?? '—' }}</td><td class="px-4 py-1 text-xs">{{ educationLabel(r.education_level) }}</td>
                
              </tr>
            </tbody></table></div></div> <div class="rounded-xl border border-border bg-surface overflow-hidden">
          <div class="px-4 py-2 border-b border-border flex items-center justify-between"><h3 class="text-xs font-semibold text-muted uppercase tracking-wide">Pendidikan Non-Formal</h3></div>
          <div class="overflow-x-auto"><table class="w-full text-sm">
            <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border"><tr><th class="px-4 py-2 text-left font-medium">Tahun</th><th class="px-4 py-2 text-left font-medium">Institusi</th><th class="px-4 py-2 text-left font-medium">Nama</th></tr></thead>
            <tbody class="divide-y divide-border">
              <tr v-if="!(profile.nonformal_educations ?? []).length"><td colspan="3" class="px-4 py-8 text-center text-muted text-xs italic">Belum ada data.</td></tr>
              <tr v-for="(r, idx) in profile.nonformal_educations ?? []" :key="r.id ?? idx" class="hover:bg-surface-muted/60 transition-colors">
                <td class="px-4 py-1 text-xs">{{ r.edu_year ?? '—' }}</td><td class="px-4 py-1 text-xs">{{ r.institution ?? '—' }}</td><td class="px-4 py-1 text-xs">{{ r.name }}</td>
                
              </tr>
            </tbody></table></div></div> <div class="rounded-xl border border-border bg-surface overflow-hidden">
          <div class="px-4 py-2 border-b border-border flex items-center justify-between"><h3 class="text-xs font-semibold text-muted uppercase tracking-wide">Riwayat Pekerjaan</h3></div>
          <div class="overflow-x-auto"><table class="w-full text-sm">
            <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border"><tr><th class="px-4 py-2 text-left font-medium">Tahun</th><th class="px-4 py-2 text-left font-medium">Instansi</th><th class="px-4 py-2 text-left font-medium">Jabatan</th><th class="px-4 py-2 text-left font-medium">Uraian</th></tr></thead>
            <tbody class="divide-y divide-border">
              <tr v-if="!(profile.work_experiences ?? []).length"><td colspan="4" class="px-4 py-8 text-center text-muted text-xs italic">Belum ada data.</td></tr>
              <tr v-for="(r, idx) in profile.work_experiences ?? []" :key="r.id ?? idx" class="hover:bg-surface-muted/60 transition-colors">
                <td class="px-4 py-1 text-xs">{{ r.year ?? '—' }}</td><td class="px-4 py-1 text-xs">{{ r.institution }}</td><td class="px-4 py-1 text-xs">{{ r.position ?? '—' }}</td><td class="px-4 py-1 text-xs">{{ r.job_desk ?? '—' }}</td>
                
              </tr>
            </tbody></table></div></div> <div class="rounded-xl border border-border bg-surface overflow-hidden">
          <div class="px-4 py-2 border-b border-border flex items-center justify-between"><h3 class="text-xs font-semibold text-muted uppercase tracking-wide">Riwayat Organisasi</h3></div>
          <div class="overflow-x-auto"><table class="w-full text-sm">
            <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border"><tr><th class="px-4 py-2 text-left font-medium">Tahun</th><th class="px-4 py-2 text-left font-medium">Organisasi</th><th class="px-4 py-2 text-left font-medium">Jabatan</th><th class="px-4 py-2 text-left font-medium">Uraian</th></tr></thead>
            <tbody class="divide-y divide-border">
              <tr v-if="!(profile.organization_experiences ?? []).length"><td colspan="4" class="px-4 py-8 text-center text-muted text-xs italic">Belum ada data.</td></tr>
              <tr v-for="(r, idx) in profile.organization_experiences ?? []" :key="r.id ?? idx" class="hover:bg-surface-muted/60 transition-colors">
                <td class="px-4 py-1 text-xs">{{ r.year ?? '—' }}</td><td class="px-4 py-1 text-xs">{{ r.institution }}</td><td class="px-4 py-1 text-xs">{{ r.position ?? '—' }}</td><td class="px-4 py-1 text-xs">{{ r.job_desk ?? '—' }}</td>
                
              </tr>
            </tbody></table></div></div> <div class="rounded-xl border border-border bg-surface overflow-hidden">
          <div class="px-4 py-2 border-b border-border flex items-center justify-between"><h3 class="text-xs font-semibold text-muted uppercase tracking-wide">Training & Seminar</h3></div>
          <div class="overflow-x-auto"><table class="w-full text-sm">
            <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border"><tr><th class="px-4 py-2 text-left font-medium">Tahun</th><th class="px-4 py-2 text-left font-medium">Materi</th><th class="px-4 py-2 text-left font-medium">Penyelenggara</th><th class="px-4 py-2 text-left font-medium">Status</th></tr></thead>
            <tbody class="divide-y divide-border">
              <tr v-if="!(profile.training_seminars ?? []).length"><td colspan="4" class="px-4 py-8 text-center text-muted text-xs italic">Belum ada data.</td></tr>
              <tr v-for="(r, idx) in profile.training_seminars ?? []" :key="r.id ?? idx" class="hover:bg-surface-muted/60 transition-colors">
                <td class="px-4 py-1 text-xs">{{ r.year ?? '—' }}</td><td class="px-4 py-1 text-xs">{{ r.topic }}</td><td class="px-4 py-1 text-xs">{{ r.institution ?? '—' }}</td><td class="px-4 py-1 text-xs">{{ r.status ?? '—' }}</td>
                
              </tr>
            </tbody></table></div></div>
      </div>
      <div v-else-if="tab === 'career'"><div class="rounded-xl border border-border bg-surface overflow-hidden">
          <div class="px-4 py-2 border-b border-border flex items-center justify-between"><h3 class="text-xs font-semibold text-muted uppercase tracking-wide">Riwayat Penempatan / Karier</h3><Button v-if="plc.canAdd.value && isActive" size="sm" @click="modal = { kind: 'placement', mode: 'create' }"><Plus aria-hidden="true" class="w-3.5 h-3.5" /> Tambah Penempatan</Button></div>
          <div class="overflow-x-auto"><table class="w-full text-sm">
            <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border"><tr><th class="px-4 py-2 text-left font-medium">Bidang Kerja</th><th class="px-4 py-2 text-left font-medium">Jabatan</th><th class="px-4 py-2 text-left font-medium">Tgl Efektif</th><th class="px-4 py-2 text-right font-medium w-24">Aksi</th></tr></thead>
            <tbody class="divide-y divide-border">
              <tr v-if="!(profile.career_histories ?? []).length"><td colspan="4" class="px-4 py-8 text-center text-muted text-xs italic">Belum ada data.</td></tr>
              <tr v-for="(r, idx) in profile.career_histories ?? []" :key="r.id ?? idx" class="hover:bg-surface-muted/60 transition-colors">
                <td class="px-4 py-1 text-xs">{{ r.work_unit_name ?? '—' }}</td><td class="px-4 py-1 text-xs">{{ r.position_name ?? '—' }}</td><td class="px-4 py-1 text-xs"><span class="tabular-nums">{{ dmy(r.effective_date) }}</span></td>
                <td class="px-4 py-1 text-right">
                  <div class="flex items-center justify-end gap-1">
                    <button v-if="plc.canEdit.value" type="button" aria-label="Edit penempatan" title="Edit" class="rounded p-1.5 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors" @click="modal = { kind: 'placement', mode: 'edit', row: r }">
                      <Pencil aria-hidden="true" class="w-4 h-4" />
                    </button>
                    <button v-if="plc.canDelete.value" type="button" aria-label="Hapus penempatan" title="Hapus" class="rounded p-1.5 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 transition-colors" @click="del = { title: 'Hapus Penempatan', description: 'Hapus riwayat penempatan tanggal ' + dmy(r.effective_date) + '?', path: '/api/hr/placements/' + r.id, success: 'Penempatan berhasil dihapus' }">
                      <Trash2 aria-hidden="true" class="w-4 h-4" />
                    </button>
                  </div>
                </td>
              </tr>
            </tbody></table></div></div></div>
      <div v-else-if="tab === 'grade'"><div class="rounded-xl border border-border bg-surface overflow-hidden">
          <div class="px-4 py-2 border-b border-border flex items-center justify-between"><h3 class="text-xs font-semibold text-muted uppercase tracking-wide">Riwayat Grade</h3><Button v-if="emp.canEdit.value && isActive" size="sm" @click="modal = { kind: 'grade', mode: 'create' }"><Plus aria-hidden="true" class="w-3.5 h-3.5" /> Tambah Grade</Button></div>
          <div class="overflow-x-auto"><table class="w-full text-sm">
            <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border"><tr><th class="px-4 py-2 text-left font-medium">Grade</th><th class="px-4 py-2 text-left font-medium">Tgl Efektif</th><th class="px-4 py-2 text-right font-medium w-24">Aksi</th></tr></thead>
            <tbody class="divide-y divide-border">
              <tr v-if="!(profile.rank_histories ?? []).length"><td colspan="3" class="px-4 py-8 text-center text-muted text-xs italic">Belum ada data.</td></tr>
              <tr v-for="(r, idx) in profile.rank_histories ?? []" :key="r.id ?? idx" class="hover:bg-surface-muted/60 transition-colors">
                <td class="px-4 py-1 text-xs">{{ r.rank ?? '—' }}</td><td class="px-4 py-1 text-xs"><span class="tabular-nums">{{ dmy(r.effective_date) }}</span></td>
                <td class="px-4 py-1 text-right">
                  <div class="flex items-center justify-end gap-1">
                    <button v-if="emp.canEdit.value" type="button" aria-label="Edit grade" title="Edit" class="rounded p-1.5 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors" @click="modal = { kind: 'grade', mode: 'edit', row: r }">
                      <Pencil aria-hidden="true" class="w-4 h-4" />
                    </button>
                    <button v-if="emp.canDelete.value" type="button" aria-label="Hapus grade" title="Hapus" class="rounded p-1.5 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 transition-colors" @click="del = { title: 'Hapus Grade', description: 'Hapus riwayat grade tanggal ' + dmy(r.effective_date) + '?', path: '/api/hr/grades/' + r.id, success: 'Grade berhasil dihapus' }">
                      <Trash2 aria-hidden="true" class="w-4 h-4" />
                    </button>
                  </div>
                </td>
              </tr>
            </tbody></table></div></div></div>
      <div v-else-if="tab === 'contract'"><div class="rounded-xl border border-border bg-surface overflow-hidden">
          <div class="px-4 py-2 border-b border-border flex items-center justify-between"><h3 class="text-xs font-semibold text-muted uppercase tracking-wide">Riwayat Kontrak Kerja</h3><Button v-if="emp.canEdit.value && isActive && profile.employment_status === 'K'" size="sm" @click="modal = { kind: 'contract' }"><Plus aria-hidden="true" class="w-3.5 h-3.5" /> Tambah Kontrak</Button></div>
          <div class="overflow-x-auto"><table class="w-full text-sm">
            <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border"><tr><th class="px-4 py-2 text-left font-medium">No. Kontrak</th><th class="px-4 py-2 text-left font-medium">Mulai</th><th class="px-4 py-2 text-left font-medium">Akhir</th><th class="px-4 py-2 text-left font-medium">Keterangan</th></tr></thead>
            <tbody class="divide-y divide-border">
              <tr v-if="!(profile.contract_histories ?? []).length"><td colspan="4" class="px-4 py-8 text-center text-muted text-xs italic">Belum ada data.</td></tr>
              <tr v-for="r in profile.contract_histories ?? []" :key="r.contract_no" class="hover:bg-surface-muted/60 transition-colors">
                <td class="px-4 py-1 text-xs"><span class="font-mono">{{ r.contract_no }}</span></td><td class="px-4 py-1 text-xs"><span class="tabular-nums">{{ dmy(r.start_date) }}</span></td><td class="px-4 py-1 text-xs"><span class="tabular-nums">{{ dmy(r.end_date) }}</span></td><td class="px-4 py-1 text-xs">{{ r.description ?? '—' }}</td>
                
              </tr>
            </tbody></table></div></div></div>
      <div v-else-if="tab === 'training'"><div class="rounded-xl border border-border bg-surface overflow-hidden">
          <div class="px-4 py-2 border-b border-border flex items-center justify-between"><h3 class="text-xs font-semibold text-muted uppercase tracking-wide">Pelatihan</h3><Button v-if="trn.canAdd.value && isActive" size="sm" @click="modal = { kind: 'training', mode: 'create' }"><Plus aria-hidden="true" class="w-3.5 h-3.5" /> Tambah Pelatihan</Button></div>
          <div class="overflow-x-auto"><table class="w-full text-sm">
            <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border"><tr><th class="px-4 py-2 text-left font-medium">Materi</th><th class="px-4 py-2 text-left font-medium">Penyelenggara</th><th class="px-4 py-2 text-left font-medium">Mulai</th><th class="px-4 py-2 text-left font-medium">Selesai</th><th class="px-4 py-2 text-left font-medium">Lokasi</th><th class="px-4 py-2 text-left font-medium">Biaya</th><th class="px-4 py-2 text-right font-medium w-24">Aksi</th></tr></thead>
            <tbody class="divide-y divide-border">
              <tr v-if="!(profile.trainings ?? []).length"><td colspan="7" class="px-4 py-8 text-center text-muted text-xs italic">Belum ada data.</td></tr>
              <tr v-for="(r, idx) in profile.trainings ?? []" :key="r.id ?? idx" class="hover:bg-surface-muted/60 transition-colors">
                <td class="px-4 py-1 text-xs">{{ r.topic ?? '—' }}</td><td class="px-4 py-1 text-xs">{{ r.institution ?? '—' }}</td><td class="px-4 py-1 text-xs"><span class="tabular-nums">{{ dmy(r.start_date) }}</span></td><td class="px-4 py-1 text-xs"><span class="tabular-nums">{{ dmy(r.end_date) }}</span></td><td class="px-4 py-1 text-xs">{{ r.location ?? '—' }}</td><td class="px-4 py-1 text-xs"><span class="tabular-nums">{{ rupiah(r.cost_amount) }}</span></td>
                <td class="px-4 py-1 text-right">
                  <div class="flex items-center justify-end gap-1">
                    <button v-if="trn.canEdit.value && !!r.topic" type="button" aria-label="Edit pelatihan" title="Edit" class="rounded p-1.5 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors" @click="modal = { kind: 'training', mode: 'edit', row: r }">
                      <Pencil aria-hidden="true" class="w-4 h-4" />
                    </button>
                    <button v-if="trn.canDelete.value" type="button" aria-label="Hapus pelatihan" title="Hapus" class="rounded p-1.5 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 transition-colors" @click="del = { title: 'Hapus Pelatihan', description: 'Hapus pelatihan ' + (r.topic ?? '') + '?', path: '/api/hr/trainings/' + r.id, success: 'Pelatihan berhasil dihapus' }">
                      <Trash2 aria-hidden="true" class="w-4 h-4" />
                    </button>
                  </div>
                </td>
              </tr>
            </tbody></table></div></div></div>
      <div v-else-if="tab === 'achievement'"><div class="rounded-xl border border-border bg-surface overflow-hidden">
          <div class="px-4 py-2 border-b border-border flex items-center justify-between"><h3 class="text-xs font-semibold text-muted uppercase tracking-wide">Prestasi</h3><Button v-if="ach.canAdd.value && isActive" size="sm" @click="modal = { kind: 'achievement', mode: 'create' }"><Plus aria-hidden="true" class="w-3.5 h-3.5" /> Tambah Prestasi</Button></div>
          <div class="overflow-x-auto"><table class="w-full text-sm">
            <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border"><tr><th class="px-4 py-2 text-left font-medium">Prestasi</th><th class="px-4 py-2 text-left font-medium">Tanggal</th><th class="px-4 py-2 text-left font-medium">Instansi</th><th class="px-4 py-2 text-right font-medium w-24">Aksi</th></tr></thead>
            <tbody class="divide-y divide-border">
              <tr v-if="!(profile.achievements ?? []).length"><td colspan="4" class="px-4 py-8 text-center text-muted text-xs italic">Belum ada data.</td></tr>
              <tr v-for="(r, idx) in profile.achievements ?? []" :key="r.id ?? idx" class="hover:bg-surface-muted/60 transition-colors">
                <td class="px-4 py-1 text-xs">{{ r.achievement_name }}</td><td class="px-4 py-1 text-xs"><span class="tabular-nums">{{ dmy(r.achievement_date) }}</span></td><td class="px-4 py-1 text-xs">{{ r.institution ?? '—' }}</td>
                <td class="px-4 py-1 text-right">
                  <div class="flex items-center justify-end gap-1">
                    <button v-if="ach.canEdit.value" type="button" aria-label="Edit prestasi" title="Edit" class="rounded p-1.5 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors" @click="modal = { kind: 'achievement', mode: 'edit', row: r }">
                      <Pencil aria-hidden="true" class="w-4 h-4" />
                    </button>
                    <button v-if="ach.canDelete.value" type="button" aria-label="Hapus prestasi" title="Hapus" class="rounded p-1.5 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 transition-colors" @click="del = { title: 'Hapus Prestasi', description: 'Hapus prestasi ' + r.achievement_name + '?', path: '/api/hr/achievements/' + r.id, success: 'Prestasi berhasil dihapus' }">
                      <Trash2 aria-hidden="true" class="w-4 h-4" />
                    </button>
                  </div>
                </td>
              </tr>
            </tbody></table></div></div></div>
      <div v-else-if="tab === 'activation'"><div class="rounded-xl border border-border bg-surface overflow-hidden">
          <div class="px-4 py-2 border-b border-border flex items-center justify-between"><h3 class="text-xs font-semibold text-muted uppercase tracking-wide">Riwayat Aktivasi</h3></div>
          <div class="overflow-x-auto"><table class="w-full text-sm">
            <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border"><tr><th class="px-4 py-2 text-left font-medium">Status</th><th class="px-4 py-2 text-left font-medium">Tanggal</th><th class="px-4 py-2 text-left font-medium">Keterangan</th></tr></thead>
            <tbody class="divide-y divide-border">
              <tr v-if="!(profile.active_histories ?? []).length"><td colspan="3" class="px-4 py-8 text-center text-muted text-xs italic">Belum ada data.</td></tr>
              <tr v-for="(r, idx) in profile.active_histories ?? []" :key="r.id ?? idx" class="hover:bg-surface-muted/60 transition-colors">
                <td class="px-4 py-1 text-xs">{{ r.active_status === 'T' ? 'Diaktifkan' : 'Dinonaktifkan' }}</td><td class="px-4 py-1 text-xs"><span class="tabular-nums">{{ dmy(r.change_date) }}</span></td><td class="px-4 py-1 text-xs">{{ r.description ?? '—' }}</td>
                
              </tr>
            </tbody></table></div></div></div>

      <PlacementModal v-if="modal?.kind === 'placement'" :mode="modal.mode" :employee-id="profile.employee_id" :career-history-id="modal.row?.id" :initial-date="modal.row?.effective_date" @close="modal = null" @saved="onChanged" />
      <GradeModal v-if="modal?.kind === 'grade'" :mode="modal.mode" :employee-id="profile.employee_id" :rank-history-id="modal.row?.id" :initial-date="modal.row?.effective_date" @close="modal = null" @saved="onChanged" />
      <ContractModal v-if="modal?.kind === 'contract'" :employee-id="profile.employee_id" @close="modal = null" @saved="onChanged" />
      <TrainingModal v-if="modal?.kind === 'training'" :mode="modal.mode" :employee-id="profile.employee_id" :data="modal.row ? { training_id: modal.row.id, ...modal.row } : null" @close="modal = null" @saved="onChanged" />
      <AchievementModal v-if="modal?.kind === 'achievement'" :mode="modal.mode" :employee-id="profile.employee_id" :data="modal.row ? { achievement_id: modal.row.id, ...modal.row } : null" @close="modal = null" @saved="onChanged" />
      <ActivationModal v-if="modal?.kind === 'activation'" :employee-id="profile.employee_id" :action="modal.action" @close="modal = null" @saved="onChanged" />
      <ConfirmDeleteModal v-if="del" :title="del.title" :description="del.description" :path="del.path" :success-message="del.success" @close="del = null" @deleted="onChanged" />
    </template>
  </div>
</template>
