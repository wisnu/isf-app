// Mendaftarkan skenario terpilih sebagai test Playwright.
import { test, expect } from './fixtures.mjs'
import { readRun } from './run-context.mjs'
import { markScenario } from './db-changes.mjs'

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
    await markScenario(cfg, { id, title, phase: 'start' })
    await s.run({ qa, expect, test })
  })
}

// Jendela xid akhir skenario untuk laporan perubahan DB (lib/db-changes.mjs).
test.afterEach(async ({}, testInfo) => {
  const id = /^\[([^\]]+)\]/.exec(testInfo.title)?.[1]
  if (id) await markScenario(cfg, { id, title: testInfo.title.replace(/^\[[^\]]+\]\s*/, ''), phase: 'end', status: testInfo.status })
})
