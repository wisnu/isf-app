import type { GuideDef } from './types'

/**
 * Semua konten panduan: `src/app/guides/*.guide.ts` + `src/modules/<domain>/guides/*.guide.ts`,
 * masing-masing `export default { ... } satisfies GuideDef`. id = nama route (atau `shell`).
 */
const modules = import.meta.glob<GuideDef>(
  ['/src/app/guides/*.guide.ts', '/src/modules/*/guides/*.guide.ts'],
  { eager: true, import: 'default' },
)

export const GUIDES: ReadonlyMap<string, GuideDef> = new Map(
  Object.values(modules).map((def) => [def.id, def]),
)

export const SHELL_GUIDE_ID = 'shell'

export function getGuide(id: string | null | undefined): GuideDef | undefined {
  return id ? GUIDES.get(id) : undefined
}
