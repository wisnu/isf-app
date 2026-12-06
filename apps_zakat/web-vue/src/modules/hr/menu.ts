import { BriefcaseBusiness, FileBarChart, Network, Settings, Users } from 'lucide-vue-next'
import { Target } from 'lucide-vue-next'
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
      id: 'report',
      label: 'Laporan HR',
      icon: FileBarChart,
      items: [
        { label: 'Laporan Daftar Karyawan', to: '/hr/reports/employee-list', menu_key: 'hr.report.employee-list' },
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
