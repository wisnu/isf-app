import { ref } from 'vue'
import { api } from '@/shared/api/client'
import type { User } from '@/app/stores/auth.store'
import { creationOptions, requestOptions, credentialJSON } from '@/shared/utils/webauthn'
import type { CreationOptionsJSON, RequestOptionsJSON } from '@/shared/utils/webauthn'

export interface Passkey {
  id: number
  name: string
  created_at: string
  last_used_at: string | null
}

export interface DeviceSession {
  id: number
  current: boolean
  auth_method: string
  device: string
  created_at: string
  last_seen_at: string
}

const DEVICE_PREFIX = 'isf.passkey.device:'
const DISMISS_PREFIX = 'isf.passkey.dismissed:'
const DISMISS_MS = 30 * 24 * 60 * 60 * 1000

export function shouldOfferPasskey(username: string): boolean {
  try {
    const dismissed = Number(localStorage.getItem(DISMISS_PREFIX + username))
    return !localStorage.getItem(DEVICE_PREFIX + username)
      && !(dismissed > 0 && Date.now() - dismissed < DISMISS_MS)
  } catch {
    return true
  }
}

export function dismissPasskey(username: string): void {
  try {
    localStorage.setItem(DISMISS_PREFIX + username, String(Date.now()))
  } catch { /* Storage unavailable. */ }
}

export function markPasskeyDevice(username: string, registered: boolean): void {
  try {
    if (registered) localStorage.setItem(DEVICE_PREFIX + username, '1')
    else localStorage.removeItem(DEVICE_PREFIX + username)
  } catch { /* Storage unavailable. */ }
}

export function isPasskeyCancelled(error: unknown): boolean {
  return error instanceof Error && error.name === 'NotAllowedError'
}

export function needsPassword(session?: DeviceSession): boolean {
  return !session || Date.now() - Date.parse(session.created_at) >= 10 * 60 * 1000
}

export function listSessions(): Promise<DeviceSession[]> {
  return api.get('/api/auth/sessions')
}

export function usePasskey() {
  const supported = ref(false)
  const config = ref({ enabled: false })
  const loading = ref(false)

  async function loadConfig(): Promise<void> {
    loading.value = true
    try {
      const [available, result] = await Promise.all([
        typeof PublicKeyCredential !== 'undefined'
          && typeof PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable === 'function'
          && PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable().catch(() => false),
        api.get<{ enabled: boolean }>('/api/auth/passkey/config'),
      ])
      supported.value = available
      config.value = result
    } finally {
      loading.value = false
    }
  }

  async function loginWithPasskey() {
    const options = await api.post<RequestOptionsJSON>('/api/auth/passkey/login/options', {})
    const credential = await navigator.credentials.get({ publicKey: requestOptions(options) })
    if (!(credential instanceof PublicKeyCredential)) throw new DOMException('Dibatalkan', 'NotAllowedError')
    return api.post<{ user: User; active_tenant_id: string }>('/api/auth/passkey/login/verify', {
      credential: credentialJSON(credential),
    })
  }

  async function registerPasskey(name?: string, password?: string): Promise<void> {
    const options = await api.post<CreationOptionsJSON>('/api/auth/passkey/register/options', { password })
    const credential = await navigator.credentials.create({ publicKey: creationOptions(options) })
    if (!(credential instanceof PublicKeyCredential)) throw new DOMException('Dibatalkan', 'NotAllowedError')
    await api.post('/api/auth/passkey/register/verify', { credential: credentialJSON(credential), name })
  }

  function listPasskeys(): Promise<Passkey[]> {
    return api.get('/api/auth/passkeys')
  }

  function removePasskey(id: number): Promise<unknown> {
    return api.delete(`/api/auth/passkeys/${id}`)
  }

  return { supported, config, loading, loadConfig, loginWithPasskey, registerPasskey, listPasskeys, removePasskey }
}
