/**
 * Uji panduan di halaman (tanpa dependensi baru): `npm run test:guide`
 * — di-bundle esbuild (bawaan Vite) lalu dijalankan `node --test`. Dijalankan dari root web-vue.
 */
import assert from 'node:assert/strict'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'

import shell from '../../src/app/guides/shell.guide'
import authorization from '../../src/modules/finance/guides/finance-monitoring-authorization.guide'
import fundCollection from '../../src/modules/finance/guides/finance-transactions-fund-collection-create.guide'
import { isSeen, markSeen, emptyProgress, parseProgress, progressKey } from '../../src/shared/guide/progress'
import type { GuideDef } from '../../src/shared/guide/types'
import { audienceAllowed, eligibleSteps, presentSteps } from '../../src/shared/guide/visibility'

const ALL: GuideDef[] = [shell, authorization, fundCollection]

function walk(dir: string, ext: string, out: string[] = []): string[] {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name)
    if (statSync(p).isDirectory()) walk(p, ext, out)
    else if (p.endsWith(ext)) out.push(p)
  }
  return out
}

const vueFiles = walk('src', '.vue').map((p) => ({ p, s: readFileSync(p, 'utf8') }))
const guideFiles = walk('src', '.guide.ts')

// ── Konten ──────────────────────────────────────────────────────────────────

test('semua file *.guide.ts tercakup uji ini (tambahkan import bila ada panduan baru)', () => {
  assert.equal(guideFiles.length, ALL.length, guideFiles.join(', '))
})

test('id panduan unik dan id halaman = nama route yang ada', () => {
  const ids = ALL.map((g) => g.id)
  assert.equal(new Set(ids).size, ids.length)
  const routes = walk('src/modules', 'routes.ts').map((p) => readFileSync(p, 'utf8')).join('\n')
  for (const g of ALL) {
    if (g.id === 'shell') continue
    assert.ok(routes.includes(`name: '${g.id}'`), `route '${g.id}' tidak ditemukan`)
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
  for (const g of ALL) {
    for (const s of g.steps) {
      if (s.target) assert.ok(markers.has(s.target), `${g.id}: target '${s.target}' tanpa data-guide`)
    }
  }
})

test('setiap <HelpHint> merujuk hint yang ada', () => {
  const byId = new Map(ALL.map((g) => [g.id, g]))
  let count = 0
  for (const { p, s } of vueFiles) {
    for (const m of s.matchAll(/<HelpHint guide="([^"]+)" hint="([^"]+)"/g)) {
      count++
      assert.ok(byId.get(m[1])?.hints?.[m[2]], `${p}: hint ${m[1]}/${m[2]} tidak ada`)
    }
  }
  assert.ok(count > 0)
})

test('konten plain text dan tidak kosong', () => {
  for (const g of ALL) {
    assert.ok(g.steps.length > 0)
    for (const s of g.steps) {
      assert.ok(s.title.trim() && s.body.trim(), `${g.id}: langkah kosong`)
      assert.ok(!/<[a-z/][^>]*>/i.test(s.body), `${g.id}: body mengandung HTML`)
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
