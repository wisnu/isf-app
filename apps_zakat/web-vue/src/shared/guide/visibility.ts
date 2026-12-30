import type { GuideAudience, GuideDef, GuideStep } from './types'

/** Fungsi murni (tanpa DOM/Vue) — diuji di `tests/guide/guide.test.ts`. */

export interface GuideContext {
  menuActions: Record<string, string[]>
  isDesktop: boolean
}

export function audienceAllowed(
  audience: GuideAudience | undefined,
  fallbackMenuKey: string | undefined,
  menuActions: Record<string, string[]>,
): boolean {
  const key = audience?.menu_key ?? fallbackMenuKey
  if (!key) return true
  const actions = menuActions[key]
  if (!actions) return false
  if (!audience?.actions?.length) return true
  return audience.actions.some((a) => actions.includes(a))
}

/** Langkah yang boleh tampil untuk user & ukuran layar ini (belum memeriksa keberadaan elemen). */
export function eligibleSteps(def: GuideDef, ctx: GuideContext): GuideStep[] {
  if (!audienceAllowed(undefined, def.menu_key, ctx.menuActions)) return []
  return def.steps.filter((s) => {
    if (s.only === 'desktop' && !ctx.isDesktop) return false
    if (s.only === 'mobile' && ctx.isDesktop) return false
    return audienceAllowed(s.audience, def.menu_key, ctx.menuActions)
  })
}

/** Langkah yang benar-benar tampil: target harus ada & terlihat; langkah tanpa target selalu tampil. */
export function presentSteps(steps: GuideStep[], hasTarget: (target: string) => boolean): GuideStep[] {
  const out = steps.filter((s) => !s.target || hasTarget(s.target))
  // Tur yang tinggal kartu tengah (tanpa satu pun target) tidak berguna kecuali memang dirancang begitu.
  return steps.some((s) => s.target) && !out.some((s) => s.target) ? [] : out
}
