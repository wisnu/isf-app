// Format tanggal ISO 'YYYY-MM-DD' → tampilan 'DD-MM-YYYY'.
export function dmy(v?: string | null): string {
  if (!v) return ''
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(v)
  return m ? `${m[3]}-${m[2]}-${m[1]}` : v
}

// Format datetime ISO → tampilan 'DD-MM-YYYY HH:MM'. Konversi ke waktu lokal.
export function dmyt(v?: string | null): string {
  if (!v) return ''
  const d = new Date(v)
  if (isNaN(d.getTime())) return dmy(v)
  const dd = String(d.getDate()).padStart(2, '0')
  const mm = String(d.getMonth() + 1).padStart(2, '0')
  const yyyy = d.getFullYear()
  const hh = String(d.getHours()).padStart(2, '0')
  const min = String(d.getMinutes()).padStart(2, '0')
  return `${dd}-${mm}-${yyyy} ${hh}:${min}`
}

// Date → 'YYYY-MM-DD' berdasarkan tanggal KALENDER LOKAL (bukan UTC).
// Jangan pakai `d.toISOString().slice(0, 10)` untuk tanggal kalender: di WIB (UTC+7)
// antara 00:00–06:59 hasilnya mundur satu hari.
export function toIsoDate(d: Date): string {
  const yyyy = d.getFullYear()
  const mm = String(d.getMonth() + 1).padStart(2, '0')
  const dd = String(d.getDate()).padStart(2, '0')
  return `${yyyy}-${mm}-${dd}`
}

// Tanggal hari ini (lokal) dalam format ISO 'YYYY-MM-DD'.
export function todayIso(): string {
  return toIsoDate(new Date())
}

export interface DatePeriod {
  date_from: string
  date_to: string
}

// Periode default filter list: `months` bulan kalender ke belakang s.d. hari ini (lokal, ISO).
// Hari di-clamp ke akhir bulan target: 31-08 → 30-06 (months=2), 30-04-2028 → 29-02-2028.
// `now` hanya untuk pengujian.
export function defaultPeriod({ months = 2, now = new Date() }: { months?: number; now?: Date } = {}): DatePeriod {
  const start = new Date(now.getFullYear(), now.getMonth() - months, 1)
  const lastDay = new Date(start.getFullYear(), start.getMonth() + 1, 0).getDate()
  start.setDate(Math.min(now.getDate(), lastDay))
  return { date_from: toIsoDate(start), date_to: toIsoDate(now) }
}

const MONTH_SHORT_ID = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des']

// Tampilan ringkas 'DD Mmm YYYY' (mis. '04 Des 2026') — hanya untuk label informatif
// seperti tanggal di header; tabel/form tetap memakai dmy().
export function dmyShort(d: Date = new Date()): string {
  return `${String(d.getDate()).padStart(2, '0')} ${MONTH_SHORT_ID[d.getMonth()]} ${d.getFullYear()}`
}
