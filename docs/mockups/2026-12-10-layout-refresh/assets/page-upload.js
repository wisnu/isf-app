// Simulasi Upload Penghimpunan: unggah (file sendiri / contoh) → baca + validasi → periksa (tab, cari, pager) → kirim ke otorisasi → terkirim.
// Dibungkus blok agar tidak bentrok dengan global shell.js (script klasik berbagi scope)
{
const { svg, renderIcons, fmt, esc, short, toast, modal, createPager, sleep } = window.Mock
const $ = (s) => document.querySelector(s)
const main = $('[data-up-main]')

const FUNDS = ['Zakat Maal', 'Zakat Profesi', 'Infaq', 'A. Yatim', 'DPU', 'T. Wakaf']
const FUND_CLS = ['bg-primary', 'bg-pos', 'bg-info', 'bg-warn', 'bg-neg', 'bg-sunken']
const ACCTS = ['7012-3456-78', '7012-3456-91', '7012-9988-10', '0221-7788-01', '1230-0045-66', '524-019-8812']
const NAMES = ['HAMBA ALLAH', 'BPK HENDRA', 'IBU SITI AMINAH', 'PT AMANAH JAYA', 'ANDI SAPUTRA', 'KELUARGA RAHMAN', 'DR. FAUZI', 'CV BERKAH', 'NN. ANISA', 'BPK JOKO S', 'YAYASAN NUR', 'IBU RINA M']
const PREFIX = ['ZAKAT MAAL', 'ZAKAT PROFESI', 'INFAQ', 'SANTUNAN YATIM', 'SEDEKAH', 'WAKAF TUNAI', 'TRF']
const ERRORS = [
  { no: 17, msg: 'Rekening tidak terdaftar', ico: 'x', acct: '7012-3456-00', date: '08-12-2026', desc: 'TRF DARI ANDI S', f: [1500000, 0, 0, 0, 0, 0] },
  { no: 42, msg: 'Di luar periode buka', ico: 'calendar', acct: '7012-3456-78', date: '28-11-2026', desc: 'ZAKAT PROFESI NOV', f: [0, 2750000, 0, 0, 0, 0] },
  { no: 58, msg: 'Total ≠ rincian (selisih 50.000)', ico: 'alert', acct: '7012-3456-91', date: '09-12-2026', desc: 'INFAQ + YATIM HMB ALLAH', f: [0, 0, 500000, 500000, 0, 0], total: 1050000 },
  { no: 103, msg: 'Nominal kosong', ico: 'alert', acct: '1230-0045-66', date: '09-12-2026', desc: 'FIDYAH 30 HARI', f: [0, 0, 0, 0, 0, 0] },
  { no: 161, msg: 'Rekening cabang lain (002)', ico: 'lock', acct: '7099-2211-03', date: '10-12-2026', desc: 'WAKAF SUMUR', f: [0, 0, 0, 0, 0, 5000000] },
  { no: 199, msg: 'Kemungkinan duplikat ref PH-2612-0421', ico: 'info', warn: true, acct: '7012-3456-78', date: '09-12-2026', desc: 'ZAKAT MAAL BPK HENDRA', f: [5000000, 0, 0, 0, 0, 0] },
  { no: 230, msg: 'Kolom rekening kosong', ico: 'x', acct: '—', date: '10-12-2026', desc: 'SETORAN TUNAI', f: [0, 0, 300000, 0, 0, 0] },
]

function makeRows(n, withErrors) {
  let seed = 3; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647
  const errs = withErrors ? Object.fromEntries(ERRORS.map((e) => [e.no, e])) : {}
  return Array.from({ length: n }, (_, i) => {
    const no = i + 1
    if (errs[no]) { const e = errs[no]; return { no, err: e.msg, ico: e.ico, warn: e.warn, acct: e.acct, date: e.date, desc: e.desc, f: e.f, total: e.total ?? e.f.reduce((a, b) => a + b, 0) } }
    const fi = Math.floor(rnd() * rnd() * FUNDS.length)
    const f = [0, 0, 0, 0, 0, 0]; f[fi] = (1 + Math.floor(rnd() * rnd() * 40)) * 50000
    if (rnd() < 0.15) f[(fi + 2) % 6] = (1 + Math.floor(rnd() * 10)) * 25000
    return { no, acct: ACCTS[Math.floor(rnd() * ACCTS.length)], date: `${String(7 + Math.floor(rnd() * 4)).padStart(2, '0')}-12-2026`, desc: `${PREFIX[fi] || 'TRF'} ${NAMES[Math.floor(rnd() * NAMES.length)]}`, f, total: f.reduce((a, b) => a + b, 0) }
  })
}

const S = { step: 1, file: null, rows: [], tab: 'err', q: '', batchNo: 213, sent: null }
let pager = null

const stepper = (n) => {
  const st = (i, label) => `<div class="step ${i < n ? 'done' : i === n ? 'now' : ''}"><span class="dot">${i < n ? svg('check', 'sm') : i}</span>${label}</div>`
  return `<div class="stepper">${st(1, 'Unggah file')}<div class="step-line ${n > 1 ? 'done' : ''}"></div>${st(2, 'Periksa validasi')}<div class="step-line ${n > 2 ? 'done' : ''}"></div>${st(3, 'Kirim ke otorisasi')}</div>`
}
const filePill = (actions = true) => `<div class="file-pill mt12"><div class="xls">${esc(S.file.ext.toUpperCase())}</div>
  <div class="grow"><div class="fw6">${esc(S.file.name)}</div><div class="xs muted">${S.file.size} · ${S.rows.length ? fmt(S.rows.length) + ' baris · ' : ''}diunggah 14.32 oleh Rahmat A.</div></div>
  ${actions ? `<button class="btn sm" data-act="replace">${svg('refresh', 'sm')} Ganti file</button><button class="btn sm ghost icon" data-act="reset" aria-label="Hapus file">${svg('x', 'sm')}</button>` : ''}</div>`

/* ── Langkah 1: dropzone ── */
function renderStep1(error = '') {
  S.step = 1
  main.innerHTML = `
    <div class="card card-pad">
      ${stepper(1)}
      <div class="dropzone mt12" data-drop>
        <div class="big-ico">${svg('upload', 'lg')}</div>
        <div class="fw7">Tarik file Excel ke sini, atau</div>
        <div class="row"><button class="btn primary" data-act="pick">${svg('file', 'sm')} Pilih file</button></div>
        <div class="xs muted">.xlsx / .xls / .csv · maks. 5 MB · format sesuai <a href="#" data-act="tpl" class="fw6">template</a></div>
        <input type="file" data-file hidden accept=".xlsx,.xls,.csv">
      </div>
      ${error ? `<div class="note neg mt12">${svg('alert', 'sm')}<p>${error}</p></div>` : ''}
      <div class="row wrap mt12 small"><span class="muted">Tidak punya file? Simulasikan dengan:</span>
        <button class="btn sm" data-act="sample-err">${svg('sheet', 'sm')} Contoh: 248 baris, 7 error</button>
        <button class="btn sm" data-act="sample-ok">${svg('sheet', 'sm')} Contoh: 120 baris, semua valid</button>
        <button class="btn sm ghost" data-act="sample-bad">${svg('file', 'sm')} Contoh: format salah (.pdf)</button>
      </div>
      <span class="anno-tag mt8">Simulasi: file apa pun yang dipilih dibaca sebagai data contoh; validasi format & ukuran tetap berjalan</span>
    </div>
    <div class="card card-pad">
      <div class="fw7 mb8">Aturan validasi</div>
      <div class="grid g2 small">
        <div class="row">${svg('check', 'sm')} Rekening terdaftar & milik cabang 001</div>
        <div class="row">${svg('check', 'sm')} Tanggal dalam periode buka (Des 2026)</div>
        <div class="row">${svg('check', 'sm')} Total = jumlah rincian per jenis dana</div>
        <div class="row">${svg('check', 'sm')} Nominal &gt; 0, kolom wajib terisi</div>
        <div class="row">${svg('check', 'sm')} Deteksi kemungkinan duplikat referensi <span class="anno-tag">usulan</span></div>
        <div class="row">${svg('check', 'sm')} Baris error tidak ikut dikirim</div>
      </div>
    </div>`
  const dz = main.querySelector('[data-drop]'); const inp = main.querySelector('[data-file]')
  ;['dragenter', 'dragover'].forEach((t) => dz.addEventListener(t, (e) => { e.preventDefault(); dz.classList.add('over') }))
  ;['dragleave', 'drop'].forEach((t) => dz.addEventListener(t, (e) => { e.preventDefault(); dz.classList.remove('over') }))
  dz.addEventListener('drop', (e) => { const f = e.dataTransfer.files[0]; if (f) acceptFile(f.name, f.size) })
  inp.addEventListener('change', () => { const f = inp.files[0]; if (f) acceptFile(f.name, f.size) })
}

function acceptFile(name, bytes, sample = 'err') {
  const ext = (name.split('.').pop() || '').toLowerCase()
  if (!['xlsx', 'xls', 'csv'].includes(ext)) { toast('Format file tidak didukung', `<b>${esc(name)}</b> bukan .xlsx/.xls/.csv.`, 'neg'); return renderStep1(`File <b>${esc(name)}</b> ditolak: format <b>.${esc(ext)}</b> tidak didukung. Gunakan template Excel.`) }
  if (bytes > 5 * 1024 * 1024) { toast('File terlalu besar', 'Maksimal 5 MB.', 'neg'); return renderStep1(`File <b>${esc(name)}</b> ditolak: ukuran ${(bytes / 1048576).toFixed(1)} MB melebihi 5 MB. Pecah menjadi beberapa file.`) }
  S.file = { name, ext, size: bytes > 1048576 ? (bytes / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(bytes / 1024)) + ' KB' }
  readFile(sample)
}

/* ── Membaca + memvalidasi (progres) ── */
async function readFile(sample) {
  const total = sample === 'ok' ? 120 : 248
  S.rows = []; S.reading = true
  main.innerHTML = `<div class="card card-pad">${stepper(2)}${filePill(false)}
    <div class="mt12 row between small"><span data-phase class="fw6">Membaca file…</span><span class="num muted" data-cnt>0 / ${total} baris</span></div>
    <div class="progress mt4"><i data-bar></i></div>
    <div class="row mt12"><button class="btn sm ghost" data-act="cancel">${svg('x', 'sm')} Batalkan</button></div></div>`
  const bar = main.querySelector('[data-bar]'), cnt = main.querySelector('[data-cnt]'), ph = main.querySelector('[data-phase]')
  for (let i = 0; i <= 20; i++) {
    if (!S.reading) return
    await sleep(55)
    const n = Math.round(total * i / 20); bar.style.width = (i * 5) + '%'
    cnt.textContent = `${n} / ${total} baris`
    if (i === 12) ph.textContent = 'Memvalidasi rekening, periode, dan nominal…'
    if (i === 18) ph.textContent = 'Mengecek kemungkinan duplikat…'
  }
  S.reading = false
  S.rows = makeRows(total, sample !== 'ok')
  const nErr = S.rows.filter((r) => r.err).length
  S.tab = nErr ? 'err' : 'all'; S.q = ''
  toast(nErr ? `Validasi selesai · ${nErr} baris error` : 'Validasi selesai · semua valid', `${fmt(total - nErr)} baris siap dikirim.`, nErr ? 'warn' : 'pos')
  renderStep2()
}

/* ── Langkah 2: hasil validasi ── */
function renderStep2() {
  S.step = 2
  const valid = S.rows.filter((r) => !r.err), errs = S.rows.filter((r) => r.err)
  const sum = valid.reduce((a, r) => a + r.total, 0)
  const per = FUNDS.map((_, i) => valid.reduce((a, r) => a + r.f[i], 0))
  main.innerHTML = `
    <div class="card card-pad">${stepper(2)}${filePill()}</div>
    <section class="kpis" aria-label="Hasil validasi">
      <div class="card kpi"><div class="ico t-info">${svg('sheet')}</div><div><div class="v">${fmt(S.rows.length)}</div><div class="k">Baris dibaca</div></div></div>
      <div class="card kpi"><div class="ico t-pos">${svg('check')}</div><div><div class="v">${fmt(valid.length)}</div><div class="k">Valid · siap dikirim</div></div></div>
      <div class="card kpi"><div class="ico ${errs.length ? 't-neg' : 't-pos'}">${svg(errs.length ? 'alert' : 'check')}</div><div><div class="v">${errs.length}</div><div class="k">Error · tidak ikut dikirim</div></div></div>
      <div class="card kpi"><div class="ico t-primary">${svg('coins')}</div><div><div class="v">${short(sum)}</div><div class="k">Total baris valid</div></div></div>
    </section>
    <div class="card card-pad">
      <div class="row between"><div class="fw7">Komposisi per jenis dana</div><div class="xs muted">dari ${fmt(valid.length)} baris valid</div></div>
      <div class="meter mt8" aria-hidden="true">${per.map((v, i) => `<i class="${FUND_CLS[i]}" style="width:${(v / (sum || 1) * 100).toFixed(2)}%"></i>`).join('')}</div>
      <div class="row wrap gap14 mt8 small">${per.map((v, i) => v ? `<span class="legend"><i class="${FUND_CLS[i]}"></i>${FUNDS[i]} <b class="num">${short(v)}</b></span>` : '').join('')}</div>
    </div>
    <div class="toolbar">
      <div class="tabs" role="tablist" data-up-tabs>
        <button class="tab ${S.tab === 'all' ? 'active' : ''}" data-t="all">Semua <span class="n">${fmt(S.rows.length)}</span></button>
        <button class="tab ${S.tab === 'err' ? 'active' : ''}" data-t="err">Error <span class="n">${errs.length}</span></button>
        <button class="tab ${S.tab === 'ok' ? 'active' : ''}" data-t="ok">Valid <span class="n">${fmt(valid.length)}</span></button>
      </div>
      <label class="input-wrap grow"><i data-i="search" class="sm"></i><input class="input" data-up-q value="${esc(S.q)}" placeholder="Cari no. baris, rekening, keterangan…"></label>
    </div>
    <div class="card list-card">
      <div data-up-pager></div>
      <div class="tbl-wrap">
        <table class="tbl nowrap">
          <thead><tr><th class="sticky-l">No</th><th>Pesan validasi</th><th>Rekening</th><th>Tanggal</th><th>Keterangan</th><th class="r">Total</th>${FUNDS.map((f) => `<th class="r">${f}</th>`).join('')}</tr></thead>
          <tbody data-up-rows></tbody>
        </table>
      </div>
    </div>
    <div class="sticky-bar">
      <div>
        <div class="fw7"><span class="num">${fmt(valid.length)} baris · Rp ${fmt(sum)}</span> siap dikirim</div>
        <div class="small muted">${errs.length ? `${errs.length} baris error tidak ikut. Unduh, perbaiki, lalu unggah sebagai batch baru.` : 'Semua baris lolos validasi.'}</div>
      </div>
      <div class="row">
        ${errs.length ? `<button class="btn" data-act="dl-err">${svg('download', 'sm')} Unduh baris error</button>` : ''}
        <button class="btn primary" data-act="send" ${valid.length ? '' : 'disabled'}>${svg('send', 'sm')} Kirim ${fmt(valid.length)} baris ke otorisasi</button>
      </div>
    </div>`
  renderIcons(main)
  pager = createPager(main.querySelector('[data-up-pager]'), { size: 25, noun: 'baris', onChange: () => { renderRows(); main.querySelector('.tbl-wrap').scrollTop = 0 } })
  main.querySelector('[data-up-tabs]').addEventListener('click', (e) => { const t = e.target.closest('[data-t]'); if (!t) return; S.tab = t.dataset.t; main.querySelectorAll('[data-t]').forEach((x) => x.classList.toggle('active', x === t)); pager.goto(1); renderRows() })
  let qT; main.querySelector('[data-up-q]').addEventListener('input', (e) => { clearTimeout(qT); qT = setTimeout(() => { S.q = e.target.value; pager.goto(1); renderRows() }, 150) })
  renderRows()
}

function renderRows() {
  const q = S.q.trim().toLowerCase()
  const list = S.rows.filter((r) => (S.tab === 'all' || (S.tab === 'err' ? r.err : !r.err)) && (!q || String(r.no) === q || r.acct.includes(q) || r.desc.toLowerCase().includes(q) || (r.err || '').toLowerCase().includes(q)))
  pager.setTotal(list.length)
  const tb = main.querySelector('[data-up-rows]')
  tb.innerHTML = list.slice(pager.offset, pager.offset + pager.size).map((r) => `
    <tr class="${r.err ? 'err' : ''}">
      <td class="sticky-l num">${r.no}</td>
      <td>${r.err ? `<span class="badge ${r.warn ? 'b-warn' : 'b-neg'}">${svg(r.ico)}${esc(r.err)}</span>` : `<span class="badge b-pos">${svg('check')}Valid</span>`}</td>
      <td class="mono">${r.acct}</td><td class="num">${r.date}</td><td>${esc(r.desc)}</td>
      <td class="r num strong">${fmt(r.total)}</td>
      ${r.f.map((v) => v ? `<td class="r num">${fmt(v)}</td>` : '<td class="r dim">–</td>').join('')}
    </tr>`).join('') || `<tr><td colspan="12"><div class="empty">${svg('search')}<div class="mt8 fw6">Tidak ada baris yang cocok</div></div></td></tr>`
}

/* ── Kirim (konfirmasi + checkbox wajib bila ada error) ── */
async function send() {
  const valid = S.rows.filter((r) => !r.err), nErr = S.rows.length - valid.length
  const sum = valid.reduce((a, r) => a + r.total, 0)
  const ok = await modal({
    title: 'Kirim batch ke Otorisasi Upload?', okText: `Kirim ${fmt(valid.length)} baris`,
    body: `<dl class="dl"><dt>File</dt><dd>${esc(S.file.name)}</dd><dt>Baris dikirim</dt><dd class="num">${fmt(valid.length)}</dd><dt>Total</dt><dd class="num">Rp ${fmt(sum)}</dd><dt>Cabang</dt><dd>001 · Pusat</dd></dl>
      ${nErr ? `<div class="note warn">${svg('alert', 'sm')}<p><b>${nErr} baris error tidak ikut dikirim.</b> Perbaiki dan unggah sebagai batch baru.</p></div>
      <label class="row small" data-ack-wrap><input type="checkbox" data-ack> Saya paham ${nErr} baris error tidak ikut dikirim</label>` : ''}
      <div class="note info">${svg('shield', 'sm')}<p>Setelah dikirim, batch menunggu persetujuan supervisor. Posting berjalan di latar belakang setelah disetujui.</p></div>`,
    onOk: async (root) => {
      const ack = root.querySelector('[data-ack]')
      if (ack && !ack.checked) {
        root.querySelector('[data-ack-wrap]').classList.add('neg', 'fw6'); ack.focus()
        toast('Konfirmasi diperlukan', 'Centang pernyataan baris error terlebih dulu.', 'warn'); return false
      }
      await sleep(1100)
    },
  })
  if (!ok) return
  S.sent = { no: S.batchNo++, rows: valid.length, sum }
  const ul = $('[data-up-batches]')
  ul.insertAdjacentHTML('afterbegin', `<li class="new"><div class="ic">${svg('sheet', 'sm')}</div><div class="t"><div>#${S.sent.no} · ${esc(S.file.name.replace(/\.\w+$/, ''))}</div><small>10-12 · ${fmt(valid.length)} baris · Rahmat A.</small></div><div class="amt">${short(sum)}<small><span class="badge b-warn">Menunggu</span></small></div></li>`)
  if (ul.children.length > 5) ul.lastElementChild.remove()
  toast(`Batch #${S.sent.no} terkirim`, 'Status: Menunggu otorisasi (P).', 'pos')
  renderStep3()
}

/* ── Langkah 3: terkirim ── */
function renderStep3() {
  S.step = 3
  main.innerHTML = `<div class="card card-pad">${stepper(4)}${filePill(false)}
    <div class="result-hero">
      <div class="big-ico">${svg('check')}</div>
      <div class="card-title">Batch #${S.sent.no} terkirim ke Otorisasi Upload</div>
      <div class="small muted">${fmt(S.sent.rows)} baris · Rp ${fmt(S.sent.sum)} · menunggu persetujuan supervisor</div>
      <div class="row mt8">
        <button class="btn" data-act="goto-auth">${svg('layers', 'sm')} Lihat di Otorisasi Upload</button>
        <button class="btn primary" data-act="reset">${svg('upload', 'sm')} Unggah file lain</button>
      </div>
    </div>
    <div class="note info">${svg('info', 'sm')}<p>Status batch: <b>P</b> menunggu → <b>Q</b> diproses → <b>A</b> terotorisasi. Bila gagal (<b>F</b>), approve ulang hanya memproses baris yang belum terposting.</p></div></div>`
}

/* ── Event global halaman ── */
main.addEventListener('click', (e) => {
  const b = e.target.closest('[data-act]'); if (!b) return
  const a = b.dataset.act
  if (a === 'pick' || a === 'replace') { if (S.step !== 1) renderStep1(); main.querySelector('[data-file]').click() }
  if (a === 'sample-err') acceptFile('penghimpunan_multibank_des_minggu2.xlsx', 88064, 'err')
  if (a === 'sample-ok') acceptFile('qris_des_minggu2.xlsx', 41200, 'ok')
  if (a === 'sample-bad') acceptFile('rekap_bank_des.pdf', 220000)
  if (a === 'tpl') { e.preventDefault(); toast('Template diunduh', 'Simulasi: template_upload_penghimpunan.xlsx', 'pos') }
  if (a === 'cancel') { S.reading = false; toast('Pembacaan dibatalkan'); renderStep1() }
  if (a === 'reset') { S.file = null; S.rows = []; renderStep1() }
  if (a === 'dl-err') toast('Baris error diunduh', `Simulasi: error_${esc(S.file.name)} (${S.rows.filter((r) => r.err).length} baris + kolom pesan).`, 'pos')
  if (a === 'send') send()
  if (a === 'goto-auth') toast('Buka Otorisasi Upload', `Simulasi: batch #${S.sent.no} tampil di antrean supervisor.`)
})
$('[data-up-template]').addEventListener('click', () => toast('Template diunduh', 'Simulasi: template_upload_penghimpunan.xlsx', 'pos'))
$('[data-up-batchlist]').addEventListener('click', () => toast('Daftar batch', 'Simulasi: halaman daftar batch upload.'))

// ?step=2 untuk screenshot langsung ke hasil validasi
if (new URLSearchParams(location.search).get('step') === '2') { S.file = { name: 'penghimpunan_multibank_des_minggu2.xlsx', ext: 'xlsx', size: '86 KB' }; S.rows = makeRows(248, true); renderStep2() } else renderStep1()
}
