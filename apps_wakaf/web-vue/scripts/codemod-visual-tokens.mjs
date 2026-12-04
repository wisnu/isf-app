#!/usr/bin/env node
// Codemod: kelas warna abu-abu mentah (zinc/slate/gray/neutral/stone, bg-white) dan ukuran
// teks arbitrer (text-[Npx]) → token tema di src/styles.css.
//
// Idempoten: aman dijalankan ulang (mis. setelah merge branch lain).
//   node scripts/codemod-visual-tokens.mjs          → tulis perubahan
//   node scripts/codemod-visual-tokens.mjs --check  → exit 1 bila masih ada yang perlu diubah
//   node scripts/codemod-visual-tokens.mjs <file...> → hanya file tertentu
//
// Sumber keputusan: docs/todos/2026-12-04-004-frontend-design-audit/analysis.md (D1, D3).
import { readFileSync, writeFileSync, readdirSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = fileURLToPath(new URL('../src', import.meta.url))
const CHECK = process.argv.includes('--check')

const NEUTRAL = '(?:zinc|slate|gray|neutral|stone)'

// Skala terang (tanpa dark:) dan skala gelap (dengan dark:) — kelas dark: lama ditulis
// dengan angka terbalik (dark:text-zinc-400 = "muted di mode gelap").
const LIGHT = {
  text: { 900: 'foreground', 800: 'foreground', 700: 'foreground', 600: 'secondary', 500: 'muted', 400: 'subtle', 300: 'subtle' },
  bg: { 50: 'surface-muted', 100: 'surface-muted' },
  line: { 50: 'border', 100: 'border', 200: 'border', 300: 'border-strong', 400: 'border-strong' },
}
const DARK = {
  text: { 50: 'foreground', 100: 'foreground', 200: 'foreground', 300: 'secondary', 400: 'muted', 500: 'subtle', 600: 'subtle' },
  bg: { 950: 'surface', 900: 'surface', 800: 'surface-muted', 700: 'surface-muted' },
  line: { 800: 'border', 700: 'border', 600: 'border-strong', 500: 'border-strong' },
}
const GROUP = { text: 'text', bg: 'bg', border: 'line', divide: 'line', ring: 'line', outline: 'line' }

const B = String.raw`(?<=^|[\s"'\`{(\[,])`
const E = String.raw`(?=$|[\s"'\`}),\]])`
const COLOR_RE = new RegExp(
  `${B}((?:[a-z0-9-]+:)*)(text|bg|border|divide|ring|outline)(-(?:x|y|t|b|l|r|s|e))?-${NEUTRAL}-(\\d{2,3})(/\\d+)?${E}`,
  'g',
)
const OLD_PLACEHOLDER_RE = new RegExp(`${B}placeholder-${NEUTRAL}-(\\d{2,3})${E}`, 'g')
const BG_WHITE_RE = new RegExp(`${B}((?:[a-z0-9-]+:)*)bg-white${E}`, 'g')
// ≤10.5px → 2xs (11px, minimum), 11–12.5px → xs (12px), 17px → lg; ukuran lain dibiarkan
function textPx(px) {
  const n = Number(px)
  if (n <= 10.5) return '2xs'
  if (n <= 12.5) return 'xs'
  if (n === 17 || n === 18) return 'lg'
  return null
}
const TEXT_PX_RE = new RegExp(`${B}((?:[a-z0-9-]+:)*)text-\\[(\\d+(?:\\.\\d+)?)px\\]${E}`, 'g')

function mapColors(src) {
  return src
    .replace(COLOR_RE, (m, prefix, prop, side = '', shade, alpha = '') => {
      const isDark = prefix.split(':').includes('dark')
      const token = (isDark ? DARK : LIGHT)[GROUP[prop]][shade]
      return token ? `${prefix}${prop}${side}-${token}${alpha}` : m
    })
    .replace(OLD_PLACEHOLDER_RE, (m, shade) => {
      const token = LIGHT.text[shade]
      return token ? `placeholder:text-${token}` : m
    })
    .replace(BG_WHITE_RE, (m, prefix) => (prefix.split(':').includes('dark') ? m : `${prefix}bg-surface`))
    .replace(TEXT_PX_RE, (m, prefix, px) => (textPx(px) ? `${prefix}text-${textPx(px)}` : m))
}

// Buang `dark:X` bila `X` (token tema, sudah adaptif) ada di daftar kelas yang sama,
// plus duplikat persis token tema. Konteks: lihat forEachClassContext.
const TOKEN_NAMES = /-(foreground|secondary|muted|subtle|surface|surface-muted|border|border-strong|background)(\/\d+)?$/
function dedupeClassList(s) {
  const parts = s.split(/(\s+)/)
  const tokens = new Set(parts.filter((p) => p.trim()))
  const seen = new Set()
  const out = []
  for (let i = 0; i < parts.length; i++) {
    const p = parts[i]
    if (!p.trim()) { out.push(p); continue }
    const base = p.replace(/(^|:)dark:/, '$1')
    const isThemeToken = TOKEN_NAMES.test(p) && /^[a-z0-9:-]+(\/\d+)?$/.test(p)
    const redundantDark = isThemeToken && base !== p && tokens.has(base)
    // hanya token tema yang boleh dibuang — teks biasa ("data data") tidak disentuh
    if (redundantDark || (isThemeToken && seen.has(p))) {
      if (out.length && !out[out.length - 1].trim()) out.pop()
      continue
    }
    seen.add(p)
    out.push(p)
  }
  return out.join('')
}
// Konteks daftar kelas yang PASTI benar: nilai `class="..."`, segmen '...' di dalam
// `:class="..."`, dan string '...' satu baris (script / cva). Sengaja TIDAK memasangkan
// "..." di seluruh file: tanda kutip di teks template (klik "Tampilkan") menggeser
// pasangan dan mencampur kelas beberapa elemen.
const CONTEXT_RE = /(?<![:\w-])class="([^"]*)"|:class="([^"]*)"|'([^'\n]*)'|`([^`\n]*)`/g
function forEachClassContext(src, fn) {
  return src.replace(CONTEXT_RE, (m, cls, bound, sq, bt) => {
    if (cls !== undefined) return m.replace(`"${cls}"`, `"${fn(cls)}"`)
    if (bound !== undefined) return `:class="${bound.replace(/'([^'\n]*)'/g, (_, x) => `'${fn(x)}'`)}"`
    if (sq !== undefined) return `'${fn(sq)}'`
    return bt.includes('${') ? m : `\`${fn(bt)}\``
  })
}
function dedupe(src) {
  return forEachClassContext(src, dedupeClassList)
}

// Langkah 2 — tint warna (badge, alert, item aktif) tanpa varian dark: tambahkan pasangan
// dark-nya, hanya bila daftar kelas itu belum punya `dark:` untuk properti yang sama.
const HUE = '(?:red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose)'
const TINT_RE = new RegExp(String.raw`(?<=^|\s)((?:hover:|group-hover:|focus:)?)(bg|text|border)-(${HUE})-(\d{2,3})(?=$|\s)`, 'g')
function darkTint(prop, hue, shade) {
  const n = Number(shade)
  if (prop === 'bg' && (n === 50 || n === 100)) return `bg-${hue}-500/${n === 50 ? 15 : 20}`
  if (prop === 'text' && n >= 600) return `text-${hue}-${n === 600 ? 400 : 300}`
  if (prop === 'border' && n >= 100 && n <= 300) return `border-${hue}-500/30`
  return null
}
function darkTintList(s) {
  const has = (prop) => new RegExp(String.raw`(^|\s)dark:(?:[a-z-]+:)*${prop}-`).test(s)
  const skip = { bg: has('bg'), text: has('text'), border: has('border') }
  return s.replace(TINT_RE, (m, prefix, prop, hue, shade) => {
    if (skip[prop]) return m
    const d = darkTint(prop, hue, shade)
    return d ? `${m} dark:${prefix}${d}` : m
  })
}
function addDarkTints(src) {
  return forEachClassContext(src, darkTintList)
}

function walk(dir, acc = []) {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name)
    if (statSync(p).isDirectory()) walk(p, acc)
    else if (/\.(vue|ts)$/.test(name) && !name.endsWith('.d.ts')) acc.push(p)
  }
  return acc
}

let changed = 0
// argumen file opsional (mis. dokumen skill .md); default: seluruh src/
const FILES = process.argv.slice(2).filter((a) => !a.startsWith('--'))
for (const file of FILES.length ? FILES : walk(ROOT)) {
  const before = readFileSync(file, 'utf8')
  const mapped = mapColors(before)
  // dedupe hanya bila ada pemetaan, agar file yang sudah bersih tidak diubah-ubah
  const after = addDarkTints(mapped === before ? before : dedupe(mapped))
  if (after !== before) {
    changed++
    if (CHECK) console.log(`perlu diubah: ${relative(ROOT, file)}`)
    else writeFileSync(file, after)
  }
}
console.log(`${CHECK ? 'cek' : 'diubah'}: ${changed} file`)
if (CHECK && changed) process.exit(1)
