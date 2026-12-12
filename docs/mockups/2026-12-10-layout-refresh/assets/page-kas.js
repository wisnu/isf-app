// Simulasi master Kas: kartu/tabel, tab/cari/cabang, riwayat per kas, Lihat · Edit · Nonaktifkan/Aktifkan · Setor ke bank (+ validasi).
// Dibungkus blok agar tidak bentrok dengan global shell.js (script klasik berbagi scope)
{
const { svg, renderIcons, fmt, parseNum, esc, short, toast, modal, sleep, viewRecord, fakeAudit } = window.Mock
const $ = (s) => document.querySelector(s)
const LIMIT_TRX = 5000000
const BANKS = ['Zakat Maal · BSI 7012 3456 78', 'Infaq / Sedekah · BSI 7012 3456 91', 'Operasional Amil · BCA 524 019 8812']

const kas = [
  { code: 'KS-001', name: 'Brankas Utama Pusat', branch: '001 · Pusat', holder: 'Siti Nurhaliza', init: 'SN', bal: 48250000, limit: 75000000, last: '14.05 hari ini', status: 'A', gl: '110101', opened: '02-01-2019' },
  { code: 'KS-002', name: 'Kas Teller Penerimaan', branch: '001 · Pusat', holder: 'Dimas Pratama', init: 'DP', bal: 12730000, limit: 20000000, last: '13.40 hari ini', status: 'A', gl: '110102', opened: '02-01-2019' },
  { code: 'KS-003', name: 'Kas Cabang Bandung', branch: '002 · Bandung', holder: 'Yusuf Hidayat', init: 'YH', bal: 31900000, limit: 30000000, last: '12.15 hari ini', status: 'A', gl: '110103', opened: '11-03-2020' },
  { code: 'KS-004', name: 'Kas Gerai Masjid Raya', branch: '001 · Pusat', holder: 'Aisyah Putri', init: 'AP', bal: 4120000, limit: 10000000, last: '09-12-2026 17.30', status: 'A', gl: '110104', opened: '05-06-2022' },
  { code: 'KS-005', name: 'Kas Event Ramadhan', branch: '001 · Pusat', holder: 'Fajar Nugroho', init: 'FN', bal: 0, limit: 15000000, last: 'Ditutup 15-04-2026', status: 'N', gl: '110106', opened: '01-03-2024' },
  { code: 'KS-006', name: 'Kas Cabang Bekasi', branch: '003 · Bekasi', holder: 'Rina Maharani', init: 'RM', bal: 23400000, limit: 30000000, last: '10.02 hari ini', status: 'A', gl: '110105', opened: '20-08-2021' },
]
const HIST = [
  ['in', 'Zakat Maal · Bpk. Hendra', 'PH-2612-0421', 5000000, '14.05', 'Hari ini, 10-12-2026'], ['in', 'Infaq kotak Jumat', 'PH-2612-0417', 3415000, '11.20', 'Hari ini, 10-12-2026'],
  ['out', 'Uang muka kegiatan baksos', 'UM-2612-0032', -2000000, '10.30', 'Hari ini, 10-12-2026'], ['swap', 'Setor ke BSI Zakat Maal', 'TR-2612-0014', -20000000, '09.05', 'Hari ini, 10-12-2026'],
  ['in', 'Zakat Fitrah (12 muzakki)', 'PH-2612-0398', 540000, '16.48', 'Kemarin, 09-12-2026'], ['out', 'Penyaluran santunan yatim', 'PY-2612-0088', -4500000, '15.10', 'Kemarin, 09-12-2026'],
]
const history = Object.fromEntries(kas.map((k, i) => [k.code, k.status === 'N' ? [] : HIST.slice(i % 2, 6 - (i % 3)).map((h) => [...h])]))

const st = { tab: '', q: '', branch: '', mode: 'cards', selected: 'KS-001', hTab: 'all' }
const byCode = (c) => kas.find((k) => k.code === c)
const over = (k) => k.status === 'A' && k.bal > k.limit
$('[data-kas-branch]').insertAdjacentHTML('beforeend', [...new Set(kas.map((k) => k.branch))].map((b) => `<option>${b}</option>`).join(''))

const statusBadge = (k) => k.status === 'P' ? `<span class="badge b-warn">${svg('clock')}Menunggu otorisasi</span>` : k.status === 'N' ? '<span class="badge b-mute">Nonaktif</span>' : over(k) ? `<span class="badge b-warn">${svg('alert')}Di atas limit</span>` : `<span class="badge b-pos">${svg('check')}Aktif</span>`
function filtered(ignoreTab = false) {
  const q = st.q.trim().toLowerCase()
  return kas.filter((k) => (ignoreTab || !st.tab || (st.tab === 'over' ? over(k) : k.status === st.tab)) && (!st.branch || k.branch === st.branch) &&
    (!q || [k.code, k.name, k.holder].some((v) => v.toLowerCase().includes(q))))
}

function renderTabs() {
  const base = filtered(true)
  const T = [['', 'Semua', base.length], ['A', 'Aktif', base.filter((k) => k.status === 'A').length], ['over', 'Perlu setor', base.filter(over).length], ['N', 'Nonaktif', base.filter((k) => k.status === 'N').length], ['P', 'Menunggu otorisasi', base.filter((k) => k.status === 'P').length]]
  $('[data-kas-tabs]').innerHTML = T.filter(([k, , n]) => k !== 'P' || n).map(([k, l, n]) => `<button class="tab ${st.tab === k ? 'active' : ''}" role="tab" data-t="${k}">${l} <span class="n">${n}</span></button>`).join('')
}

function actionsFor(k, compact = false) {
  const lock = k.status === 'N' ? ['react', 'refresh', 'Aktifkan kembali'] : ['deact', 'lock', 'Nonaktifkan']
  const dis = k.status === 'P' ? 'disabled' : ''
  if (compact) return `<button class="btn ghost sm icon" data-a="view" title="Lihat detail" aria-label="Lihat ${esc(k.name)}">${svg('eye', 'sm')}</button><button class="btn ghost sm icon" data-a="edit" title="Edit" aria-label="Edit ${esc(k.name)}" ${dis}>${svg('pencil', 'sm')}</button><button class="btn ghost sm icon" data-a="${lock[0]}" title="${lock[2]}" aria-label="${lock[2]} ${esc(k.name)}" ${dis}>${svg(lock[1], 'sm')}</button>`
  // Kas di atas limit: "Setor ke bank" jadi aksi utama, Lihat/Edit menjadi ikon agar tetap satu baris
  if (over(k)) return `<button class="btn sm primary" data-a="deposit">${svg('landmark', 'sm')} Setor ke bank</button>
    <button class="btn sm icon" data-a="view" title="Lihat detail" aria-label="Lihat detail">${svg('eye', 'sm')}</button>
    <button class="btn sm icon" data-a="edit" title="Edit" aria-label="Edit" ${dis}>${svg('pencil', 'sm')}</button>
    <button class="btn sm icon" data-a="${lock[0]}" title="${lock[2]}" aria-label="${lock[2]}" ${dis}>${svg(lock[1], 'sm')}</button>`
  return `<button class="btn sm" data-a="view">${svg('eye', 'sm')} Lihat</button>
    <button class="btn sm" data-a="edit" ${dis}>${svg('pencil', 'sm')} Edit</button>
    <button class="btn sm icon" data-a="${lock[0]}" title="${lock[2]}" aria-label="${lock[2]}" ${dis}>${svg(lock[1], 'sm')}</button>`
}

function renderView() {
  const list = filtered(), host = $('[data-kas-view]')
  if (!list.length) { host.innerHTML = `<div class="card"><div class="empty">${svg('search')}<div class="mt8 fw6">Tidak ada kas yang cocok</div></div></div>`; renderIcons(host); return summary() }
  if (st.mode === 'cards') {
    host.innerHTML = `<div class="cards">${list.map((k) => {
      const pct = k.limit ? Math.round(k.bal / k.limit * 100) : 0
      return `<article class="card cash-card ${k.code === st.selected ? 'selected' : ''}" data-code="${k.code}" tabindex="0">
        <div class="top"><div class="ico ${k.status === 'N' ? 't-info' : over(k) ? 't-warn' : 't-primary'}">${svg(k.status === 'N' ? 'lock' : 'wallet')}</div>
          <div class="grow"><div class="title ${k.status === 'N' ? 'muted' : ''}">${esc(k.name)}</div><div class="code mono">${k.code} · ${k.branch.replace(' · ', ' ')}</div></div>${statusBadge(k)}</div>
        <div><div class="amt ${k.status === 'N' ? 'muted' : ''}">Rp ${fmt(k.bal)}</div>
          <div class="meter mt8"><i class="${over(k) ? 'bg-warn' : 'bg-primary'}" style="width:${Math.min(100, pct)}%"></i></div>
          <div class="row between xs mt4"><span class="${over(k) ? 'neg fw6' : 'muted'}">${k.status === 'N' ? k.last : `${pct}% dari limit ${short(k.limit)}`}</span><span class="muted">${k.status === 'N' ? '—' : k.last}</span></div></div>
        <div class="who"><div class="avatar soft">${k.init}</div><div class="cell-2"><span class="fw6">${esc(k.holder)}</span><small class="muted">Pemegang kas</small></div></div>
        <div class="row wrap gap6">${actionsFor(k)}</div>
      </article>`
    }).join('')}</div>`
  } else {
    host.innerHTML = `<div class="card list-card"><div class="pager2"><span>Menampilkan <b>1–${list.length}</b> dari <b>${list.length}</b> kas</span></div><div class="tbl-wrap"><table class="tbl nowrap">
      <thead><tr><th>Kas</th><th>Cabang</th><th>Pemegang</th><th class="r">Saldo</th><th class="r">Limit</th><th>Status</th><th class="c">Aksi</th></tr></thead>
      <tbody>${list.map((k) => `<tr data-code="${k.code}" class="${k.code === st.selected ? 'selected' : ''}" tabindex="0">
        <td><div class="cell-2"><span class="strong">${esc(k.name)}</span><small class="mono">${k.code}</small></div></td><td>${k.branch}</td><td>${esc(k.holder)}</td>
        <td class="r num strong">${fmt(k.bal)}</td><td class="r num dim">${fmt(k.limit)}</td><td>${statusBadge(k)}</td><td class="act c">${actionsFor(k, true)}</td></tr>`).join('')}</tbody></table></div></div>`
  }
  summary()
}

function summary() {
  const act = kas.filter((k) => k.status !== 'N'), total = act.reduce((s, k) => s + k.bal, 0), nOver = kas.filter(over).length
  $('[data-kas-summary]').innerHTML = `<b>${kas.length} kas fisik</b> · ${kas.filter((k) => k.status === 'A').length} aktif · total saldo <b>${short(total)}</b>${nOver ? ` · <span class="neg fw6">${nOver} kas melebihi limit</span>` : ''}`
  $('[data-kpi="total"]').textContent = short(total); $('[data-kpi="total-k"]').textContent = `Total saldo ${act.length} kas`; $('[data-kpi="over"]').textContent = nOver
}

function renderPanel() {
  const k = byCode(st.selected), h = history[k.code] || []
  const list = h.filter((x) => st.hTab === 'all' || (st.hTab === 'in' ? x[3] > 0 : x[3] < 0))
  let run = k.bal; const days = {}
  list.forEach((x) => { (days[x[5]] ||= []).push({ x, sisa: run }); run -= x[3] })
  $('[data-kas-panel]').innerHTML = `<div class="card">
    <div class="card-head"><div><h2 class="card-title">Riwayat keluar-masuk</h2><div class="card-sub">${esc(k.name)} · ${k.code}</div></div><span class="badge b-mute">7 hari</span></div>
    <div class="card-tabs"><div class="tabs" data-htabs>${[['all', 'Semua'], ['in', 'Masuk'], ['out', 'Keluar']].map(([t, l]) => `<button class="tab ${st.hTab === t ? 'active' : ''}" data-h="${t}">${l} <span class="n">${h.filter((x) => t === 'all' || (t === 'in' ? x[3] > 0 : x[3] < 0)).length}</span></button>`).join('')}</div></div>
    ${Object.keys(days).length ? Object.entries(days).map(([d, xs]) => `<div class="feed-day">${d}</div><ul class="feed">${xs.map(({ x, sisa }) => `<li class="${x.isNew ? 'new' : ''}"><div class="ic">${svg(x[0], 'sm')}</div><div class="t"><div>${esc(x[1])}</div><small class="mono">${x[2]} · ${k.holder.split(' ')[0]} ${k.holder.split(' ')[1]?.[0] || ''}.</small></div><div class="amt ${x[3] > 0 ? 'pos' : 'neg'}">${x[3] > 0 ? '+' : '−'}${fmt(Math.abs(x[3]))}<small>${x[4]} · sisa ${short(sisa).replace('Rp ', '')}</small></div></li>`).join('')}</ul>`).join('') : '<div class="empty small">Belum ada mutasi dalam 7 hari.</div>'}
    <div class="card-pad grid g2"><button class="btn" data-a="mutasi">${svg('history', 'sm')} Lihat semua mutasi</button><button class="btn ghost" data-a="report">${svg('sheet', 'sm')} Laporan harian</button></div></div>
    <span class="anno-tag">Pola "Riwayat" seperti capture Stok — klik kartu → riwayat kas tsb.</span>`
}

function select(code) { st.selected = code; document.querySelectorAll('[data-kas-view] [data-code]').forEach((el) => el.classList.toggle('selected', el.dataset.code === code)); renderPanel() }
const refresh = () => { renderTabs(); renderView(); renderPanel() }

/* ── Form kas (baru/edit) ── */
function kasForm(k) {
  const isEdit = !!k
  return modal({
    title: isEdit ? 'Edit kas ' + k.code : 'Kas baru', okText: 'Simpan & submit', wide: true,
    body: `<div class="grid g2">
      <div class="field required span2"><label>Nama kas <span class="req">*</span></label><input class="input" name="name" required placeholder="Wajib diisi" value="${isEdit ? esc(k.name) : ''}"></div>
      <div class="field required"><label>Cabang <span class="req">*</span></label><select class="input" name="branch" required ${isEdit ? 'disabled' : ''}><option value="">— pilih cabang —</option>${['001 · Pusat', '002 · Bandung', '003 · Bekasi'].map((b) => `<option ${isEdit && k.branch === b ? 'selected' : ''}>${b}</option>`).join('')}</select></div>
      <div class="field required"><label>Pemegang kas <span class="req">*</span></label><input class="input" name="holder" required placeholder="Wajib diisi" value="${isEdit ? esc(k.holder) : ''}"><span class="help">Di aplikasi memakai SearchSelect pegawai.</span></div>
      <div class="field required"><label>Limit saldo (Rp) <span class="req">*</span> <span class="anno-tag">usulan</span></label><input class="input amount" name="limit" required placeholder="Wajib diisi" inputmode="numeric" value="${isEdit ? fmt(k.limit) : ''}"><span class="help">Di atas limit → status "Perlu setor".</span></div>
      <div class="field"><label>Akun GL</label><input class="input mono" disabled value="${isEdit ? k.gl : 'otomatis (1101xx)'}"></div>
    </div>
    <div class="note info">${svg('shield', 'sm')}<p>Perubahan master kas masuk antrean <b>Otorisasi</b> sebelum berlaku.</p></div>`,
    onOk: async (root) => {
      const f = (n) => root.querySelector(`[name="${n}"]`), v = (n) => f(n).value.trim()
      root.querySelectorAll('.err').forEach((e) => e.remove()); root.querySelectorAll('.invalid').forEach((e) => e.classList.remove('invalid'))
      const errs = []
      if (!v('name')) errs.push(['name', 'Nama kas wajib diisi.'])
      else if (kas.some((x) => x.name.toLowerCase() === v('name').toLowerCase() && x !== k)) errs.push(['name', 'Nama kas sudah dipakai.'])
      if (!isEdit && !v('branch')) errs.push(['branch', 'Pilih cabang.'])
      if (!v('holder')) errs.push(['holder', 'Pemegang kas wajib diisi.'])
      const lim = parseNum(v('limit'))
      if (!v('limit')) errs.push(['limit', 'Limit saldo wajib diisi.'])
      else if (!(lim > 0)) errs.push(['limit', 'Limit harus angka lebih dari 0.'])
      else if (isEdit && lim < k.bal) errs.push(['limit', `Limit di bawah saldo saat ini (Rp ${fmt(k.bal)}); kas akan langsung "Perlu setor".`])
      if (errs.length) { errs.forEach(([n, m]) => { f(n).classList.add('invalid'); f(n).closest('.field').insertAdjacentHTML('beforeend', `<span class="err">${svg('alert', 'sm')}${esc(m)}</span>`) }); f(errs[0][0]).focus(); toast('Periksa kembali form', `${errs.length} isian perlu diperbaiki.`, 'neg'); return false }
      await sleep(700)
      const init = v('holder').split(/\s+/).map((w) => w[0]).join('').slice(0, 2).toUpperCase()
      if (isEdit) Object.assign(k, { name: v('name'), holder: v('holder'), init, limit: lim, status: 'P' })
      else { const code = 'KS-' + String(kas.length + 1).padStart(3, '0'); kas.push({ code, name: v('name'), branch: v('branch'), holder: v('holder'), init, bal: 0, limit: lim, last: 'baru', status: 'P', gl: '—', opened: '10-12-2026' }); history[code] = []; st.selected = code; st.tab = ''; st.q = ''; st.branch = ''; $('[data-kas-q]').value = ''; $('[data-kas-branch]').value = '' }
      toast(isEdit ? 'Perubahan dikirim ke Otorisasi' : 'Kas baru dikirim ke Otorisasi', 'Status: Menunggu otorisasi (PENDING).', 'pos')
    },
  })
}

/* ── Aksi ── */
function doAction(act, k) {
  if (act === 'view') viewRecord({
    title: 'Kas ' + k.code,
    head: `<div class="view-head"><div class="ico t-primary">${svg('wallet')}</div><div class="grow"><div class="fw7">${esc(k.name)}</div><div class="xs muted mono">${k.code} · ${k.branch}</div></div>${statusBadge(k)}</div>`,
    sections: [
      { title: 'Data kas', rows: [['Kode', `<span class="mono">${k.code}</span>`], ['Nama', esc(k.name)], ['Cabang', k.branch], ['Pemegang kas', esc(k.holder)], ['Tgl dibuat', k.opened]] },
      { title: 'Saldo & akuntansi', rows: [['Saldo per 10-12-2026', `<b class="num">Rp ${fmt(k.bal)}</b>`], ['Limit saldo (usulan)', `Rp ${fmt(k.limit)}`], ['Pemakaian limit', k.limit ? Math.round(k.bal / k.limit * 100) + '%' : '—'], ['Akun GL', `<span class="mono">${k.gl}</span>`], ['Mutasi terakhir', k.last]] },
    ],
    audit: fakeAudit(k.code, k.opened, k.status),
    actions: [
      { label: 'Edit', icon: 'pencil', disabled: k.status === 'P', onClick: () => doAction('edit', k) },
      k.status === 'N' ? { label: 'Aktifkan kembali', icon: 'refresh', onClick: () => doAction('react', k) } : { label: 'Nonaktifkan', icon: 'lock', disabled: k.status === 'P', onClick: () => doAction('deact', k) },
    ],
  })
  if (act === 'edit') kasForm(k).then((ok) => ok && refresh())
  if (act === 'mutasi') location.href = `inquiry-mutasi.html?type=kas&acct=${k.code}&auto=1`
  if (act === 'report') toast('Buka laporan', `Simulasi: Transaksi Kas Harian · ${k.code}.`)
  if (act === 'deact' || act === 'react') {
    const on = act === 'react'
    modal({ title: on ? 'Aktifkan kembali kas?' : 'Nonaktifkan kas?', okText: on ? 'Aktifkan' : 'Nonaktifkan',
      body: `<p class="p0"><b>${esc(k.name)}</b> (${k.code}) ${on ? 'bisa dipakai lagi untuk transaksi' : 'tidak bisa dipakai untuk transaksi baru'} setelah disetujui.</p>
        ${!on && k.bal ? `<div class="note warn">${svg('alert', 'sm')}<p>Saldo masih <b>Rp ${fmt(k.bal)}</b>. Setor ke bank terlebih dulu sampai saldo 0.</p></div>` : ''}
        <div class="field required"><label>Alasan <span class="req">*</span></label><textarea class="input" name="reason" required placeholder="Wajib diisi"></textarea></div>`,
      onOk: async (root) => {
        const rs = root.querySelector('[name="reason"]'); root.querySelector('.err')?.remove(); rs.classList.remove('invalid')
        if (!on && k.bal) { toast('Tidak bisa dinonaktifkan', 'Saldo kas harus 0. Gunakan "Setor ke bank".', 'neg'); return false }
        if (rs.value.trim().length < 5) { rs.classList.add('invalid'); rs.closest('.field').insertAdjacentHTML('beforeend', `<span class="err">${svg('alert', 'sm')}Alasan minimal 5 karakter.</span>`); rs.focus(); return false }
        await sleep(500); k.status = 'P'; toast('Dikirim ke Otorisasi', `${on ? 'Pengaktifan' : 'Penonaktifan'} menunggu persetujuan supervisor.`, 'pos')
      },
    }).then((ok) => ok && refresh())
  }
  if (act === 'deposit') {
    const suggest = Math.max(0, k.bal - Math.round(k.limit * 0.5))
    modal({ title: 'Setor ke bank · ' + k.name, okText: 'Simpan & submit',
      body: `<dl class="dl"><dt>Saldo kas</dt><dd class="num">Rp ${fmt(k.bal)}</dd><dt>Limit</dt><dd class="num">Rp ${fmt(k.limit)}</dd></dl>
        <div class="field required"><label>Rekening tujuan <span class="req">*</span></label><select class="input" name="to" required><option value="">— pilih rekening —</option>${BANKS.map((b) => `<option>${b}</option>`).join('')}</select></div>
        <div class="field required"><label>Jumlah setor (Rp) <span class="req">*</span></label><input class="input amount" name="amt" required placeholder="Wajib diisi" inputmode="numeric" value="${fmt(suggest)}"><span class="help">Saran: sisakan 50% limit (Rp ${fmt(Math.round(k.limit * 0.5))}).</span></div>`,
      onOk: async (root) => {
        const f = (n) => root.querySelector(`[name="${n}"]`); root.querySelectorAll('.err').forEach((e) => e.remove()); root.querySelectorAll('.invalid').forEach((e) => e.classList.remove('invalid'))
        const errs = [], amt = parseNum(f('amt').value)
        if (!f('to').value) errs.push(['to', 'Pilih rekening tujuan.'])
        if (!f('amt').value.trim()) errs.push(['amt', 'Jumlah wajib diisi.'])
        else if (!(amt > 0)) errs.push(['amt', 'Jumlah harus lebih dari 0.'])
        else if (amt > k.bal) errs.push(['amt', `Melebihi saldo kas (Rp ${fmt(k.bal)}).`])
        if (errs.length) { errs.forEach(([n, m]) => { f(n).classList.add('invalid'); f(n).closest('.field').insertAdjacentHTML('beforeend', `<span class="err">${svg('alert', 'sm')}${esc(m)}</span>`) }); f(errs[0][0]).focus(); return false }
        await sleep(800)
        const pending = amt > LIMIT_TRX
        if (!pending) { k.bal -= amt; history[k.code].unshift(Object.assign(['swap', 'Setor ke ' + f('to').value.split(' · ')[1], 'TR-2612-0021', -amt, '14.36', 'Hari ini, 10-12-2026'], { isNew: true })) }
        toast(pending ? 'Setoran masuk antrean Otorisasi' : 'Setoran tercatat', pending ? `Rp ${fmt(amt)} melebihi limit Anda (Rp ${fmt(LIMIT_TRX)}) → PENDING. Saldo berubah setelah disetujui.` : `TR-2612-0021 · Rp ${fmt(amt)} · saldo kas Rp ${fmt(k.bal)}.`, 'pos')
      },
    }).then((ok) => ok && refresh())
  }
}

/* ── Event ── */
$('[data-kas-tabs]').addEventListener('click', (e) => { const t = e.target.closest('[data-t]'); if (!t) return; st.tab = t.dataset.t; renderTabs(); renderView() })
$('[data-kas-q]').addEventListener('input', (e) => { st.q = e.target.value; renderTabs(); renderView() })
$('[data-kas-branch]').addEventListener('change', (e) => { st.branch = e.target.value; renderTabs(); renderView() })
$('[data-kas-mode]').addEventListener('click', (e) => { const t = e.target.closest('[data-mode]'); if (!t) return; st.mode = t.dataset.mode; $('[data-kas-mode]').querySelectorAll('[data-mode]').forEach((x) => x.classList.toggle('active', x === t)); renderView() })
$('[data-kas-view]').addEventListener('click', (e) => { const c = e.target.closest('[data-code]'); if (!c) return; select(c.dataset.code); const b = e.target.closest('[data-a]'); if (b && !b.disabled) doAction(b.dataset.a, byCode(c.dataset.code)) })
$('[data-kas-view]').addEventListener('keydown', (e) => { const c = e.target.closest('[data-code]'); if (c && e.key === 'Enter' && e.target === c) select(c.dataset.code) })
$('[data-kas-panel]').addEventListener('click', (e) => {
  const t = e.target.closest('[data-h]'); if (t) { st.hTab = t.dataset.h; renderPanel(); return }
  const b = e.target.closest('[data-a]'); if (b) doAction(b.dataset.a, byCode(st.selected))
})
$('[data-kas-new]').addEventListener('click', () => kasForm(null).then((ok) => ok && refresh()))

refresh()
}
