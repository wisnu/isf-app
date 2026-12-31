import type { RouteRecordRaw } from 'vue-router'

export const appadminRoutes: RouteRecordRaw[] = [
  // ── Dashboard modul (halaman awal) — tanpa menu_key: KPI & akses cepat di-gate per menu ──
  {
    path: '/appadmin',
    name: 'appadmin-dashboard',
    component: () => import('@/modules/appadmin/views/DashboardView.vue'),
    meta: { title: 'Dashboard Pengaturan Akses', domain: 'appadmin' },
  },
  {
    path: '/appadmin/role-menu',
    name: 'appadmin-role-menu',
    component: () => import('./views/role-menu/RoleMenuView.vue'),
    meta: { title: 'Mapping Role-Menu', menu_key: 'appadmin.role_menu', domain: 'appadmin' },
  },
  {
    path: '/appadmin/users',
    name: 'appadmin-users',
    component: () => import('./views/users/UsersView.vue'),
    meta: { title: 'List User', menu_key: 'appadmin.users', domain: 'appadmin' },
  },
  {
    path: '/appadmin/branches',
    name: 'appadmin-branches',
    component: () => import('./views/branches/BranchesView.vue'),
    meta: { title: 'List Cabang', menu_key: 'appadmin.branch.list', domain: 'appadmin' },
  },
  {
    path: '/appadmin/roles',
    name: 'appadmin-roles',
    component: () => import('./views/roles/RolesView.vue'),
    meta: { title: 'List Role', menu_key: 'appadmin.roles', domain: 'appadmin' },
  },
  {
    path: '/appadmin/announcements',
    name: 'appadmin-announcements',
    component: () => import('./views/announcements/AnnouncementsView.vue'),
    meta: { title: 'Pengumuman', menu_key: 'appadmin.announcement', domain: 'appadmin' },
  },
]
