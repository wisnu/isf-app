// Tipe & label domain Karyawan HR. Field profil dibuat opsional: pada access_level 'limited'
// (atasan melihat bawahan) kolom sensitif dihapus oleh api-python — UI wajib tahan undefined.

export type AccessLevel = 'full' | 'owner' | 'limited'

export interface Pagination {
  page: number
  page_size: number
  total: number
  total_pages: number
}

export interface EmployeeRow {
  employee_id: string
  full_name: string
  initial_name: string | null
  gender: string | null
  work_unit_id: string | null
  work_unit_name: string | null
  position_id: string | null
  position_name: string | null
  rank: number | null
  employment_status: string | null
  entry_date: string | null
  is_active: 'T' | 'F' | null
  branch_code: string | null
}

export interface FamilyItem {
  id?: number | null
  relationship: number
  gender: string | null
  family_name: string
  birth_place: string | null
  birth_date: string | null
  education: number | null
  work_sector: string | null
}
export interface FormalEducationItem {
  id?: number | null
  edu_year: string | null
  institution: string | null
  education_level: number | null
}
export interface NonformalEducationItem {
  id?: number | null
  edu_year: string | null
  institution: string | null
  name: string
}
export interface ExperienceItem {
  id?: number | null
  year: string | null
  institution: string
  position: string | null
  job_desk: string | null
}
export interface TrainingSeminarItem {
  id?: number | null
  year: string | null
  topic: string
  institution: string | null
  status: string | null
}

export interface CareerHistoryItem {
  id: number
  work_unit_id: string | null
  work_unit_name: string | null
  position_id: string | null
  position_name: string | null
  effective_date: string | null
}
export interface RankHistoryItem {
  id: number
  rank: number | null
  effective_date: string | null
}
export interface ContractItem {
  contract_no: string
  start_date: string | null
  end_date: string | null
  description: string | null
}
export interface ActiveHistoryItem {
  id: number
  active_status: 'T' | 'F'
  description: string | null
  change_date: string | null
}
export interface EmployeeTrainingItem {
  id: number
  topic: string | null
  institution: string | null
  start_date: string | null
  end_date: string | null
  location: string | null
  cost_amount: number | string | null
  certificate: string | null
}
export interface AchievementItem {
  id: number
  achievement_name: string
  achievement_date: string | null
  institution: string | null
}

export interface EmployeeProfile {
  employee_id: string
  access_level: AccessLevel
  full_name: string
  initial_name?: string | null
  gender?: string | null
  birth_place?: string | null
  birth_date?: string | null
  identity_type?: string | null
  identity_number?: string | null
  dependent?: number | null
  supervisor_id?: string | null
  supervisor_name?: string | null
  employment_status?: string | null
  entry_date?: string | null
  rank?: number | null
  work_unit_id?: string | null
  work_unit_name?: string | null
  position_id?: string | null
  position_name?: string | null
  personal_phone?: string | null
  mobile_personal?: string | null
  mobile_corporate?: string | null
  personal_email?: string | null
  corporate_email?: string | null
  formal_education?: number | null
  marital?: string | null
  religion?: number | null
  address_street?: string | null
  address_kelurahan?: string | null
  address_kecamatan?: string | null
  address_city?: string | null
  address_postal_code?: string | null
  account_no?: string | null
  basic_salary?: number | null
  attendance_id?: string | null
  is_active?: 'T' | 'F' | null
  nonactive_date?: string | null
  nonactive_description?: string | null
  branch_code?: string | null
  has_profile_photo?: boolean
  has_signature?: boolean
  has_initial_paraf?: boolean
  families?: FamilyItem[]
  formal_educations?: FormalEducationItem[]
  nonformal_educations?: NonformalEducationItem[]
  work_experiences?: ExperienceItem[]
  organization_experiences?: ExperienceItem[]
  training_seminars?: TrainingSeminarItem[]
  career_histories?: CareerHistoryItem[]
  rank_histories?: RankHistoryItem[]
  contract_histories?: ContractItem[]
  active_histories?: ActiveHistoryItem[]
  trainings?: EmployeeTrainingItem[]
  achievements?: AchievementItem[]
}

export interface WorkUnitOption {
  work_unit_id: string
  work_unit_name: string | null
  status: string | null
}
export interface WorkUnitPositionOption {
  work_unit_id: string
  work_unit_name: string | null
  position_id: string
  position_name: string | null
}
export interface SupervisorOption {
  employee_id: string
  full_name: string | null
  work_unit_name: string | null
  position_name: string | null
}

export interface SubmitResult {
  submission_id: number
  status: string
}

export const EMPLOYMENT_STATUS_OPTIONS = [
  { value: 'T', label: 'Tetap' },
  { value: 'K', label: 'Kontrak' },
  { value: 'M', label: 'Magang' },
  { value: 'S', label: 'Staff Ahli' },
]
export const GENDER_OPTIONS = [
  { value: 'L', label: 'Laki-laki' },
  { value: 'P', label: 'Perempuan' },
]
export const IDENTITY_TYPE_OPTIONS = [
  { value: 'K', label: 'KTP' },
  { value: 'S', label: 'SIM' },
  { value: 'F', label: 'KK' },
  { value: 'P', label: 'Paspor' },
]
export const MARITAL_OPTIONS = [
  { value: 'TK', label: 'Belum Menikah (TK)' },
  { value: 'K', label: 'Menikah (K)' },
  { value: 'K0', label: 'Menikah, 0 Anak (K0)' },
  { value: 'K1', label: 'Menikah, 1 Anak (K1)' },
  { value: 'K2', label: 'Menikah, 2 Anak (K2)' },
  { value: 'K3', label: 'Menikah, 3 Anak (K3)' },
  { value: 'KN', label: 'Menikah, >3 Anak (KN)' },
]
export const RELIGION_OPTIONS = [
  { value: 1, label: 'Islam' },
  { value: 2, label: 'Kristen' },
  { value: 3, label: 'Katolik' },
  { value: 4, label: 'Hindu' },
  { value: 5, label: 'Buddha' },
  { value: 6, label: 'Lainnya' },
]
export const RELATIONSHIP_OPTIONS = [
  { value: 1, label: 'Suami/Istri' },
  { value: 2, label: 'Anak' },
  { value: 3, label: 'Ayah' },
  { value: 4, label: 'Ibu' },
  { value: 5, label: 'Kakak' },
  { value: 6, label: 'Adik' },
]
// Enum pendidikan 0..8 (kode legacy); label bersifat umum — sesuaikan bila ada acuan resmi.
export const EDUCATION_OPTIONS = [
  { value: 0, label: 'Tidak Sekolah' },
  { value: 1, label: 'SD' },
  { value: 2, label: 'SMP' },
  { value: 3, label: 'SMA/SMK' },
  { value: 4, label: 'D1/D2/D3' },
  { value: 5, label: 'D4/S1' },
  { value: 6, label: 'S2' },
  { value: 7, label: 'S3' },
  { value: 8, label: 'Lainnya' },
]

function labelOf(opts: { value: string | number; label: string }[], v: string | number | null | undefined): string {
  if (v === null || v === undefined || v === '') return '—'
  return opts.find((o) => String(o.value) === String(v))?.label ?? String(v)
}
export const employmentStatusLabel = (v: string | null | undefined) => labelOf(EMPLOYMENT_STATUS_OPTIONS, v)
export const genderLabel = (v: string | null | undefined) => labelOf(GENDER_OPTIONS, v)
export const identityTypeLabel = (v: string | null | undefined) => labelOf(IDENTITY_TYPE_OPTIONS, v)
export const maritalLabel = (v: string | null | undefined) => labelOf(MARITAL_OPTIONS, v)
export const religionLabel = (v: number | null | undefined) => labelOf(RELIGION_OPTIONS, v)
export const relationshipLabel = (v: number | null | undefined) => labelOf(RELATIONSHIP_OPTIONS, v)
export const educationLabel = (v: number | null | undefined) => labelOf(EDUCATION_OPTIONS, v)

/** Tampilan nilai profil: undefined (dihapus server pada akses terbatas) → "Tidak tersedia". */
export function fieldText(v: unknown): string {
  if (v === undefined) return 'Tidak tersedia'
  if (v === null || v === '') return '—'
  return String(v)
}

const idr = new Intl.NumberFormat('id-ID', { maximumFractionDigits: 2 })
export function rupiah(v: unknown): string {
  if (v === undefined) return 'Tidak tersedia'
  if (v === null || v === '') return '—'
  const n = Number(v)
  return Number.isFinite(n) ? `Rp ${idr.format(n)}` : String(v)
}

/** Masker PII: hanya 4 digit terakhir yang tampil. */
export function maskTail(v: unknown): string {
  if (v === undefined) return 'Tidak tersedia'
  if (v === null || v === '') return '—'
  const s = String(v)
  return s.length <= 4 ? '••••' : `••••${s.slice(-4)}`
}
