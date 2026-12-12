// Simulasi Inquiry Mutasi Bank & Kas: filter + validasi → Tampilkan → ringkasan saldo, tab Masuk/Keluar, cari, pager atas, saldo berjalan, detail jurnal.
// Dibungkus blok agar tidak bentrok dengan global shell.js (script klasik berbagi scope)
{
const { svg, renderIcons, fmt, esc, short, toast, createPager, sleep } = window.Mock
const $ = (s) => document.querySelector(s)
const SYS = '10-12-2026'

/* ── Master rekening & kas (selaras dengan bank.html / kas.html) ── */
const ACCOUNTS = {
  bank: [
    { code: '1101-0101', name: 'Zakat Maal', inst: 'BSI', no: '1000 7748 10', gl: '110201', bal: 181000000, branch: '001 · Pusat' },
    { code: '1101-0102', name: 'Infaq / Sedekah', inst: 'BSI', no: '2265 5692 65', gl: '110202', bal: 290750000, branch: '001 · Pusat' },
    { code: '1101-0103', name: 'Wakaf Tunai', inst: 'BSI', no: '3770 5221 60', gl: '110203', bal: 12000000, branch: '001 · Pusat' },
    { code: '1101-0104', name: 'Dana Kemanusiaan', inst: 'BJBS', no: '3884 6381 09', gl: '110204', bal: 22000000, branch: '001 · Pusat' },
    { code: '1101-0105', name: 'Operasional Amil', inst: 'MDR', no: '4882 9830 09', gl: '110205', bal: 204000000, branch: '001 · Pusat' },
    { code: '1101-0106', name: 'Zakat Fitrah', inst: 'MDR', no: '5584 2611 75', gl: '110206', bal: 481000000, branch: '001 · Pusat' },
    { code: '1101-0201', name: 'Infaq / Sedekah Bandung', inst: 'BCAS', no: '6532 1637 06', gl: '110207', bal: 9250000, branch: '002 · Bandung' },
  ],
  kas: [
    { code: 'KS-001', name: 'Brankas Utama Pusat', inst: 'Kas', no: 'Siti Nurhaliza', gl: '110101', bal: 48250000, branch: '001 · Pusat' },
    { code: 'KS-002', name: 'Kas Teller Penerimaan', inst: 'Kas', no: 'Dimas Pratama', gl: '110102', bal: 12730000, branch: '001 · Pusat' },
    { code: 'KS-003', name: 'Kas Cabang Bandung', inst: 'Kas', no: 'Yusuf Hidayat', gl: '110103', bal: 31900000, branch: '002 · Bandung' },
    { code: 'KS-004', name: 'Kas Gerai Masjid Raya', inst: 'Kas', no: 'Aisyah Putri', gl: '110104', bal: 4120000, branch: '001 · Pusat' },
    { code: 'KS-005', name: 'Kas Event Ramadhan', inst: 'Kas', no: 'Fajar Nugroho', gl: '110106', bal: 0, branch: '001 · Pusat', inactive: true },
    { code: 'KS-006', name: 'Kas Cabang Bekasi', inst: 'Kas', no: 'Rina Maharani', gl: '110105', bal: 23400000, branch: '003 · Bekasi' },
  ],
}
const label = (a) => `${a.code} · ${a.name} · ${a.inst === 'Kas' ? a.no : a.inst + ' ' + a.no}`

/* ── Tanggal ── */
const parseD = (v) => { const m = /^(\d{2})-(\d{2})-(\d{4})$/.exec(String(v).trim()); if (!m) return null; const d = new Date(+m[3], +m[2] - 1, +m[1]); return d.getDate() === +m[1] && d.getMonth() === +m[2] - 1 ? d : null }
const fmtD = (d) => `${String(d.getDate()).padStart(2, '0')}-${String(d.getMonth() + 1).padStart(2, '0')}-${d.getFullYear()}`
const addD = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x }
const sysD = parseD(SYS)

/* ── Generator mutasi deterministik per (akun, tanggal) ── */
const hash = (s) => { let h = 2166136261; for (const c of s) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return (h >>> 0) || 1 }
const SRC = {
  PH: { label: 'Penghimpunan', cls: 'b-pos' }, UPL: { label: 'Upload', cls: 'b-info' }, PY: { label: 'Penyaluran', cls: 'b-warn' },
  TR: { label: 'Transfer', cls: 'b-mute' }, UM: { label: 'Uang muka', cls: 'b-warn' }, JU: { label: 'Jurnal umum', cls: 'b-mute' },
}
const DONORS = ['Hamba Allah', 'Bpk. Hendra', 'Ibu Siti Aminah', 'PT Amanah Jaya', 'Dr. Fauzi', 'CV Berkah', 'Keluarga Rahman', 'Nn. Anisa']
const PROGS = ['Beasiswa Yatim', 'Santunan Dhuafa', 'Tanggap Bencana', 'Klinik Dhuafa', 'Modal Usaha Mikro', 'Bantuan Masjid']
const USERS = ['Rahmat A.', 'Siti N.', 'Dimas P.', 'Rina M.']
const SPV = ['Wisnu P. (SPV)', 'Hadi S. (SPV)']

function dayTrx(a, type, d) {
  let seed = hash(a.code + fmtD(d)); const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647
  if (a.inactive) return []
  const wk = d.getDay(); const n = Math.floor(rnd() * (type === 'bank' ? 7 : 5)) + (wk === 0 ? 0 : 1)
  const out = []
  for (let i = 0; i < n; i++) {
    const r = rnd(); let t
    const seq = String(Math.floor(rnd() * 900) + 100)
    if (type === 'bank') {
      if (r < 0.45) t = { src: 'PH', dir: 1, desc: `Penghimpunan · ${DONORS[Math.floor(rnd() * DONORS.length)]}`, amt: (1 + Math.floor(rnd() * rnd() * 60)) * 100000, counter: ['410101', 'Zakat Maal Perorangan'] }
      else if (r < 0.58) t = { src: 'UPL', dir: 1, desc: `Upload batch #2${seq.slice(1)} (${20 + Math.floor(rnd() * 200)} baris)`, amt: (10 + Math.floor(rnd() * 400)) * 100000, counter: ['4202xx', 'Rincian per jenis dana'] }
      else if (r < 0.68) t = { src: 'TR', dir: 1, desc: 'Setoran dari Kas Teller Penerimaan', amt: (5 + Math.floor(rnd() * 150)) * 100000, counter: ['110102', 'Kas Teller Penerimaan'] }
      else if (r < 0.86) t = { src: 'PY', dir: -1, desc: `Penyaluran · ${PROGS[Math.floor(rnd() * PROGS.length)]}`, amt: (5 + Math.floor(rnd() * 200)) * 100000, counter: ['510201', 'Penyaluran asnaf'] }
      else if (r < 0.95) t = { src: 'TR', dir: -1, desc: 'Transfer ke Operasional Amil', amt: (10 + Math.floor(rnd() * 100)) * 100000, counter: ['110205', 'BCA Operasional Amil'] }
      else t = { src: 'JU', dir: -1, desc: 'Biaya administrasi bank', amt: [6500, 12500, 15000][Math.floor(rnd() * 3)], counter: ['530402', 'Biaya Administrasi Bank'] }
    } else {
      if (r < 0.55) t = { src: 'PH', dir: 1, desc: `Penerimaan loket · ${DONORS[Math.floor(rnd() * DONORS.length)]}`, amt: (1 + Math.floor(rnd() * rnd() * 50)) * 50000, counter: ['420201', 'Infaq Umum'] }
      else if (r < 0.65) t = { src: 'PH', dir: 1, desc: 'Infaq kotak amal', amt: (5 + Math.floor(rnd() * 60)) * 50000, counter: ['420203', 'Infaq Kotak Amal'] }
      else if (r < 0.8) t = { src: 'UM', dir: -1, desc: `Uang muka kegiatan · ${PROGS[Math.floor(rnd() * PROGS.length)]}`, amt: (2 + Math.floor(rnd() * 40)) * 50000, counter: ['110403', 'Uang Muka Kegiatan'] }
      else if (r < 0.92) t = { src: 'PY', dir: -1, desc: `Santunan tunai · ${PROGS[Math.floor(rnd() * PROGS.length)]}`, amt: (2 + Math.floor(rnd() * 40)) * 50000, counter: ['510201', 'Penyaluran asnaf'] }
      else t = { src: 'TR', dir: -1, desc: 'Setor ke BSI Zakat Maal', amt: (20 + Math.floor(rnd() * 200)) * 100000, counter: ['110201', 'Bank BSI Zakat Maal'] }
    }
    const h = 8 + Math.floor(rnd() * 9), m = Math.floor(rnd() * 60)
    const mm = String(d.getMonth() + 1).padStart(2, '0'), yy = String(d.getFullYear()).slice(2)
    out.push({ ...t, date: fmtD(d), d, time: `${String(h).padStart(2, '0')}.${String(m).padStart(2, '0')}`, no: `${t.src === 'UPL' ? 'UPL' : t.src}-${yy}${mm}-${seq}${i}`, by: USERS[Math.floor(rnd() * 4)], spv: t.amt > 5000000 ? SPV[Math.floor(rnd() * 2)] : '— (dalam limit)' })
  }
  return out.sort((x, y) => x.time.localeCompare(y.time))
}

/* ── State ── */
const S = { type: 'bank', acct: null, from: null, to: null, rows: [], opening: 0, closing: 0, loaded: false, tab: 'all', q: '', src: '', desc: false, selected: null }
let pager = null
const main = $('[data-inq-main]'), aside = $('[data-inq-aside]')

function setType(t, keepAcct = false) {
  S.type = t
  $('[data-inq-type]').querySelectorAll('[data-type]').forEach((b) => b.classList.toggle('active', b.dataset.type === t))
  $('[data-inq-acct-label]').textContent = t === 'bank' ? 'Rekening bank' : 'Kas'
  $('[data-inq-title]').textContent = t === 'bank' ? 'Inquiry Mutasi Bank' : 'Inquiry Mutasi Kas'
  document.title = `Mockup · ${$('[data-inq-title]').textContent} — isf-app`
  $('#inq-acct-list').innerHTML = ACCOUNTS[t].map((a) => `<option value="${esc(label(a))}">`).join('')
  if (!keepAcct) $('[data-inq-acct]').value = ''
  // sorot menu sidebar yang sesuai
  document.querySelectorAll('.nav a').forEach((a) => a.classList.toggle('active', a.getAttribute('href') === `inquiry-mutasi.html?type=${t}`))
  resetResult()
}

function resetResult() {
  S.loaded = false; S.rows = []; S.selected = null
  $('[data-inq-export]').disabled = true; $('[data-inq-print]').disabled = true
  main.innerHTML = `<div class="card"><div class="empty">
    <div class="big-ico-wrap">${svg('search', 'lg')}</div>
    <div class="mt8 fw7">Pilih ${S.type === 'bank' ? 'rekening bank' : 'kas'} dan periode, lalu klik Tampilkan</div>
    <div class="small mt4">Inquiry tidak memuat data otomatis agar query besar tidak berjalan tanpa diminta.</div></div></div>
    <span class="anno-tag">Rule #7 (pola laporan): tanpa auto-load · Export nonaktif sampai ada data</span>`
  aside.innerHTML = `<div class="card card-pad"><div class="fw7 mb8">Tentang inquiry mutasi</div>
    <ul class="small secondary p0 inq-tips">
      <li>Menampilkan transaksi yang sudah <b>terposting</b> (AUTHORIZED).</li>
      <li>Saldo awal = saldo per akhir hari sebelum tanggal <b>Dari</b>.</li>
      <li>Rentang maksimal <b>3 bulan</b>; untuk lebih panjang gunakan laporan Buku Besar.</li>
      <li>Klik baris untuk melihat jurnal &amp; pembuat/penyetuju.</li>
    </ul></div>`
  renderIcons(main)
}

/* ── Validasi filter + muat ── */
function clearErrs() { document.querySelectorAll('.inq-filter .err').forEach((e) => e.remove()); document.querySelectorAll('.inq-filter .invalid').forEach((e) => e.classList.remove('invalid')) }
function err(el, msg) { el.classList.add('invalid'); el.closest('.field').insertAdjacentHTML('beforeend', `<span class="err">${svg('alert', 'sm')}${esc(msg)}</span>`) }

async function run() {
  clearErrs()
  const aEl = $('[data-inq-acct]'), fEl = $('[data-inq-from]'), tEl = $('[data-inq-to]')
  const acct = ACCOUNTS[S.type].find((a) => label(a) === aEl.value.trim() || a.code === aEl.value.trim())
  const f = parseD(fEl.value), t = parseD(tEl.value)
  const errs = []
  if (!aEl.value.trim()) errs.push([aEl, `${S.type === 'bank' ? 'Rekening' : 'Kas'} wajib dipilih.`])
  else if (!acct) errs.push([aEl, 'Tidak ditemukan. Pilih dari daftar.'])
  if (!fEl.value.trim()) errs.push([fEl, 'Tanggal Dari wajib diisi.'])
  else if (!f) errs.push([fEl, 'Format DD-MM-YYYY.'])
  if (!tEl.value.trim()) errs.push([tEl, 'Tanggal Sampai wajib diisi.'])
  else if (!t) errs.push([tEl, 'Format DD-MM-YYYY.'])
  else if (t > sysD) errs.push([tEl, `Maksimal tanggal sistem ${SYS}.`])
  if (f && t && f > t) errs.push([fEl, 'Dari harus ≤ Sampai.'])
  if (f && t && f <= t && (t - f) / 864e5 > 92) errs.push([tEl, 'Rentang maksimal 3 bulan.'])
  if (errs.length) { errs.forEach(([el, m]) => err(el, m)); errs[0][0].focus(); toast('Filter belum lengkap', `${errs.length} isian perlu diperbaiki.`, 'neg'); return }

  aEl.value = label(acct) // normalisasi bila user mengetik kode saja
  const btn = $('[data-inq-run]'); const lbl = btn.innerHTML; btn.disabled = true; btn.innerHTML = '<span class="spin"></span> Memuat…'
  main.innerHTML = `<div class="card"><div class="empty"><span class="spin"></span><div class="mt8">Mengambil mutasi ${esc(acct.name)}…</div></div></div>`
  await sleep(650)
  btn.disabled = false; btn.innerHTML = lbl

  // Generate dari titik tetap (120 hari sebelum tgl sistem) s.d. tgl sistem → angka konsisten untuk periode apa pun.
  const all = []; for (let d = addD(sysD, -120); d <= sysD; d = addD(d, 1)) all.push(...dayTrx(acct, S.type, d))
  const r1k = (v) => Math.max(5000, Math.round(v / 1000) * 1000)
  // 1) skala nominal sesuai besar saldo akun (akun kecil → transaksi kecil)
  const sc = Math.min(2, Math.max(0.05, acct.bal / (S.type === 'bank' ? 150e6 : 30e6)))
  all.forEach((r) => { r.amt = r1k(r.amt * sc) })
  // 2) seimbangkan masuk vs keluar (drift ≈ 0)
  const tIn = all.filter((r) => r.dir > 0).reduce((x, r) => x + r.amt, 0), tOut = all.filter((r) => r.dir < 0).reduce((x, r) => x + r.amt, 0)
  const kOut = Math.min(2, Math.max(0.5, tIn / (tOut || 1)))
  all.forEach((r) => { if (r.dir < 0) r.amt = r1k(r.amt * kOut) })
  // 3) saldo berjalan ≥ 0 ⇔ saldo kini ≥ maks. jumlah akhiran (suffix) mutasi; bila tidak, skalakan semua nominal sekali
  let suf = 0, maxSuf = 0
  for (let i = all.length - 1; i >= 0; i--) { suf += all[i].dir * all[i].amt; maxSuf = Math.max(maxSuf, suf) }
  if (maxSuf > 0.8 * acct.bal) { const c = (0.8 * acct.bal) / maxSuf; all.forEach((r) => { r.amt = Math.max(1000, Math.round(r.amt * c / 1000) * 1000) }) }
  let run = acct.bal - all.reduce((x, r) => x + r.dir * r.amt, 0)
  all.forEach((r) => { run += r.dir * r.amt; r.bal = run })
  const before = all.filter((r) => r.d < f)
  S.opening = before.length ? before[before.length - 1].bal : acct.bal - all.reduce((x, r) => x + r.dir * r.amt, 0)
  const inPeriod = all.filter((r) => r.d >= f)
  S.rows = inPeriod.filter((r) => r.d <= t)
  S.closing = S.rows.length ? S.rows[S.rows.length - 1].bal : S.opening
  Object.assign(S, { acct, from: f, to: t, loaded: true, tab: 'all', q: '', src: '', selected: S.rows[S.rows.length - 1]?.no || null })
  $('[data-inq-export]').disabled = !S.rows.length; $('[data-inq-print]').disabled = !S.rows.length
  renderResult()
  toast('Mutasi dimuat', `${fmt(S.rows.length)} transaksi · ${fmtD(f)} s.d. ${fmtD(t)}`, 'pos')
}

/* ── Hasil ── */
function filtered() {
  const q = S.q.trim().toLowerCase()
  const list = S.rows.filter((r) => (S.tab === 'all' || (S.tab === 'in' ? r.dir > 0 : r.dir < 0)) && (!S.src || r.src === S.src) && (!q || r.no.toLowerCase().includes(q) || r.desc.toLowerCase().includes(q)))
  return S.desc ? [...list].reverse() : list
}

function renderResult() {
  const a = S.acct, ins = S.rows.filter((r) => r.dir > 0), outs = S.rows.filter((r) => r.dir < 0)
  const tin = ins.reduce((s, r) => s + r.amt, 0), tout = outs.reduce((s, r) => s + r.amt, 0)
  main.innerHTML = `
    <section class="kpis" aria-label="Ringkasan saldo">
      <div class="card kpi"><div class="ico t-info">${svg('clock')}</div><div><div class="v">${short(S.opening)}</div><div class="k">Saldo awal · ${fmtD(addD(S.from, -1))}</div></div></div>
      <div class="card kpi"><div class="ico t-pos">${svg('in')}</div><div><div class="v">${short(tin)}</div><div class="k">Masuk · ${fmt(ins.length)} transaksi</div></div></div>
      <div class="card kpi"><div class="ico t-neg">${svg('out')}</div><div><div class="v">${short(tout)}</div><div class="k">Keluar · ${fmt(outs.length)} transaksi</div></div></div>
      <div class="card kpi"><div class="ico t-primary">${svg(S.type === 'bank' ? 'landmark' : 'wallet')}</div><div><div class="v">${short(S.closing)}</div><div class="k">Saldo akhir · ${fmtD(S.to)}</div></div></div>
    </section>
    <div class="toolbar">
      <div class="tabs" role="tablist" data-inq-tabs>
        <button class="tab active" data-t="all">Semua <span class="n">${fmt(S.rows.length)}</span></button>
        <button class="tab" data-t="in">Masuk <span class="n">${fmt(ins.length)}</span></button>
        <button class="tab" data-t="out">Keluar <span class="n">${fmt(outs.length)}</span></button>
      </div>
      <label class="input-wrap grow"><i data-i="search" class="sm"></i><input class="input" data-inq-q placeholder="Cari no. transaksi / keterangan…"></label>
      <select class="select-native" data-inq-src aria-label="Sumber"><option value="">Sumber: Semua</option>${Object.entries(SRC).filter(([k]) => S.rows.some((r) => r.src === k)).map(([k, v]) => `<option value="${k}">${v.label}</option>`).join('')}</select>
    </div>
    <div class="card list-card">
      <div data-inq-pager></div>
      <div class="tbl-wrap">
        <table class="tbl nowrap">
          <thead><tr>
            <th class="sort ${S.desc ? 'desc' : 'asc'}" data-sort-date>Tanggal <span class="arr">${S.desc ? '↓' : '↑'}</span></th><th>No. transaksi</th><th>Keterangan</th><th>Sumber</th>
            <th class="r">Masuk</th><th class="r">Keluar</th><th class="r">Saldo</th>
          </tr></thead>
          <tbody data-inq-rows></tbody>
        </table>
      </div>
    </div>
    <span class="anno-tag">Saldo berjalan dihitung dari saldo awal; filter tab/cari tidak mengubah saldo per baris</span>`
  renderIcons(main)
  pager = createPager(main.querySelector('[data-inq-pager]'), { size: 25, noun: 'transaksi', onChange: () => { renderRows(); main.querySelector('.tbl-wrap').scrollTop = 0 } })
  main.querySelector('[data-inq-tabs]').addEventListener('click', (e) => { const t = e.target.closest('[data-t]'); if (!t) return; S.tab = t.dataset.t; main.querySelectorAll('[data-t]').forEach((x) => x.classList.toggle('active', x === t)); pager.goto(1); renderRows() })
  let qT; main.querySelector('[data-inq-q]').addEventListener('input', (e) => { clearTimeout(qT); qT = setTimeout(() => { S.q = e.target.value; pager.goto(1); renderRows() }, 150) })
  main.querySelector('[data-inq-src]').addEventListener('change', (e) => { S.src = e.target.value; pager.goto(1); renderRows() })
  main.querySelector('[data-sort-date]').addEventListener('click', (e) => { S.desc = !S.desc; const th = e.currentTarget; th.classList.toggle('asc', !S.desc); th.classList.toggle('desc', S.desc); th.querySelector('.arr').textContent = S.desc ? '↓' : '↑'; pager.goto(1); renderRows() })
  main.querySelector('[data-inq-rows]').addEventListener('click', (e) => { const tr = e.target.closest('tr[data-no]'); if (tr) select(tr.dataset.no) })
  main.querySelector('[data-inq-rows]').addEventListener('keydown', (e) => {
    const tr = e.target.closest('tr[data-no]'); if (!tr) return
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); const n = e.key === 'ArrowDown' ? tr.nextElementSibling : tr.previousElementSibling; if (n?.dataset.no) { n.focus(); select(n.dataset.no) } }
  })
  renderRows(); renderAside()
}

function renderRows() {
  const list = filtered(); pager.setTotal(list.length)
  const tb = main.querySelector('[data-inq-rows]')
  let lastDate = ''
  tb.innerHTML = list.slice(pager.offset, pager.offset + pager.size).map((r) => {
    const first = r.date !== lastDate; lastDate = r.date
    return `<tr data-no="${r.no}" tabindex="0" class="${r.no === S.selected ? 'selected' : ''}">
      <td class="num">${first ? `<span class="fw6">${r.date}</span>` : `<span class="dim">${r.date}</span>`} <small class="muted">${r.time}</small></td>
      <td class="mono">${r.no}</td>
      <td>${esc(r.desc)}</td>
      <td><span class="badge ${SRC[r.src].cls}">${SRC[r.src].label}</span></td>
      <td class="r num ${r.dir > 0 ? 'pos fw6' : 'dim'}">${r.dir > 0 ? fmt(r.amt) : '–'}</td>
      <td class="r num ${r.dir < 0 ? 'neg fw6' : 'dim'}">${r.dir < 0 ? fmt(r.amt) : '–'}</td>
      <td class="r num strong">${fmt(r.bal)}</td>
    </tr>`
  }).join('') || `<tr><td colspan="7"><div class="empty">${svg('search')}<div class="mt8 fw6">${S.rows.length ? 'Tidak ada transaksi yang cocok dengan filter' : 'Tidak ada mutasi pada periode ini'}</div>${S.acct.inactive ? '<div class="small">Kas ini nonaktif sejak 15-04-2026.</div>' : ''}</div></td></tr>`
}

function renderAside() {
  const a = S.acct, r = S.rows.find((x) => x.no === S.selected)
  // saldo akhir harian (maks. 14 hari terakhir periode)
  const days = {}; S.rows.forEach((x) => { days[x.date] = x.bal })
  const dates = []; for (let d = new Date(S.to); d >= S.from && dates.length < 14; d = addD(d, -1)) dates.unshift(fmtD(d))
  let carry = S.opening; const vals = dates.map((k) => (carry = days[k] ?? carry))
  // nilai sebelum hari pertama di jendela
  const max = Math.max(...vals, 1), min = Math.min(...vals, 0)
  aside.innerHTML = `
    <div class="card card-pad">
      <div class="row between"><div class="who"><div class="ico t-primary">${svg(S.type === 'bank' ? 'landmark' : 'wallet')}</div><div class="cell-2"><span class="fw7">${esc(a.name)}</span><small class="muted mono">${a.code} · ${a.inst === 'Kas' ? 'Pemegang: ' + esc(a.no) : a.inst + ' ' + a.no}</small></div></div>${a.inactive ? '<span class="badge b-mute">Nonaktif</span>' : ''}</div>
      <div class="small muted mt12">Saldo per ${fmtD(S.to)}</div>
      <div class="hero-amt">Rp ${fmt(S.closing)}</div>
      <div class="small ${S.closing >= S.opening ? 'pos' : 'neg'} fw6 mt4">${S.closing >= S.opening ? '▲' : '▼'} Rp ${fmt(Math.abs(S.closing - S.opening))} dalam periode</div>
      <div class="bars mt12" aria-label="Saldo akhir harian">${vals.map((v, i) => `<div class="h${Math.max(10, Math.round((v - min) / (max - min || 1) * 10) * 10)} ${i === vals.length - 1 ? 'on' : ''}" title="${dates[i]} · Rp ${fmt(v)}"></div>`).join('')}</div>
      <div class="bars-x"><span>${dates[0].slice(0, 5)}</span><span class="right">${dates[dates.length - 1].slice(0, 5)}</span></div>
      <div class="divider"></div>
      <dl class="dl"><dt>Akun GL</dt><dd class="mono">${a.gl}</dd><dt>Cabang</dt><dd>${a.branch}</dd><dt>Periode</dt><dd class="num">${fmtD(S.from)} – ${fmtD(S.to)}</dd></dl>
    </div>
    <div class="card">
      <div class="card-head"><h2 class="card-title">Detail transaksi</h2>${r ? `<span class="badge b-pos">${svg('check')}Terposting</span>` : ''}</div>
      ${r ? `<div class="card-pad">
        <div class="mono muted">${r.no}</div>
        <div class="fw7">${esc(r.desc)}</div>
        <div class="xs muted mt4">${r.date} ${r.time} · ${SRC[r.src].label}</div>
        <div class="hero-amt mt8 ${r.dir > 0 ? 'pos' : 'neg'}">${r.dir > 0 ? '+' : '−'}Rp ${fmt(r.amt)}</div>
        <div class="divider"></div>
        <div class="fw6 small mb8">Jurnal</div>
        <table class="tbl"><thead><tr><th>Akun</th><th class="r">Debit</th><th class="r">Kredit</th></tr></thead><tbody>
          <tr><td><span class="mono">${r.dir > 0 ? a.gl : r.counter[0]}</span> <small class="muted">${esc(r.dir > 0 ? a.name : r.counter[1])}</small></td><td class="r num">${fmt(r.amt)}</td><td class="r dim">–</td></tr>
          <tr><td><span class="mono">${r.dir > 0 ? r.counter[0] : a.gl}</span> <small class="muted">${esc(r.dir > 0 ? r.counter[1] : a.name)}</small></td><td class="r dim">–</td><td class="r num">${fmt(r.amt)}</td></tr>
        </tbody></table>
        <div class="divider"></div>
        <dl class="dl"><dt>Dibuat oleh</dt><dd>${r.by}</dd><dt>Disetujui</dt><dd>${r.spv}</dd><dt>Saldo setelah</dt><dd class="num">Rp ${fmt(r.bal)}</dd></dl>
        <button class="btn block mt12" data-open-src>${svg('file', 'sm')} Buka transaksi sumber</button>
      </div>` : '<div class="empty small">Klik baris untuk melihat jurnal dan pembuat/penyetuju.</div>'}
    </div>`
  aside.querySelector('[data-open-src]')?.addEventListener('click', () => toast('Buka transaksi sumber', `Simulasi: ${SRC[r.src].label} <span class="mono">${r.no}</span>.`))
}

function select(no) { S.selected = no; main.querySelectorAll('[data-inq-rows] tr').forEach((tr) => tr.classList.toggle('selected', tr.dataset.no === no)); renderAside() }

/* ── Event filter ── */
$('[data-inq-type]').addEventListener('click', (e) => { const b = e.target.closest('[data-type]'); if (b && b.dataset.type !== S.type) { setType(b.dataset.type); history.replaceState(null, '', `?type=${b.dataset.type}`) } })
$('[data-inq-run]').addEventListener('click', run)
document.querySelectorAll('.inq-filter .input').forEach((i) => {
  i.addEventListener('input', () => { if (i.classList.contains('invalid')) { i.classList.remove('invalid'); i.closest('.field').querySelector('.err')?.remove() } })
  i.addEventListener('keydown', (e) => { if (e.key === 'Enter') run() })
})
document.querySelectorAll('[data-range]').forEach((b) => b.addEventListener('click', () => {
  const k = b.dataset.range; let f, t = sysD
  if (k === 'today') f = sysD
  else if (k === '7') f = addD(sysD, -6)
  else if (k === 'month') f = new Date(sysD.getFullYear(), sysD.getMonth(), 1)
  else { f = new Date(sysD.getFullYear(), sysD.getMonth() - 1, 1); t = new Date(sysD.getFullYear(), sysD.getMonth(), 0) }
  $('[data-inq-from]').value = fmtD(f); $('[data-inq-to]').value = fmtD(t)
  clearErrs()
}))
$('[data-inq-export]').addEventListener('click', () => toast('Export dimulai', `Simulasi: mutasi_${S.acct.code}_${fmtD(S.from)}_${fmtD(S.to)}.xlsx (${fmt(filtered().length)} baris sesuai filter).`, 'pos'))
$('[data-inq-print]').addEventListener('click', () => toast('Cetak', 'Simulasi: rekening koran PDF untuk periode terpilih.'))

/* ── Inisialisasi dari URL: ?type=bank|kas&acct=<kode>&auto=1 ── */
const P = new URLSearchParams(location.search)
setType(P.get('type') === 'kas' ? 'kas' : 'bank')
const month1 = new Date(sysD.getFullYear(), sysD.getMonth(), 1)
$('[data-inq-from]').value = fmtD(month1); $('[data-inq-to]').value = SYS
if (P.get('acct')) {
  let a = ACCOUNTS[S.type].find((x) => x.code === P.get('acct'))
  if (!a && P.get('name')) { a = { code: P.get('acct'), name: P.get('name'), inst: P.get('inst') || 'Bank', no: P.get('no') || '', gl: P.get('gl') || '—', bal: Number(P.get('bal')) || 0, branch: P.get('branch') || '—' }; ACCOUNTS[S.type].push(a); setType(S.type) }
  if (a) { $('[data-inq-acct]').value = label(a); if (P.get('auto')) run() }
}
}
