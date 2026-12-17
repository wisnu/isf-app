// Mendaftarkan skenario terpilih sebagai test Playwright.
import { test, expect } from './fixtures.mjs'
import { readRun } from './run-context.mjs'

const { cfg, selected } = await readRun()

// Skenario yang logout/login ulang (meta.endsSession) dijalankan terakhir: sesi server untuk user itu
// bisa dibatalkan, sehingga storageState milik skenario lain jadi kedaluwarsa.
const ordered = [...selected].sort((a, b) => Number(!!a.meta.endsSession) - Number(!!b.meta.endsSession))

for (const s of ordered) {
  const { id, title, tags } = s.meta
  test(`[${id}] ${title}`, { tag: tags.map((t) => `@${t}`) }, async ({ qa }) => {
    if (tags.includes('write')) {
      test.skip(!cfg.allowWrite, 'skenario menulis data — jalankan dengan --allow-write')
    }
    await s.run({ qa, expect, test })
  })
}
