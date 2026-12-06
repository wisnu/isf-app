import { BarChart2, Building2, FileText, FolderOpen, Settings } from 'lucide-vue-next'
import type { DomainConfig } from '@/shared/constants/domains'

// Path = route path di modules/generalaffair/routes.ts (sama dengan isf_auth.menu.route_path).
export const generalaffairMenu: DomainConfig = {
  id: 'generalaffair',
  label: 'Administrasi & Umum',
  sub: 'Kepegawaian, surat, aset & perlengkapan',
  icon: FolderOpen,
  locked: false,
  defaultRoute: '/generalaffair/document/incoming',
  groups: [
    {
      id: 'parameter',
      label: 'Parameter',
      icon: Settings,
      items: [
        { label: 'Jenis Dokumen', to: '/generalaffair/parameter/document-type', menu_key: 'generalaffair.parameter.document-type' },
        { label: 'Jenis Asset', to: '/generalaffair/parameter/asset-type', menu_key: 'generalaffair.parameter.asset-type' },
      ],
    },
    {
      id: 'asset',
      label: 'Aset Tetap',
      icon: Building2,
      items: [
        { label: 'Daftar Asset', to: '/generalaffair/asset/list', menu_key: 'generalaffair.asset.list' },
        { label: 'Proses Depresiasi Asset', to: '/generalaffair/asset/depreciation', menu_key: 'generalaffair.asset.depreciation' },
      ],
    },
    {
      id: 'document',
      label: 'Manajemen Dokumen',
      icon: FileText,
      items: [
        { label: 'Dokumen Masuk', to: '/generalaffair/document/incoming', menu_key: 'generalaffair.document.incoming' },
        { label: 'Dokumen Keluar', to: '/generalaffair/document/outgoing', menu_key: 'generalaffair.document.outgoing' },
      ],
    },
    {
      id: 'report',
      label: 'Laporan',
      icon: BarChart2,
      items: [
        { label: 'Laporan Dokumen Masuk', to: '/generalaffair/report/incoming-document', menu_key: 'generalaffair.report.incoming-document' },
        { label: 'Laporan Dokumen Keluar', to: '/generalaffair/report/outgoing-document', menu_key: 'generalaffair.report.outgoing-document' },
        { label: 'Laporan Daftar Aset', to: '/generalaffair/report/asset-list', menu_key: 'generalaffair.report.asset-list' },
      ],
    },
  ],
}
