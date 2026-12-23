import { Building2, Megaphone, Settings, Users, LayoutDashboard } from 'lucide-vue-next'
import type { DomainConfig } from '@/shared/constants/domains'

export const appadminMenu: DomainConfig = {
  id: 'appadmin',
  label: 'Pengaturan Akses',
  sub: 'Manajemen user & hak akses',
  icon: Settings,
  locked: false,
  defaultRoute: '/appadmin',
  groups: [
    {
      id: 'dashboard',
      label: 'Dashboard',
      icon: LayoutDashboard,
      items: [
        { label: 'Overview', to: '/appadmin' },
      ],
    },
    {
      id: 'user-mgmt',
      label: 'Manajemen User',
      icon: Users,
      items: [
        { label: 'List User',   to: '/appadmin/users',    menu_key: 'appadmin.users' },
        { label: 'List Role',   to: '/appadmin/roles',    menu_key: 'appadmin.roles' },
        { label: 'Role & Menu', to: '/appadmin/role-menu', menu_key: 'appadmin.role_menu' },
      ],
    },
    {
      id: 'branch-mgmt',
      label: 'Manajemen Cabang',
      icon: Building2,
      items: [
        { label: 'List Cabang', to: '/appadmin/branches', menu_key: 'appadmin.branch.list' },
      ],
    },
    {
      id: 'communication',
      label: 'Komunikasi',
      icon: Megaphone,
      items: [
        { label: 'Pengumuman', to: '/appadmin/announcements', menu_key: 'appadmin.announcement' },
      ],
    },
  ],
}
