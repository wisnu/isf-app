<script setup lang="ts">
import { Plus, Search } from 'lucide-vue-next'
import { onMounted, ref, shallowRef, watch } from 'vue'

import Button from '@/shared/components/Button.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import Input from '@/shared/components/Input.vue'
import Select from '@/shared/components/Select.vue'
import { api, ApiError } from '@/shared/api/client'
import { useAuthStore } from '@/app/stores/auth.store'

import UserForceLogoutModal from '../../components/users/UserForceLogoutModal.vue'
import UserEmployeeModal from '../../components/users/UserEmployeeModal.vue'
import UserFormModal from '../../components/users/UserFormModal.vue'
import UserLimitModal from '../../components/users/UserLimitModal.vue'
import UserPasswordModal from '../../components/users/UserPasswordModal.vue'
import UsersTable from '../../components/users/UsersTable.vue'
import UserStatusModal from '../../components/users/UserStatusModal.vue'
import type { BranchOption, LimitItem, RoleOption, UserDetail, UserListItem } from '../../components/users/types'

interface ListResp { rows: UserListItem[]; pagination: { page: number; limit: number; total: number; total_pages: number } }

const auth = useAuthStore()

const rows = ref<UserListItem[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const totalPages = shallowRef(1)
const totalRec = shallowRef(0)
const pageSize = shallowRef(25)
const searchInput = ref('')
const statusFilter = ref('')

const allRoles = ref<RoleOption[]>([])
const allBranches = ref<BranchOption[]>([])

// ----- modal state -----
const showModal = shallowRef(false)
const editDetail = ref<UserDetail | null>(null)
const showPasswordModal = shallowRef(false)
const passwordTarget = ref<UserListItem | null>(null)
const showStatusModal = shallowRef(false)
const statusTarget = ref<UserListItem | null>(null)
const showForceLogoutModal = shallowRef(false)
const forceLogoutTarget = ref<UserListItem | null>(null)
const showEmployeeModal = shallowRef(false)
const employeeTarget = ref<UserListItem | null>(null)
const showLimitModal = shallowRef(false)
const limitTarget = ref<UserListItem | null>(null)
const limitRows = ref<LimitItem[]>([])

let searchTimer: ReturnType<typeof setTimeout> | null = null
watch(searchInput, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => { page.value = 1; loadData() }, 300)
})
watch(statusFilter, () => { page.value = 1; loadData() })

async function loadData() {
  loading.value = true
  errorMsg.value = null
  try {
    const params = new URLSearchParams({ page: String(page.value), limit: String(pageSize.value) })
    if (searchInput.value.trim()) params.set('keyword', searchInput.value.trim())
    if (statusFilter.value) params.set('status', statusFilter.value)
    const res = await api.get<ListResp>(`/api/appadmin/users?${params}`)
    rows.value = res.rows
    totalRec.value = res.pagination.total
    totalPages.value = res.pagination.total_pages
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data user'
  } finally {
    loading.value = false
  }
}

async function loadRolesAndBranches() {
  const [roleRes, branchRes] = await Promise.allSettled([
    api.get<{ rows: RoleOption[] }>('/api/appadmin/roles?limit=100&status=active'),
    api.get<{ rows: BranchOption[] }>('/api/appadmin/branches/parents'),
  ])
  if (roleRes.status === 'fulfilled') allRoles.value = roleRes.value.rows
  if (branchRes.status === 'fulfilled') allBranches.value = branchRes.value.rows
}

function openCreate() {
  editDetail.value = null
  showModal.value = true
}

async function openEdit(row: UserListItem) {
  editDetail.value = await api.get<UserDetail>(`/api/appadmin/users/${row.user_id}`)
  showModal.value = true
}

function onUserSaved() { showModal.value = false; loadData() }

function openPasswordReset(row: UserListItem) { passwordTarget.value = row; showPasswordModal.value = true }
function openStatusToggle(row: UserListItem) { statusTarget.value = row; showStatusModal.value = true }
function onStatusSaved() { showStatusModal.value = false; loadData() }
function openEmployee(row: UserListItem) { employeeTarget.value = row; showEmployeeModal.value = true }
function openForceLogout(row: UserListItem) { forceLogoutTarget.value = row; showForceLogoutModal.value = true }

async function openLimitModal(row: UserListItem) {
  limitTarget.value = row
  try {
    const res = await api.get<LimitItem[]>(`/api/appadmin/users/${row.user_id}/limits`)
    limitRows.value = res.length > 0 ? res : [{ jenis_limit: 'O', nilai_limit: 0 }]
  } catch {
    limitRows.value = [{ jenis_limit: 'O', nilai_limit: 0 }]
  }
  showLimitModal.value = true
}

onMounted(async () => {
  await Promise.all([loadData(), loadRolesAndBranches()])
})
</script>

<template>
  <div class="space-y-4">
    <PageHeader
      title="Manajemen User"
      subtitle="Kelola akun pengguna, role, dan akses cabang"
    >
      <template #actions>
        <Button
          v-if="auth.hasMenu('appadmin.users.create')"
          data-guide="users.add"
          size="sm"
          @click="openCreate"
        >
          <Plus aria-hidden="true" class="w-3.5 h-3.5" />
          Input User Baru
        </Button>
      </template>
    </PageHeader>

    <div v-if="errorMsg" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-4 py-3 text-sm text-red-700 dark:text-red-300">
      {{ errorMsg }}
    </div>

    <!-- Table container -->
    <div class="rounded border border-border overflow-hidden bg-surface">
      <!-- Toolbar -->
      <div class="flex flex-wrap items-center gap-2 rounded-t border-b border-border bg-surface px-4 py-3" data-guide="users.filters">
        <div class="relative flex-1 min-w-[180px]">
          <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input size="sm" class="w-full pl-8"
            v-model="searchInput"
            placeholder="Cari ID / nama user..."
           
          />
        </div>

        <Select size="sm"
          v-model="statusFilter"
         
        >
          <option value="">Semua Status</option>
          <option value="active">Aktif</option>
          <option value="inactive">Tidak Aktif</option>
        </Select>
      </div>

      <!-- Pagination bar -->
      <div class="flex items-center justify-between border-b border-border bg-surface px-4 py-2 flex-wrap gap-x-3 gap-y-2">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="totalRec > 0">
            {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, totalRec) }} dari {{ totalRec }} user
          </template>
          <template v-else>Tidak ada data</template>
        </span>
        <TablePagination
          :page="page"
          :total-pages="totalPages"
          :total="totalRec"
          :page-size="pageSize"
          :page-size-options="[25, 50, 100]"
          @prev="() => { if (page > 1) { page--; loadData() } }"
          @next="() => { if (page < totalPages) { page++; loadData() } }"
          @update:page-size="(s) => { pageSize = s; page = 1; loadData() }"
        />
      </div>

      <UsersTable
        :rows="rows"
        :loading="loading"
        @edit="openEdit"
        @reset-password="openPasswordReset"
        @limit="openLimitModal"
        @force-logout="openForceLogout"
        @toggle-status="openStatusToggle"
        @employee="openEmployee"
      />
    </div>

    <UserFormModal
      v-if="showModal"
      :detail="editDetail"
      :all-roles="allRoles"
      :all-branches="allBranches"
      @close="showModal = false"
      @saved="onUserSaved"
    />
    <UserPasswordModal
      v-if="showPasswordModal && passwordTarget"
      :target="passwordTarget"
      @close="showPasswordModal = false"
      @saved="showPasswordModal = false"
    />
    <UserStatusModal
      v-if="showStatusModal && statusTarget"
      :target="statusTarget"
      @close="showStatusModal = false"
      @saved="onStatusSaved"
    />
    <UserForceLogoutModal
      v-if="showForceLogoutModal && forceLogoutTarget"
      :target="forceLogoutTarget"
      @close="showForceLogoutModal = false"
      @done="showForceLogoutModal = false"
    />
    <UserEmployeeModal
      v-if="showEmployeeModal && employeeTarget"
      :target="employeeTarget"
      @close="showEmployeeModal = false"
      @saved="showEmployeeModal = false"
    />
    <UserLimitModal
      v-if="showLimitModal && limitTarget"
      :target="limitTarget"
      :initial-rows="limitRows"
      @close="showLimitModal = false"
      @saved="showLimitModal = false"
    />
  </div>
</template>
