<script setup lang="ts">
import { computed } from 'vue'
import { IdCard, KeyRound, LogOut, Pencil, Sliders, UserCheck, UserX } from 'lucide-vue-next'

import { usePermission } from '@/shared/composables/usePermission'
import type { MenuKey } from '@/shared/constants/menu-keys'
import { useAuthStore } from '@/app/stores/auth.store'

import type { UserListItem } from './types'

defineProps<{ rows: UserListItem[]; loading: boolean }>()
const emit = defineEmits<{
  (e: 'edit', row: UserListItem): void
  (e: 'reset-password', row: UserListItem): void
  (e: 'limit', row: UserListItem): void
  (e: 'force-logout', row: UserListItem): void
  (e: 'toggle-status', row: UserListItem): void
  (e: 'employee', row: UserListItem): void
}>()

const auth = useAuthStore()
// Force logout butuh aksi `edit` pada menu appadmin.users.edit (sama dengan BFF).
const USERS_EDIT_MENU: MenuKey = 'appadmin.users.edit'
const { canEdit: canForceLogout } = usePermission(USERS_EDIT_MENU)
// Pemetaan karyawan: hanya ADM (K7/O2) — server menegakkan ulang.
const canMapEmployee = computed(() => canForceLogout.value && (auth.user?.roles ?? []).includes('ADM'))
</script>

<template>
  <div class="overflow-x-auto">
    <table class="w-full text-sm">
      <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border bg-surface-50">
        <tr>
          <th class="px-4 py-2 text-left font-medium">ID User</th>
          <th class="px-4 py-2 text-left font-medium">Nama</th>
          <th class="px-4 py-2 text-left font-medium">Role</th>
          <th class="px-4 py-2 text-left font-medium">Cabang Utama</th>
          <th class="px-4 py-2 text-left font-medium">Akses Cabang</th>
          <th class="px-4 py-2 text-left font-medium">Status</th>
          <th class="px-4 py-2 text-left font-medium">Aksi</th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="loading">
          <td colspan="7" class="px-4 py-8 text-center text-muted text-sm">Memuat data...</td>
        </tr>
        <tr v-else-if="rows.length === 0">
          <td colspan="7" class="px-4 py-8 text-center text-muted text-sm">Tidak ada user ditemukan</td>
        </tr>
        <tr
          v-for="row in rows"
          :key="row.user_id"
          class="border-t border-border hover:bg-surface-50 transition-colors"
        >
          <td class="px-4 py-2 font-mono text-xs font-medium">{{ row.user_id }}</td>
          <td class="px-4 py-2">{{ row.display_name }}</td>
          <td class="px-4 py-2">
            <div class="flex flex-wrap gap-1">
              <span
                v-for="rid in row.role_ids.slice(0, 3)"
                :key="rid"
                class="inline-flex items-center rounded-full bg-blue-50 dark:bg-blue-500/15 px-2 py-0.5 text-2xs font-medium text-blue-700 dark:text-blue-300"
              >{{ rid }}</span>
              <span
                v-if="row.role_ids.length > 3"
                class="inline-flex items-center rounded-full bg-surface-100 px-2 py-0.5 text-2xs text-muted"
              >+{{ row.role_ids.length - 3 }}</span>
              <span v-if="row.role_ids.length === 0" class="text-xs text-muted">—</span>
            </div>
          </td>
          <td class="px-4 py-2 font-mono text-xs">{{ row.primary_branch ?? '—' }}</td>
          <td class="px-4 py-2">
            <span
              :class="row.branch_access === 'all'
                ? 'bg-teal-50 dark:bg-teal-500/15 text-teal-700 dark:text-teal-300'
                : 'bg-surface-100 text-muted'"
              class="inline-flex items-center rounded-full px-2 py-0.5 text-2xs font-medium"
            >
              {{ row.branch_access === 'all' ? 'Seluruh' : 'Tunggal' }}
            </span>
          </td>
          <td class="px-4 py-2">
            <span
              :class="row.status === 'active'
                ? 'bg-green-50 dark:bg-green-500/15 text-green-700 dark:text-green-300'
                : 'bg-red-50 dark:bg-red-500/15 text-red-600 dark:text-red-400'"
              class="inline-flex items-center rounded-full px-2 py-0.5 text-2xs font-medium"
            >
              {{ row.status === 'active' ? 'Aktif' : 'Tidak Aktif' }}
              <span v-if="row.is_locked" class="ml-1 text-2xs">(Terkunci)</span>
            </span>
          </td>
          <td class="px-4 py-2">
            <div class="flex items-center gap-1">
              <button aria-label="Edit"
                v-if="auth.hasMenu('appadmin.users.edit')"
                class="rounded border border-border p-1 text-muted hover:border-primary hover:text-primary transition"
                title="Edit"
                @click="emit('edit', row)"
              >
                <Pencil aria-hidden="true" class="w-3.5 h-3.5" />
              </button>
              <button aria-label="Reset Password"
                v-if="auth.hasMenu('appadmin.users.edit')"
                class="rounded border border-border p-1 text-muted hover:border-amber-500 hover:text-amber-500 transition"
                title="Reset Password"
                @click="emit('reset-password', row)"
              >
                <KeyRound aria-hidden="true" class="w-3.5 h-3.5" />
              </button>
              <button aria-label="Limit Transaksi"
                v-if="auth.hasMenu('appadmin.users.edit')"
                class="rounded border border-border p-1 text-muted hover:border-violet-500 hover:text-violet-600 dark:hover:text-violet-400 transition"
                title="Limit Transaksi"
                @click="emit('limit', row)"
              >
                <Sliders aria-hidden="true" class="w-3.5 h-3.5" />
              </button>
              <button aria-label="Pemetaan Karyawan"
                v-if="canMapEmployee"
                class="rounded border border-border p-1 text-muted hover:border-teal-500 hover:text-teal-600 dark:hover:text-teal-400 transition"
                title="Pemetaan Karyawan"
                @click="emit('employee', row)"
              >
                <IdCard aria-hidden="true" class="w-3.5 h-3.5" />
              </button>
              <button aria-label="Paksa Logout"
                v-if="canForceLogout"
                class="rounded border border-border p-1 text-muted hover:border-red-400 hover:text-red-500 transition"
                title="Paksa Logout"
                @click="emit('force-logout', row)"
              >
                <LogOut aria-hidden="true" class="w-3.5 h-3.5" />
              </button>
              <button :aria-label="row.status === 'active' ? 'Nonaktifkan' : 'Aktifkan'"
                v-if="auth.hasMenu('appadmin.users.edit')"
                :class="row.status === 'active'
                  ? 'hover:border-red-400 hover:text-red-500'
                  : 'hover:border-green-500 hover:text-green-600 dark:hover:text-green-400'"
                class="rounded border border-border p-1 text-muted transition"
                :title="row.status === 'active' ? 'Nonaktifkan' : 'Aktifkan'"
                @click="emit('toggle-status', row)"
              >
                <UserX aria-hidden="true" v-if="row.status === 'active'" class="w-3.5 h-3.5" />
                <UserCheck aria-hidden="true" v-else class="w-3.5 h-3.5" />
              </button>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
