// Simulasi Input Penghimpunan: baris rincian dinamis, total/terbilang/limit live, validasi saat submit, draft, batal, ganti donatur.
// Dibungkus blok agar tidak bentrok dengan global shell.js (script klasik berbagi scope)
{
const { svg, renderIcons, fmt, parseNum, esc, terbilang, toast, modal, sleep } = window.Mock
const $ = (s) => document.querySelector(s)
const form = $('[data-req-form]')
const LIMIT = 5000000
const SYS_DATE = '10-12-2026'

const PRODUCTS = ['[Zakat] Zakat Maal', '[Zakat] Zakat Profesi', '[Zakat] Zakat Fitrah', '[Infaq] Infaq Umum', '[Infaq] Infaq Anak Yatim', '[Infaq] Infaq Bencana', '[Program] Santunan Anak Yatim', '[Program] Beasiswa Dhuafa', '[Wakaf] Wakaf Tunai', '[Fidyah] Fidyah']
const RECV = {
  'Kas Cabang': { label: 'Kas cabang', opts: ['Kas Brankas Pusat · KS-001', 'Kas Teller Penerimaan · KS-002', 'Kas Gerai Masjid Raya · KS-004'], help: 'Kas tunai di loket cabang 001' },
  Bank: { label: 'Rekening bank', opts: ['Zakat Maal · BSI 7012 3456 78', 'Infaq / Sedekah · BSI 7012 3456 91', 'Wakaf Tunai · BCAS 0221 7788 01', 'Operasional Amil · BCA 524 019 8812'], help: 'Saldo Rp 1.284.550.000 · akun GL 110201' },
  'Kas Kecil': { label: 'Kas kecil', opts: ['Kas Kecil Pusat · KK-001'], help: 'Plafon Rp 10.000.000' },
  'Aset / GL': { label: 'Akun GL', opts: ['110401 · Piutang Karyawan', '120105 · Peralatan Kantor', '210302 · Titipan UPZ'], help: 'Pilih akun GL lawan (selain kas/bank)' },
}
const DONORS = [
  { id: 'DN-001284', name: 'Bpk. Hendra Wijaya', init: 'HW', city: 'Bandung', last: 'donasi terakhir 12-11-2026 (Rp 5.000.000)' },
  { id: 'DN-000917', name: 'Ibu Siti Aminah', init: 'SA', city: 'Jakarta', last: 'donasi terakhir 01-12-2026 (Rp 750.000)' },
  { id: 'DN-002210', name: 'PT Amanah Jaya', init: 'AJ', city: 'Bekasi', last: 'donasi terakhir 28-11-2026 (Rp 25.000.000)' },
  { id: 'DN-001502', name: 'Dr. Fauzi Rahman', init: 'FR', city: 'Depok', last: 'donasi terakhir 15-10-2026 (Rp 2.500.000)' },
  { id: 'DN-003001', name: 'Hendrawan Saputra', init: 'HS', city: 'Bogor', last: 'donor baru' },
]
const HAMBA = { id: '', name: 'Hamba Allah', init: 'HA', city: '', last: 'tanpa data donatur' }

const S = { donor: DONORS[0], recv: 'Bank', items: [{ p: '[Zakat] Zakat Maal', d: '', a: 5000000 }, { p: '[Infaq] Infaq Umum', d: '', a: 1000000 }, { p: '[Program] Santunan Anak Yatim', d: 'Program yatim Desember', a: 500000 }], draftNo: 3320, phNo: 422 }
const itemsEl = $('[data-items]')
$('#product-list').innerHTML = PRODUCTS.map((p) => `<option value="${esc(p)}">`).join('')

/* ── Baris rincian ── */
function renderItems(focusIdx) {
  itemsEl.innerHTML = S.items.map((it, i) => `
    <div class="item-row" data-row="${i}">
      <span class="idx">${i + 1}</span>
      <div class="input-wrap trail"><input class="input" data-f="p" list="product-list" required data-label="Produk dana baris ${i + 1}" placeholder="Wajib diisi" value="${esc(it.p)}">${svg('down', 'sm')}</div>
      <input class="input" data-f="d" placeholder="Opsional" value="${esc(it.d)}">
      <input class="input amount" data-f="a" required data-label="Jumlah baris ${i + 1}" placeholder="Wajib diisi" inputmode="numeric" value="${it.a ? fmt(it.a) : ''}">
      <button class="btn ghost sm icon" data-del="${i}" aria-label="Hapus baris ${i + 1}" ${S.items.length === 1 ? 'disabled' : ''}>${svg('trash', 'sm')}</button>
    </div>`).join('')
  if (focusIdx != null) itemsEl.querySelector(`[data-row="${focusIdx}"] [data-f="p"]`)?.focus()
  recalc(); form.dispatchEvent(new Event('input'))
}
itemsEl.addEventListener('input', (e) => {
  const row = e.target.closest('[data-row]'); if (!row) return
  const it = S.items[row.dataset.row], f = e.target.dataset.f
  it[f] = f === 'a' ? (parseNum(e.target.value) || 0) : e.target.value
  clearErr(e.target); recalc()
})
itemsEl.addEventListener('focusout', (e) => { if (e.target.dataset.f === 'a') { const v = parseNum(e.target.value); if (Number.isFinite(v) && v > 0) e.target.value = fmt(v) } })
itemsEl.addEventListener('click', (e) => {
  const d = e.target.closest('[data-del]'); if (!d) return
  const i = Number(d.dataset.del); const it = S.items[i]
  S.items.splice(i, 1); renderItems()
  toast('Baris dihapus', `${esc(it.p || 'Baris ' + (i + 1))}${it.a ? ' · ' + fmt(it.a) : ''}`)
})
const addRow = () => { S.items.push({ p: '', d: '', a: 0 }); renderItems(S.items.length - 1) }
$('[data-add-row]').addEventListener('click', addRow)

/* ── Ringkasan live ── */
function recalc() {
  const total = S.items.reduce((s, it) => s + (it.a || 0), 0)
  $('[data-sum-total]').textContent = 'Rp ' + fmt(total)
  $('[data-items-total]').textContent = 'Rp ' + fmt(total)
  $('[data-sum-words]').textContent = terbilang(total)
  $('[data-sum-lines]').innerHTML = S.items.filter((it) => it.p || it.a).map((it) => `<div class="sum-line"><span>${esc(it.p.replace(/^\[.*?\]\s*/, '') || '(produk belum dipilih)')}</span><b>${fmt(it.a)}</b></div>`).join('') || '<div class="sum-line"><span class="muted">Belum ada rincian</span><b>0</b></div>'
  $('[data-sum-recv]').textContent = $('[data-recv]').value || '—'
  $('[data-sum-donor]').textContent = S.donor ? S.donor.name.replace(/^(Bpk\.|Ibu|Dr\.)\s*/, '') : '—'
  $('[data-sum-date]').textContent = $('[data-date]').value || '—'
  const note = $('[data-limit-note]')
  if (total > LIMIT) { note.className = 'note warn mt12'; note.innerHTML = `${svg('shield', 'sm')}<p><b>Melebihi limit Anda (Rp ${fmt(LIMIT)}).</b> Setelah submit, transaksi menunggu persetujuan supervisor di Otorisasi.</p>` }
  else { note.className = 'note pos mt12'; note.innerHTML = `${svg('check', 'sm')}<p><b>Dalam limit Anda (Rp ${fmt(LIMIT)}).</b> Saat submit, transaksi langsung terotorisasi.</p>` }
}

/* ── Diterima melalui ── */
function setRecv(kind, keepValue = false) {
  S.recv = kind; const c = RECV[kind]
  $('[data-recv-label]').textContent = c.label
  const inp = $('[data-recv]'); inp.dataset.label = c.label
  if (!keepValue) inp.value = kind === 'Aset / GL' ? '' : c.opts[0]
  $('#recv-list').innerHTML = c.opts.map((o) => `<option value="${esc(o)}">`).join('')
  $('[data-recv-help]').textContent = c.help
  clearErr(inp); recalc(); form.dispatchEvent(new Event('input'))
}
$('[data-recv-seg]').addEventListener('click', (e) => { const b = e.target.closest('button'); if (!b) return; const k = b.textContent.trim().replace(/(tunai di loket|transfer \/ setoran|petty cash|akun lain)$/, '').trim(); $('[data-recv-seg]').querySelectorAll('button').forEach((x) => x.setAttribute('aria-checked', String(x === b))); setRecv(k) })

/* ── Donatur ── */
function renderDonor(searching = false) {
  const host = $('[data-donor]')
  if (!searching && S.donor) {
    const d = S.donor
    host.innerHTML = `<div class="donor-pick"><div class="avatar">${d.init}</div><div class="grow">
      <div class="fw7">${esc(d.name)} ${d.id ? '<span class="badge b-info">Terdaftar</span>' : '<span class="badge b-mute">Tanpa data</span>'}</div>
      <div class="small muted">${d.id ? `<span class="mono">${d.id}</span> · ${d.city} · ` : ''}${d.last}</div></div>
      <button class="btn sm ghost" data-donor-change>${svg('x', 'sm')} Ganti</button></div>`
  } else {
    host.innerHTML = `<label class="input-wrap"><i data-i="search" class="sm"></i><input class="input big" data-donor-q placeholder="Ketik nama, no. donatur, atau no. HP…" autocomplete="off"></label>
      <div class="card mt8" data-donor-res></div>`
    renderIcons(host)
    const q = host.querySelector('[data-donor-q]'); q.focus()
    const list = () => {
      const t = q.value.trim().toLowerCase()
      const res = DONORS.filter((d) => !t || d.name.toLowerCase().includes(t) || d.id.toLowerCase().includes(t))
      host.querySelector('[data-donor-res]').innerHTML = `<ul class="feed">${res.map((d) => `<li class="cursor-pointer" data-pick="${d.id}"><div class="avatar soft">${d.init}</div><div class="t"><div>${esc(d.name)}</div><small><span class="mono">${d.id}</span> · ${d.city} · ${d.last}</small></div></li>`).join('')}
        <li class="cursor-pointer" data-pick=""><div class="avatar soft">HA</div><div class="t"><div>Hamba Allah</div><small>Simpan tanpa data donatur</small></div></li></ul>`
    }
    q.addEventListener('input', list); list()
  }
  recalc()
}
$('[data-donor]').addEventListener('click', (e) => {
  if (e.target.closest('[data-donor-change]')) return renderDonor(true)
  const li = e.target.closest('[data-pick]'); if (!li) return
  S.donor = li.dataset.pick ? DONORS.find((d) => d.id === li.dataset.pick) : HAMBA
  const payer = $('[data-payer]'); if (!payer.value || payer.dataset.auto) { payer.value = S.donor.id ? S.donor.name.replace(/^(Bpk\.|Ibu|Dr\.)\s*/, '') : ''; payer.dataset.auto = '1' }
  renderDonor(); toast('Donatur dipilih', esc(S.donor.name))
})

/* ── Validasi ── */
function clearErr(el) {
  el.classList.remove('invalid')
  const host = el.closest('.field') || el.closest('.item-row')
  if (host?.classList.contains('item-row')) { const n = host.nextElementSibling; if (n?.classList.contains('err') && n.dataset.for === el.dataset.label) n.remove() }
  else host?.querySelector('.err')?.remove()
}
function setErr(el, msg) {
  el.classList.add('invalid')
  const row = el.closest('.item-row')
  const html = `<span class="err" data-for="${esc(el.dataset.label || '')}">${svg('alert', 'sm')}${esc(msg)}</span>`
  if (row) row.insertAdjacentHTML('afterend', html)
  else el.closest('.field').insertAdjacentHTML('beforeend', html)
}
function parseDate(v) {
  const m = /^(\d{2})-(\d{2})-(\d{4})$/.exec(v); if (!m) return null
  const d = new Date(+m[3], +m[2] - 1, +m[1]); return d.getDate() === +m[1] && d.getMonth() === +m[2] - 1 ? d : null
}
function validate(full = true) {
  form.querySelectorAll('.err').forEach((e) => e.remove()); form.querySelectorAll('.invalid').forEach((e) => e.classList.remove('invalid'))
  const errs = []
  const push = (el, msg) => errs.push([el, msg])
  if (full) form.querySelectorAll('.input[required]').forEach((el) => { if (!el.value.trim()) push(el, `${el.dataset.label.replace(/ baris \d+$/, '')} wajib diisi.`) })
  const dEl = $('[data-date]'), dv = dEl.value.trim()
  if (dv) {
    const d = parseDate(dv), sys = parseDate(SYS_DATE)
    if (!d) push(dEl, 'Format tanggal DD-MM-YYYY, mis. 10-12-2026.')
    else if (d > sys) push(dEl, `Tidak boleh melebihi tanggal sistem ${SYS_DATE}.`)
    else if (d.getMonth() !== 11 || d.getFullYear() !== 2026) push(dEl, 'Di luar periode buka (Desember 2026).')
  }
  const seen = {}
  itemsEl.querySelectorAll('[data-row]').forEach((row) => {
    const i = Number(row.dataset.row), it = S.items[i]
    const aEl = row.querySelector('[data-f="a"]'), pEl = row.querySelector('[data-f="p"]')
    if (aEl.value.trim() && !(parseNum(aEl.value) > 0)) push(aEl, `Jumlah baris ${i + 1} harus angka lebih dari 0.`)
    if (it.p && !PRODUCTS.includes(it.p)) push(pEl, `Produk dana baris ${i + 1} tidak ada di daftar.`)
    else if (it.p && seen[it.p] != null) push(pEl, `Produk dana sama dengan baris ${seen[it.p] + 1}; gabungkan jumlahnya.`)
    else if (it.p) seen[it.p] = i
  })
  const rEl = $('[data-recv]')
  if (rEl.value.trim() && !RECV[S.recv].opts.includes(rEl.value.trim())) push(rEl, `${RECV[S.recv].label} tidak ditemukan. Pilih dari daftar.`)
  // satu pesan per elemen
  const done = new Set(); errs.forEach(([el, m]) => { if (!done.has(el)) { setErr(el, m); done.add(el) } })
  return [...done]
}
form.addEventListener('input', (e) => { if (e.target.classList?.contains('invalid') && !e.target.closest('[data-items]')) clearErr(e.target); if (e.target.matches('[data-date], [data-recv]')) recalc() })

/* ── Aksi ── */
function feedItem(title, ref, amount, badge) {
  const ul = $('[data-my-feed]')
  ul.insertAdjacentHTML('afterbegin', `<li class="new"><div class="ic">${svg('coins', 'sm')}</div><div class="t"><div>${esc(title)}</div><small class="mono">${ref} · 14.${String(30 + ul.children.length).padStart(2, '0')}</small></div><div class="amt">${fmt(amount)}<small>${badge}</small></div></li>`)
  if (ul.children.length > 4) ul.lastElementChild.remove()
}
function resetForm() {
  $('[data-desc]').value = ''; $('[data-payer]').value = ''; S.donor = null
  form.querySelectorAll('.sec-body .grid .input:not([data-date]):not([data-desc]):not([data-payer]):not([data-recv])').forEach((i) => { if (i.placeholder?.startsWith('Opsional')) i.value = '' })
  S.items = [{ p: '', d: '', a: 0 }]
  form.querySelectorAll('.err').forEach((e) => e.remove()); form.querySelectorAll('.invalid').forEach((e) => e.classList.remove('invalid'))
  renderDonor(true); setRecv(S.recv); renderItems()
  $('[data-form-status]').textContent = 'Draft baru'
}
async function submit() {
  const bad = validate(true)
  if (bad.length) {
    bad[0].focus(); bad[0].scrollIntoView({ block: 'center', behavior: 'smooth' })
    toast('Belum bisa disimpan', `${bad.length} isian perlu diperbaiki. Lihat tanda merah pada form.`, 'neg'); return
  }
  const total = S.items.reduce((s, it) => s + it.a, 0), over = total > LIMIT
  const ok = await modal({
    title: 'Simpan & submit penghimpunan?', okText: over ? 'Submit ke Otorisasi' : 'Simpan & otorisasi',
    body: `<dl class="dl"><dt>Tanggal</dt><dd class="num">${esc($('[data-date]').value)}</dd><dt>Donatur</dt><dd>${esc(S.donor?.name || 'Hamba Allah')}</dd><dt>Diterima di</dt><dd>${esc($('[data-recv]').value)}</dd><dt>Rincian</dt><dd>${S.items.length} produk dana</dd><dt>Total</dt><dd class="num fw7">Rp ${fmt(total)}</dd></dl>
      <div class="note ${over ? 'warn' : 'pos'}">${svg(over ? 'shield' : 'check', 'sm')}<p>${over ? `Total melebihi limit Anda (Rp ${fmt(LIMIT)}): submission berstatus <b>PENDING</b> dan menunggu supervisor.` : 'Dalam limit Anda: submission langsung <b>AUTHORIZED</b> dan jurnal terbentuk.'}</p></div>`,
    onOk: async () => { await sleep(900) },
  })
  if (!ok) return
  const title = (S.items[0].p.replace(/^\[.*?\]\s*/, '') + (S.items.length > 1 ? ` +${S.items.length - 1}` : '')) + ' · ' + (S.donor?.name.replace(/^(Bpk\.|Ibu|Dr\.)\s*/, '') || 'Hamba Allah')
  if (over) { const no = S.draftNo++; feedItem(title, `Draft #${no}`, total, '<span class="badge b-warn">Menunggu</span>'); toast('Masuk antrean Otorisasi', `Draft #${no} · Rp ${fmt(total)} · status PENDING.`, 'pos') }
  else { const no = `PH-2612-0${S.phNo++}`; feedItem(title, no, total, '<span class="badge b-pos">Terotorisasi</span>'); toast('Tersimpan & terotorisasi', `${no} · Rp ${fmt(total)} · jurnal terbentuk.`, 'pos') }
  resetForm()
}
async function saveDraft() {
  const bad = validate(false)
  if (bad.length) { bad[0].focus(); toast('Draft belum bisa disimpan', `${bad.length} isian formatnya salah.`, 'neg'); return }
  const btn = $('[data-act-draft]'); const lbl = btn.innerHTML; btn.disabled = true; btn.innerHTML = '<span class="spin"></span> Menyimpan…'
  await sleep(600); btn.disabled = false; btn.innerHTML = lbl
  const total = S.items.reduce((s, it) => s + (it.a || 0), 0), no = S.draftNo++
  $('[data-form-status]').textContent = `Draft #${no}`
  feedItem((S.items[0].p.replace(/^\[.*?\]\s*/, '') || 'Tanpa produk') + ' · draft', `Draft #${no}`, total, '<span class="badge b-mute">Draft</span>')
  toast(`Draft #${no} disimpan`, 'Field wajib boleh belum lengkap; lengkapi sebelum submit.', 'pos')
}
$('[data-req-submit]').addEventListener('click', submit)
$('[data-act-draft]').addEventListener('click', saveDraft)
$('[data-act-cancel]').addEventListener('click', async () => {
  if (await modal({ title: 'Buang isian form?', body: '<p class="p0">Semua isian yang belum disimpan akan hilang.</p>', okText: 'Buang isian', cancelText: 'Kembali' })) { resetForm(); toast('Isian dibuang') }
})
document.addEventListener('keydown', (e) => {
  if (document.querySelector('.modal')) return
  if (e.altKey && (e.key === 'n' || e.key === 'N')) { e.preventDefault(); addRow() }
  if (e.ctrlKey && e.key === 'Enter') { e.preventDefault(); submit() }
})

setRecv('Bank', true); renderDonor(); renderItems()
}
