function resolveBaseUrl(): string {
  const explicit = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim()
  if (explicit) return explicit
  if (typeof window !== 'undefined') {
    const port = (import.meta.env.VITE_BFF_PORT as string | undefined) ?? '7000'
    return `${window.location.protocol}//${window.location.hostname}:${port}`
  }
  return 'http://localhost:7000'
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

async function uploadFormData<T>(path: string, formData: FormData, method: 'POST' | 'PUT' = 'POST'): Promise<T> {
  const response = await fetch(`${BASE_URL}${path}`, {
    method,
    credentials: 'include',
    headers: { ...CSRF_HEADERS },
    body: formData,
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

async function fetchBlob(path: string, params?: URLSearchParams): Promise<{ blob: Blob; headers: Headers }> {
  const fetchUrl = params ? `${BASE_URL}${path}?${params}` : `${BASE_URL}${path}`
  const response = await fetch(fetchUrl, { credentials: 'include', headers: { ...CSRF_HEADERS } })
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
  return { blob: await response.blob(), headers: response.headers }
}

async function downloadBlob(path: string, suggestedFilename: string, params?: URLSearchParams): Promise<void> {
  const { blob, headers } = await fetchBlob(path, params)
  const disp = headers.get('Content-Disposition') ?? ''
  const match = /filename\s*=\s*"?([^";]+)"?/i.exec(disp)
  const filename = match?.[1] ?? suggestedFilename

  const objectUrl = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = objectUrl
  a.download = filename || 'download'
  a.rel = 'noopener'
  document.body.appendChild(a)
  a.click()
  // Tunda cleanup: revoke blob URL secara sinkron tepat setelah click membuat
  // Chrome kehilangan nama download (jatuh ke UUID blob URL). Beri jeda.
  setTimeout(() => {
    document.body.removeChild(a)
    URL.revokeObjectURL(objectUrl)
  }, 1000)
}

/** Query params opsional untuk `api.get`; nilai undefined/null/'' dilewati. */
export type QueryParams = Record<string, string | number | boolean | null | undefined>

function withQuery(path: string, params?: QueryParams): string {
  if (!params) return path
  const qs = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== '') qs.set(k, String(v))
  }
  const q = qs.toString()
  if (!q) return path
  return `${path}${path.includes('?') ? '&' : '?'}${q}`
}

export const api = {
  get: <T>(path: string, params?: QueryParams) => request<T>('GET', withQuery(path, params)),
  post: <T>(path: string, body?: unknown) => request<T>('POST', path, body),
  put: <T>(path: string, body?: unknown) => request<T>('PUT', path, body),
  patch: <T>(path: string, body?: unknown) => request<T>('PATCH', path, body),
  delete: <T>(path: string, body?: unknown) => request<T>('DELETE', path, body),
  upload: <T>(path: string, formData: FormData) => uploadFormData<T>(path, formData),
  uploadFormData,
  uploadPut: <T>(path: string, formData: FormData) => uploadFormData<T>(path, formData, 'PUT'),
  downloadBlob,
}

export { fetchBlob as blob }
