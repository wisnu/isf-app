/** Akses DOM untuk target panduan (`data-guide="..."`). */

export function findTarget(target: string): HTMLElement | null {
  const el = document.querySelector<HTMLElement>(`[data-guide="${CSS.escape(target)}"]`)
  if (!el) return null
  const r = el.getBoundingClientRect()
  // Sidebar tertutup (lebar 0), elemen `hidden`/`display:none` → dianggap tidak ada.
  return r.width > 0 && r.height > 0 ? el : null
}

export function prefersReducedMotion(): boolean {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
}
