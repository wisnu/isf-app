/**
 * Uji panduan di halaman (tanpa dependensi baru): `npm run test:guide`
 * — di-bundle esbuild (bawaan Vite) lalu dijalankan `node --test`. Dijalankan dari root web-vue.
 */
import assert from 'node:assert/strict'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'

import { createRequire } from 'node:module'

import shell from '../../src/app/guides/shell.guide'
import authorization from '../../src/modules/finance/guides/finance-monitoring-authorization.guide'
import { isSeen, markSeen, emptyProgress, parseProgress, progressKey } from '../../src/shared/guide/progress'
import type { GuideDef } from '../../src/shared/guide/types'
import { audienceAllowed, eligibleSteps, presentSteps } from '../../src/shared/guide/visibility'
// @ts-expect-error — skrip .mjs tanpa deklarasi tipe
import { listRoutes } from './coverage.mjs'

function walk(dir: string, ext: string, out: string[] = []): string[] {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name)
    if (statSync(p).isDirectory()) walk(p, ext, out)
    else if (p.endsWith(ext)) out.push(p)
  }
  return out
}

// Semua *.guide.ts ditemukan otomatis: transpile (esbuild dari node_modules proyek) → import data URL.
// File panduan hanya boleh `import type` (terhapus saat transpile) sehingga mandiri.
const { transformSync } = createRequire(join(process.cwd(), 'package.json'))('esbuild') as typeof import('esbuild')
const guideFiles = walk('src', '.guide.ts')
const ALL: { file: string; def: GuideDef }[] = []
for (const file of guideFiles) {
  const { code } = transformSync(readFileSync(file, 'utf8'), { loader: 'ts', format: 'esm' })
  const mod = await import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}`)
  ALL.push({ file, def: mod.default as GuideDef })
}

assert.ok(ALL.length >= 3, 'katalog panduan tidak terbaca')
const vueFiles = walk('src', '.vue').map((p) => ({ p, s: readFileSync(p, 'utf8') }))
const routeNames = new Set<string>((listRoutes() as { name: string }[]).map((r) => r.name))
const menuKeys = new Set([...readFileSync('src/shared/constants/menu-keys.ts', 'utf8').matchAll(/^\s*'([a-z0-9_.-]+)',/gm)].map((m) => m[1]))
const ACTIONS = new Set(['view', 'tambah', 'edit', 'hapus', 'detail'])

// ── Konten (berlaku untuk setiap panduan) ──────────────────────────────────

test('nama file = <id>.guide.ts; id unik; id/alias = nama route yang ada; satu route satu panduan', () => {
  const claimed = new Map<string, string>()
  for (const { file, def } of ALL) {
    assert.ok(file.endsWith(`/${def.id}.guide.ts`), `${file}: nama file harus ${def.id}.guide.ts`)
    assert.ok(Number.isInteger(def.version) && def.version >= 1, `${def.id}: version`)
    for (const r of [def.id, ...(def.routes ?? [])]) {
      if (r !== 'shell') assert.ok(routeNames.has(r), `${def.id}: route '${r}' tidak ada`)
      assert.ok(!claimed.has(r), `route '${r}' diklaim ${claimed.get(r)} dan ${def.id}`)
      claimed.set(r, def.id)
    }
  }
})

test('menu_key & audience valid', () => {
  for (const { def } of ALL) {
    if (def.menu_key) assert.ok(menuKeys.has(def.menu_key), `${def.id}: menu_key '${def.menu_key}' tidak terdaftar`)
    for (const s of def.steps) {
      if (s.audience?.menu_key) assert.ok(menuKeys.has(s.audience.menu_key), `${def.id}: audience.menu_key`)
      for (const a of s.audience?.actions ?? []) assert.ok(ACTIONS.has(a), `${def.id}: aksi '${a}'`)
    }
  }
})

test('setiap target langkah punya elemen data-guide di salah satu .vue', () => {
  // data-guide="x" statis, atau :data-guide="cond ? 'x' : undefined" dinamis.
  const markers = new Set<string>()
  for (const { s } of vueFiles) {
    for (const m of s.matchAll(/data-guide="([^"]+)"/g)) {
      const quoted = [...m[1].matchAll(/'([^']+)'/g)].map((q) => q[1])
      for (const v of quoted.length ? quoted : [m[1]]) markers.add(v)
    }
  }
  for (const { def } of ALL) {
    for (const s of def.steps) {
      if (s.target) assert.ok(markers.has(s.target), `${def.id}: target '${s.target}' tanpa data-guide`)
    }
  }
})

test('setiap <HelpHint> merujuk hint yang ada', () => {
  const byId = new Map(ALL.map(({ def }) => [def.id, def]))
  for (const { p, s } of vueFiles) {
    for (const m of s.matchAll(/<HelpHint\s+guide="([^"]+)"\s+hint="([^"]+)"/g)) {
      assert.ok(byId.get(m[1])?.hints?.[m[2]], `${p}: hint ${m[1]}/${m[2]} tidak ada`)
    }
  }
})

test('konten plain text, tidak kosong, ringkas', () => {
  for (const { def } of ALL) {
    assert.ok(def.title.trim() && def.steps.length > 0 && def.steps.length <= 10, `${def.id}: 1–10 langkah`)
    const texts = [...def.steps, ...Object.values(def.hints ?? {})]
    for (const t of texts) {
      assert.ok(t.body.trim(), `${def.id}: body kosong`)
      assert.ok(t.body.length <= 500, `${def.id}: body > 500 karakter`)
      assert.ok(!/<[a-z/][^>]*>/i.test(t.body), `${def.id}: body mengandung HTML`)
    }
  }
})

// ── Visibilitas per hak menu & layar ────────────────────────────────────────

const AUTH_KEY = 'finance.monitoring.authorization'

test('audienceAllowed: tanpa menu → false; aksi disaring', () => {
  assert.equal(audienceAllowed(undefined, undefined, {}), true)
  assert.equal(audienceAllowed(undefined, AUTH_KEY, {}), false)
  assert.equal(audienceAllowed(undefined, AUTH_KEY, { [AUTH_KEY]: ['view'] }), true)
  assert.equal(audienceAllowed({ actions: ['edit'] }, AUTH_KEY, { [AUTH_KEY]: ['view'] }), false)
  assert.equal(audienceAllowed({ actions: ['edit'] }, AUTH_KEY, { [AUTH_KEY]: ['view', 'edit'] }), true)
})

test('Otorisasi: langkah centang hanya untuk approver (aksi edit)', () => {
  const viewer = eligibleSteps(authorization, { menuActions: { [AUTH_KEY]: ['view'] }, isDesktop: true })
  const approver = eligibleSteps(authorization, { menuActions: { [AUTH_KEY]: ['view', 'edit'] }, isDesktop: true })
  assert.ok(!viewer.some((s) => s.target === 'authorization.select'))
  assert.ok(approver.some((s) => s.target === 'authorization.select'))
  assert.equal(approver.length, viewer.length + 1)
  assert.deepEqual(eligibleSteps(authorization, { menuActions: {}, isDesktop: true }), [])
})

test('shell: langkah only=mobile disaring di desktop', () => {
  const desk = eligibleSteps(shell, { menuActions: {}, isDesktop: true })
  const mob = eligibleSteps(shell, { menuActions: {}, isDesktop: false })
  assert.ok(!desk.some((s) => s.target === 'shell.bottom-nav'))
  assert.ok(mob.some((s) => s.target === 'shell.bottom-nav'))
})

test('presentSteps: target hilang dilewati; tur tanpa satu target pun dibatalkan', () => {
  const steps = shell.steps
  const some = presentSteps(steps, (t) => t === 'shell.help')
  assert.deepEqual(some.map((s) => s.target), [undefined, 'shell.help'])
  assert.deepEqual(presentSteps(steps, () => false), [])
  assert.equal(presentSteps(steps, () => true).length, steps.length)
})

// ── Progres (localStorage) ──────────────────────────────────────────────────

test('progres: kunci per tenant+user, versi naik → ditawarkan lagi, data rusak aman', () => {
  assert.equal(progressKey('LAZ', 'rais'), 'isf-guide:LAZ:RAIS')
  const p = markSeen(emptyProgress(), { id: 'shell', version: 1 }, 'done', '2026-12-30')
  assert.equal(isSeen(p, { id: 'shell', version: 1 }), true)
  assert.equal(isSeen(p, { id: 'shell', version: 2 }), false)
  assert.equal(isSeen(p, { id: 'other', version: 1 }), false)
  assert.deepEqual(parseProgress(JSON.stringify(p)), p)
  assert.deepEqual(parseProgress('{rusak'), emptyProgress())
  assert.deepEqual(parseProgress('{"v":9}'), emptyProgress())
  assert.deepEqual(parseProgress(null), emptyProgress())
})
