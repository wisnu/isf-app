import type { RouteRecordRaw } from 'vue-router'

// Route domain HR & Kepegawaian — path English kebab-case, meta.menu_key sama dengan
// isf_auth.menu (seed-menu-hr-org-master.sql). Grup 5–8 menambahkan route lain di sini.
export const hrRoutes: RouteRecordRaw[] = [
  {
    path: '/hr/master/work-units',
    name: 'hr-master-work-unit',
    component: () => import('./views/master/WorkUnitListView.vue'),
    meta: { title: 'Bidang Kerja', menu_key: 'hr.master.work-unit', domain: 'hr' },
  },
  {
    path: '/hr/master/positions',
    name: 'hr-master-position',
    component: () => import('./views/master/PositionListView.vue'),
    meta: { title: 'Level Jabatan', menu_key: 'hr.master.position', domain: 'hr' },
  },
  {
    path: '/hr/master/work-unit-positions',
    name: 'hr-master-work-unit-position',
    component: () => import('./views/master/WorkUnitPositionListView.vue'),
    meta: { title: 'Jabatan Bidang Kerja', menu_key: 'hr.master.work-unit-position', domain: 'hr' },
  },
  {
    path: '/hr/parameter/work-hours',
    name: 'hr-parameter-work-hours',
    component: () => import('./views/parameter/WorkHoursView.vue'),
    meta: { title: 'Jam Kerja', menu_key: 'hr.parameter.work-hours', domain: 'hr' },
  },
  {
    path: '/hr/parameter/attendance-codes',
    name: 'hr-parameter-attendance-codes',
    component: () => import('./views/parameter/AttendanceCodeListView.vue'),
    meta: { title: 'Kode Absensi', menu_key: 'hr.parameter.attendance-codes', domain: 'hr' },
  },
]
