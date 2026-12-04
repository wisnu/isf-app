export const API_PREFIX = '/api/distribution/realization-return'

export function formatAmount(n: number | null | undefined): string {
  if (n === null || n === undefined) return '-'
  return new Intl.NumberFormat('id-ID', { maximumFractionDigits: 2 }).format(n)
}
