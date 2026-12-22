import { onMounted, ref } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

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

/** Logout must proceed even when the browser cannot remove its subscription. */
export async function unsubscribeLocalPush(): Promise<void> {
  try {
    if (!('serviceWorker' in navigator)) return
    const registration = await navigator.serviceWorker.getRegistration()
    const subscription = await registration?.pushManager?.getSubscription()
    await subscription?.unsubscribe()
  } catch {
    // BFF logout also removes all subscriptions belonging to the user.
  }
}

export function usePushNotifications() {
  const toast = useToast()
  const supported = ref('serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window)
  const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent)
    || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)
  const needsInstall = ref(isIOS && !window.matchMedia('(display-mode: standalone)').matches)
  const permission = ref<NotificationPermission>(supported.value ? Notification.permission : 'default')
  const enabled = ref(false)
  const eligible = ref(false)
  const subscribed = ref(false)
  const loading = ref(true)
  let publicKey: string | null = null

  async function registration(): Promise<ServiceWorkerRegistration> {
    const worker = await navigator.serviceWorker.getRegistration()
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
        subscribed.value = Boolean(await worker?.pushManager.getSubscription())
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
      toast.success('Notifikasi otorisasi aktif.')
    } catch (error) {
      // Jangan meninggalkan subscription lokal yang belum berhasil terdaftar.
      await subscription?.unsubscribe().catch(() => {})
      subscribed.value = false
      toast.error(error instanceof ApiError ? error.message : 'Gagal mengaktifkan notifikasi otorisasi.')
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
