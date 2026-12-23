import { fileURLToPath, URL } from 'node:url'
import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'
import { VitePWA } from 'vite-plugin-pwa'

const PORTALS: Record<string, { name: string; short_name: string }> = {
  zakat: { name: 'Portal Zakat · isf-app', short_name: 'ISF Zakat' },
  wakaf: { name: 'Portal Wakaf · isf-app', short_name: 'ISF Wakaf' },
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const domain = (env.VITE_PORTAL_DOMAIN || process.env.VITE_PORTAL_DOMAIN || 'zakat').toLowerCase()
  const portal = PORTALS[domain] ?? PORTALS.zakat

  return {
    plugins: [
      vue(),
      tailwindcss(),
      VitePWA({
        registerType: 'prompt',
        injectRegister: false,
        manifest: {
          id: '/',
          name: portal.name,
          short_name: portal.short_name,
          start_url: '/',
          scope: '/',
          display: 'standalone',
          theme_color: '#1B4F72',
          background_color: '#FFFFFF',
          lang: 'id',
          shortcuts: [
            {
              name: 'Dashboard',
              description: 'Buka ringkasan dashboard',
              url: '/',
              icons: [{ src: 'pwa-192x192.png', sizes: '192x192', type: 'image/png' }],
            },
            {
              name: 'Otorisasi',
              description: 'Buka halaman otorisasi transaksi',
              url: '/finance/monitoring/authorization',
              icons: [{ src: 'pwa-192x192.png', sizes: '192x192', type: 'image/png' }],
            },
          ],
          icons: [
            { src: 'pwa-64x64.png', sizes: '64x64', type: 'image/png' },
            { src: 'pwa-192x192.png', sizes: '192x192', type: 'image/png' },
            { src: 'pwa-512x512.png', sizes: '512x512', type: 'image/png' },
            { src: 'maskable-icon-512x512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
          ],
        },
        // Invariant I1–I3: hanya precache aset statis. TANPA runtimeCaching,
        // /api tidak pernah dilayani SW, tanpa background sync.
        workbox: {
          importScripts: ['push-sw.js'],
          globPatterns: ['**/*.{js,css,html,svg,png,woff2}'],
          navigateFallback: 'index.html',
          navigateFallbackDenylist: [/^\/api\//],
          cleanupOutdatedCaches: true,
        },
        devOptions: { enabled: false },
      }),
    ],
    resolve: {
      alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
    },
    // allowedHosts eksplisit (bukan true): cegah DNS rebinding ke dev server (insiden 2026-12-23)
    server: { host: true, port: 5173, allowedHosts: ['isf-zakat.ekyqmp.easypanel.host'] },
  }
})
