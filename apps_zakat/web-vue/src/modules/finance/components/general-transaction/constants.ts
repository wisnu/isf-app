export const FUND_ENTITY_ALL = [
  { value: 1, label: 'Zakat' },
  { value: 2, label: 'Infaq' },
  { value: 3, label: 'Wakaf' },
  { value: 4, label: 'Amil' },
  { value: 5, label: 'Non-halal' },
]
export const FUND_ENTITY_PENGHIMPUNAN = FUND_ENTITY_ALL.filter(o => o.value <= 3)

export const ASHNAF_OPTIONS = [
  { value: 'F', label: 'Fakir' },
  { value: 'M', label: 'Miskin' },
  { value: 'U', label: 'Mualaf' },
  { value: 'H', label: 'Riqab' },
  { value: 'G', label: 'Gharimin' },
  { value: 'S', label: 'Fisabilillah' },
  { value: 'I', label: 'Ibnu Sabil' },
  { value: 'A', label: 'Amil' },
]

export const VALUTA_OPTIONS = [
  { value: 'IDR', label: 'IDR — Rupiah' },
  { value: 'USD', label: 'USD — Dolar Amerika' },
  { value: 'EUR', label: 'EUR — Euro' },
  { value: 'MYR', label: 'MYR — Ringgit Malaysia' },
  { value: 'SGD', label: 'SGD — Dolar Singapura' },
  { value: 'SAR', label: 'SAR — Riyal Arab Saudi' },
]

export const ITEM_LABELS: Record<string, string> = {
  G: 'GL Accounting',
  B: 'Kas/Bank',
  C: 'Penghimpunan',
  D: 'Penyaluran',
}
export const ITEM_BADGES: Record<string, string> = {
  G: 'bg-blue-100 dark:bg-blue-500/20 text-blue-700 dark:text-blue-300',
  B: 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300',
  C: 'bg-violet-100 dark:bg-violet-500/20 text-violet-700 dark:text-violet-300',
  D: 'bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300',
}
