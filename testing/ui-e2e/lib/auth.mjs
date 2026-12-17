// Login via UI + penyimpanan storageState per profil (.auth/, gitignored).
import fs from 'node:fs'
import path from 'node:path'

export const statePath = (cfg, profile) => path.join(cfg.authDirAbs, `${profile}.json`)
const statusFile = (cfg) => path.join(cfg.authDirAbs, '_status.json')

export function readStatus(cfg) {
  try { return JSON.parse(fs.readFileSync(statusFile(cfg), 'utf8')) } catch { return {} }
}
export function writeStatus(cfg, status) {
  fs.mkdirSync(cfg.authDirAbs, { recursive: true })
  fs.writeFileSync(statusFile(cfg), JSON.stringify(status, null, 2))
}

/** Isi form login & submit. Tidak menunggu hasil. */
export async function fillLogin(page, username, password) {
  await page.goto('/login')
  await page.getByLabel('Username').fill(username)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Masuk', exact: true }).click()
}

/** Login penuh: sukses bila URL meninggalkan /login dan chrome aplikasi tampil. */
export async function uiLogin(page, username, password, timeout = 30000) {
  await fillLogin(page, username, password)
  await page.waitForURL((u) => !u.pathname.startsWith('/login'), { timeout })
  await page.getByRole('navigation', { name: 'Modul aplikasi' }).waitFor({ timeout })
}
