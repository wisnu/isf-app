function resolveBaseUrl(): string {
  const explicit = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim()
  if (explicit) return explicit
  if (typeof window !== 'undefined') {
    const port = (import.meta.env.VITE_BFF_PORT as string | undefined) ?? '7001'
    return `${window.location.protocol}//${window.location.hostname}:${port}`
  }
  return 'http://localhost:7001'
}

export const BASE_URL = resolveBaseUrl()

/**
 * S10 CSRF: BFF menolak POST/PUT/PATCH/DELETE `/api/*` tanpa header ini
 * (403 `CSRF_REJECTED`). Dikirim di SEMUA request, termasuk upload & blob.
 */
const CSRF_HEADERS: Record<string, string> = { 'X-Requested-With': 'XMLHttpRequest' }

export class ApiError extends Error {
  constructor(public code: string, message: string, public status: number) {
    super(message)
  }
}

/**
 * Dipanggil saat BFF membalas 401 `UNAUTHORIZED` (session kadaluarsa/idle,
 * di-force-logout, password diganti). Didaftarkan di `app/main.ts` — client
 * tidak mengimpor store/router supaya tidak ada import melingkar.
 */
export type UnauthorizedHandler = (error: ApiError) => void

let unauthorizedHandler: UnauthorizedHandler | null = null

export function onUnauthorized(handler: UnauthorizedHandler | null): void {
  unauthorizedHandler = handler
}

function apiError(code: string, message: string, status: number): ApiError {
  const error = new ApiError(code, message, status)
  if (status === 401 && code === 'UNAUTHORIZED') unauthorizedHandler?.(error)
  return error
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await fetch(`${BASE_URL}${path}`, {
    method,
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', ...CSRF_HEADERS },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  const payload = await response.json().catch(() => ({} as Record<string, unknown>))
  if (!response.ok) {
    const errorPayload = (payload as { error?: { code?: string; message?: string } }).error
    const code = errorPayload?.code ?? 'UNKNOWN_ERROR'
    const message = errorPayload?.message ?? response.statusText
    throw apiError(code, message, response.status)
  }
  return (payload as { data: T }).data
}

async function downloadBlob(path: string, suggestedFilename: string): Promise<void> {
  const response = await fetch(`${BASE_URL}${path}`, { credentials: 'include', headers: { ...CSRF_HEADERS } })
  if (!response.ok) {
    let code = `HTTP_${response.status}`
    let message = response.statusText
    try {
      const j = await response.json()
      code = j?.error?.code ?? code
      message = j?.error?.message ?? message
    } catch {
      // not JSON
    }
    throw apiError(code, message, response.status)
  }
  // Prefer filename dari Content-Disposition kalau ada
  const disp = response.headers.get('Content-Disposition') ?? ''
  const match = /filename\s*=\s*"?([^";]+)"?/i.exec(disp)
  const filename = match?.[1] ?? suggestedFilename

  const blob = await response.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename || 'download'
  a.rel = 'noopener'
  document.body.appendChild(a)
  a.click()
  // Tunda cleanup: revoke blob URL secara sinkron tepat setelah click membuat
  // Chrome kehilangan nama download (jatuh ke UUID blob URL). Beri jeda.
  setTimeout(() => {
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }, 1000)
}

export const api = {
  get: <T>(path: string) => request<T>('GET', path),
  post: <T>(path: string, body?: unknown) => request<T>('POST', path, body),
  put: <T>(path: string, body?: unknown) => request<T>('PUT', path, body),
  patch: <T>(path: string, body?: unknown) => request<T>('PATCH', path, body),
  delete: <T>(path: string, body?: unknown) => request<T>('DELETE', path, body),
  downloadBlob,
}
