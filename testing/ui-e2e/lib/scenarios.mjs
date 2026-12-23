// Discovery & seleksi skenario dari folder scenarios/ (file yang berawalan "_" diabaikan).
import fs from 'node:fs'
import path from 'node:path'
import { pathToFileURL } from 'node:url'
import { ROOT } from './config.mjs'

const DIR = path.join(ROOT, 'scenarios')

export async function discoverScenarios() {
  const files = fs.readdirSync(DIR).filter((f) => f.endsWith('.mjs') && !f.startsWith('_')).sort()
  const out = []
  for (const f of files) {
    const mod = await import(pathToFileURL(path.join(DIR, f)).href)
    const entries = mod.scenarios === undefined ? [mod] : mod.scenarios
    if (!Array.isArray(entries)) throw new Error(`scenarios/${f}: scenarios harus berupa array`)
    for (const entry of entries) {
      const m = entry?.meta
      if (!m?.id || !m.title || !Array.isArray(m.tags) || typeof entry.run !== 'function') {
        throw new Error(`scenarios/${f}: wajib mengekspor meta {id,title,tags,user,description} dan fungsi run()`)
      }
      const users = [m.user].flat().filter(Boolean)
      out.push({ file: f, meta: { ...m, users }, run: entry.run })
    }
  }
  const ids = out.map((s) => s.meta.id)
  const dup = ids.find((id, i) => ids.indexOf(id) !== i)
  if (dup) throw new Error(`id skenario ganda: ${dup}`)
  return out
}

/** Union dari --all, --scenario, --tag. Mengembalikan {selected, unknown}. */
export function selectScenarios(all, { all: everything, scenario = [], tag = [] }) {
  if (everything) return { selected: all, unknown: [] }
  const unknown = []
  for (const id of scenario) if (!all.some((s) => s.meta.id === id)) unknown.push(`skenario "${id}"`)
  for (const t of tag) if (!all.some((s) => s.meta.tags.includes(t))) unknown.push(`tag "${t}"`)
  const selected = all.filter((s) => scenario.includes(s.meta.id) || s.meta.tags.some((t) => tag.includes(t)))
  return { selected, unknown }
}

export function formatList(all) {
  const w = Math.max(...all.map((s) => s.meta.id.length)) + 2
  return all.map((s) =>
    `  ${s.meta.id.padEnd(w)}[${s.meta.tags.join(', ')}]  user: ${s.meta.users.join('+') || '-'}\n  ${' '.repeat(w)}${s.meta.title} — ${s.meta.description}`,
  ).join('\n')
}
