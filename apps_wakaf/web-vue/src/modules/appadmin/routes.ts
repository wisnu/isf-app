import type { RouteRecordRaw } from 'vue-router'

export const appadminRoutes: RouteRecordRaw[] = [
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
]
