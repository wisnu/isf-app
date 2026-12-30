import type { GuideDef } from './types'

/**
 * Semua konten panduan: `src/app/guides/*.guide.ts` + `src/modules/<domain>/guides/*.guide.ts`,
 * masing-masing `export default { ... } satisfies GuideDef`; nama file = `<id>.guide.ts`.
 * Modul ini hanya diimpor dinamis oleh `registry.ts` → konten berada di chunk terpisah.
 */
const modules = import.meta.glob<GuideDef>(
  ['/src/app/guides/*.guide.ts', '/src/modules/*/guides/*.guide.ts'],
  { eager: true, import: 'default' },
)

export const CATALOG: GuideDef[] = Object.values(modules)
