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
  // [PERSONALIA-MIGRATION] Grup 6 — Kehadiran & Cuti Kerja (path final: seed-menu-hr-attendance-leave.sql)
  {
    path: '/hr/attendance/clock',
    name: 'hr-attendance-clock',
    component: () => import('./views/attendance/AttendanceClockView.vue'),
    meta: { title: 'Absensi Harian', menu_key: 'hr.attendance.clock', domain: 'hr' },
  },
  {
    path: '/hr/attendance/list',
    name: 'hr-attendance-list',
    component: () => import('./views/attendance/AttendanceListView.vue'),
    meta: { title: 'Daftar & Rekap Kehadiran', menu_key: 'hr.attendance.list', domain: 'hr' },
  },
  {
    path: '/hr/attendance/manual',
    name: 'hr-attendance-manual',
    component: () => import('./views/attendance/AttendanceListView.vue'),
    meta: { title: 'Absensi Manual HRD', menu_key: 'hr.attendance.manual', domain: 'hr' },
  },
  {
    path: '/hr/attendance/import',
    name: 'hr-attendance-import',
    component: () => import('./views/attendance/AttendanceImportView.vue'),
    meta: { title: 'Import Absensi Excel', menu_key: 'hr.attendance.import', domain: 'hr' },
  },
  {
    path: '/hr/leave/quotas',
    name: 'hr-leave-quota',
    component: () => import('./views/leave/LeaveQuotaView.vue'),
    meta: { title: 'Plafond & Tutup Tahun Cuti', menu_key: 'hr.leave.quota', domain: 'hr' },
  },
  {
    path: '/hr/leave/requests/new',
    name: 'hr-leave-request',
    component: () => import('./views/leave/LeaveRequestView.vue'),
    meta: { title: 'Pengajuan Cuti Kerja', menu_key: 'hr.leave.request', domain: 'hr' },
  },
  {
    path: '/hr/leave/review',
    name: 'hr-leave-review',
    component: () => import('./views/leave/LeaveReviewView.vue'),
    meta: { title: 'Tinjauan Pengajuan Cuti', menu_key: 'hr.leave.review', domain: 'hr' },
  },
  {
    path: '/hr/leave/activation',
    name: 'hr-leave-activation',
    component: () => import('./views/leave/LeaveActivationView.vue'),
    meta: { title: 'Aktivasi Cuti Kerja', menu_key: 'hr.leave.activation', domain: 'hr' },
  },
  {
    path: '/hr/leave/history',
    name: 'hr-leave-history',
    component: () => import('./views/leave/LeaveHistoryView.vue'),
    meta: { title: 'Riwayat Cuti Kerja', menu_key: 'hr.leave.history', domain: 'hr' },
  },
  {
    path: '/hr/report/attendance-recap',
    name: 'hr-report-attendance-recap',
    component: () => import('./views/report/AttendanceRecapReportView.vue'),
    meta: { title: 'Laporan Rekapitulasi Absensi', menu_key: 'hr.report.attendance-recap', domain: 'hr' },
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
