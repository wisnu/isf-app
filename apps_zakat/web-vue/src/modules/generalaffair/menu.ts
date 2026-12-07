import { BarChart2, Building2, FileText, FolderOpen, Globe, PenLine, Settings, LayoutDashboard } from 'lucide-vue-next'
import type { DomainConfig } from '@/shared/constants/domains'

// Path = route path di modules/generalaffair/routes.ts (sama dengan isf_auth.menu.route_path).
export const generalaffairMenu: DomainConfig = {
  id: 'generalaffair',
  label: 'Administrasi & Umum',
  sub: 'Kepegawaian, surat, aset & perlengkapan',
  icon: FolderOpen,
  locked: false,
  defaultRoute: '/generalaffair',
  groups: [
    {
      id: 'dashboard',
      label: 'Dashboard',
      icon: LayoutDashboard,
      items: [
        { label: 'Overview', to: '/generalaffair' },
      ],
    },
    {
      id: 'parameter',
      label: 'Parameter',
      icon: Settings,
      items: [
        { label: 'Jenis Dokumen', to: '/generalaffair/parameter/document-type', menu_key: 'generalaffair.parameter.document-type' },
        { label: 'Jenis Asset', to: '/generalaffair/parameter/asset-type', menu_key: 'generalaffair.parameter.asset-type' },
        { label: 'Satuan Unit ATK', to: '/generalaffair/parameter/stationery-unit', menu_key: 'generalaffair.parameter.stationery-unit' },
        { label: 'Daftar Alat Tulis Kantor', to: '/generalaffair/parameter/stationery-item', menu_key: 'generalaffair.parameter.stationery-item' },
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
      id: 'stationery',
      label: 'Alat Tulis Kantor',
      icon: PenLine,
      items: [
        { label: 'Penerimaan ATK', to: '/generalaffair/stationery/receipt', menu_key: 'generalaffair.stationery.receipt' },
        { label: 'Retur ATK', to: '/generalaffair/stationery/return', menu_key: 'generalaffair.stationery.return' },
        { label: 'Pemakaian ATK', to: '/generalaffair/stationery/usage', menu_key: 'generalaffair.stationery.usage' },
        { label: 'ATK Hilang/Rusak', to: '/generalaffair/stationery/disposal', menu_key: 'generalaffair.stationery.disposal' },
        { label: 'Stock Opname ATK', to: '/generalaffair/stationery/stock-opname', menu_key: 'generalaffair.stationery.stock-opname' },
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
        { label: 'Lap. Penerimaan ATK', to: '/generalaffair/report/stationery-receipt', menu_key: 'generalaffair.report.stationery-receipt' },
        { label: 'Lap. Retur ATK', to: '/generalaffair/report/stationery-return', menu_key: 'generalaffair.report.stationery-return' },
        { label: 'Lap. Pemakaian ATK', to: '/generalaffair/report/stationery-usage', menu_key: 'generalaffair.report.stationery-usage' },
        { label: 'Lap. ATK Hilang/Rusak', to: '/generalaffair/report/stationery-disposal', menu_key: 'generalaffair.report.stationery-disposal' },
        { label: 'Lap. Rekap ATK', to: '/generalaffair/report/stationery-recap', menu_key: 'generalaffair.report.stationery-recap' },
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
