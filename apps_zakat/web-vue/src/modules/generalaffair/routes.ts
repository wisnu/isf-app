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
