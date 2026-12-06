// Tipe & label domain Kinerja & Pengembangan HR (Grup 8). TANPA last_salary (O8).

export interface ParameterRow {
  parameter_id: string
  parameter_name: string
  description: string | null
  parent_id: string | null
  parent_name: string | null
  is_active: 'T' | 'F'
  level: number | null
  is_detail_level: 'T' | 'F'
}

export interface ParameterLookup {
  parameter_id: string
  parameter_name: string
  level: number | null
}

export interface UnitWeightRow {
  work_unit_id: string
  parameter_id: string
  parameter_name: string | null
  parent_id: string | null
  parent_name: string | null
  level: number | null
  weight_percentage: number
}

export interface TargetRow {
  target_id: number
  employee_id: string
  full_name: string | null
  period_year: string
  work_unit_id: string | null
  position_id: string | null
  rank: number | null
  evaluator_employee_id: string | null
  target_date: string | null
  achievement_date: string | null
  has_target_file: boolean
  has_target_legal_file: boolean
  has_achievement_file: boolean
  has_achievement_legal_file: boolean
}

export interface PlanRow {
  edp_id: number
  employee_id: string
  full_name: string | null
  period_year: string
  evaluator_employee_id: string | null
  edp_date: string | null
  has_edp_file: boolean
  has_edp_legal_file: boolean
}

export interface AppraisalRow {
  appraisal_id: number
  employee_id: string
  full_name: string | null
  work_unit_id: string | null
  year_period: string
  appraisal_date: string | null
  total_value: number | null
  general_value_scale: string | null
  employee_opinion: OpinionCode | null
  has_legal_file: boolean
}

export type OpinionCode = 'ST' | 'SC' | 'TS'

export const OPINION_LABEL: Record<OpinionCode, string> = {
  ST: 'Setuju',
  SC: 'Setuju dengan catatan',
  TS: 'Tidak setuju',
}

export interface AppraisalItemNode {
  item_id: number
  parent_item_id: number | null
  parameter_id: string
  parameter_name: string | null
  description: string | null
  level: number | null
  value: number | null
  weight: number | null
  subtotal: number | null
  scale: string | null
  children: AppraisalItemNode[]
}

export interface AppraisalDetail {
  appraisal_id: number
  employee_id: string
  full_name: string | null
  work_unit_id: string | null
  work_unit_name: string | null
  position_id: string | null
  position_name: string | null
  rank: number | null
  initial_period: string | null
  ending_period: string | null
  year_period: string
  appraisal_date: string | null
  total_value: number | null
  general_value_scale: string | null
  appraisal_annotation: string | null
  evaluator_employee_id: string | null
  employee_opinion: OpinionCode | null
  opinion_annotation: string | null
  opinion_at: string | null
  has_legal_file: boolean
  legal_uploaded_at: string | null
  items: AppraisalItemNode[]
  viewer_role: 'full' | 'owner' | 'supervisor'
}

export interface FormItem {
  parameter_id: string
  name: string
  parent_id: string | null
  group_name: string | null
}

export interface FormItemsResponse {
  employee: {
    employee_id: string
    full_name: string | null
    work_unit_id: string | null
    position_id: string | null
    rank: number | null
    supervisor_id: string | null
  }
  items: FormItem[]
}

/** Slot file Sasaran Kerja / Program Pengembangan + ekstensi yang diizinkan (UX saja; server otoritatif). */
export interface FileSlot {
  slot: string
  label: string
  accept: string[]
}

export const TARGET_SLOTS: FileSlot[] = [
  { slot: 'target', label: 'Sasaran Kerja', accept: ['doc', 'docx', 'xls', 'xlsx'] },
  { slot: 'target_legal', label: 'Legal Sasaran Kerja', accept: ['pdf'] },
  { slot: 'achievement', label: 'Pencapaian', accept: ['doc', 'docx', 'xls', 'xlsx'] },
  { slot: 'achievement_legal', label: 'Legal Pencapaian', accept: ['pdf'] },
]

export const EDP_SLOTS: FileSlot[] = [
  { slot: 'edp', label: 'Program Pengembangan', accept: ['xls', 'xlsx'] },
  { slot: 'edp_legal', label: 'Legal Program Pengembangan', accept: ['pdf'] },
]

/** Role tier HR `full` (selaras `_FULL_ROLES` BFF hr/_common.py). */
export const HR_FULL_ROLES: readonly string[] = ['ADM', 'ADMIN', 'GA', 'SPVGA']

/** Slot `*_legal` hanya boleh diunggah HR (api-python menolak 403 untuk tier lain). */
export function uploadableSlots(slots: FileSlot[], roles: readonly string[] | undefined): FileSlot[] {
  const isHr = (roles ?? []).some((r) => HR_FULL_ROLES.includes(r))
  return isHr ? slots : slots.filter((s) => !s.slot.endsWith('_legal'))
}

export function lookupRows<T>(res: T[] | { rows: T[] }): T[] {
  return Array.isArray(res) ? res : res.rows
}
