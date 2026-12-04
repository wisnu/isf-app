export interface RoleOption { role_id: string; role_name: string }
export interface BranchOption { branch_code: string; branch_name: string }

export interface UserListItem {
  user_id: string
  display_name: string
  status: string
  is_locked: boolean
  primary_branch: string | null
  branch_access: string
  role_ids: string[]
}

export interface UserDetail extends UserListItem {
  roles: { role_id: string; role_name: string }[]
  allowed_branches: string[]
}

export interface LimitItem { jenis_limit: string; nilai_limit: number }
