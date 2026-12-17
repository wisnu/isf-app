// Ringkasan terminal: PASS/FAIL/SKIP per skenario + durasi. Tanpa dependency.
const tty = process.stdout.isTTY && !process.env.NO_COLOR
const c = (code, s) => (tty ? `\x1b[${code}m${s}\x1b[0m` : s)

export default class SummaryReporter {
  constructor() { this.results = new Map() }
  printsToStdio() { return false }
  onTestEnd(test, result) { this.results.set(test.id, { test, result }) } // attempt terakhir menang
  onEnd() {
    const rows = [...this.results.values()]
    if (!rows.length) { console.log('\nTidak ada skenario yang dijalankan.'); return }
    const counts = { pass: 0, fail: 0, skip: 0 }
    console.log('\n' + c(1, '=== Ringkasan QA browser ==='))
    for (const { test, result } of rows) {
      const dur = `${(result.duration / 1000).toFixed(1)}s`
      let tag
      if (result.status === 'skipped') { counts.skip++; tag = c(33, 'SKIP') }
      else if (result.status === 'passed') { counts.pass++; tag = c(32, 'PASS') }
      else { counts.fail++; tag = c(31, 'FAIL') }
      console.log(`  ${tag}  ${test.title.padEnd(62)} ${dur}`)
      if (result.status === 'skipped') {
        const why = test.annotations.find((a) => a.type === 'skip')?.description
        if (why) console.log(`        ↳ ${why}`)
      } else if (result.status !== 'passed') {
        const msg = (result.error?.message ?? result.status).replace(/\x1b\[[0-9;]*m/g, '').split('\n').slice(0, 6)
        for (const l of msg) console.log(`        ${l}`)
      }
    }
    console.log(`\n  ${c(32, `${counts.pass} PASS`)} · ${c(31, `${counts.fail} FAIL`)} · ${c(33, `${counts.skip} SKIP`)}`)
  }
}
