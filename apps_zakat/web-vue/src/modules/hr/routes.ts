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
  {
    path: '/hr/performance/parameters',
    name: 'hr-performance-parameters',
    component: () => import('./views/performance/PerformanceParameterListView.vue'),
    meta: { title: 'Parameter Kinerja', menu_key: 'hr.performance.parameters', domain: 'hr' },
  },
  {
    path: '/hr/performance/unit-weights',
    name: 'hr-performance-unit-weights',
    component: () => import('./views/performance/UnitPerformanceWeightView.vue'),
    meta: { title: 'Bobot Bidang Kerja', menu_key: 'hr.performance.unit-weights', domain: 'hr' },
  },
  {
    path: '/hr/performance/targets',
    name: 'hr-performance-targets',
    component: () => import('./views/performance/TargetAchievementListView.vue'),
    meta: { title: 'Sasaran Kerja', menu_key: 'hr.performance.targets', domain: 'hr' },
  },
  {
    path: '/hr/development/plans',
    name: 'hr-development-plans',
    component: () => import('./views/development/DevelopmentPlanListView.vue'),
    meta: { title: 'Program Pengembangan', menu_key: 'hr.development.plans', domain: 'hr' },
  },
  {
    path: '/hr/performance/appraisals',
    name: 'hr-performance-appraisals',
    component: () => import('./views/performance/AppraisalListView.vue'),
    meta: { title: 'Penilaian Kinerja', menu_key: 'hr.performance.appraisals', domain: 'hr' },
  },
  {
    path: '/hr/performance/appraisals/new',
    name: 'hr-performance-appraisal-new',
    component: () => import('./views/performance/AppraisalFormView.vue'),
    meta: { title: 'Buat Penilaian Kinerja', menu_key: 'hr.performance.appraisals', domain: 'hr' },
  },
  {
    path: '/hr/performance/appraisals/:id',
    name: 'hr-performance-appraisal-detail',
    component: () => import('./views/performance/AppraisalDetailView.vue'),
    meta: { title: 'Detail Penilaian Kinerja', menu_key: 'hr.performance.appraisals', domain: 'hr' },
  },
  {
    path: '/hr/performance/appraisal-reviews',
    name: 'hr-performance-appraisal-reviews',
    component: () => import('./views/performance/AppraisalListView.vue'),
    meta: { title: 'Tinjauan PA', menu_key: 'hr.performance.appraisal-reviews', domain: 'hr' },
  },
  {
    path: '/hr/performance/appraisal-reviews/:id',
    name: 'hr-performance-appraisal-review-detail',
    component: () => import('./views/performance/AppraisalDetailView.vue'),
    meta: { title: 'Detail Tinjauan PA', menu_key: 'hr.performance.appraisal-reviews', domain: 'hr' },
  },
  {
    path: '/hr/performance/legal-files',
    name: 'hr-performance-legal-files',
    component: () => import('./views/performance/LegalFileListView.vue'),
    meta: { title: 'File Legal PA', menu_key: 'hr.performance.legal-files', domain: 'hr' },
  },
]
