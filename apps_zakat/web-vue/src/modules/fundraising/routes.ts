import type { RouteRecordRaw } from 'vue-router'

export const fundraisingRoutes: RouteRecordRaw[] = [
  // ── Dashboard modul (halaman awal) — tanpa menu_key: KPI & akses cepat di-gate per menu ──
  {
    path: '/fundraising',
    name: 'fundraising-dashboard',
    component: () => import('@/modules/fundraising/views/DashboardView.vue'),
    meta: { title: 'Dashboard Penghimpunan', domain: 'fundraising' },
  },
  // ── Donor Korporat ──────────────────────────────────────────────────────────
  {
    path: '/fundraising/donors/corporate',
    name: 'fundraising-donor-corporate-list',
    component: () => import('@/modules/fundraising/views/donor/CorporateDonorView.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.donor.corporate' },
  },
  {
    path: '/fundraising/donors/corporate/create',
    name: 'fundraising-donor-corporate-create',
    component: () => import('@/modules/fundraising/views/donor/CorporateDonorFormView.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.donor.corporate' },
  },
  {
    path: '/fundraising/donors/corporate/:id/edit',
    name: 'fundraising-donor-corporate-edit',
    component: () => import('@/modules/fundraising/views/donor/CorporateDonorFormView.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.donor.corporate' },
  },
  // ── Donor Individu ──────────────────────────────────────────────────────────
  {
    path: '/fundraising/donors/individual',
    name: 'fundraising-donor-individual-list',
    component: () => import('@/modules/fundraising/views/donor/IndividualDonorView.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.donor.individual' },
  },
  {
    path: '/fundraising/donors/individual/create',
    name: 'fundraising-donor-individual-create',
    component: () => import('@/modules/fundraising/views/donor/IndividualDonorFormView.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.donor.individual' },
  },
  {
    path: '/fundraising/donors/individual/:id/edit',
    name: 'fundraising-donor-individual-edit',
    component: () => import('@/modules/fundraising/views/donor/IndividualDonorFormView.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.donor.individual' },
  },
  // ── [FUND-MIGRATION 009] Target Penghimpunan ────────────────────────────────
  {
    path: '/fundraising/targets/collection',
    name: 'fundraising-collection-target-list',
    component: () => import('@/modules/fundraising/views/target/CollectionTargetListPage.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.target.collection' },
  },
  {
    path: '/fundraising/targets/collection/:periodId(\\d+)',
    name: 'fundraising-collection-target-detail',
    component: () => import('@/modules/fundraising/views/target/CollectionTargetDetailPage.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.target.collection' },
  },
  // ── Konfirmasi Transaksi Donasi ─────────────────────────────────────
  {
    path: '/fundraising/donation-confirm',
    name: 'fundraising-donation-confirm',
    component: () => import('@/modules/fundraising/views/DonationConfirmPage.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.donation.confirm' },
  },
  // ── Cetak Bukti Setor Zakat (BSZ) ────────────────────────────────────
  {
    path: '/fundraising/bsz',
    name: 'fundraising-bsz-list',
    component: () => import('@/modules/fundraising/views/bsz/BszListPage.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.donation.bsz' },
  },
  {
    path: '/fundraising/bsz/create',
    name: 'fundraising-bsz-create',
    component: () => import('@/modules/fundraising/views/bsz/BszFormPage.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.donation.bsz' },
  },
  {
    path: '/fundraising/bsz/:id/print',
    name: 'fundraising-bsz-print',
    component: () => import('@/modules/fundraising/views/bsz/BszPrintPage.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.donation.bsz' },
  },
  // ── Export Penghimpunan Website ─────────────────────────────────
  {
    path: '/fundraising/report/export-collection-website-hc-batch',
    name: 'fundraising-report-export-hc-batch',
    component: () => import('@/modules/fundraising/views/reports/ExportPenghimpunanHcBatchPage.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.report.export-penghimpunan-website-hc-batch' },
  },
  {
    path: '/fundraising/report/export-collection-website-new',
    name: 'fundraising-report-export-website-new',
    component: () => import('@/modules/fundraising/views/reports/ExportPenghimpunanWebsiteNewPage.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.report.export-penghimpunan-website-new' },
  },
  // ── FUND-GATEWAY: Notifikasi SMS/Email (Opsi A: template + log read-only) ──────
  {
    path: '/fundraising/notification/sms/template-donation',
    name: 'fundraising-notification-sms-template-donation',
    component: () => import('@/modules/fundraising/views/notification/NotificationTemplateView.vue'),
    props: { kind: 'sms-donation' },
    meta: { domain: 'fundraising', menu_key: 'fundraising.sms.template-donation' },
  },
  {
    path: '/fundraising/notification/sms/template-birthday',
    name: 'fundraising-notification-sms-template-birthday',
    component: () => import('@/modules/fundraising/views/notification/NotificationTemplateView.vue'),
    props: { kind: 'sms-birthday' },
    meta: { domain: 'fundraising', menu_key: 'fundraising.sms.template-birthday' },
  },
  {
    path: '/fundraising/notification/email/template-donation',
    name: 'fundraising-notification-email-template-donation',
    component: () => import('@/modules/fundraising/views/notification/NotificationTemplateView.vue'),
    props: { kind: 'email-donation' },
    meta: { domain: 'fundraising', menu_key: 'fundraising.email.template-donation' },
  },
  {
    path: '/fundraising/notification/email/template-birthday',
    name: 'fundraising-notification-email-template-birthday',
    component: () => import('@/modules/fundraising/views/notification/NotificationTemplateView.vue'),
    props: { kind: 'email-birthday' },
    meta: { domain: 'fundraising', menu_key: 'fundraising.email.template-birthday' },
  },
  {
    path: '/fundraising/notification/email/sender',
    name: 'fundraising-notification-email-sender',
    component: () => import('@/modules/fundraising/views/notification/EmailSenderView.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.email.sender-setting' },
  },
  {
    path: '/fundraising/notification/sms/log',
    name: 'fundraising-notification-sms-log',
    component: () => import('@/modules/fundraising/views/notification/SmsLogView.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.sms.log' },
  },
  {
    path: '/fundraising/notification/sms/log-deleted',
    name: 'fundraising-notification-sms-log-deleted',
    component: () => import('@/modules/fundraising/views/notification/SmsLogView.vue'),
    props: { deleted: true },
    meta: { domain: 'fundraising', menu_key: 'fundraising.sms.log-deleted' },
  },
  // ── [FUND-MIGRATION 007] Parameter master ───────────────────────────
  {
    path: '/fundraising/parameter/work-area',
    name: 'fundraising-parameter-work-area',
    component: () => import('@/modules/fundraising/views/parameter/WorkAreaView.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.parameter.work-area' },
  },
  {
    path: '/fundraising/parameter/field-of-work',
    name: 'fundraising-parameter-field-of-work',
    component: () => import('@/modules/fundraising/views/parameter/FieldOfWorkView.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.parameter.field-of-work' },
  },
  // ── FUND-MIGRATION 010 — fund-donor-extras ──────────────────────────────
  {
    path: '/fundraising/donation-confirm/:id/receipt',
    name: 'fundraising-donation-receipt',
    component: () => import('@/modules/fundraising/views/DonationReceiptPage.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.donation.confirm' },
  },
  {
    path: '/fundraising/donors/history',
    name: 'fundraising-donor-history',
    component: () => import('@/modules/fundraising/views/donor/DonorTransactionHistoryView.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.donor.history' },
  },
  {
    path: '/fundraising/donors/inactivation',
    name: 'fundraising-donor-inactivation',
    component: () => import('@/modules/fundraising/views/donor/DonorInactivationView.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.donor.inactivation' },
  },
  // [FUND-ZISAM] ZIS Account Manager (Internal & Independen)
  {
    path: '/fundraising/account-managers/internal',
    name: 'fundraising-account-manager-internal',
    component: () => import('@/modules/fundraising/views/account-manager/AccountManagerListView.vue'),
    props: { kind: 'internal' },
    meta: { domain: 'fundraising', menu_key: 'fundraising.account-manager.internal' },
  },
  {
    path: '/fundraising/account-managers/internal/new',
    name: 'fundraising-account-manager-internal-new',
    component: () => import('@/modules/fundraising/views/account-manager/AccountManagerFormView.vue'),
    props: { kind: 'internal', mode: 'create' },
    meta: { domain: 'fundraising', menu_key: 'fundraising.account-manager.internal' },
  },
  {
    path: '/fundraising/account-managers/internal/:id',
    name: 'fundraising-account-manager-internal-detail',
    component: () => import('@/modules/fundraising/views/account-manager/AccountManagerFormView.vue'),
    props: { kind: 'internal', mode: 'view' },
    meta: { domain: 'fundraising', menu_key: 'fundraising.account-manager.internal' },
  },
  {
    path: '/fundraising/account-managers/internal/:id/edit',
    name: 'fundraising-account-manager-internal-edit',
    component: () => import('@/modules/fundraising/views/account-manager/AccountManagerFormView.vue'),
    props: { kind: 'internal', mode: 'edit' },
    meta: { domain: 'fundraising', menu_key: 'fundraising.account-manager.internal' },
  },
  {
    path: '/fundraising/account-managers/external',
    name: 'fundraising-account-manager-external',
    component: () => import('@/modules/fundraising/views/account-manager/AccountManagerListView.vue'),
    props: { kind: 'external' },
    meta: { domain: 'fundraising', menu_key: 'fundraising.account-manager.external' },
  },
  {
    path: '/fundraising/account-managers/external/new',
    name: 'fundraising-account-manager-external-new',
    component: () => import('@/modules/fundraising/views/account-manager/AccountManagerFormView.vue'),
    props: { kind: 'external', mode: 'create' },
    meta: { domain: 'fundraising', menu_key: 'fundraising.account-manager.external' },
  },
  {
    path: '/fundraising/account-managers/external/:id',
    name: 'fundraising-account-manager-external-detail',
    component: () => import('@/modules/fundraising/views/account-manager/AccountManagerFormView.vue'),
    props: { kind: 'external', mode: 'view' },
    meta: { domain: 'fundraising', menu_key: 'fundraising.account-manager.external' },
  },
  {
    path: '/fundraising/account-managers/external/:id/edit',
    name: 'fundraising-account-manager-external-edit',
    component: () => import('@/modules/fundraising/views/account-manager/AccountManagerFormView.vue'),
    props: { kind: 'external', mode: 'edit' },
    meta: { domain: 'fundraising', menu_key: 'fundraising.account-manager.external' },
  },
  // ── [FUND-MIGRATION 009] laporan ─────────────────────────────────────────
  {
    path: '/fundraising/report/donor-data',
    name: 'fundraising-report-donor-data',
    component: () => import('@/modules/fundraising/views/reports/DonorDataReportPage.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.report.donor-data' },
  },
  {
    path: '/fundraising/report/top-donor',
    name: 'fundraising-report-top-donor',
    component: () => import('@/modules/fundraising/views/reports/TopDonorReportPage.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.report.top-donor' },
  },
  {
    path: '/fundraising/report/donor-transaction',
    name: 'fundraising-report-donor-transaction',
    component: () => import('@/modules/fundraising/views/reports/DonorTransactionReportPage.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.report.donor-transaction' },
  },
  {
    path: '/fundraising/report/collection-target',
    name: 'fundraising-report-collection-target',
    component: () => import('@/modules/fundraising/views/reports/CollectionTargetReportPage.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.report.collection-target' },
  },
  {
    path: '/fundraising/report/hc-upload',
    name: 'fundraising-report-hc-upload',
    component: () => import('@/modules/fundraising/views/reports/HcUploadReportPage.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.report.hc-upload' },
  },
  {
    path: '/fundraising/report/hc-recap',
    name: 'fundraising-report-hc-recap',
    component: () => import('@/modules/fundraising/views/reports/HcRecapReportPage.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.report.hc-recap' },
  },
  {
    path: '/fundraising/report/marketer-data',
    name: 'fundraising-report-marketer-data',
    component: () => import('@/modules/fundraising/views/reports/MarketerDataReportPage.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.report.marketer-data' },
  },
  {
    path: '/fundraising/report/marketer-target',
    name: 'fundraising-report-marketer-target',
    component: () => import('@/modules/fundraising/views/reports/MarketerTargetReportPage.vue'),
    meta: { domain: 'fundraising', menu_key: 'fundraising.report.marketer-target' },
  },
  // Path lama (Indonesia) → redirect agar bookmark tidak rusak.
  { path: '/fundraising/report/export-penghimpunan-website-hc-batch', redirect: { name: 'fundraising-report-export-hc-batch' } },
  { path: '/fundraising/report/export-penghimpunan-website-new', redirect: { name: 'fundraising-report-export-website-new' } },
]
