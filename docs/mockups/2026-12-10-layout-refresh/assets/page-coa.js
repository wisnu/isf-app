// Simulasi halaman Chart of Accounts: data fiktif ±190 akun, filter, sort, pager atas, detail, form akun + validasi.
// Dibungkus blok agar tidak bentrok dengan global shell.js (script klasik berbagi scope)
{
const { svg, renderIcons, fmt, esc, toast, modal, createPager, sleep, viewRecord, fakeAudit } = window.Mock

/* ── Data: [kode golongan/kelompok/akun, nama, anak] — anak level 3 berupa array nama akun detail ── */
const TREE = [
  ['1', 'ASET', [
    ['11', 'Aset Lancar', [
      ['1101', 'Kas', ['Kas Brankas Pusat', 'Kas Teller Penerimaan', 'Kas Cabang Bandung', 'Kas Gerai Masjid Raya', 'Kas Cabang Bekasi', 'Kas Event Ramadhan']],
      ['1102', 'Bank', ['Bank BSI Zakat Maal', 'Bank BSI Infaq/Sedekah', 'BCA Syariah Wakaf Tunai', 'Bank Mandiri Dana Kemanusiaan', 'BCA Operasional Amil', 'BSI Penampungan Valas', 'BSI Zakat Maal Bandung', 'Bank Muamalat Zakat Fitrah', 'BJB Syariah Infaq Bandung', 'Bank Mandiri Qurban (lama)']],
      ['1103', 'Kas Kecil', ['Kas Kecil Pusat', 'Kas Kecil Bandung', 'Kas Kecil Bekasi']],
      ['1104', 'Piutang', ['Piutang Karyawan', 'Piutang Non-Karyawan', 'Uang Muka Kegiatan', 'Uang Muka Perjalanan Dinas', 'Uang Muka Pengadaan', 'Piutang Realisasi Program']],
      ['1105', 'Persediaan', ['Persediaan Paket Sembako', 'Persediaan Hewan Qurban', 'Persediaan ATK']],
      ['1106', 'Biaya Dibayar di Muka', ['Sewa Dibayar di Muka', 'Asuransi Dibayar di Muka']],
    ]],
    ['12', 'Aset Tidak Lancar', [
      ['1201', 'Aset Tetap', ['Tanah', 'Bangunan Kantor', 'Kendaraan Operasional', 'Ambulans', 'Peralatan Kantor', 'Komputer & Jaringan']],
      ['1202', 'Akumulasi Penyusutan', ['Akum. Penyusutan Bangunan', 'Akum. Penyusutan Kendaraan', 'Akum. Penyusutan Peralatan', 'Akum. Penyusutan Komputer']],
      ['1203', 'Aset Kelolaan', ['Aset Kelolaan Klinik', 'Aset Kelolaan Sekolah', 'Aset Kelolaan Sumur Wakaf']],
    ]],
  ]],
  ['2', 'KEWAJIBAN', [
    ['21', 'Kewajiban Jangka Pendek', [
      ['2101', 'Utang Usaha', ['Utang Vendor Program', 'Utang Vendor Operasional']],
      ['2102', 'Utang Pajak', ['PPh 21', 'PPh 23', 'PPh 4 Ayat 2']],
      ['2103', 'Dana Titipan', ['Titipan Donatur', 'Titipan UPZ', 'Titipan Qurban', 'Titipan Mitra']],
      ['2104', 'Biaya Masih Harus Dibayar', ['Gaji YMH Dibayar', 'Listrik & Air YMH Dibayar', 'BPJS YMH Dibayar']],
    ]],
    ['22', 'Kewajiban Jangka Panjang', [
      ['2201', 'Imbalan Kerja', ['Liabilitas Imbalan Pasca Kerja']],
    ]],
  ]],
  ['3', 'SALDO DANA', [
    ['31', 'Dana Zakat', [['3101', 'Saldo Dana Zakat', ['Dana Zakat Tidak Terikat', 'Dana Zakat Terikat']]]],
    ['32', 'Dana Infaq/Sedekah', [['3201', 'Saldo Dana Infaq', ['Dana Infaq Tidak Terikat', 'Dana Infaq Terikat']]]],
    ['33', 'Dana Amil', [['3301', 'Saldo Dana Amil', ['Dana Amil', 'Dana Amil Aset Tetap']]]],
    ['34', 'Dana Non-halal', [['3401', 'Saldo Dana Non-halal', ['Dana Non-halal']]]],
    ['35', 'Dana Wakaf', [['3501', 'Saldo Dana Wakaf', ['Wakaf Tunai', 'Wakaf Melalui Uang']]]],
  ]],
  ['4', 'PENERIMAAN', [
    ['41', 'Penerimaan Zakat', [
      ['4101', 'Zakat Maal', ['Zakat Maal Perorangan', 'Zakat Maal Badan', 'Zakat Perdagangan', 'Zakat Emas & Perak']],
      ['4102', 'Zakat Fitrah', ['Zakat Fitrah Uang', 'Zakat Fitrah Beras']],
      ['4103', 'Zakat Profesi', ['Zakat Profesi Perorangan', 'Zakat Profesi Payroll Mitra']],
    ]],
    ['42', 'Penerimaan Infaq/Sedekah', [
      ['4201', 'Infaq Terikat', ['Infaq Anak Yatim', 'Infaq Pendidikan', 'Infaq Kesehatan', 'Infaq Bencana', 'Infaq Masjid', 'Infaq Qurban', 'Fidyah', 'Infaq Palestina']],
      ['4202', 'Infaq Tidak Terikat', ['Infaq Umum', 'Sedekah Umum', 'Infaq Kotak Amal', 'Infaq QRIS']],
    ]],
    ['43', 'Penerimaan Amil', [['4301', 'Bagian Amil', ['Bagian Amil dari Zakat', 'Bagian Amil dari Infaq', 'Hibah Operasional']]]],
    ['44', 'Penerimaan Wakaf', [['4401', 'Wakaf', ['Wakaf Tunai', 'Wakaf Sumur', 'Wakaf Al-Quran']]]],
    ['45', 'Penerimaan Non-halal', [['4501', 'Non-halal', ['Bunga Bank', 'Jasa Giro']]]],
  ]],
  ['5', 'PENYALURAN & BEBAN', [
    ['51', 'Penyaluran Zakat', [
      ['5101', 'Asnaf Fakir', ['Bantuan Hidup Fakir', 'Paket Pangan Fakir']],
      ['5102', 'Asnaf Miskin', ['Bantuan Hidup Miskin', 'Modal Usaha Mustahik', 'Beasiswa Dhuafa', 'Layanan Kesehatan Dhuafa']],
      ['5103', 'Asnaf Amil', ['Bagian Amil Zakat']],
      ['5104', 'Asnaf Muallaf', ['Pembinaan Muallaf', 'Bantuan Hidup Muallaf']],
      ['5105', 'Asnaf Riqab', ['Pembebasan Korban Perdagangan Orang']],
      ['5106', 'Asnaf Gharimin', ['Pelunasan Utang Mustahik']],
      ['5107', 'Asnaf Fisabilillah', ['Dakwah & Pembinaan', 'Beasiswa Santri', 'Operasional Dai']],
      ['5108', 'Asnaf Ibnu Sabil', ['Bantuan Musafir', 'Beasiswa Perantau']],
    ]],
    ['52', 'Penyaluran Infaq/Sedekah', [
      ['5201', 'Program Pendidikan', ['Beasiswa Yatim', 'Sarana Sekolah', 'Guru Pelosok']],
      ['5202', 'Program Kesehatan', ['Ambulans Gratis', 'Klinik Dhuafa', 'Operasi Katarak']],
      ['5203', 'Program Ekonomi', ['Modal Usaha Mikro', 'Pelatihan Wirausaha']],
      ['5204', 'Program Kemanusiaan', ['Tanggap Bencana', 'Pemulihan Pascabencana', 'Bantuan Palestina']],
      ['5205', 'Program Dakwah', ['Bantuan Masjid', 'Distribusi Al-Quran', 'Qurban Pelosok']],
    ]],
    ['53', 'Beban Amil', [
      ['5301', 'Beban Pegawai', ['Gaji Pokok', 'Tunjangan', 'BPJS Kesehatan', 'BPJS Ketenagakerjaan', 'Lembur']],
      ['5302', 'Beban Operasional Kantor', ['Sewa Kantor', 'Listrik & Air', 'Telepon & Internet', 'ATK & Cetak', 'Pemeliharaan Kantor']],
      ['5303', 'Beban Penghimpunan', ['Promosi & Iklan', 'Event Penghimpunan', 'Komisi Mitra', 'Biaya Payment Gateway']],
      ['5304', 'Beban Lain-lain', ['Transport & Perjalanan', 'Biaya Administrasi Bank', 'Beban Penyusutan']],
    ]],
  ]],
]

const fundGroup = (c) => ({ 31: 'Zakat', 41: 'Zakat', 51: 'Zakat', 32: 'Infaq/Sedekah', 42: 'Infaq/Sedekah', 52: 'Infaq/Sedekah', 33: 'Amil', 43: 'Amil', 53: 'Amil', 34: 'Non-halal', 45: 'Non-halal', 35: 'Wakaf', 44: 'Wakaf' }[c.slice(0, 2)] || '')
const normalOf = (c) => (c[0] === '1' || c[0] === '5' ? 'D' : 'K')
const GOL = { 1: 'Aset', 2: 'Kewajiban', 3: 'Saldo Dana', 4: 'Penerimaan', 5: 'Penyaluran' }

let seed = 7
const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647
const accounts = []
const add = (code, name, level, parent, isHeader) => accounts.push({
  code, name, level, parent, type: isHeader ? 'H' : 'D', normal: normalOf(code), fund: fundGroup(code),
  status: 'A', balance: isHeader ? null : Math.round(rnd() * rnd() * 900) * 250000,
})
for (const [g, gn, kids] of TREE) {
  add(g + '00000', gn, 1, null, true)
  for (const [k, kn, accs] of kids) {
    add(k + '0000', kn, 2, g + '00000', true)
    for (const [a, an, det] of accs) {
      add(a + '00', an, 3, k + '0000', true)
      det.forEach((dn, i) => add(a + String(i + 1).padStart(2, '0'), dn, 4, a + '00', false))
    }
  }
}
// Beberapa akun nonaktif + satu perubahan menunggu otorisasi (maker-checker)
;['110210', '110106', '120206', '520303'].forEach((c) => { const x = accounts.find((a) => a.code === c); if (x) { x.status = 'N'; x.balance = 0 } })
accounts.find((a) => a.code === '420108').status = 'P'
// Saldo header = jumlah anak (biar konsisten)
for (const lvl of [3, 2, 1]) accounts.filter((a) => a.level === lvl).forEach((h) => { h.balance = accounts.filter((x) => x.parent === h.code).reduce((s, x) => s + (x.balance || 0), 0) })
const byCode = (c) => accounts.find((a) => a.code === c)

/* ── State & elemen ── */
const $ = (s) => document.querySelector(s)
const st = { gol: '', q: '', detailOnly: false, status: '', sort: 'code', dir: 1, selected: '110201' }
const rowsEl = $('[data-coa-rows]')
const pager = createPager($('[data-coa-pager]'), { size: 25, noun: 'akun', onChange: () => { renderRows(); rowsEl.closest('.tbl-wrap').scrollTop = 0 } })

function filtered() {
  const q = st.q.trim().toLowerCase()
  let list = accounts.filter((a) =>
    (!st.gol || a.code[0] === st.gol) &&
    (!st.detailOnly || a.type === 'D') &&
    (!st.status || a.status === st.status) &&
    (!q || a.code.includes(q) || a.name.toLowerCase().includes(q)))
  if (st.sort !== 'code' || st.dir !== 1) {
    list = [...list].sort((x, y) => {
      const a = x[st.sort] ?? -1, b = y[st.sort] ?? -1
      return (typeof a === 'string' ? a.localeCompare(b, 'id') : a - b) * st.dir
    })
  }
  return list
}

const hl = (text) => {
  const q = st.q.trim(); if (!q) return esc(text)
  const i = text.toLowerCase().indexOf(q.toLowerCase()); if (i < 0) return esc(text)
  return esc(text.slice(0, i)) + '<mark>' + esc(text.slice(i, i + q.length)) + '</mark>' + esc(text.slice(i + q.length))
}
const statusBadge = (s) => s === 'A' ? '<span class="badge b-pos">Aktif</span>' : s === 'N' ? '<span class="badge b-mute">Nonaktif</span>' : '<span class="badge b-warn">' + svg('clock') + 'Menunggu otorisasi</span>'
const rowActions = (a) => `<button class="btn ghost sm icon" data-row-act="view" title="Lihat detail" aria-label="Lihat ${esc(a.name)}">${svg('eye', 'sm')}</button><button class="btn ghost sm icon" data-row-act="edit" title="${a.status === 'P' ? 'Sedang menunggu otorisasi' : 'Edit'}" aria-label="Edit ${esc(a.name)}" ${a.status === 'P' ? 'disabled' : ''}>${svg('pencil', 'sm')}</button>${a.status === 'N' ? `<button class="btn ghost sm icon" data-row-act="react" title="Aktifkan kembali" aria-label="Aktifkan ${esc(a.name)}">${svg('refresh', 'sm')}</button>` : `<button class="btn ghost sm icon" data-row-act="deact" title="${a.status === 'P' ? 'Sedang menunggu otorisasi' : a.type === 'H' ? 'Header: nonaktifkan semua sub-akun dulu' : 'Nonaktifkan'}" aria-label="Nonaktifkan ${esc(a.name)}" ${a.status === 'P' ? 'disabled' : ''}>${svg('lock', 'sm')}</button>`}`
const flat = () => st.q || st.detailOnly || st.sort !== 'code' // tampilan datar (tanpa indentasi) saat cari/sort

function renderTabs() {
  const counts = { '': accounts.length }
  accounts.forEach((a) => { counts[a.code[0]] = (counts[a.code[0]] || 0) + 1 })
  $('[data-coa-tabs]').innerHTML = [['', 'Semua'], ...Object.entries(GOL)].map(([k, n]) =>
    `<button class="tab ${st.gol === k ? 'active' : ''}" role="tab" aria-selected="${st.gol === k}" data-gol="${k}">${n} <span class="n">${counts[k] || 0}</span></button>`).join('')
}

function renderRows() {
  const list = filtered()
  pager.setTotal(list.length)
  const page = list.slice(pager.offset, pager.offset + pager.size)
  rowsEl.innerHTML = page.length ? page.map((a) => `
    <tr data-code="${a.code}" class="${flat() ? '' : 'lvl' + a.level} ${a.code === st.selected ? 'selected' : ''}" tabindex="0">
      <td class="mono">${hl(a.code)}</td>
      <td><span class="nm">${hl(a.name)}</span></td>
      <td>${a.type === 'H' ? '<span class="badge b-info">Header</span>' : '<span class="badge b-mute">Detail</span>'}</td>
      <td class="c">${a.normal}</td>
      <td class="${a.fund ? '' : 'dim'}">${a.fund || '—'}</td>
      <td>${statusBadge(a.status)}</td>
      <td class="r num ${a.type === 'H' ? 'strong' : ''}">${a.balance == null ? '—' : fmt(a.balance)}</td>
      <td class="act c">${rowActions(a)}</td>
    </tr>`).join('')
    : `<tr><td colspan="8"><div class="empty">${svg('search')}<div class="mt8 fw6">Tidak ada akun yang cocok</div><div class="small">Ubah kata kunci atau filter.</div></div></td></tr>`
  renderIcons(rowsEl)
  const nAct = accounts.filter((a) => a.status === 'A').length
  $('[data-coa-summary]').innerHTML = `<b>${accounts.length} akun</b> · ${accounts.filter((a) => a.type === 'D').length} detail · ${nAct} aktif · <span class="${accounts.some((a) => a.status === 'P') ? '' : 'hide'}">${accounts.filter((a) => a.status === 'P').length} perubahan menunggu otorisasi</span>`
}

function renderDetail() {
  const a = byCode(st.selected); const host = $('[data-coa-detail-panel]')
  if (!a) { host.innerHTML = '<div class="card card-pad muted">Pilih akun di tabel.</div>'; return }
  const chain = []; let p = a.parent; while (p) { const x = byCode(p); chain.unshift(x); p = x.parent }
  const kids = accounts.filter((x) => x.parent === a.code)
  host.innerHTML = `
    <div class="card card-pad">
      <div class="row between"><span class="badge ${a.type === 'H' ? 'b-info' : 'b-mute'}">${a.type === 'H' ? 'Header' : 'Detail'} · level ${a.level}</span>${statusBadge(a.status)}</div>
      <div class="mono muted mt12">${a.code}</div>
      <div class="fw7 card-title">${esc(a.name)}</div>
      <div class="xs muted mt4">${chain.map((c) => esc(c.name)).join(' › ') || 'Golongan'}</div>
      <div class="divider"></div>
      <div class="small muted">Saldo per 10-12-2026</div>
      <div class="hero-amt">Rp ${fmt(a.balance || 0)}</div>
      <div class="divider"></div>
      <dl class="dl">
        <dt>Saldo normal</dt><dd>${a.normal === 'D' ? 'Debit' : 'Kredit'}</dd>
        <dt>Kelompok dana</dt><dd>${a.fund || '—'}</dd>
        <dt>Induk</dt><dd>${a.parent ? '<span class="mono">' + a.parent + '</span>' : '—'}</dd>
        <dt>Sub-akun</dt><dd>${kids.length || '—'}</dd>
      </dl>
      <div class="grid g2 mt12">
        <button class="btn" data-act="view">${svg('eye', 'sm')} Lihat detail</button>
        <button class="btn" data-act="edit" ${a.status === 'P' ? 'disabled' : ''}>${svg('pencil', 'sm')} Edit</button>
        ${a.type === 'H' ? `<button class="btn" data-act="child">${svg('plus', 'sm')} Sub-akun</button>` : `<button class="btn" data-act="ledger">${svg('book', 'sm')} Buku besar</button>`}
        ${a.status === 'N' ? `<button class="btn" data-act="react">${svg('refresh', 'sm')} Aktifkan</button>` : `<button class="btn" data-act="deact" ${a.status === 'P' ? 'disabled' : ''}>${svg('lock', 'sm')} Nonaktifkan</button>`}
      </div>
      <div class="note info mt12">${svg('shield', 'sm')}<p>${a.status === 'P' ? 'Perubahan akun ini <b>menunggu otorisasi</b> supervisor.' : 'Tambah, edit, dan nonaktifkan akun masuk antrean <b>Otorisasi</b> sebelum berlaku.'}</p></div>
      <span class="anno-tag mt8">Usulan: entity <code>coa</code> di otorisasi belum punya dispatcher</span>
    </div>
    ${kids.length ? `<div class="card"><div class="card-head"><h2 class="card-title">Sub-akun</h2><span class="xs muted">${kids.length}</span></div>
      <ul class="feed">${kids.slice(0, 6).map((k) => `<li data-code="${k.code}" class="cursor-pointer"><div class="t"><div>${esc(k.name)}</div><small class="mono">${k.code}</small></div><div class="amt num">${fmt(k.balance || 0)}</div></li>`).join('')}</ul>
      ${kids.length > 6 ? `<div class="card-tabs xs muted">+ ${kids.length - 6} sub-akun lain</div>` : ''}</div>` : ''}`
}

function select(code, scroll = false) {
  st.selected = code
  rowsEl.querySelectorAll('tr').forEach((tr) => tr.classList.toggle('selected', tr.dataset.code === code))
  renderDetail()
  if (scroll) {
    // Lompat ke halaman yang memuat akun tsb (bila ada di hasil filter)
    const i = filtered().findIndex((a) => a.code === code)
    if (i >= 0) { pager.goto(Math.floor(i / pager.size) + 1); renderRows(); rowsEl.querySelector(`[data-code="${code}"]`)?.scrollIntoView({ block: 'center' }) }
  }
}

/* ── Form akun (baru / sub-akun / edit) + validasi ── */
async function accountForm(mode, base) {
  const isEdit = mode === 'edit'
  const parent = isEdit ? byCode(base.parent) : base
  const headers = accounts.filter((a) => a.type === 'H' && a.level < 4)
  const initCode = isEdit ? base.code : parent?.code || ''
  const ok = await modal({
    title: isEdit ? 'Edit akun ' + base.code : 'Akun baru',
    okText: 'Simpan & submit',
    body: `
      <div class="grid g2">
        <div class="field required span2"><label>Akun induk <span class="req">*</span></label>
          <select class="input" name="parent" required ${isEdit ? 'disabled' : ''}>
            <option value="">— pilih induk —</option>
            ${headers.map((h) => `<option value="${h.code}" ${parent && parent.code === h.code ? 'selected' : ''}>${h.code} · ${'  '.repeat(h.level - 1)}${esc(h.name)}</option>`).join('')}
          </select><span class="help">Di aplikasi memakai <b>SearchSelect</b> (cari kode/nama).</span></div>
        <div class="field required"><label>Kode akun <span class="req">*</span></label>
          <input class="input mono" name="code" required placeholder="Wajib diisi" maxlength="6" inputmode="numeric" value="${isEdit ? base.code : ''}" ${isEdit ? 'disabled' : ''}>
          <span class="help" data-hint>6 digit, diawali kode induk.</span></div>
        <div class="field"><label>Tipe</label>
          <select class="input" name="type"><option value="D">Detail (bisa dijurnal)</option><option value="H" ${isEdit && base.type === 'H' ? 'selected' : ''}>Header (pengelompok)</option></select></div>
        <div class="field required span2"><label>Nama akun <span class="req">*</span></label>
          <input class="input" name="name" required placeholder="Wajib diisi" value="${isEdit ? esc(base.name) : ''}"></div>
        <div class="field"><label>Saldo normal</label><input class="input" name="normal" disabled value="${initCode ? (normalOf(initCode) === 'D' ? 'Debit' : 'Kredit') : ''}"></div>
        <div class="field"><label>Kelompok dana</label><input class="input" name="fund" disabled value="${initCode ? fundGroup(initCode) || '—' : ''}"></div>
      </div>
      <div class="note info">${svg('shield', 'sm')}<p>Setelah disimpan, akun berstatus <b>Menunggu otorisasi</b> sampai disetujui supervisor.</p></div>`,
    onOk: async (root) => {
      const f = (n) => root.querySelector(`[name="${n}"]`)
      root.querySelectorAll('.err').forEach((e) => e.remove()); root.querySelectorAll('.invalid').forEach((e) => e.classList.remove('invalid'))
      const errs = []
      const P = f('parent').value, code = f('code').value.trim(), name = f('name').value.trim()
      const prefix = P ? P.replace(/0+$/, '') : ''
      if (!isEdit) {
        if (!P) errs.push(['parent', 'Pilih akun induk.'])
        if (!code) errs.push(['code', 'Kode akun wajib diisi.'])
        else if (!/^\d{6}$/.test(code)) errs.push(['code', 'Kode harus 6 digit angka.'])
        else if (prefix && !code.startsWith(prefix)) errs.push(['code', `Kode harus diawali ${prefix} (kode induk).`])
        else if (byCode(code)) errs.push(['code', `Kode ${code} sudah dipakai: ${byCode(code).name}.`])
      }
      if (!name) errs.push(['name', 'Nama akun wajib diisi.'])
      else if (name.length < 3) errs.push(['name', 'Nama minimal 3 karakter.'])
      else if (accounts.some((a) => a.name.toLowerCase() === name.toLowerCase() && a.code !== (isEdit ? base.code : code) && a.parent === (isEdit ? base.parent : P))) errs.push(['name', 'Nama sudah ada di induk yang sama.'])
      if (errs.length) {
        errs.forEach(([n, m]) => { const el = f(n); el.classList.add('invalid'); el.closest('.field').insertAdjacentHTML('beforeend', `<span class="err">${svg('alert', 'sm')}${esc(m)}</span>`) })
        f(errs[0][0]).focus()
        toast('Periksa kembali form', `${errs.length} isian perlu diperbaiki.`, 'neg')
        return false
      }
      await sleep(700)
      if (isEdit) { base.name = name; base.type = f('type').value; base.status = 'P' }
      else {
        const p = byCode(P)
        accounts.push({ code, name, level: p.level + 1, parent: P, type: f('type').value, normal: normalOf(code), fund: fundGroup(code), status: 'P', balance: 0 })
        accounts.sort((x, y) => x.code.localeCompare(y.code))
        st.selected = code
      }
      toast(isEdit ? 'Perubahan dikirim ke Otorisasi' : 'Akun baru dikirim ke Otorisasi', `<span class="mono">${isEdit ? base.code : code}</span> · status Menunggu otorisasi (PENDING).`, 'pos')
    },
  })
  if (ok) {
    // Pastikan akun yang baru disimpan terlihat: sesuaikan filter bila menyembunyikannya
    if (!filtered().some((x) => x.code === st.selected)) {
      st.gol = st.selected[0]; st.q = ''; st.status = ''; st.detailOnly = false
      $('[data-coa-q]').value = ''; $('[data-coa-status]').value = ''; $('[data-coa-detail]').classList.remove('on')
    }
    renderTabs(); renderRows(); select(st.selected, true)
  }
}

// Isi otomatis saldo normal & kelompok dana di form
document.addEventListener('input', (e) => {
  const root = e.target.closest('.modal'); if (!root || !root.querySelector('[name="code"]')) return
  const code = root.querySelector('[name="code"]').value || root.querySelector('[name="parent"]').value
  root.querySelector('[name="normal"]').value = code ? (normalOf(code) === 'D' ? 'Debit' : 'Kredit') : ''
  root.querySelector('[name="fund"]').value = code ? fundGroup(code) || '—' : ''
  const P = root.querySelector('[name="parent"]').value
  if (P && e.target.name === 'parent' && !root.querySelector('[name="code"]').disabled) {
    const prefix = P.replace(/0+$/, ''); const used = accounts.filter((a) => a.parent === P).map((a) => a.code)
    let i = 1, sug; do { sug = (prefix + String(i).padStart(6 - prefix.length, '0')).slice(0, 6); i++ } while (used.includes(sug) && i < 99)
    root.querySelector('[data-hint]').innerHTML = `6 digit, diawali <b class="mono">${prefix}</b>. Saran: <b class="mono">${sug}</b>`
  }
})

/* ── Event ── */
$('[data-coa-tabs]').addEventListener('click', (e) => { const t = e.target.closest('[data-gol]'); if (!t) return; st.gol = t.dataset.gol; renderTabs(); pager.goto(1); renderRows() })
let qT; $('[data-coa-q]').addEventListener('input', (e) => { clearTimeout(qT); qT = setTimeout(() => { st.q = e.target.value; pager.goto(1); renderRows() }, 150) })
$('[data-coa-detail]').addEventListener('click', (e) => { st.detailOnly = !st.detailOnly; e.currentTarget.classList.toggle('on', st.detailOnly); e.currentTarget.setAttribute('aria-pressed', st.detailOnly); pager.goto(1); renderRows() })
$('[data-coa-status]').addEventListener('change', (e) => { st.status = e.target.value; pager.goto(1); renderRows() })
document.querySelectorAll('th[data-sort]').forEach((th) => th.addEventListener('click', () => {
  const k = th.dataset.sort; st.dir = st.sort === k ? -st.dir : 1; st.sort = k
  document.querySelectorAll('th[data-sort]').forEach((x) => { x.classList.remove('asc', 'desc'); x.querySelector('.arr').textContent = '↕' })
  th.classList.add(st.dir === 1 ? 'asc' : 'desc'); th.querySelector('.arr').textContent = st.dir === 1 ? '↑' : '↓'
  renderRows()
}))
rowsEl.addEventListener('click', (e) => { const tr = e.target.closest('tr[data-code]'); if (!tr) return; select(tr.dataset.code); const b = e.target.closest('[data-row-act]'); if (b) doAction(b.dataset.rowAct, byCode(tr.dataset.code)) })
rowsEl.addEventListener('keydown', (e) => {
  const tr = e.target.closest('tr[data-code]'); if (!tr) return
  if (e.key === 'Enter') select(tr.dataset.code)
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); const n = e.key === 'ArrowDown' ? tr.nextElementSibling : tr.previousElementSibling; if (n) { n.focus(); select(n.dataset.code) } }
})
function doAction(act, a) {
  if (act === 'view') {
    const chain = []; let p = a.parent; while (p) { const x = byCode(p); chain.unshift(x); p = x.parent }
    const kids = accounts.filter((x) => x.parent === a.code)
    viewRecord({
      title: 'Akun ' + a.code,
      head: `<div class="view-head"><div class="ico t-primary">${svg('book')}</div><div class="grow"><div class="fw7">${esc(a.name)}</div><div class="xs muted">${chain.map((c) => esc(c.name)).join(' › ') || 'Golongan'}</div></div>${statusBadge(a.status)}</div>`,
      sections: [
        { title: 'Identitas akun', rows: [['Kode', `<span class="mono">${a.code}</span>`], ['Nama', esc(a.name)], ['Tipe', a.type === 'H' ? 'Header (pengelompok)' : 'Detail (bisa dijurnal)'], ['Level', a.level], ['Induk', a.parent ? `<span class="mono">${a.parent}</span> · ${esc(byCode(a.parent).name)}` : '—']] },
        { title: 'Akuntansi', rows: [['Saldo normal', a.normal === 'D' ? 'Debit' : 'Kredit'], ['Kelompok dana', a.fund || '—'], ['Sub-akun', kids.length || '—'], ['Saldo per 10-12-2026', `<b class="num">Rp ${fmt(a.balance || 0)}</b>`]] },
      ],
      audit: fakeAudit(a.code, '02-01-2019', a.status),
      actions: [
        { label: 'Edit', icon: 'pencil', disabled: a.status === 'P', onClick: () => doAction('edit', a) },
        a.status === 'N' ? { label: 'Aktifkan kembali', icon: 'refresh', onClick: () => doAction('react', a) } : { label: 'Nonaktifkan', icon: 'lock', disabled: a.status === 'P', onClick: () => doAction('deact', a) },
      ],
    })
  }
  if (act === 'edit') accountForm('edit', a)
  if (act === 'child') accountForm('new', a)
  if (act === 'ledger') toast('Buka Buku Besar', `Simulasi: laporan Buku Besar akun <span class="mono">${a.code}</span>.`)
  if (act === 'deact' || act === 'react') {
    const on = act === 'react'
    const activeKids = accounts.filter((x) => x.parent === a.code && x.status !== 'N')
    modal({ title: on ? 'Aktifkan kembali akun?' : 'Nonaktifkan akun?', okText: on ? 'Aktifkan' : 'Nonaktifkan',
      body: `<p class="p0">Akun <b class="mono">${a.code}</b> ${esc(a.name)} ${on ? 'bisa dipakai lagi untuk transaksi' : 'tidak bisa dipakai untuk transaksi baru'} setelah disetujui.</p>
        ${!on && a.balance ? `<div class="note warn">${svg('alert', 'sm')}<p>Saldo masih <b>Rp ${fmt(a.balance)}</b>. Pindahkan saldo terlebih dulu.</p></div>` : ''}
        ${!on && activeKids.length ? `<div class="note warn">${svg('alert', 'sm')}<p>Masih ada <b>${activeKids.length} sub-akun aktif</b>. Nonaktifkan sub-akun terlebih dulu.</p></div>` : ''}
        <div class="field required"><label>Alasan <span class="req">*</span></label><textarea class="input" name="reason" required placeholder="Wajib diisi"></textarea></div>`,
      onOk: async (root) => {
        const rs = root.querySelector('[name="reason"]'); root.querySelector('.err')?.remove(); rs.classList.remove('invalid')
        if (!on && activeKids.length) { toast('Tidak bisa dinonaktifkan', 'Sub-akun masih aktif.', 'neg'); return false }
        if (!on && a.balance) { toast('Tidak bisa dinonaktifkan', 'Saldo akun harus 0.', 'neg'); return false }
        if (rs.value.trim().length < 5) { rs.classList.add('invalid'); rs.closest('.field').insertAdjacentHTML('beforeend', `<span class="err">${svg('alert', 'sm')}Alasan minimal 5 karakter.</span>`); rs.focus(); return false }
        await sleep(500); a.status = 'P'; toast('Dikirim ke Otorisasi', `${on ? 'Pengaktifan' : 'Penonaktifan'} menunggu persetujuan supervisor.`, 'pos')
      },
    }).then((ok) => { if (ok) { renderRows(); renderDetail() } })
  }
}
$('[data-coa-detail-panel]').addEventListener('click', (e) => {
  const li = e.target.closest('li[data-code]'); if (li) return select(li.dataset.code, true)
  const b = e.target.closest('[data-act]'); if (!b) return
  doAction(b.dataset.act, byCode(st.selected))
})
$('[data-coa-new]').addEventListener('click', () => accountForm('new', byCode(st.selected)?.type === 'H' ? byCode(st.selected) : byCode(byCode(st.selected)?.parent)))
$('[data-coa-export]').addEventListener('click', () => toast('Export dimulai', `Simulasi: coa_${new Date().toISOString().slice(0, 10)}.xlsx (${filtered().length} akun sesuai filter).`, 'pos'))
document.addEventListener('keydown', (e) => {
  if (e.key === '/' && !/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName) && !document.querySelector('.modal')) { e.preventDefault(); $('[data-coa-q]').focus() }
})

renderTabs(); renderRows(); renderDetail()
}
