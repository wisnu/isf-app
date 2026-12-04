/**
 * Validasi target redirect pasca-login (cegah open redirect).
 * Hanya menerima path internal: berawalan "/", bukan "//", tanpa "\"
 * dan tanpa karakter kontrol. Array (query berulang) → elemen pertama.
 */
const MAX_LEN = 2048

export function safeRedirect(raw: unknown, fallback = '/'): string {
  const value = Array.isArray(raw) ? raw[0] : raw
  if (typeof value !== 'string') return fallback
  if (value.length === 0 || value.length > MAX_LEN) return fallback
  if (!value.startsWith('/') || value.startsWith('//')) return fallback
  if (value.includes('\\')) return fallback
  // eslint-disable-next-line no-control-regex
  if (/[\u0000-\u001f\u007f]/.test(value)) return fallback
  return value
}
