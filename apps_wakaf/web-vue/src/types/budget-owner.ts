export interface OwnerRow {
  owner_id: number
  owner_code: string
  owner_name: string
  level: number
  is_detail: string
  parent_owner_id: number | null
  status: string
  updated_date?: string | null
  updated_by?: string | null
}

/** Konteks revisi submission REJECTED → PUT save-and-submit/{id}. */
export interface RevisionContext {
  submissionId: number
  payload: Record<string, unknown>
}
