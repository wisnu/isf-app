import type { GuideDef, GuideProgress, GuideState } from './types'

/** Status "sudah dilihat" per user + tenant (PC cabang sering dipakai bergantian). */
export function progressKey(tenantId: string, username: string): string {
  return `isf-guide:${tenantId}:${username.toUpperCase()}`
}

/** Saklar perangkat untuk tawaran otomatis ('0' = mati). Juga dipakai ui-e2e agar tawaran tidak menghalangi. */
export const OFFERS_KEY = 'isf-guide-offers'

export function emptyProgress(): GuideProgress {
  return { v: 1, seen: {} }
}

export function parseProgress(raw: string | null): GuideProgress {
  if (!raw) return emptyProgress()
  try {
    const p = JSON.parse(raw) as Partial<GuideProgress>
    if (p && p.v === 1 && p.seen && typeof p.seen === 'object') return { v: 1, seen: p.seen }
  } catch { /* data rusak → mulai bersih */ }
  return emptyProgress()
}

export function isSeen(progress: GuideProgress, def: Pick<GuideDef, 'id' | 'version'>): boolean {
  const s = progress.seen[def.id]
  return Boolean(s && s.version >= def.version)
}

export function markSeen(
  progress: GuideProgress, def: Pick<GuideDef, 'id' | 'version'>, state: GuideState, today: string,
): GuideProgress {
  return { v: 1, seen: { ...progress.seen, [def.id]: { version: def.version, state, at: today } } }
}
