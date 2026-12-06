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
  {
    path: '/hr/employees',
    name: 'hr-employees',
    component: () => import('./views/employees/EmployeeListView.vue'),
    meta: { title: 'Data Karyawan', menu_key: 'hr.employees', domain: 'hr' },
  },
  {
    path: '/hr/employees/new',
    name: 'hr-employees-new',
    component: () => import('./views/employees/EmployeeFormView.vue'),
    meta: { title: 'Tambah Karyawan', menu_key: 'hr.employees', domain: 'hr' },
  },
  {
    path: '/hr/employees/:id',
    name: 'hr-employees-detail',
    component: () => import('./views/employees/EmployeeDetailView.vue'),
    meta: { title: 'Detail Karyawan', menu_key: 'hr.employees', domain: 'hr' },
  },
  {
    path: '/hr/employees/:id/edit',
    name: 'hr-employees-edit',
    component: () => import('./views/employees/EmployeeFormView.vue'),
    meta: { title: 'Edit Karyawan', menu_key: 'hr.employees', domain: 'hr' },
  },
  {
    path: '/hr/employees/:id/card',
    name: 'hr-employees-card',
    component: () => import('./views/employees/EmployeeCardView.vue'),
    meta: { title: 'Kartu Karyawan', menu_key: 'hr.employees', domain: 'hr' },
  },
  {
    path: '/hr/placements',
    name: 'hr-placements',
    component: () => import('./views/placements/PlacementListView.vue'),
    meta: { title: 'Penempatan Karyawan', menu_key: 'hr.placements', domain: 'hr' },
  },
  {
    path: '/hr/trainings',
    name: 'hr-trainings',
    component: () => import('./views/trainings/TrainingListView.vue'),
    meta: { title: 'Pelatihan Karyawan', menu_key: 'hr.trainings', domain: 'hr' },
  },
  {
    path: '/hr/achievements',
    name: 'hr-achievements',
    component: () => import('./views/achievements/AchievementListView.vue'),
    meta: { title: 'Prestasi Karyawan', menu_key: 'hr.achievements', domain: 'hr' },
  },
  {
    path: '/hr/reports/employee-list',
    name: 'hr-reports-employee-list',
    component: () => import('./views/reports/EmployeeReportView.vue'),
    meta: { title: 'Laporan Daftar Karyawan', menu_key: 'hr.report.employee-list', domain: 'hr' },
  },
  // [HR-PAYROLL] Penggajian (Grup 7)
  {
    path: '/hr/payroll/parameter-groups',
    name: 'hr-payroll-parameter-groups',
    component: () => import('./views/payroll/ParamGroupView.vue'),
    meta: { title: 'Grup Parameter Gaji', menu_key: 'hr.payroll.parameter-groups', domain: 'hr' },
  },
  {
    path: '/hr/payroll/parameters',
    name: 'hr-payroll-parameters',
    component: () => import('./views/payroll/ParamItemView.vue'),
    meta: { title: 'Komponen Gaji & Tunjangan', menu_key: 'hr.payroll.parameters', domain: 'hr' },
  },
  {
    path: '/hr/payroll/schemes',
    name: 'hr-payroll-schemes',
    component: () => import('./views/payroll/SchemeListView.vue'),
    meta: { title: 'Rencana Gaji & Tunjangan', menu_key: 'hr.payroll.schemes', domain: 'hr' },
  },
  {
    path: '/hr/payroll/schemes/new',
    name: 'hr-payroll-schemes-new',
    component: () => import('./views/payroll/SchemeFormView.vue'),
    meta: { title: 'Tambah Rencana Gaji', menu_key: 'hr.payroll.schemes', domain: 'hr' },
  },
  {
    path: '/hr/payroll/schemes/:id/edit',
    name: 'hr-payroll-schemes-edit',
    component: () => import('./views/payroll/SchemeFormView.vue'),
    meta: { title: 'Edit Rencana Gaji', menu_key: 'hr.payroll.schemes', domain: 'hr' },
  },
  {
    path: '/hr/payroll/variables',
    name: 'hr-payroll-variables',
    component: () => import('./views/payroll/VariableView.vue'),
    meta: { title: 'Variabel Penggajian', menu_key: 'hr.payroll.variables', domain: 'hr' },
  },
  {
    path: '/hr/payroll/slips',
    name: 'hr-payroll-slips',
    component: () => import('./views/payroll/SlipListView.vue'),
    meta: { title: 'Slip & Riwayat Penggajian', menu_key: 'hr.payroll.slips', domain: 'hr' },
  },
  {
    path: '/hr/payroll/slips/new',
    name: 'hr-payroll-slips-new',
    component: () => import('./views/payroll/SlipFormView.vue'),
    meta: { title: 'Buat Slip Gaji', menu_key: 'hr.payroll.slips', domain: 'hr' },
  },
  {
    path: '/hr/payroll/slips/:id',
    name: 'hr-payroll-slips-detail',
    component: () => import('./views/payroll/SlipDetailView.vue'),
    meta: { title: 'Detail Slip Gaji', menu_key: 'hr.payroll.slips', domain: 'hr' },
  },
  {
    path: '/hr/reports/payroll-recap',
    name: 'hr-reports-payroll-recap',
    component: () => import('./views/reports/PayrollRecapReportView.vue'),
    meta: { title: 'Laporan Rekap Gaji Karyawan', menu_key: 'hr.report.payroll-recap', domain: 'hr' },
  },
]
