export function formatIdr(n: number): string {
  return new Intl.NumberFormat('id-ID', {
    style: 'currency',
    currency: 'IDR',
    maximumFractionDigits: 0,
  }).format(n)
}

/** Rupiah ringkas untuk sumbu chart / label sempit: `Rp 2.5 M`, `-Rp 500 jt`, `Rp 12 rb`. */
export function formatIdrShort(n: number): string {
  const sign = n < 0 ? '-' : ''
  const a = Math.abs(n)
  if (a >= 1e9) return `${sign}Rp ${(a / 1e9).toFixed(1)} M`
  if (a >= 1e6) return `${sign}Rp ${(a / 1e6).toFixed(0)} jt`
  if (a >= 1e3) return `${sign}Rp ${(a / 1e3).toFixed(0)} rb`
  return `${sign}Rp ${a}`
}

export function formatDate(input: string | Date): string {
  const d = typeof input === 'string' ? new Date(input) : input
  return new Intl.DateTimeFormat('id-ID', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  }).format(d)
}

export function formatNumber(n: number): string {
  return new Intl.NumberFormat('id-ID').format(n)
}
