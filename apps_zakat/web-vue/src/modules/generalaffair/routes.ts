import type { RouteRecordRaw } from 'vue-router'

// Path lama berbahasa Indonesia → path baru (English kebab-case, sama dengan
// isf_auth.menu.route_path di seed-menu-manajemen-dokumen.sql). Redirect dipertahankan
// agar bookmark lama tidak rusak.
const legacyRedirects: RouteRecordRaw[] = ([
  ['/generalaffair/parameter/jenis-dokumen', 'generalaffair-document-type'],
  ['/generalaffair/dokumen-masuk', 'generalaffair-incoming-document-list'],
  ['/generalaffair/dokumen-masuk/baru', 'generalaffair-incoming-document-create'],
  ['/generalaffair/dokumen-masuk/:id/edit', 'generalaffair-incoming-document-edit'],
  ['/generalaffair/dokumen-keluar', 'generalaffair-outgoing-document-list'],
  ['/generalaffair/dokumen-keluar/baru', 'generalaffair-outgoing-document-create'],
  ['/generalaffair/dokumen-keluar/:id/edit', 'generalaffair-outgoing-document-edit'],
  ['/generalaffair/laporan/dokumen-masuk', 'generalaffair-report-incoming-document'],
  ['/generalaffair/laporan/dokumen-keluar', 'generalaffair-report-outgoing-document'],
] as const).map(([path, name]): RouteRecordRaw => ({
  path,
  redirect: (to) => ({ name, params: to.params, query: to.query }),
}))

export const generalaffairRoutes: RouteRecordRaw[] = [
  // ── Dashboard modul (halaman awal) — tanpa menu_key: KPI & akses cepat di-gate per menu ──
  {
    path: '/generalaffair',
    name: 'generalaffair-dashboard',
    component: () => import('@/modules/generalaffair/views/DashboardView.vue'),
    meta: { title: 'Dashboard Administrasi & Umum', domain: 'generalaffair' },
  },
  // Parameter
  {
    path: '/generalaffair/parameter/document-type',
    name: 'generalaffair-document-type',
    component: () => import('./views/document/JenisDokumenView.vue'),
    meta: { menu_key: 'generalaffair.parameter.document-type', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/parameter/asset-type',
    name: 'generalaffair-asset-type',
    component: () => import('./views/assets/AssetTypeView.vue'),
    meta: { title: 'Jenis Asset', menu_key: 'generalaffair.parameter.asset-type', domain: 'generalaffair' },
  },
  // Aset Tetap
  {
    path: '/generalaffair/asset/list',
    name: 'generalaffair-asset-list',
    component: () => import('./views/assets/FixedAssetListView.vue'),
    meta: { title: 'Daftar Asset', menu_key: 'generalaffair.asset.list', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/asset/list/new',
    name: 'generalaffair-asset-create',
    component: () => import('./views/assets/FixedAssetFormView.vue'),
    meta: { title: 'Tambah Asset', menu_key: 'generalaffair.asset.list', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/asset/list/:id',
    name: 'generalaffair-asset-detail',
    component: () => import('./views/assets/FixedAssetDetailView.vue'),
    meta: { title: 'Detail Asset', menu_key: 'generalaffair.asset.list', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/asset/list/:id/edit',
    name: 'generalaffair-asset-edit',
    component: () => import('./views/assets/FixedAssetFormView.vue'),
    meta: { title: 'Ubah Asset', menu_key: 'generalaffair.asset.list', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/asset/depreciation',
    name: 'generalaffair-asset-depreciation',
    component: () => import('./views/assets/AssetDepreciationView.vue'),
    meta: { title: 'Proses Depresiasi Asset', menu_key: 'generalaffair.asset.depreciation', domain: 'generalaffair' },
  },
  // Dokumen Masuk
  {
    path: '/generalaffair/document/incoming',
    name: 'generalaffair-incoming-document-list',
    component: () => import('./views/document/DokumenMasukListView.vue'),
    meta: { menu_key: 'generalaffair.document.incoming', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/document/incoming/new',
    name: 'generalaffair-incoming-document-create',
    component: () => import('./views/document/DokumenMasukFormView.vue'),
    meta: { menu_key: 'generalaffair.document.incoming', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/document/incoming/:id/edit',
    name: 'generalaffair-incoming-document-edit',
    component: () => import('./views/document/DokumenMasukFormView.vue'),
    meta: { menu_key: 'generalaffair.document.incoming', domain: 'generalaffair' },
  },
  // Dokumen Keluar
  {
    path: '/generalaffair/document/outgoing',
    name: 'generalaffair-outgoing-document-list',
    component: () => import('./views/document/DokumenKeluarListView.vue'),
    meta: { menu_key: 'generalaffair.document.outgoing', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/document/outgoing/new',
    name: 'generalaffair-outgoing-document-create',
    component: () => import('./views/document/DokumenKeluarFormView.vue'),
    meta: { menu_key: 'generalaffair.document.outgoing', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/document/outgoing/:id/edit',
    name: 'generalaffair-outgoing-document-edit',
    component: () => import('./views/document/DokumenKeluarFormView.vue'),
    meta: { menu_key: 'generalaffair.document.outgoing', domain: 'generalaffair' },
  },
  // Laporan
  {
    path: '/generalaffair/report/incoming-document',
    name: 'generalaffair-report-incoming-document',
    component: () => import('./views/document/LaporanDokumenMasukView.vue'),
    meta: { menu_key: 'generalaffair.report.incoming-document', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/report/outgoing-document',
    name: 'generalaffair-report-outgoing-document',
    component: () => import('./views/document/LaporanDokumenKeluarView.vue'),
    meta: { menu_key: 'generalaffair.report.outgoing-document', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/report/asset-list',
    name: 'generalaffair-report-asset-list',
    component: () => import('./views/assets/AssetReportView.vue'),
    meta: { title: 'Laporan Daftar Aset', menu_key: 'generalaffair.report.asset-list', domain: 'generalaffair' },
  },
  // Alat Tulis Kantor (ATK)
  {
    path: '/generalaffair/parameter/stationery-unit',
    name: 'generalaffair-stationery-unit',
    component: () => import('./views/stationery/StationeryUnitListView.vue'),
    meta: { title: 'Satuan Unit ATK', menu_key: 'generalaffair.parameter.stationery-unit', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/parameter/stationery-item',
    name: 'generalaffair-stationery-item',
    component: () => import('./views/stationery/StationeryItemListView.vue'),
    meta: { title: 'Daftar Alat Tulis Kantor', menu_key: 'generalaffair.parameter.stationery-item', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/stationery/receipt',
    name: 'generalaffair-stationery-receipt',
    component: () => import('./views/stationery/StationeryReceiptView.vue'),
    meta: { title: 'Penerimaan ATK', menu_key: 'generalaffair.stationery.receipt', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/stationery/return',
    name: 'generalaffair-stationery-return',
    component: () => import('./views/stationery/StationeryReturnView.vue'),
    meta: { title: 'Retur ATK', menu_key: 'generalaffair.stationery.return', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/stationery/usage',
    name: 'generalaffair-stationery-usage',
    component: () => import('./views/stationery/StationeryUsageView.vue'),
    meta: { title: 'Pemakaian ATK', menu_key: 'generalaffair.stationery.usage', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/stationery/disposal',
    name: 'generalaffair-stationery-disposal',
    component: () => import('./views/stationery/StationeryDisposalView.vue'),
    meta: { title: 'ATK Hilang/Rusak', menu_key: 'generalaffair.stationery.disposal', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/stationery/stock-opname',
    name: 'generalaffair-stationery-stock-opname',
    component: () => import('./views/stationery/StationeryStockOpnameView.vue'),
    meta: { title: 'Stock Opname ATK', menu_key: 'generalaffair.stationery.stock-opname', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/report/stationery-receipt',
    name: 'generalaffair-report-stationery-receipt',
    component: () => import('./views/stationery/StationeryReceiptReportView.vue'),
    meta: { title: 'Lap. Penerimaan ATK', menu_key: 'generalaffair.report.stationery-receipt', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/report/stationery-return',
    name: 'generalaffair-report-stationery-return',
    component: () => import('./views/stationery/StationeryReturnReportView.vue'),
    meta: { title: 'Lap. Retur ATK', menu_key: 'generalaffair.report.stationery-return', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/report/stationery-usage',
    name: 'generalaffair-report-stationery-usage',
    component: () => import('./views/stationery/StationeryUsageReportView.vue'),
    meta: { title: 'Lap. Pemakaian ATK', menu_key: 'generalaffair.report.stationery-usage', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/report/stationery-disposal',
    name: 'generalaffair-report-stationery-disposal',
    component: () => import('./views/stationery/StationeryDisposalReportView.vue'),
    meta: { title: 'Lap. ATK Hilang/Rusak', menu_key: 'generalaffair.report.stationery-disposal', domain: 'generalaffair' },
  },
  {
    path: '/generalaffair/report/stationery-recap',
    name: 'generalaffair-report-stationery-recap',
    component: () => import('./views/stationery/StationeryRecapReportView.vue'),
    meta: { title: 'Lap. Rekap ATK', menu_key: 'generalaffair.report.stationery-recap', domain: 'generalaffair' },
  },
  // Hubungan Eksternal
  {
    path: '/generalaffair/external-relations/regions',
    name: 'generalaffair-external-relations-region',
    component: () => import('./views/external-relations/RegionAreaListView.vue'),
    meta: {
      title: 'Perwakilan BPZIS & Kanwil',
      breadcrumb: ['Hubungan Eksternal', 'Perwakilan BPZIS & Kanwil'],
      domain: 'generalaffair',
      menu_key: 'generalaffair.external-relations.region',
    },
  },
  {
    path: '/generalaffair/external-relations/islamic-organizations',
    name: 'generalaffair-external-relations-islamic-org',
    component: () => import('./views/external-relations/IslamicOrgListView.vue'),
    meta: {
      title: 'BAZNAS, FOZ & FORSIMTA',
      breadcrumb: ['Hubungan Eksternal', 'BAZNAS, FOZ & FORSIMTA'],
      domain: 'generalaffair',
      menu_key: 'generalaffair.external-relations.islamic-org',
    },
  },
  {
    path: '/generalaffair/external-relations/news-agencies',
    name: 'generalaffair-external-relations-news-agency',
    component: () => import('./views/external-relations/NewsAgencyListView.vue'),
    meta: {
      title: 'Kantor Berita',
      breadcrumb: ['Hubungan Eksternal', 'Kantor Berita'],
      domain: 'generalaffair',
      menu_key: 'generalaffair.external-relations.news-agency',
    },
  },
  ...legacyRedirects,
]
