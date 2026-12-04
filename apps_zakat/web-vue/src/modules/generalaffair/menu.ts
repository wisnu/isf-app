import { FolderOpen } from 'lucide-vue-next'
import type { DomainConfig } from '@/shared/constants/domains'

export const generalaffairMenu: DomainConfig = {
  id: 'generalaffair',
  label: 'Administrasi & Umum',
  sub: 'Kepegawaian, surat, aset & perlengkapan',
  icon: FolderOpen,
  locked: false,
  defaultRoute: '/generalaffair/document/incoming',
  groups: [
    {
      label: 'Parameter',
      children: [
        { label: 'Jenis Dokumen', menu_key: 'generalaffair.parameter.document-type', route: 'generalaffair-document-type' },
      ],
    },
    {
      label: 'Manajemen Dokumen',
      children: [
        { label: 'Dokumen Masuk', menu_key: 'generalaffair.document.incoming', route: 'generalaffair-incoming-document-list' },
        { label: 'Dokumen Keluar', menu_key: 'generalaffair.document.outgoing', route: 'generalaffair-outgoing-document-list' },
      ],
    },
    {
      label: 'Laporan',
      children: [
        { label: 'Laporan Dokumen Masuk', menu_key: 'generalaffair.report.incoming-document', route: 'generalaffair-report-incoming-document' },
        { label: 'Laporan Dokumen Keluar', menu_key: 'generalaffair.report.outgoing-document', route: 'generalaffair-report-outgoing-document' },
      ],
    },
  ],
}
