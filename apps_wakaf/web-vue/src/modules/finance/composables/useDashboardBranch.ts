import { shallowRef } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'

/**
 * State filter cabang dashboard per halaman.
 * Default = primary_branch user; '' = biarkan BFF memakai default session.
 * `branchQuery()` menghasilkan potongan query `&branch=...` (atau '' bila kosong).
 */
export function useDashboardBranch() {
  const auth = useAuthStore()
  const branch = shallowRef<string>(auth.user?.primary_branch ?? '')

  function branchQuery(): string {
    return branch.value ? `&branch=${encodeURIComponent(branch.value)}` : ''
  }

  return { branch, branchQuery }
}
