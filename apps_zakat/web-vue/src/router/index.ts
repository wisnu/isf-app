import { createRouter, createWebHistory } from 'vue-router'

import { financeRoutes }       from '@/modules/finance/routes'
import { appadminRoutes }      from '@/modules/appadmin/routes'
import { generalaffairRoutes } from '@/modules/generalaffair/routes'
import { hrRoutes }            from '@/modules/hr/routes'
import { fundraisingRoutes }   from '@/modules/fundraising/routes'
import { distributionRoutes }  from '@/modules/distribution/routes'
import { registerGuards }      from '@/app/router/guards'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    // ── App-level routes ──────────────────────────────────────────────────
    {
      path: '/login',
      name: 'login',
      component: () => import('@/app/views/LoginView.vue'),
      meta: { public: true, title: 'Masuk' },
    },
    {
      path: '/no-tenant',
      name: 'no-tenant',
      component: () => import('@/app/views/NoTenantView.vue'),
      meta: { requiresNoTenant: true, title: 'Akun' },
    },
    {
      path: '/profile/password',
      name: 'profile-password',
      component: () => import('@/app/views/profile/PasswordView.vue'),
      meta: { title: 'Ganti Password' },
    },

    {
      path: '/profile/security',
      name: 'profile-security',
      component: () => import('@/app/views/profile/SecurityView.vue'),
      meta: { title: 'Keamanan & Perangkat' },
    },

    // Sengaja TANPA meta.menu_key: daftar export bersifat per user (BFF hanya mengembalikan job
    // milik user sendiri, dan unduhan mengecek ulang menu laporannya). Cukup login.
    {
      path: '/exports',
      name: 'exports',
      component: () => import('@/app/views/exports/ExportsView.vue'),
      meta: { title: 'Unduhan' },
    },

    // ── Domain module routes ──────────────────────────────────────────────
    ...financeRoutes,
    ...appadminRoutes,
    ...generalaffairRoutes,
    ...hrRoutes,
    ...fundraisingRoutes,
    ...distributionRoutes,

    { path: '/:catchAll(.*)', redirect: '/' },
  ],
})

registerGuards(router)

export default router
