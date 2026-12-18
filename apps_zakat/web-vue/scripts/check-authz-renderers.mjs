#!/usr/bin/env node
// Pengaman: setiap entity_type yang punya dispatcher otorisasi (register_dispatcher di api-python)
// wajib punya renderer di PAYLOAD_RENDERERS (payload/index.ts). Exit 1 + daftar bila ada yang belum.
// Jalankan: node scripts/check-authz-renderers.mjs   (dari apps_zakat/web-vue)
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const SERVICE = resolve(here, '../../api-python/app/modules/finance/monitoring/authorization/service.py')
const INDEX = resolve(here, '../src/modules/finance/components/authorization/payload/index.ts')

// Entity tanpa renderer yang disengaja (belum ada dispatcher/UI input); tampilan lama di drawer dipertahankan.
const ALLOWLIST = new Set(['coa', 'kas'])

const strip = (src, re) => src.replace(re, '')
const service = strip(readFileSync(SERVICE, 'utf8'), /^\s*#.*$/gm) // abaikan baris komentar
const index = readFileSync(INDEX, 'utf8')

// register_dispatcher('x', ...) atau register_dispatcher(\n 'x', ...)
const dispatchers = new Set(
  [...service.matchAll(/register_dispatcher\(\s*['"]([a-z0-9_]+)['"]/g)].map((m) => m[1]),
)

// Isi objek PAYLOAD_RENDERERS: baris `key: Komponen,`
const body = index.match(/PAYLOAD_RENDERERS[^=]*=\s*\{([\s\S]*?)\n\}/)
if (!body) { console.error('PAYLOAD_RENDERERS tidak ditemukan di index.ts'); process.exit(2) }
const renderers = new Set(
  [...strip(body[1], /^\s*\/\/.*$/gm).matchAll(/^\s*['"]?([a-z0-9_]+)['"]?\s*:\s*\w+/gm)].map((m) => m[1]),
)

const missing = [...dispatchers].filter((e) => !renderers.has(e) && !ALLOWLIST.has(e)).sort()
const orphan = [...renderers].filter((e) => !dispatchers.has(e)).sort()

console.log(`dispatcher: ${dispatchers.size}, renderer: ${renderers.size}, allowlist: ${[...ALLOWLIST].join(', ')}`)
if (orphan.length) console.log(`info: renderer tanpa dispatcher terdaftar (mis. didaftarkan di modul lain): ${orphan.join(', ')}`)
if (missing.length) {
  console.error(`GAGAL — entity belum punya renderer di PAYLOAD_RENDERERS:\n  - ${missing.join('\n  - ')}`)
  process.exit(1)
}
console.log('OK — semua entity ber-dispatcher punya renderer.')
