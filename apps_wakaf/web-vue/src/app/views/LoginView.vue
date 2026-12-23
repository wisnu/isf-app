<script setup lang="ts">
import { Eye, EyeOff, Fingerprint, Globe, Info } from 'lucide-vue-next'
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import Card from '@/shared/components/Card.vue'
import CardContent from '@/shared/components/CardContent.vue'
import CardDescription from '@/shared/components/CardDescription.vue'
import CardHeader from '@/shared/components/CardHeader.vue'
import CardTitle from '@/shared/components/CardTitle.vue'
import Input from '@/shared/components/Input.vue'
import Label from '@/shared/components/Label.vue'
import AppLogo from '@/layouts/AppLogo.vue'
import { ApiError } from '@/shared/api/client'
import { portalLabel } from '@/shared/utils/portal'
import { safeRedirect } from '@/shared/utils/safe-redirect'
import { useAuthStore } from '@/app/stores/auth.store'
import { isPasskeyCancelled, usePasskey } from '@/shared/composables/usePasskey'
import { useToast } from '@/shared/composables/useToast'

const username = ref('')
const password = ref('')
const showPassword = ref(false)
const errorMsg = ref<string | null>(null)
const submitting = ref(false)
const demoOpen = ref(false)

const passkey = usePasskey()
const toast = useToast()
const canUsePasskey = computed(() => passkey.supported.value && passkey.config.value.enabled)
const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

const isDev = import.meta.env.DEV
const demoAccounts = isDev
  ? [
      { user: 'ADMIN', pass: 'admin123', scope: '2 perusahaan' },
      { user: 'FINANCE.A', pass: 'finance123', scope: 'Perusahaan A saja' },
      { user: 'FINANCE.B', pass: 'finance123', scope: 'Perusahaan B saja' },
    ]
  : []

// Username disimpan uppercase; v-model di dalam Input menulis balik nilai uppercase ke DOM.
function onUsernameInput(value: string | null) {
  username.value = (value ?? '').toUpperCase()
}

const TOO_MANY_ATTEMPTS_MSG = 'Terlalu banyak percobaan login gagal. Silakan coba lagi dalam 15 menit.'

// Diisi handler 401 global (app/main.ts) saat session berakhir di server.
const sessionExpired = computed(() => route.query.reason === 'session_expired')

const ssoErrorMessages: Record<string, string> = {
  invalid_state: 'Sesi SSO tidak valid. Silakan coba lagi.',
  verification_failed: 'Verifikasi token Google gagal.',
  email_not_allowed: 'Email Anda tidak diizinkan akses portal.',
  email_not_verified: 'Email akun Google Anda belum terverifikasi.',
  provider_error: 'Login Google gagal. Silakan coba lagi.',
  access_denied: 'Permintaan login Google dibatalkan.',
  too_many_attempts: TOO_MANY_ATTEMPTS_MSG,
  no_tenant: 'Akun Anda belum terdaftar pada tenant manapun. Hubungi administrator.',
}
const ssoError = computed(() => {
  const code = (route.query.sso_error as string) || ''
  if (!code) return null
  return ssoErrorMessages[code] ?? `Login Google gagal: ${code}`
})

const passwordChangedNotice = computed(() => route.query.changed === '1')

onMounted(() => {
  auth.loadProviders()
  void passkey.loadConfig().catch(() => {})
})

async function submit(withPasskey = false) {
  if (submitting.value) return
  errorMsg.value = null
  submitting.value = true
  try {
    if (withPasskey) {
      auth.establishLogin(await passkey.loginWithPasskey())
      toast.success('Berhasil masuk dengan passkey.')
    } else await auth.login(username.value.trim().toUpperCase(), password.value)
    const target = safeRedirect(route.query.redirect)
    router.replace(target)
  } catch (e) {
    if (withPasskey && isPasskeyCancelled(e)) return
    if (e instanceof ApiError) {
      if (e.code === 'IDENTITY_UNAVAILABLE' || e.code === 'IDENTITY_TIMEOUT') {
        errorMsg.value = 'Layanan identitas sedang tidak tersedia. Coba beberapa saat lagi.'
      } else if (e.code === 'UNKNOWN_IDENTITY') {
        errorMsg.value = 'Akun Anda belum terdaftar di sistem identitas. Hubungi administrator.'
      } else if (e.code === 'NO_TENANT') {
        errorMsg.value = 'Akun Anda belum punya akses ke tenant. Hubungi administrator.'
      } else if (e.status === 429 || e.code === 'TOO_MANY_ATTEMPTS') {
        errorMsg.value = TOO_MANY_ATTEMPTS_MSG
      } else if (e.code === 'INVALID_CREDENTIALS') {
        errorMsg.value = 'Username atau password salah.'
      } else {
        errorMsg.value = e.message || 'Login gagal.'
      }
    } else {
      errorMsg.value = 'Login gagal. Coba lagi.'
    }
  } finally {
    submitting.value = false
  }
}

function loginWithGoogle() {
  const base = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:7000'
  const redirect = safeRedirect(route.query.redirect)
  window.location.assign(
    `${base}/api/auth/google/start?redirect=${encodeURIComponent(redirect)}`,
  )
}
</script>

<template>
  <div class="min-h-[80vh] grid place-items-center p-4 sm:p-6 -mt-6">
    <Card class="w-full max-w-md">
      <CardHeader>
        <AppLogo class="h-16 w-auto mb-2" />
        <CardTitle>{{ portalLabel }}</CardTitle>
        <CardDescription>Manajemen ZIS · masuk dengan akun demo atau Google</CardDescription>
      </CardHeader>
      <CardContent>
        <Alert v-if="passwordChangedNotice" variant="default" class="mb-4">
          Password berhasil diganti. Silakan login ulang dengan password baru.
        </Alert>
        <Alert v-if="sessionExpired && !ssoError" variant="default" class="mb-4">
          Sesi berakhir, silakan login kembali.
        </Alert>
        <Alert v-if="ssoError" variant="destructive" class="mb-4">
          {{ ssoError }}
        </Alert>

        <form class="space-y-4" @submit.prevent="submit()">
          <div class="space-y-1.5">
            <Label for="username">Username</Label>
            <Input
              id="username"
              :model-value="username"
              autocomplete="username"
              autocapitalize="characters"
              spellcheck="false"
              required
              class="uppercase"
              @update:model-value="onUsernameInput"
            />
          </div>

          <div class="space-y-1.5">
            <Label for="password">Password</Label>
            <div class="relative">
              <Input
                id="password"
                v-model="password"
                :type="showPassword ? 'text' : 'password'"
                autocomplete="current-password"
                required
                class="pr-10"
              />
              <button
                type="button"
                class="absolute right-0 top-0 h-10 w-10 grid place-items-center text-muted hover:text-foreground"
                :title="showPassword ? 'Sembunyikan' : 'Tampilkan'"
                @click="showPassword = !showPassword"
              >
                <EyeOff v-if="showPassword" class="w-4 h-4" />
                <Eye v-else class="w-4 h-4" />
              </button>
            </div>
          </div>

          <Alert v-if="errorMsg" variant="destructive">
            {{ errorMsg }}
          </Alert>

          <Button type="submit" class="w-full" :disabled="submitting">
            {{ submitting ? 'Memproses…' : 'Masuk' }}
          </Button>

          <div class="relative py-2">
            <div class="absolute inset-0 flex items-center">
              <span class="w-full border-t border-border"></span>
            </div>
            <div class="relative flex justify-center text-xs">
              <span class="bg-surface px-2 text-muted uppercase tracking-wide">atau</span>
            </div>
          </div>

          <Button v-if="canUsePasskey" type="button" variant="outline" class="w-full"
            :disabled="submitting" @click="submit(true)">
            <Fingerprint class="w-4 h-4" />
            Masuk dengan passkey
          </Button>

          <Button
            type="button"
            variant="outline"
            class="w-full"
            :disabled="submitting || !auth.providers.google"
            :title="auth.providers.google ? '' : 'Google SSO belum dikonfigurasi'"
            @click="loginWithGoogle"
          >
            <Globe class="w-4 h-4" />
            Continue with Google
          </Button>
          <p
            v-if="auth.providersLoaded && !auth.providers.google"
            class="text-xs text-muted text-center"
          >
            Google SSO belum dikonfigurasi.
          </p>

          <div v-if="isDev" class="border border-border rounded-md">
            <button
              type="button"
              class="w-full flex items-center gap-2 px-3 py-2 text-sm text-muted hover:text-foreground"
              @click="demoOpen = !demoOpen"
            >
              <Info class="w-4 h-4" />
              <span>Akun demo</span>
              <span class="ml-auto text-xs">{{ demoOpen ? '−' : '+' }}</span>
            </button>
            <ul v-if="demoOpen" class="border-t border-border divide-y divide-border">
              <li
                v-for="acc in demoAccounts"
                :key="acc.user"
                class="px-3 py-2 text-sm"
              >
                <div>
                  <code class="text-xs bg-background px-1.5 py-0.5 rounded">{{ acc.user }}</code>
                  <span class="text-muted mx-1">/</span>
                  <code class="text-xs bg-background px-1.5 py-0.5 rounded">{{ acc.pass }}</code>
                </div>
                <div class="text-xs text-muted mt-0.5">{{ acc.scope }}</div>
              </li>
            </ul>
          </div>
        </form>
      </CardContent>
    </Card>
  </div>
</template>
