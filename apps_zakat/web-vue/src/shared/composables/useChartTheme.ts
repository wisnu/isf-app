import { computed, type ComputedRef } from 'vue'

import { useThemeStore } from '@/app/stores/theme.store'

export interface ChartTheme {
  /** Palet kategorikal `--color-chart-1..8` (urutan tetap — seri ke-n selalu warna ke-n). */
  palette: string[]
  /** Teks legend & tick sumbu. */
  text: string
  /** Garis grid. */
  grid: string
  /** Warna `palette[i]` dengan alpha (0–1), untuk area fill. */
  alpha: (color: string, a: number) => string
}

function cssVar(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

function withAlpha(color: string, a: number): string {
  const hex = color.replace('#', '')
  if (!/^[0-9a-f]{6}$/i.test(hex)) return color
  const n = Math.round(Math.min(1, Math.max(0, a)) * 255)
  return `#${hex}${n.toString(16).padStart(2, '0')}`
}

/**
 * Warna Chart.js dari token tema di styles.css. Canvas tidak bisa memakai class Tailwind,
 * jadi warna dibaca dari CSS variable dan dihitung ulang saat tema light/dark berganti.
 */
export function useChartTheme(): ComputedRef<ChartTheme> {
  const theme = useThemeStore()
  return computed(() => {
    void theme.mode // dependensi reaktif: hitung ulang saat tema berganti
    return {
      palette: Array.from({ length: 8 }, (_, i) => cssVar(`--color-chart-${i + 1}`)),
      text: cssVar('--color-muted'),
      grid: withAlpha(cssVar('--color-border'), 0.9),
      alpha: withAlpha,
    }
  })
}
