import { BarChart2, FileText, FolderOpen, Globe, Settings } from 'lucide-vue-next'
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
      ],
    },
    {
      id: 'external-relations',
      label: 'Hubungan Eksternal',
      icon: Globe,
      items: [
        { label: 'Perwakilan BPZIS & Kanwil', to: '/generalaffair/external-relations/regions', menu_key: 'generalaffair.external-relations.region' },
        { label: 'BAZNAS, FOZ & FORSIMTA', to: '/generalaffair/external-relations/islamic-organizations', menu_key: 'generalaffair.external-relations.islamic-org' },
        { label: 'Kantor Berita', to: '/generalaffair/external-relations/news-agencies', menu_key: 'generalaffair.external-relations.news-agency' },
      ],
    },
  ],
}
