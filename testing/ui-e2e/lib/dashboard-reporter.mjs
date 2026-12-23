// Dashboard HTML mandiri: data dan tampilan dalam satu file, artefak relatif.
import fs from 'node:fs'
import path from 'node:path'

const clean = (text) => String(text ?? '').replace(/\x1b\[[0-9;]*m/g, '')
const status = (value) => value === 'passed' ? 'PASS' : value === 'skipped' ? 'SKIP' : 'FAIL'

function collectSteps(steps, depth = 0) {
  return steps.flatMap((step) => {
    const isStep = step.category === 'test.step'
    const skip = step.annotations?.find((a) => a.type === 'skip')
    const row = {
      title: step.title, depth, duration: step.duration,
      status: skip ? 'SKIP' : step.error ? 'FAIL' : 'PASS',
      error: clean(step.error?.message ?? skip?.description),
    }
    return [...(isStep ? [row] : []), ...collectSteps(step.steps ?? [], depth + Number(isStep))]
  })
}

export default class DashboardReporter {
  constructor({ outputDir, baseUrl, browser, headed }) {
    this.dir = path.join(outputDir, 'dashboard')
    this.info = { baseUrl, browser, mode: headed ? 'headed' : 'headless' }
    this.results = new Map()
    this.errors = []
  }

  printsToStdio() { return false }
  onTestEnd(test, result) { this.results.set(test.id, { test, result }) }
  onError(error) { this.errors.push(clean(error.message ?? error.stack)) }

  onEnd(run) {
    const assets = path.join(this.dir, 'assets')
    fs.rmSync(assets, { recursive: true, force: true })
    fs.mkdirSync(assets, { recursive: true })
    let assetId = 0
    const rows = [...this.results.values()].map(({ test, result }) => {
      const annotations = [...(result.annotations ?? []), ...test.annotations]
      const annotation = (type) => annotations.find((a) => a.type === type)?.description
      const attachments = []
      for (const a of result.attachments) {
        const type = a.contentType.startsWith('image/') ? 'image'
          : a.contentType.startsWith('video/') ? 'video'
          : a.name === 'trace' ? 'trace' : null
        if (!type || (!a.path && !a.body)) continue
        const ext = path.extname(a.path ?? '') || ({
          'image/png': '.png', 'image/jpeg': '.jpg', 'video/webm': '.webm', 'video/mp4': '.mp4',
        }[a.contentType] ?? (type === 'trace' ? '.zip' : ''))
        const name = String(++assetId) + ext
        const dest = path.join(assets, name)
        if (a.path && fs.existsSync(a.path)) fs.copyFileSync(a.path, dest)
        else if (a.body) fs.writeFileSync(dest, a.body)
        else continue
        attachments.push({ name: a.name, type, url: 'assets/' + encodeURIComponent(name) })
      }
      return {
        id: test.title.match(/^\[([^\]]+)\]/)?.[1] ?? test.id,
        title: test.title, tags: test.tags,
        module: annotation('module') || 'lainnya',
        group: annotation('group') || '—',
        menu: annotation('menu') || test.title,
        path: annotation('path') || '—',
        menu_key: annotation('menu_key') || '',
        status: status(result.status), duration: result.duration,
        steps: collectSteps(result.steps),
        errors: result.errors.map((e) => clean(e.message ?? e.stack ?? e.value)),
        skip: result.status === 'skipped' ? annotation('skip') ?? annotation('fixme') ?? '' : '',
        attachments,
      }
    })
    const data = { ...this.info, startTime: run.startTime, duration: run.duration, status: run.status, errors: this.errors, rows }
    fs.writeFileSync(path.join(this.dir, 'index.html'), render(data))
  }
}

function render(data) {
  // Escape '<' agar pesan error/annotation tidak dapat menutup elemen script.
  const json = JSON.stringify(data).replace(/</g, '\\u003c')
  return `<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Dashboard QA browser</title>
<style>
:root { color-scheme: light dark; --bg: #f4f6fa; --panel: #fff; --text: #182332; --muted: #526174; --line: #d8e0e8; --pass: #08784c; --fail: #b42318; --skip: #926000; }
@media (prefers-color-scheme: dark) {
  :root { --bg: #111820; --panel: #1c2632; --text: #e6edf4; --muted: #aab9ca; --line: #394759; --pass: #62d6a1; --fail: #ff9b91; --skip: #f8ca72; }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text); font: 14px/1.5 system-ui, sans-serif; }
main { max-width: 1440px; padding: 24px; margin: auto; }
h1 { margin: 0; font-size: 28px; } h2 { margin: 24px 0 12px; font-size: 19px; }
p { margin: 8px 0; } .muted { color: var(--muted); overflow-wrap: anywhere; }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 12px; margin-top: 20px; }
.card, .panel { background: var(--panel); border: 1px solid var(--line); border-radius: 10px; padding: 16px; }
.card strong { display: block; font-size: 30px; } .PASS { color: var(--pass); } .FAIL { color: var(--fail); } .SKIP { color: var(--skip); }
.matrix { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; }
.group { display: flex; justify-content: space-between; gap: 12px; margin-top: 10px; }
progress { width: 100%; height: 10px; accent-color: var(--pass); }
.filters { display: flex; flex-wrap: wrap; gap: 12px; margin-bottom: 12px; }
label { display: grid; gap: 4px; } input, select, button { font: inherit; color: inherit; background: var(--panel); border: 1px solid var(--line); border-radius: 5px; padding: 7px 10px; }
button, tr.scenario { cursor: pointer; } .scroll { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; text-align: left; }
th, td { padding: 10px; border-bottom: 1px solid var(--line); vertical-align: top; overflow-wrap: anywhere; }
th { color: var(--muted); } tr.scenario:hover { background: var(--bg); }
.badge { font-weight: 700; } .detail { background: var(--bg); }
pre { white-space: pre-wrap; overflow-wrap: anywhere; font-size: 13px; }
.thumb { width: 180px; max-width: 100%; border: 1px solid var(--line); border-radius: 5px; }
a { color: inherit; } .attachments { display: flex; flex-wrap: wrap; gap: 16px; align-items: start; }
</style>
</head>
<body><main>
<h1>Dashboard QA browser</h1>
<p id="run" class="muted"></p>
<div id="errors"></div>
<div id="cards" class="cards"></div>
<h2>Ringkasan modul / grup</h2>
<div id="matrix" class="matrix"></div>
<h2>Skenario</h2>
<section class="panel">
<div class="filters">
<label>Status<select id="status"></select></label>
<label>Modul<select id="module"></select></label>
<label>Grup<select id="group"></select></label>
<label>Cari<input id="search" type="search" placeholder="Menu, ID, tag, path…"></label>
</div>
<p id="count" class="muted"></p>
<div class="scroll"><table>
<thead><tr><th>Status</th><th>Modul</th><th>Grup</th><th>Menu / skenario</th><th>Path</th><th>Durasi</th></tr></thead>
<tbody id="scenarios"></tbody>
</table></div>
</section>
</main>
<script id="run-data" type="application/json">${json}</script>
<script>
(${dashboard.toString()})();
</script>
</body></html>`
}

// Dipasang langsung di HTML; hanya API browser vanilla.
function dashboard() {
  const data = JSON.parse(document.getElementById('run-data').textContent)
  const $ = (id) => document.getElementById(id)
  const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[c])
  const duration = (ms) => (ms / 1000).toFixed(1) + ' s'
  const pass = (rows) => rows.filter((r) => r.status === 'PASS').length
  const unique = (rows, key) => [...new Set(rows.map((r) => r[key]))].sort()
  $('run').textContent = [new Date(data.startTime).toLocaleString('id-ID'), data.baseUrl,
    data.browser + ' (' + data.mode + ')', duration(data.duration), 'Run: ' + data.status].join(' · ')
  $('errors').innerHTML = data.errors.map((e) => '<pre class="FAIL">' + esc(e) + '</pre>').join('')
  const rows = data.rows
  $('cards').innerHTML = ['PASS', 'FAIL', 'SKIP', 'Total', 'Lulus'].map((label) => {
    const value = label === 'Total' ? rows.length : label === 'Lulus'
      ? (rows.length ? (100 * pass(rows) / rows.length).toFixed(1) : '0') + '%'
      : rows.filter((r) => r.status === label).length
    return '<div class="card"><span>' + label + '</span><strong class="' + label + '">' + value + '</strong></div>'
  }).join('')
  $('matrix').innerHTML = unique(rows, 'module').map((module) => {
    const moduleRows = rows.filter((r) => r.module === module)
    return '<section class="panel"><strong>' + esc(module) + '</strong>' +
      unique(moduleRows, 'group').map((group) => {
        const groupRows = moduleRows.filter((r) => r.group === group)
        return '<div class="group"><span>' + esc(group) + '</span><span>' +
          pass(groupRows) + '/' + groupRows.length + ' pass</span></div>' +
          '<progress aria-label="' + esc(module + ' / ' + group) + '" value="' + pass(groupRows) + '" max="' + groupRows.length + '"></progress>'
      }).join('') + '</section>'
  }).join('')

  for (const key of ['status', 'module', 'group']) {
    const values = key === 'status' ? ['PASS', 'FAIL', 'SKIP'] : unique(rows, key)
    $(key).add(new Option('Semua', ''))
    for (const value of values) $(key).add(new Option(value, value))
    $(key).addEventListener('change', draw)
  }
  $('search').addEventListener('input', draw)

  function detail(row) {
    const steps = row.steps.map((s) => '<div style="padding-left:' + (s.depth * 16) + 'px"><strong class="' +
      s.status + '">' + s.status + '</strong> · ' + esc(s.title) + ' (' + duration(s.duration) + ')' +
      (s.error ? '<pre>' + esc(s.error) + '</pre>' : '') + '</div>').join('')
    const attachments = row.attachments.map((a) => {
      const url = esc(a.url)
      if (a.type === 'image') return '<a href="' + url + '" target="_blank"><img class="thumb" src="' + url + '" alt="' + esc(a.name) + '"></a>'
      return '<div><a href="' + url + '" target="_blank">' + esc(a.name) + '</a>' +
        (a.type === 'trace' ? '<p class="muted">Dari folder dashboard:</p><pre>npx playwright show-trace ' + url + '</pre>' : '') + '</div>'
    }).join('')
    return '<p><strong>' + esc(row.title) + '</strong></p><p class="muted">ID: ' + esc(row.id) +
      ' · Tag: ' + esc(row.tags.join(', ')) + (row.menu_key ? ' · menu_key: ' + esc(row.menu_key) : '') +
      '</p><p><strong>Langkah</strong></p>' + (steps || '<p class="muted">Tidak ada test.step.</p>') +
      (row.skip ? '<p class="SKIP">' + esc(row.skip) + '</p>' : '') +
      row.errors.filter((e) => !row.steps.some((s) => s.error && s.error === e)).map((e) => '<pre class="FAIL">' + esc(e) + '</pre>').join('') +
      '<div class="attachments">' + attachments + '</div>'
  }

  function draw() {
    const query = $('search').value.trim().toLowerCase()
    const filtered = rows.filter((r) => ['status', 'module', 'group'].every((key) =>
      !$(key).value || r[key] === $(key).value) &&
      [r.title, r.id, r.menu, r.path, r.menu_key, r.module, r.group, ...r.tags].join(' ').toLowerCase().includes(query))
    $('count').textContent = filtered.length + ' dari ' + rows.length + ' skenario'
    $('scenarios').innerHTML = filtered.map((r, i) =>
      '<tr class="scenario"><td class="badge ' + r.status + '">' + r.status + '</td><td>' +
      esc(r.module) + '</td><td>' + esc(r.group) + '</td><td><button aria-expanded="false" aria-controls="detail-' + i + '">' +
      esc(r.menu) + '</button><div class="muted">' + esc(r.id) + ' · ' + esc(r.tags.join(', ')) +
      '</div></td><td>' + esc(r.path) + '</td><td>' + duration(r.duration) +
      '</td></tr><tr id="detail-' + i + '" class="detail" hidden><td colspan="6">' + detail(r) + '</td></tr>').join('')
    for (const tr of $('scenarios').querySelectorAll('.scenario')) {
      tr.addEventListener('click', () => {
        const detailRow = tr.nextElementSibling
        detailRow.hidden = !detailRow.hidden
        tr.querySelector('button').setAttribute('aria-expanded', String(!detailRow.hidden))
      })
    }
  }
  draw()
}
