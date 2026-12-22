// Jalankan dari direktori mana pun: node tools/check-menu-coverage.mjs finance
import fs from 'node:fs'
import path from 'node:path'
import { ROOT } from '../lib/config.mjs'
import { pathToFileURL } from 'node:url'
import { discoverScenarios } from '../lib/scenarios.mjs'

const module = process.argv[2]
if (!module || !/^[a-z][a-z0-9-]*$/.test(module)) {
  console.error('Pemakaian: node tools/check-menu-coverage.mjs <modul>')
  process.exit(2)
}
const dir = path.resolve(ROOT, '../../apps_zakat/web-vue/src/modules', module)
const menu = fs.readFileSync(path.join(dir, 'menu.ts'), 'utf8')
const routes = fs.readFileSync(path.join(dir, 'routes.ts'), 'utf8')
const paths = [...menu.matchAll(/\bto:\s*['"]([^'"]+)['"]/g)].map((m) => m[1])
const creates = [...routes.matchAll(/\bpath:\s*['"]([^'"]+\/create)['"]/g)].map((m) => m[1]).filter((p) => paths.includes(p.slice(0, -7)))
const scenarios = (await discoverScenarios()).filter((s) => s.file === `${module}-menus.mjs` && s.meta.tags.includes(module))
const { menus } = await import(pathToFileURL(path.join(ROOT, 'scenarios', `${module}-menus.mjs`)).href)
const covered = new Set(menus.map((m) => m.path))
const missing = [...paths, ...creates].filter((p) => !covered.has(p))
if (!paths.length || missing.length || scenarios.length !== menus.length) {
  console.error(`Menu/route belum tercakup: ${missing.join(', ') || '(menu kosong)'}`)
  process.exitCode = 1
} else {
  console.log(`${module}: ${paths.length} menu + ${creates.length} route create tercakup (${scenarios.length} skenario).`)
}
