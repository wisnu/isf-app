import { BriefcaseBusiness, CalendarClock, FileBarChart, Network, Plane, Settings, Target, Users, Wallet, LayoutDashboard } from 'lucide-vue-next'
import type { DomainConfig } from '@/shared/constants/domains'

// Path = route path di modules/hr/routes.ts (sama dengan isf_auth.menu.route_path).
// Grup lain (karyawan, kehadiran, cuti, penggajian) ditambahkan oleh Grup 5–8.
export const hrMenu: DomainConfig = {
  id: 'hr',
  label: 'HR & Kepegawaian',
  sub: 'Karyawan, kehadiran, cuti & penggajian',
  icon: BriefcaseBusiness,
  locked: false,
  defaultRoute: '/hr',
  groups: [
    {
      id: 'dashboard',
      label: 'Dashboard',
      icon: LayoutDashboard,
      items: [
        { label: 'Overview', to: '/hr' },
      ],
    },
    {
      id: 'employee',
      label: 'Karyawan',
      icon: Users,
      items: [
        { label: 'Data Karyawan', to: '/hr/employees', menu_key: 'hr.employees' },
        { label: 'Penempatan', to: '/hr/placements', menu_key: 'hr.placements' },
        { label: 'Pelatihan', to: '/hr/trainings', menu_key: 'hr.trainings' },
        { label: 'Prestasi', to: '/hr/achievements', menu_key: 'hr.achievements' },
      ],
    },
    {
      id: 'master',
      label: 'Master Organisasi',
      icon: Network,
      items: [
        { label: 'Bidang Kerja', to: '/hr/master/work-units', menu_key: 'hr.master.work-unit' },
        { label: 'Level Jabatan', to: '/hr/master/positions', menu_key: 'hr.master.position' },
        { label: 'Jabatan Bidang Kerja', to: '/hr/master/work-unit-positions', menu_key: 'hr.master.work-unit-position' },
      ],
    },
    {
      id: 'parameter',
      label: 'Parameter HR',
      icon: Settings,
      items: [
        { label: 'Jam Kerja', to: '/hr/parameter/work-hours', menu_key: 'hr.parameter.work-hours' },
        { label: 'Kode Absensi', to: '/hr/parameter/attendance-codes', menu_key: 'hr.parameter.attendance-codes' },
      ],
    },
    {
      id: 'payroll',
      label: 'Penggajian',
      icon: Wallet,
      items: [
        { label: 'Grup Parameter Gaji', to: '/hr/payroll/parameter-groups', menu_key: 'hr.payroll.parameter-groups' },
        { label: 'Komponen Gaji & Tunjangan', to: '/hr/payroll/parameters', menu_key: 'hr.payroll.parameters' },
        { label: 'Rencana Gaji & Tunjangan', to: '/hr/payroll/schemes', menu_key: 'hr.payroll.schemes' },
        { label: 'Variabel Penggajian', to: '/hr/payroll/variables', menu_key: 'hr.payroll.variables' },
        { label: 'Slip & Riwayat Penggajian', to: '/hr/payroll/slips', menu_key: 'hr.payroll.slips' },
      ],
    },
    {
      id: 'report',
      label: 'Laporan HR',
      icon: FileBarChart,
      items: [
        { label: 'Laporan Daftar Karyawan', to: '/hr/reports/employee-list', menu_key: 'hr.report.employee-list' },
        { label: 'Laporan Rekap Gaji Karyawan', to: '/hr/reports/payroll-recap', menu_key: 'hr.report.payroll-recap' },
        // [PERSONALIA-MIGRATION] Grup 6 — laporan rekap absensi (item terakhir grup Laporan)
        { label: 'Rekap Absensi', to: '/hr/report/attendance-recap', menu_key: 'hr.report.attendance-recap' },
      ],
    },
    // [PERSONALIA-MIGRATION] Grup 6 — Kehadiran & Cuti Kerja
    {
      id: 'attendance',
      label: 'Kehadiran',
      icon: CalendarClock,
      items: [
        { label: 'Absensi Harian', to: '/hr/attendance/clock', menu_key: 'hr.attendance.clock' },
        { label: 'Daftar & Rekap Kehadiran', to: '/hr/attendance/list', menu_key: 'hr.attendance.list' },
        { label: 'Absensi Manual HRD', to: '/hr/attendance/manual', menu_key: 'hr.attendance.manual' },
        { label: 'Import Absensi Excel', to: '/hr/attendance/import', menu_key: 'hr.attendance.import' },
      ],
    },
    {
      id: 'leave',
      label: 'Cuti Kerja',
      icon: Plane,
      items: [
        { label: 'Plafond & Tutup Tahun', to: '/hr/leave/quotas', menu_key: 'hr.leave.quota' },
        { label: 'Pengajuan Cuti', to: '/hr/leave/requests/new', menu_key: 'hr.leave.request' },
        { label: 'Tinjauan Pengajuan', to: '/hr/leave/review', menu_key: 'hr.leave.review' },
        { label: 'Aktivasi Cuti', to: '/hr/leave/activation', menu_key: 'hr.leave.activation' },
        { label: 'Riwayat Cuti', to: '/hr/leave/history', menu_key: 'hr.leave.history' },
      ],
    },
    {
      id: 'performance',
      label: 'Kinerja & Pengembangan',
      icon: Target,
      items: [
        { label: 'Parameter Kinerja', to: '/hr/performance/parameters', menu_key: 'hr.performance.parameters' },
        { label: 'Bobot Bidang Kerja', to: '/hr/performance/unit-weights', menu_key: 'hr.performance.unit-weights' },
        { label: 'Sasaran Kerja', to: '/hr/performance/targets', menu_key: 'hr.performance.targets' },
        { label: 'Program Pengembangan', to: '/hr/development/plans', menu_key: 'hr.development.plans' },
        { label: 'Penilaian Kinerja', to: '/hr/performance/appraisals', menu_key: 'hr.performance.appraisals' },
        { label: 'Tinjauan PA', to: '/hr/performance/appraisal-reviews', menu_key: 'hr.performance.appraisal-reviews' },
        { label: 'File Legal PA', to: '/hr/performance/legal-files', menu_key: 'hr.performance.legal-files' },
      ],
    },
  ],
}
