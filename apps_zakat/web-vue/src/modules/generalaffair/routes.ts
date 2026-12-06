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
  // Parameter
  {
    path: '/generalaffair/parameter/document-type',
    name: 'generalaffair-document-type',
    component: () => import('./views/document/JenisDokumenView.vue'),
    meta: { menu_key: 'generalaffair.parameter.document-type' },
  },
  {
    path: '/generalaffair/parameter/asset-type',
    name: 'generalaffair-asset-type',
    component: () => import('./views/assets/AssetTypeView.vue'),
    meta: { title: 'Jenis Asset', menu_key: 'generalaffair.parameter.asset-type' },
  },
  // Aset Tetap
  {
    path: '/generalaffair/asset/list',
    name: 'generalaffair-asset-list',
    component: () => import('./views/assets/FixedAssetListView.vue'),
    meta: { title: 'Daftar Asset', menu_key: 'generalaffair.asset.list' },
  },
  {
    path: '/generalaffair/asset/list/new',
    name: 'generalaffair-asset-create',
    component: () => import('./views/assets/FixedAssetFormView.vue'),
    meta: { title: 'Tambah Asset', menu_key: 'generalaffair.asset.list' },
  },
  {
    path: '/generalaffair/asset/list/:id',
    name: 'generalaffair-asset-detail',
    component: () => import('./views/assets/FixedAssetDetailView.vue'),
    meta: { title: 'Detail Asset', menu_key: 'generalaffair.asset.list' },
  },
  {
    path: '/generalaffair/asset/list/:id/edit',
    name: 'generalaffair-asset-edit',
    component: () => import('./views/assets/FixedAssetFormView.vue'),
    meta: { title: 'Ubah Asset', menu_key: 'generalaffair.asset.list' },
  },
  {
    path: '/generalaffair/asset/depreciation',
    name: 'generalaffair-asset-depreciation',
    component: () => import('./views/assets/AssetDepreciationView.vue'),
    meta: { title: 'Proses Depresiasi Asset', menu_key: 'generalaffair.asset.depreciation' },
  },
  // Dokumen Masuk
  {
    path: '/generalaffair/document/incoming',
    name: 'generalaffair-incoming-document-list',
    component: () => import('./views/document/DokumenMasukListView.vue'),
    meta: { menu_key: 'generalaffair.document.incoming' },
  },
  {
    path: '/generalaffair/document/incoming/new',
    name: 'generalaffair-incoming-document-create',
    component: () => import('./views/document/DokumenMasukFormView.vue'),
    meta: { menu_key: 'generalaffair.document.incoming' },
  },
  {
    path: '/generalaffair/document/incoming/:id/edit',
    name: 'generalaffair-incoming-document-edit',
    component: () => import('./views/document/DokumenMasukFormView.vue'),
    meta: { menu_key: 'generalaffair.document.incoming' },
  },
  // Dokumen Keluar
  {
    path: '/generalaffair/document/outgoing',
    name: 'generalaffair-outgoing-document-list',
    component: () => import('./views/document/DokumenKeluarListView.vue'),
    meta: { menu_key: 'generalaffair.document.outgoing' },
  },
  {
    path: '/generalaffair/document/outgoing/new',
    name: 'generalaffair-outgoing-document-create',
    component: () => import('./views/document/DokumenKeluarFormView.vue'),
    meta: { menu_key: 'generalaffair.document.outgoing' },
  },
  {
    path: '/generalaffair/document/outgoing/:id/edit',
    name: 'generalaffair-outgoing-document-edit',
    component: () => import('./views/document/DokumenKeluarFormView.vue'),
    meta: { menu_key: 'generalaffair.document.outgoing' },
  },
  // Laporan
  {
    path: '/generalaffair/report/incoming-document',
    name: 'generalaffair-report-incoming-document',
    component: () => import('./views/document/LaporanDokumenMasukView.vue'),
    meta: { menu_key: 'generalaffair.report.incoming-document' },
  },
  {
    path: '/generalaffair/report/outgoing-document',
    name: 'generalaffair-report-outgoing-document',
    component: () => import('./views/document/LaporanDokumenKeluarView.vue'),
    meta: { menu_key: 'generalaffair.report.outgoing-document' },
  },
  {
    path: '/generalaffair/report/asset-list',
    name: 'generalaffair-report-asset-list',
    component: () => import('./views/assets/AssetReportView.vue'),
    meta: { title: 'Laporan Daftar Aset', menu_key: 'generalaffair.report.asset-list' },
  },
  ...legacyRedirects,
]
