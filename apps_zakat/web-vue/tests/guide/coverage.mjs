#!/usr/bin/env node
// Cakupan panduan per route: `npm run guide:coverage [-- <prefix-nama-route>]`.
// Mencetak route yang belum punya panduan (id atau `routes` alias di *.guide.ts).
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'

const SKIP = new Set(['login', 'no-tenant'])
const prefix = process.argv[2] ?? ''

function walk(dir, test, out = []) {
  for (const n of readdirSync(dir)) {
    const p = join(dir, n)
    if (statSync(p).isDirectory()) walk(p, test, out)
    else if (test(p)) out.push(p)
  }
  return out
}

/** Route bernama yang punya komponen (bukan redirect). */
export function listRoutes() {
  const files = [...walk('src/modules', (p) => p.endsWith('routes.ts')), 'src/router/index.ts']
  const routes = []
  for (const f of files) {
    const s = readFileSync(f, 'utf8')
    // Pecah per objek route: setiap `path:` memulai blok baru.
    for (const block of s.split(/(?=\bpath:\s*')/)) {
      const name = block.match(/\bname:\s*'([^']+)'/)?.[1]
      const path = block.match(/\bpath:\s*'([^']+)'/)?.[1]
      const comp = block.match(/import\('([^']+)'\)/)?.[1]
      if (!name || !comp || SKIP.has(name)) continue
      routes.push({ name, path, component: comp, file: f })
    }
  }
  return routes
}

export function coveredNames() {
  const names = new Set()
  for (const f of walk('src', (p) => p.endsWith('.guide.ts'))) {
    const s = readFileSync(f, 'utf8')
    const id = s.match(/\bid:\s*'([^']+)'/)?.[1]
    if (id) names.add(id)
    const alias = s.match(/\broutes:\s*\[([^\]]*)\]/)?.[1] ?? ''
    for (const m of alias.matchAll(/'([^']+)'/g)) names.add(m[1])
  }
  return names
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const covered = coveredNames()
  const all = listRoutes().filter((r) => r.name.startsWith(prefix))
  const missing = all.filter((r) => !covered.has(r.name))
  for (const r of missing) console.log(`${r.name}\t${r.path}\t${r.component}`)
  console.log(`\n${all.length - missing.length}/${all.length} route punya panduan${prefix ? ` (prefix '${prefix}')` : ''}; ${missing.length} belum.`)
}
