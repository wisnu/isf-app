// Simulasi halaman Rekening Bank: 46 rekening fiktif, tab/cari/filter, sort, pager atas, panel detail, form + validasi.
// Dibungkus blok agar tidak bentrok dengan global shell.js (script klasik berbagi scope)
{
const { svg, renderIcons, fmt, esc, short, toast, modal, createPager, sleep, viewRecord, fakeAudit } = window.Mock

const BANKS = {
  BSI: { name: 'Bank Syariah Indonesia', logo: 'lg-bsi', label: 'BSI' },
  BMI: { name: 'Bank Muamalat', logo: 'lg-bmi', label: 'BMI' },
  BCAS: { name: 'BCA Syariah', logo: 'lg-bca', label: 'BCAS' },
  BCA: { name: 'Bank Central Asia', logo: 'lg-bca', label: 'BCA' },
  MDR: { name: 'Bank Mandiri', logo: 'lg-mdr', label: 'MDR' },
  BJBS: { name: 'BJB Syariah', logo: 'lg-bjb', label: 'BJBS' },
}
const BRANCHES = ['001 · Pusat', '002 · Bandung', '003 · Bekasi', '004 · Bogor', '005 · Depok']
const PURPOSES = [['Zakat Maal', 'Zakat Maal'], ['Infaq / Sedekah', 'Infaq Umum'], ['Wakaf Tunai', 'Wakaf Tunai'], ['Dana Kemanusiaan', 'Infaq Bencana'],
  ['Operasional Amil', 'Dana Amil'], ['Zakat Fitrah', 'Zakat Fitrah'], ['Anak Yatim', 'Infaq Anak Yatim'], ['Qurban', 'Infaq Qurban'], ['Pendidikan', 'Infaq Pendidikan'], ['Payroll Mitra', 'Zakat Profesi']]
const BANK_KEYS = Object.keys(BANKS)

let seed = 11
const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647
const pick = (arr) => arr[Math.floor(rnd() * arr.length)]
const rows = []
BRANCHES.forEach((br, bi) => {
  const n = bi === 0 ? 14 : 8
  for (let i = 0; i < n; i++) {
    const [purpose, product] = PURPOSES[(i + bi) % PURPOSES.length]
    const bank = bi === 0 && i < 3 ? 'BSI' : pick(BANK_KEYS)
    const usd = bi === 0 && i === 9
    const no = String(Math.floor(rnd() * 9e9 + 1e9)).replace(/(\d{4})(\d{4})(\d+)/, '$1 $2 $3')
    const bal = usd ? 12450 : Math.round(rnd() * rnd() * 5200) * 250000
    rows.push({
      code: `1101-${String(bi + 1).padStart(2, '0')}${String(i + 1).padStart(2, '0')}`,
      name: purpose + (bi ? ' ' + br.split(' · ')[1] : ''), product, bank, bankName: BANKS[bank].name, no, branch: br,
      cur: usd ? 'USD' : 'IDR', bal, idr: usd ? bal * 15840 : bal, status: 'A',
      gl: '1102' + String((i % 10) + 1).padStart(2, '0'), opened: `${String(1 + Math.floor(rnd() * 27)).padStart(2, '0')}-${String(1 + Math.floor(rnd() * 12)).padStart(2, '0')}-${2015 + Math.floor(rnd() * 10)}`,
      trend: Array.from({ length: 6 }, () => 3 + Math.floor(rnd() * 8)),
    })
  }
})
rows[9].name = 'Penampungan Valas'
;[13, 21, 37].forEach((i) => { rows[i].status = 'N'; rows[i].bal = 0; rows[i].idr = 0; rows[i].name += ' (lama)' })
rows[3].status = 'P'
rows.find((r) => r.cur === 'USD').trend[5] = 10

/* ── State ── */
const $ = (s) => document.querySelector(s)
const st = { tab: '', q: '', branch: '', bank: '', cur: '', sort: 'code', dir: 1, selected: rows[0].code }
const rowsEl = $('[data-bank-rows]')
const pager = createPager($('[data-bank-pager]'), { size: 25, noun: 'rekening', onChange: () => { renderRows(); rowsEl.closest('.tbl-wrap').scrollTop = 0 } })
const byCode = (c) => rows.find((r) => r.code === c)
const TABS = [['', 'Semua'], ['A', 'Aktif'], ['N', 'Nonaktif'], ['P', 'Menunggu otorisasi']]

$('[data-bank-f="branch"]').insertAdjacentHTML('beforeend', BRANCHES.map((b) => `<option>${b}</option>`).join(''))
$('[data-bank-f="bank"]').insertAdjacentHTML('beforeend', BANK_KEYS.map((k) => `<option value="${k}">${BANKS[k].name}</option>`).join(''))

function filtered(ignoreTab = false) {
  const q = st.q.trim().toLowerCase()
  const list = rows.filter((r) =>
    (ignoreTab || !st.tab || r.status === st.tab) && (!st.branch || r.branch === st.branch) && (!st.bank || r.bank === st.bank) && (!st.cur || r.cur === st.cur) &&
    (!q || [r.code, r.name, r.bankName, r.no.replace(/\s/g, ''), r.no].some((v) => v.toLowerCase().includes(q))))
  return [...list].sort((x, y) => { const a = x[st.sort], b = y[st.sort]; return (typeof a === 'string' ? a.localeCompare(b, 'id') : a - b) * st.dir })
}
const statusBadge = (s) => s === 'A' ? `<span class="badge b-pos">${svg('check')}Aktif</span>` : s === 'N' ? '<span class="badge b-mute">Nonaktif</span>' : `<span class="badge b-warn">${svg('clock')}Menunggu otorisasi</span>`
const logo = (r) => `<div class="bank-logo ${BANKS[r.bank].logo}">${BANKS[r.bank].label}</div>`
const rowActions = (r) => `<button class="btn ghost sm icon" data-row-act="view" title="Lihat detail" aria-label="Lihat ${esc(r.name)}">${svg('eye', 'sm')}</button><button class="btn ghost sm icon" data-row-act="edit" title="${r.status === 'P' ? 'Sedang menunggu otorisasi' : 'Edit'}" aria-label="Edit ${esc(r.name)}" ${r.status === 'P' ? 'disabled' : ''}>${svg('pencil', 'sm')}</button>${r.status === 'N' ? `<button class="btn ghost sm icon" data-row-act="react" title="Aktifkan kembali" aria-label="Aktifkan ${esc(r.name)}">${svg('refresh', 'sm')}</button>` : `<button class="btn ghost sm icon" data-row-act="deact" title="${r.status === 'P' ? 'Sedang menunggu otorisasi' : 'Nonaktifkan'}" aria-label="Nonaktifkan ${esc(r.name)}" ${r.status === 'P' ? 'disabled' : ''}>${svg('lock', 'sm')}</button>`}`
const money = (r) => r.cur === 'USD' ? `${fmt(r.bal)},00<small class="muted"> ≈ ${short(r.idr)}</small>` : fmt(r.bal)

function renderTabs() {
  const base = filtered(true)
  $('[data-bank-tabs]').innerHTML = TABS.map(([k, n]) => `<button class="tab ${st.tab === k ? 'active' : ''}" role="tab" aria-selected="${st.tab === k}" data-st="${k}">${n} <span class="n">${base.filter((r) => !k || r.status === k).length}</span></button>`).join('')
}

function renderRows() {
  const list = filtered()
  pager.setTotal(list.length)
  const page = list.slice(pager.offset, pager.offset + pager.size)
  rowsEl.innerHTML = page.length ? page.map((r) => `
    <tr data-code="${r.code}" tabindex="0" class="${r.code === st.selected ? 'selected' : ''}">
      <td><div class="cell-2"><span class="strong ${r.status === 'N' ? 'dim' : ''}">${esc(r.name)}</span><small class="mono">${r.code}</small></div></td>
      <td><div class="who">${logo(r)}<div class="cell-2"><span class="${r.status === 'N' ? 'dim' : ''}">${r.bankName}</span><small class="mono">${r.no}</small></div></div></td>
      <td class="${r.status === 'N' ? 'dim' : ''}">${r.branch}</td><td class="c ${r.status === 'N' ? 'dim' : ''}">${r.cur}</td>
      <td class="r num ${r.status === 'N' ? 'dim' : 'strong'}"><div class="cell-2">${money(r)}</div></td>
      <td>${statusBadge(r.status)}</td>
      <td class="act c">${rowActions(r)}</td>
    </tr>`).join('')
    : `<tr><td colspan="7"><div class="empty">${svg('search')}<div class="mt8 fw6">Tidak ada rekening yang cocok</div><div class="small">Ubah kata kunci atau filter.</div></div></td></tr>`
  renderIcons(rowsEl)
  const act = rows.filter((r) => r.status === 'A'), idr = rows.filter((r) => r.cur === 'IDR' && r.status !== 'N')
  const total = idr.reduce((s, r) => s + r.bal, 0), pend = rows.filter((r) => r.status === 'P').length
  $('[data-bank-summary]').innerHTML = `<b>${rows.length} rekening</b> · ${act.length} aktif · ${BRANCHES.length} cabang · total saldo <b>${short(total)}</b>${pend ? ` · ${pend} perubahan menunggu otorisasi` : ''}`
  $('[data-kpi="total"]').textContent = short(total)
  $('[data-kpi="total-k"]').textContent = `Total saldo IDR · ${idr.length} rekening`
  $('[data-kpi="pending"]').textContent = pend
}

function renderPanel() {
  const r = byCode(st.selected); const host = $('[data-bank-panel]')
  if (!r) { host.innerHTML = '<div class="card card-pad muted">Pilih rekening di tabel.</div>'; return }
  const max = Math.max(...r.trend)
  const m = ['Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des']
  host.innerHTML = `
    <div class="card"><div class="card-pad">
      <div class="row between"><div class="who">${logo(r)}<div class="cell-2"><span class="fw7">${esc(r.name)}</span><small class="muted mono">${BANKS[r.bank].label} · ${r.no}</small></div></div>${statusBadge(r.status)}</div>
      <div class="mt12 muted small">Saldo per 10-12-2026</div>
      <div class="hero-amt">${r.cur === 'USD' ? 'USD ' + fmt(r.bal) + ',00' : 'Rp ' + fmt(r.bal)}</div>
      ${r.cur === 'USD' ? `<div class="small muted mt4">≈ Rp ${fmt(r.idr)} (kurs 15.840)</div>` : `<div class="small ${r.trend[5] >= r.trend[4] ? 'pos' : 'neg'} fw6 mt4">${r.trend[5] >= r.trend[4] ? '▲' : '▼'} dibanding akhir bulan lalu</div>`}
      <div class="bars mt12" aria-label="Saldo 6 bulan terakhir">${r.trend.map((v, i) => `<div class="h${Math.max(10, Math.round(v / max * 10) * 10)} ${i === 5 ? 'on' : ''}" title="${m[i]}"></div>`).join('')}</div>
      <div class="bars-x">${m.map((x) => `<span>${x}</span>`).join('')}</div>
      <div class="divider"></div>
      <dl class="dl">
        <dt>Kode rekening</dt><dd class="mono">${r.code}</dd>
        <dt>Akun GL</dt><dd><span class="mono">${r.gl}</span> · ${BANKS[r.bank].label}</dd>
        <dt>Cabang</dt><dd>${r.branch}</dd>
        <dt>Produk dana</dt><dd>${r.product}</dd>
        <dt>Tgl buka</dt><dd class="num">${r.opened}</dd>
      </dl>
      <div class="grid g2 mt12">
        <button class="btn" data-act="view">${svg('eye', 'sm')} Lihat detail</button>
        <button class="btn" data-act="edit" ${r.status === 'P' ? 'disabled' : ''}>${svg('pencil', 'sm')} Edit</button>
      </div>
      <div class="grid g2 mt8">
        <button class="btn" data-act="mutasi">${svg('history', 'sm')} Lihat mutasi</button>
        <button class="btn ghost" data-act="ledger">${svg('book', 'sm')} Buku besar</button>
      </div>
      ${r.status === 'A' ? `<button class="btn ghost block mt8" data-act="deact">${svg('lock', 'sm')} Nonaktifkan</button>` : r.status === 'N' ? `<button class="btn ghost block mt8" data-act="react">${svg('refresh', 'sm')} Aktifkan kembali</button>` : ''}
      <div class="note ${r.status === 'P' ? 'warn' : 'info'} mt12">${svg('shield', 'sm')}<p>${r.status === 'P' ? 'Ada perubahan rekening ini yang <b>menunggu otorisasi</b>.' : 'Edit dan nonaktifkan masuk antrean <b>Otorisasi</b> sebelum berlaku.'}</p></div>
    </div></div>
    <span class="anno-tag">Panel detail menggantikan kolom Aksi &amp; modal</span>`
}

function select(code) {
  st.selected = code
  rowsEl.querySelectorAll('tr').forEach((tr) => tr.classList.toggle('selected', tr.dataset.code === code))
  renderPanel()
}
const refresh = (resetPage = true) => { renderTabs(); if (resetPage) pager.goto(1); renderRows() }

/* ── Form rekening (baru / edit) + validasi ── */
async function accountForm(r) {
  const isEdit = !!r
  await modal({
    title: isEdit ? 'Edit rekening ' + r.code : 'Rekening baru', okText: 'Simpan & submit', wide: true,
    body: `
      <div class="grid g2">
        <div class="field required span2"><label>Nama rekening <span class="req">*</span></label><input class="input" name="name" required placeholder="Wajib diisi" value="${isEdit ? esc(r.name) : ''}"></div>
        <div class="field required"><label>Bank <span class="req">*</span></label><select class="input" name="bank" required><option value="">— pilih bank —</option>${BANK_KEYS.map((k) => `<option value="${k}" ${isEdit && r.bank === k ? 'selected' : ''}>${BANKS[k].name}</option>`).join('')}</select></div>
        <div class="field required"><label>No. rekening <span class="req">*</span></label><input class="input mono" name="no" required placeholder="Wajib diisi" inputmode="numeric" value="${isEdit ? r.no : ''}"><span class="help">10–16 digit, spasi boleh.</span></div>
        <div class="field required"><label>Cabang <span class="req">*</span></label><select class="input" name="branch" required ${isEdit ? 'disabled' : ''}><option value="">— pilih cabang —</option>${BRANCHES.map((b) => `<option ${isEdit && r.branch === b ? 'selected' : ''}>${b}</option>`).join('')}</select></div>
        <div class="field required"><label>Valuta <span class="req">*</span></label><select class="input" name="cur" required ${isEdit ? 'disabled' : ''}><option ${isEdit && r.cur === 'IDR' ? 'selected' : ''}>IDR</option><option ${isEdit && r.cur === 'USD' ? 'selected' : ''}>USD</option></select></div>
        <div class="field required span2"><label>Produk dana <span class="req">*</span></label><select class="input" name="product" required><option value="">— pilih produk dana —</option>${[...new Set(PURPOSES.map((p) => p[1]))].map((p) => `<option ${isEdit && r.product === p ? 'selected' : ''}>${p}</option>`).join('')}</select><span class="help">Di aplikasi memakai <b>SearchSelect</b>.</span></div>
      </div>
      <div class="note info">${svg('shield', 'sm')}<p>Disimpan sebagai submission entity <b>bank</b> → status <b>Menunggu otorisasi</b> sampai disetujui supervisor.</p></div>`,
    onOk: async (root) => {
      const f = (n) => root.querySelector(`[name="${n}"]`)
      root.querySelectorAll('.err').forEach((e) => e.remove()); root.querySelectorAll('.invalid').forEach((e) => e.classList.remove('invalid'))
      const errs = []; const v = (n) => f(n).value.trim()
      if (!v('name')) errs.push(['name', 'Nama rekening wajib diisi.'])
      if (!v('bank')) errs.push(['bank', 'Pilih bank.'])
      const digits = v('no').replace(/\s/g, '')
      if (!digits) errs.push(['no', 'No. rekening wajib diisi.'])
      else if (!/^\d{10,16}$/.test(digits)) errs.push(['no', 'No. rekening harus 10–16 digit angka.'])
      else if (rows.some((x) => x.no.replace(/\s/g, '') === digits && x.bank === v('bank') && x !== r)) errs.push(['no', 'No. rekening ini sudah terdaftar di bank yang sama.'])
      if (!isEdit && !v('branch')) errs.push(['branch', 'Pilih cabang.'])
      if (!v('product')) errs.push(['product', 'Pilih produk dana.'])
      if (errs.length) {
        errs.forEach(([n, m]) => { f(n).classList.add('invalid'); f(n).closest('.field').insertAdjacentHTML('beforeend', `<span class="err">${svg('alert', 'sm')}${esc(m)}</span>`) })
        f(errs[0][0]).focus(); toast('Periksa kembali form', `${errs.length} isian perlu diperbaiki.`, 'neg'); return false
      }
      await sleep(700)
      const no = digits.replace(/(\d{4})(\d{4})(\d+)/, '$1 $2 $3')
      if (isEdit) Object.assign(r, { name: v('name'), bank: v('bank'), bankName: BANKS[v('bank')].name, no, product: v('product'), status: 'P' })
      else {
        const bi = BRANCHES.indexOf(v('branch')) + 1
        const seq = rows.filter((x) => x.branch === v('branch')).length + 1
        const code = `1101-${String(bi).padStart(2, '0')}${String(seq).padStart(2, '0')}`
        rows.push({ code, name: v('name'), product: v('product'), bank: v('bank'), bankName: BANKS[v('bank')].name, no, branch: v('branch'), cur: v('cur'), bal: 0, idr: 0, status: 'P', gl: '—', opened: '10-12-2026', trend: [1, 1, 1, 1, 1, 1] })
        st.selected = code; st.tab = ''; st.q = ''; st.branch = ''; st.bank = ''; st.cur = ''
        document.querySelectorAll('[data-bank-f]').forEach((s) => { s.value = '' }); $('[data-bank-q]').value = ''
      }
      toast(isEdit ? 'Perubahan dikirim ke Otorisasi' : 'Rekening baru dikirim ke Otorisasi', 'Status: Menunggu otorisasi (PENDING).', 'pos')
    },
  }).then((ok) => {
    if (!ok) return
    renderTabs()
    const i = filtered().findIndex((x) => x.code === st.selected)
    pager.setTotal(filtered().length); if (i >= 0) pager.goto(Math.floor(i / pager.size) + 1)
    renderRows(); renderPanel(); rowsEl.querySelector('tr.selected')?.scrollIntoView({ block: 'center' })
  })
}

/* ── Event ── */
$('[data-bank-tabs]').addEventListener('click', (e) => { const t = e.target.closest('[data-st]'); if (!t) return; st.tab = t.dataset.st; refresh() })
let qT; $('[data-bank-q]').addEventListener('input', (e) => { clearTimeout(qT); qT = setTimeout(() => { st.q = e.target.value; refresh() }, 150) })
document.querySelectorAll('[data-bank-f]').forEach((s) => s.addEventListener('change', () => { st[s.dataset.bankF] = s.value; refresh() }))
document.querySelectorAll('th[data-sort]').forEach((th) => th.addEventListener('click', () => {
  const k = th.dataset.sort; st.dir = st.sort === k ? -st.dir : 1; st.sort = k
  document.querySelectorAll('th[data-sort]').forEach((x) => { x.classList.remove('asc', 'desc'); x.querySelector('.arr').textContent = '↕' })
  th.classList.add(st.dir === 1 ? 'asc' : 'desc'); th.querySelector('.arr').textContent = st.dir === 1 ? '↑' : '↓'
  renderRows()
}))
rowsEl.addEventListener('click', (e) => { const tr = e.target.closest('tr[data-code]'); if (!tr) return; select(tr.dataset.code); const b = e.target.closest('[data-row-act]'); if (b) doAction(b.dataset.rowAct, byCode(tr.dataset.code)) })
rowsEl.addEventListener('keydown', (e) => {
  const tr = e.target.closest('tr[data-code]'); if (!tr) return
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); const n = e.key === 'ArrowDown' ? tr.nextElementSibling : tr.previousElementSibling; if (n?.dataset.code) { n.focus(); select(n.dataset.code) } }
})
function doAction(act, r) {
  if (act === 'view') viewRecord({
    title: 'Rekening ' + r.code,
    head: `<div class="view-head">${logo(r)}<div class="grow"><div class="fw7">${esc(r.name)}</div><div class="xs muted mono">${r.bankName} · ${r.no}</div></div>${statusBadge(r.status)}</div>`,
    sections: [
      { title: 'Rekening', rows: [['Kode rekening', `<span class="mono">${r.code}</span>`], ['Nama', esc(r.name)], ['Bank', r.bankName], ['No. rekening', `<span class="mono">${r.no}</span>`], ['Valuta', r.cur]] },
      { title: 'Akuntansi', rows: [['Cabang', r.branch], ['Produk dana', r.product], ['Akun GL', `<span class="mono">${r.gl}</span>`], ['Saldo per 10-12-2026', `<b class="num">${r.cur} ${fmt(r.bal)}</b>`], ['Tgl buka', r.opened]] },
    ],
    audit: fakeAudit(r.code, r.opened, r.status),
    actions: [
      { label: 'Edit', icon: 'pencil', disabled: r.status === 'P', onClick: () => doAction('edit', r) },
      r.status === 'N' ? { label: 'Aktifkan kembali', icon: 'refresh', onClick: () => doAction('react', r) } : { label: 'Nonaktifkan', icon: 'lock', disabled: r.status === 'P', onClick: () => doAction('deact', r) },
    ],
  })
  if (act === 'edit') accountForm(r)
  if (act === 'mutasi') location.href = 'inquiry-mutasi.html?' + new URLSearchParams({ type: 'bank', acct: r.code, name: r.name, inst: BANKS[r.bank].label, no: r.no, gl: r.gl, bal: r.cur === 'USD' ? r.idr : r.bal, branch: r.branch, auto: 1 })
  if (act === 'ledger') toast('Buka Buku Besar', `Simulasi: Buku Besar akun GL <span class="mono">${r.gl}</span>.`)
  if (act === 'deact' || act === 'react') {
    const on = act === 'react'
    modal({ title: on ? 'Aktifkan kembali rekening?' : 'Nonaktifkan rekening?', okText: on ? 'Aktifkan' : 'Nonaktifkan',
      body: `<p class="p0">Rekening <b>${esc(r.name)}</b> (<span class="mono">${r.no}</span>) ${on ? 'bisa dipakai lagi untuk transaksi' : 'tidak bisa dipakai untuk transaksi baru'} setelah disetujui.</p>${!on && r.bal ? `<div class="note warn">${svg('alert', 'sm')}<p>Saldo masih <b>${r.cur} ${fmt(r.bal)}</b>. Pindahkan saldo terlebih dulu.</p></div>` : ''}
        <div class="field required"><label>Alasan <span class="req">*</span></label><textarea class="input" name="reason" required placeholder="Wajib diisi"></textarea></div>`,
      onOk: async (root) => {
        const rs = root.querySelector('[name="reason"]'); root.querySelector('.err')?.remove(); rs.classList.remove('invalid')
        if (!on && r.bal) { toast('Tidak bisa dinonaktifkan', 'Saldo rekening harus 0.', 'neg'); return false }
        if (rs.value.trim().length < 5) { rs.classList.add('invalid'); rs.closest('.field').insertAdjacentHTML('beforeend', `<span class="err">${svg('alert', 'sm')}Alasan minimal 5 karakter.</span>`); rs.focus(); return false }
        await sleep(500); r.status = 'P'; toast('Dikirim ke Otorisasi', `${on ? 'Pengaktifan' : 'Penonaktifan'} menunggu persetujuan supervisor.`, 'pos')
      },
    }).then((ok) => { if (ok) { renderTabs(); renderRows(); renderPanel() } })
  }
}
$('[data-bank-panel]').addEventListener('click', (e) => {
  const b = e.target.closest('[data-act]'); if (!b) return
  doAction(b.dataset.act, byCode(st.selected))
})
$('[data-bank-new]').addEventListener('click', () => accountForm(null))
$('[data-bank-export]').addEventListener('click', () => toast('Export dimulai', `Simulasi: rekening_bank.xlsx (${filtered().length} rekening sesuai filter).`, 'pos'))

renderTabs(); renderRows(); renderPanel()
}
