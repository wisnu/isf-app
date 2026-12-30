// Fixture `qa`: membuka page ter-autentikasi per profil + console guard otomatis.
import fs from 'node:fs'
import { test as base, expect } from '@playwright/test'
import { credentialsFor } from './config.mjs'
import { createGuard } from './console-guard.mjs'
import { readStatus, statePath } from './auth.mjs'
import { readRun } from './run-context.mjs'

const { cfg } = await readRun()

export const test = base.extend({
  qa: async ({ browser }, use, testInfo) => {
    const handles = []
    const make = async (storageState) => {
      // Konteks manual: video harus diaktifkan eksplisit (opsi `use.video` tidak berlaku di sini).
      const recordVideo = cfg.video === 'off' ? undefined : { dir: testInfo.outputPath('video') }
      const context = await browser.newContext({ storageState, recordVideo })
      // Matikan tawaran panduan (kartu pojok kanan bawah) agar tidak menutupi elemen yang diuji.
      await context.addInitScript(() => localStorage.setItem('isf-guide-offers', '0'))
      const page = await context.newPage()
      const guard = createGuard(page, { ignore: cfg.ignoreConsole })
      const h = { context, page, guard }
      handles.push(h)
      return h
    }
    const qa = {
      cfg,
      data: cfg.data ?? {},
      creds: (profile) => credentialsFor(cfg, profile),
      /** Sesi ter-login untuk profil (skip bila password tidak tersedia, gagal bila login gagal). */
      async open(profile) {
        const st = readStatus(cfg)[profile]
        if (!st) throw new Error(`profil "${profile}" tidak dideklarasikan di meta.user skenario`)
        if (!st.ok && st.kind === 'nopass') testInfo.skip(true, st.reason)
        if (!st.ok) throw new Error(st.reason)
        return make(statePath(cfg, profile))
      },
      /** Sesi tanpa login. */
      anonymous: () => make(undefined),
    }
    await use(qa)
    const problems = []
    if (testInfo.status === 'passed' || testInfo.status === undefined) {
      for (const h of handles) {
        try { h.guard.assertClean() } catch (e) { problems.push(e.message) }
      }
    }
    const failed = testInfo.status !== 'passed' && testInfo.status !== 'skipped' || problems.length > 0
    for (const h of handles) {
      const video = h.page.video()
      await h.context.close().catch(() => {}) // video baru final setelah context ditutup
      if (!video) continue
      const file = await video.path().catch(() => null)
      if (!file || !fs.existsSync(file)) continue
      if (cfg.video === 'always' || (cfg.video === 'on-failure' && failed)) {
        await testInfo.attach('video', { path: file, contentType: 'video/webm' })
      } else {
        fs.rmSync(file, { force: true })
      }
    }
    if (problems.length) throw new Error(problems.join('\n'))
  },
})
export { expect }
