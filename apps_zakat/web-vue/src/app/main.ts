import { createApp } from 'vue'
import { createPinia } from 'pinia'
import PrimeVue from 'primevue/config'

import App from './App.vue'
import '@/shared/utils/charts'
import router from '@/router'
import { onUnauthorized } from '@/shared/api/client'
import { useAuthStore } from '@/app/stores/auth.store'
import { useNotificationsStore } from '@/app/stores/notification.store'
import { useSidebarStore } from '@/app/stores/sidebar.store'
import { useThemeStore } from '@/app/stores/theme.store'
import { vStackMobile } from '@/shared/directives/stackMobile'
import '@/styles.css'

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.use(PrimeVue, { unstyled: true })
app.directive('stack-mobile', vStackMobile)

useThemeStore().init()
useSidebarStore().init()
useNotificationsStore().init()

// 401 UNAUTHORIZED dari BFF saat user masih tercatat login di store = session
// berakhir di server (idle/umur maksimum, force logout, ganti password).
// Bersihkan store lalu arahkan ke login dengan pesan. Bila store sudah kosong
// (mis. bootstrap /api/auth/me sebelum login) biarkan guard router menangani.
onUnauthorized(() => {
  const auth = useAuthStore()
  if (!auth.user) return
  auth.clearSession()
  const current = router.currentRoute.value
  if (current.name === 'login') return
  router.replace({
    name: 'login',
    query: { reason: 'session_expired', redirect: current.fullPath },
  })
})

app.mount('#app')
