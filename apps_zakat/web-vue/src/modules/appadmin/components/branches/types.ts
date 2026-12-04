export interface BranchListItem {
  branch_code: string
  branch_name: string
  branch_type: string
  branch_status: string
  parent_branch_code: string | null
  parent_branch_name: string | null
  is_active: boolean
}

export interface BranchDetail extends BranchListItem {
  office_name: string | null
  office_npwp: string | null
  office_address: string | null
  office_postal_code: string | null
  office_phone1: string | null
  office_phone2: string | null
  office_phone3: string | null
  access_status: string | null
  created_by: string | null
  created_at: string | null
}

export interface ParentBranchItem {
  branch_code: string
  branch_name: string
}

export const BRANCH_TYPE_OPTIONS = [
  { value: 'CP', label: 'Cabang Pembantu' },
  { value: 'CU', label: 'Cabang Umum' },
  { value: 'GM', label: 'Gerai' },
  { value: 'KS', label: 'Kantor Kas' },
  { value: 'NO', label: 'Pusat Non Operasional' },
  { value: 'PO', label: 'Pusat Operasional' },
]

export function getBranchTypeLabel(type: string): string {
  return BRANCH_TYPE_OPTIONS.find(o => o.value === type)?.label || type
}
