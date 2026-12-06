import { BriefcaseBusiness, FileBarChart, Network, Settings, Users, Wallet } from 'lucide-vue-next'
import type { DomainConfig } from '@/shared/constants/domains'

// Path = route path di modules/hr/routes.ts (sama dengan isf_auth.menu.route_path).
// Grup lain (karyawan, kehadiran, cuti, penggajian) ditambahkan oleh Grup 5–8.
export const hrMenu: DomainConfig = {
  id: 'hr',
  label: 'HR & Kepegawaian',
  sub: 'Karyawan, kehadiran, cuti & penggajian',
  icon: BriefcaseBusiness,
  locked: false,
  defaultRoute: '/hr/master/work-units',
  groups: [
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
      ],
    },
  ],
}
