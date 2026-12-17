// Dijalankan sekali sebelum test: login per profil yang dibutuhkan → .auth/<profil>.json
import fs from 'node:fs'
import { chromium, firefox, webkit } from '@playwright/test'
import { credentialsFor, launchOptions, loadConfig, loadEnvLocal } from './config.mjs'
import { statePath, uiLogin, writeStatus } from './auth.mjs'
import { readRun } from './run-context.mjs'

const ENGINES = { chromium, firefox, webkit }

export default async function globalSetup() {
  loadEnvLocal()
  const { cfg, profiles } = await readRun()
  fs.rmSync(cfg.authDirAbs, { recursive: true, force: true })
  const status = {}
  const todo = []
  for (const profile of profiles) {
    const c = credentialsFor(cfg, profile)
    if (!c.password) status[profile] = { ok: false, kind: 'nopass', reason: `password profil "${profile}" tidak diset (env ${c.passEnv} atau .env.local)` }
    else todo.push(c)
  }
  if (todo.length) {
    const browser = await ENGINES[cfg.browser].launch(launchOptions(cfg))
    try {
      for (const c of todo) {
        const ctx = await browser.newContext({
          baseURL: cfg.baseUrl, viewport: cfg.viewport, locale: cfg.locale,
          timezoneId: cfg.timezoneId, ignoreHTTPSErrors: cfg.ignoreHTTPSErrors,
        })
        const page = await ctx.newPage()
        try {
          await uiLogin(page, c.username, c.password, cfg.timeouts.navigation)
          fs.mkdirSync(cfg.authDirAbs, { recursive: true })
          await ctx.storageState({ path: statePath(cfg, c.profile) })
          status[c.profile] = { ok: true }
        } catch (e) {
          status[c.profile] = { ok: false, kind: 'loginfail', reason: `login ${c.username} gagal di ${cfg.baseUrl}: ${String(e.message).split('\n')[0]}` }
        } finally {
          await ctx.close()
        }
      }
    } finally {
      await browser.close()
    }
  }
  writeStatus(cfg, status)
}
