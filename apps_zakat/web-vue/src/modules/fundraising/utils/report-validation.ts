// Validasi filter laporan penghimpunan (sisi klien; server tetap memvalidasi ulang).

const MS_PER_DAY = 86_400_000

function parseIso(v: string): number | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(v)) return null
  const t = Date.parse(`${v}T00:00:00Z`)
  return Number.isNaN(t) ? null : t
}

/** Mengembalikan pesan error (Indonesia) atau null bila valid. */
export function validateDateRange(
  from: string | null,
  to: string | null,
  maxDays?: number,
): string | null {
  if (!from || !to) return 'Tanggal dari dan sampai wajib diisi'
  const a = parseIso(from)
  const b = parseIso(to)
  if (a === null || b === null) return 'Format tanggal tidak valid'
  if (a > b) return 'Tanggal dari tidak boleh melebihi tanggal sampai'
  if (maxDays !== undefined && (b - a) / MS_PER_DAY + 1 > maxDays) {
    return `Rentang tanggal maksimal ${maxDays} hari`
  }
  return null
}

/** Pasangan tanggal opsional: kosong semua = valid; terisi satu = error. */
export function validateOptionalDateRange(from: string | null, to: string | null): string | null {
  if (!from && !to) return null
  return validateDateRange(from, to)
}

export function validateYear(year: number | string | null): string | null {
  const y = Number(year)
  if (year === null || year === '' || !Number.isInteger(y)) return 'Tahun wajib diisi'
  if (y < 2000 || y > 2100) return 'Tahun harus antara 2000 dan 2100'
  return null
}

export const MAX_RANGE_DAYS = 366
