import { onMounted, ref } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { useAuthStore } from '@/app/stores/auth.store'
import { usePushPromptStore } from '@/app/stores/push-prompt.store'

interface PushConfig {
  enabled: boolean
  public_key: string | null
  eligible: boolean
}

function applicationServerKey(publicKey: string): Uint8Array {
  const base64 = publicKey.replace(/-/g, '+').replace(/_/g, '/')
  const padded = base64.padEnd(Math.ceil(base64.length / 4) * 4, '=')
  return Uint8Array.from(atob(padded), (char) => char.charCodeAt(0))
}

/**
 * Opt-in per perangkat + per user (hanya penanda, tanpa data lain). Dipakai untuk
 * mengaktifkan ulang otomatis setelah login di perangkat yang sama.
 */
const OPT_IN_PREFIX = 'isf.push.optin:'

function setOptIn(username: string | undefined, value: boolean): void {
  if (!username) return
  try {
    if (value) localStorage.setItem(OPT_IN_PREFIX + username, '1')
    else localStorage.removeItem(OPT_IN_PREFIX + username)
  } catch {
    // localStorage tidak tersedia (mode privat) — aktivasi ulang manual.
  }
}

function hasOptIn(username: string): boolean {
  try {
    return localStorage.getItem(OPT_IN_PREFIX + username) === '1'
  } catch {
    return false
  }
}

async function localSubscription(): Promise<PushSubscription | null> {
  if (!('serviceWorker' in navigator)) return null
  const registration = await navigator.serviceWorker.getRegistration()
  return (await registration?.pushManager?.getSubscription()) ?? null
}

/** Endpoint push perangkat ini (dikirim saat logout agar BFF menghapus subscription perangkat ini saja). */
export async function localPushEndpoint(): Promise<string | null> {
  try {
    return (await localSubscription())?.endpoint ?? null
  } catch {
    return null
  }
}

/** Logout must proceed even when the browser cannot remove its subscription. */
export async function unsubscribeLocalPush(): Promise<void> {
  try {
    await (await localSubscription())?.unsubscribe()
  } catch {
    // Subscription server perangkat ini sudah dihapus lewat body logout.
  }
}

const DISMISS_PREFIX = 'isf.push.dismissed:'
const DISMISS_MS = 7 * 24 * 60 * 60 * 1000

/** "Nanti" pada tawaran setelah login: jangan tawarkan lagi di perangkat ini selama 7 hari. */
export function dismissPushPrompt(username: string | undefined): void {
  if (!username) return
  try {
    localStorage.setItem(DISMISS_PREFIX + username, String(Date.now()))
  } catch {
    // abaikan
  }
}

function recentlyDismissed(username: string): boolean {
  try {
    const at = Number(localStorage.getItem(DISMISS_PREFIX + username))
    return at > 0 && Date.now() - at < DISMISS_MS
  } catch {
    return false
  }
}

/**
 * Setelah login: isi `eligible`; bila perangkat ini sudah pernah opt-in dan izin
 * `granted` → daftarkan ulang diam-diam; bila belum aktif → tawarkan dialog
 * (kecuali izin diblokir, iOS belum di-install, atau baru saja dijawab "Nanti").
 */
export async function checkPushOnLogin(username: string, isCurrent = () => true): Promise<void> {
  const prompt = usePushPromptStore()
  try {
    const config = await api.get<PushConfig>('/api/push/config')
    if (!isCurrent()) return
    prompt.eligible = config.eligible
    if (!config.enabled || !config.eligible || !config.public_key) return
    if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) return
    if (isIOS() && !window.matchMedia('(display-mode: standalone)').matches) return
    if (Notification.permission === 'denied') return

    if (Notification.permission === 'granted' && hasOptIn(username)) {
      const worker = await navigator.serviceWorker.ready
      if (!isCurrent()) return
      const subscription = (await worker.pushManager.getSubscription())
        ?? await worker.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: applicationServerKey(config.public_key),
        })
      const { endpoint, keys } = subscription.toJSON()
      if (!isCurrent() || !endpoint || !keys?.p256dh || !keys.auth) return
      await api.post('/api/push/subscription', { endpoint, keys: { p256dh: keys.p256dh, auth: keys.auth } })
      return
    }
    if (!recentlyDismissed(username)) prompt.show('prompt')
  } catch {
    // Best effort — user masih bisa membuka "Notifikasi Otorisasi" dari menu avatar.
  }
}

/** Detail singkat error browser (nama + pesan DOMException) agar penyebab kegagalan bisa ditelusuri. */
function errorDetail(error: unknown): string {
  if (error instanceof Error) return ` (${error.name}: ${error.message})`.slice(0, 200)
  return '.'
}

function isIOS(): boolean {
  return /iPad|iPhone|iPod/.test(navigator.userAgent)
    || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)
}

export function usePushNotifications() {
  const toast = useToast()
  const auth = useAuthStore()
  const supported = ref('serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window)
  const needsInstall = ref(isIOS() && !window.matchMedia('(display-mode: standalone)').matches)
  const permission = ref<NotificationPermission>(supported.value ? Notification.permission : 'default')
  const enabled = ref(false)
  const eligible = ref(false)
  const subscribed = ref(false)
  const loading = ref(true)
  let publicKey: string | null = null

  /** Tunggu service worker aktif (mis. tepat setelah login / pembaruan versi), maksimal 10 detik. */
  async function registration(): Promise<ServiceWorkerRegistration> {
    const timeout = new Promise<null>((resolve) => setTimeout(() => resolve(null), 10_000))
    const worker = await Promise.race([navigator.serviceWorker.ready, timeout])
    if (!worker?.active) throw new Error('Aplikasi belum siap. Muat ulang halaman dan coba lagi.')
    return worker
  }

  async function loadConfig(): Promise<void> {
    loading.value = true
    try {
      const config = await api.get<PushConfig>('/api/push/config')
      enabled.value = config.enabled
      eligible.value = config.eligible
      publicKey = config.public_key
      if (eligible.value && enabled.value && supported.value && !needsInstall.value) {
        const worker = await navigator.serviceWorker.getRegistration()
        const existing = await worker?.pushManager.getSubscription()
        if (existing) {
          // Sinkronkan ke server (mis. subscription lokal tersisa setelah logout di perangkat lain).
          const { endpoint, keys } = existing.toJSON()
          if (endpoint && keys?.p256dh && keys.auth) {
            await api.post('/api/push/subscription', { endpoint, keys: { p256dh: keys.p256dh, auth: keys.auth } })
            setOptIn(auth.user?.username, true)
          }
        }
        subscribed.value = Boolean(existing)
      }
    } catch {
      toast.error('Gagal memuat pengaturan notifikasi otorisasi.')
    } finally {
      loading.value = false
    }
  }

  async function subscribe(): Promise<void> {
    if (loading.value || !supported.value || needsInstall.value || !enabled.value || !eligible.value || !publicKey) return
    loading.value = true
    let subscription: PushSubscription | null = null
    try {
      permission.value = await Notification.requestPermission()
      if (permission.value !== 'granted') {
        toast.warning('Izin notifikasi belum diberikan.')
        return
      }
      const worker = await registration()
      subscription = await worker.pushManager.getSubscription()
      subscription ??= await worker.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: applicationServerKey(publicKey),
      })
      const { endpoint, keys } = subscription.toJSON()
      if (!endpoint || !keys?.p256dh || !keys.auth) throw new Error('Subscription tidak lengkap.')
      await api.post<{ subscribed: true }>('/api/push/subscription', {
        endpoint,
        keys: { p256dh: keys.p256dh, auth: keys.auth },
      })
      subscribed.value = true
      setOptIn(auth.user?.username, true)
      toast.success('Notifikasi otorisasi aktif.')
    } catch (error) {
      // Jangan meninggalkan subscription lokal yang belum berhasil terdaftar.
      await subscription?.unsubscribe().catch(() => {})
      subscribed.value = false
      toast.error(error instanceof ApiError ? error.message : `Gagal mengaktifkan notifikasi otorisasi${errorDetail(error)}`)
    } finally {
      loading.value = false
    }
  }

  async function unsubscribe(): Promise<void> {
    if (loading.value || !supported.value) return
    loading.value = true
    try {
      const worker = await registration()
      const subscription = await worker.pushManager.getSubscription()
      if (subscription) {
        await api.delete<{ subscribed: false }>('/api/push/subscription', { endpoint: subscription.endpoint })
        if (!await subscription.unsubscribe()) throw new Error('Gagal menonaktifkan subscription lokal.')
      }
      subscribed.value = false
      setOptIn(auth.user?.username, false)
      toast.success('Notifikasi otorisasi nonaktif.')
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : 'Gagal menonaktifkan notifikasi otorisasi.')
    } finally {
      loading.value = false
    }
  }

  async function sendTest(): Promise<void> {
    if (loading.value || !subscribed.value || !enabled.value || !eligible.value) return
    loading.value = true
    try {
      const { sent } = await api.post<{ sent: number }>('/api/push/test')
      if (sent > 0) toast.success('Notifikasi tes dikirim.')
      else toast.warning('Tidak ada notifikasi tes yang terkirim.')
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : 'Gagal mengirim notifikasi tes.')
    } finally {
      loading.value = false
    }
  }

  onMounted(loadConfig)

  return { supported, needsInstall, permission, subscribed, enabled, eligible, loading, subscribe, unsubscribe, sendTest }
}
