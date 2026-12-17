// Mengumpulkan console error, pageerror, dan response HTTP 5xx pada satu page.
export function createGuard(page, { ignore = [] } = {}) {
  const patterns = ignore.map((p) => (p instanceof RegExp ? p : new RegExp(p, 'i')))
  const issues = []
  const push = (kind, text, url = '') => issues.push({ kind, text: String(text).slice(0, 300), url })

  page.on('console', (m) => {
    if (m.type() !== 'error') return
    const text = m.text()
    // 5xx sudah ditangkap lewat event response — hindari duplikat.
    if (/Failed to load resource/i.test(text) && /status of 5\d\d/.test(text)) return
    push('console', text, m.location().url)
  })
  page.on('pageerror', (e) => push('pageerror', e.message))
  page.on('response', (r) => {
    if (r.status() >= 500) push('http5xx', `${r.status()} ${r.request().method()}`, r.url())
  })

  const active = () => issues.filter((i) => !patterns.some((p) => p.test(`${i.text} ${i.url}`)))
  return {
    /** Abaikan pola tertentu (mis. 401 yang memang diharapkan pada login salah). */
    allow(pattern) { patterns.push(pattern instanceof RegExp ? pattern : new RegExp(pattern, 'i')) },
    issues: active,
    assertClean() {
      const found = active()
      if (!found.length) return
      const lines = found.map((i) => `  - [${i.kind}] ${i.text}${i.url ? ` (${i.url})` : ''}`)
      throw new Error(`Console/HTTP guard: ${found.length} masalah\n${lines.join('\n')}`)
    },
  }
}
