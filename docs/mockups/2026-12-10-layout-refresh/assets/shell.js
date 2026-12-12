// Shell mockup: ikon (subset Lucide), sidebar bersama, dan sakelar tema/kepadatan/anotasi.
// Pemakaian: <body data-page="bank"> … <i data-i="landmark"></i> … <script src="assets/shell.js"></script>
// Parameter URL untuk screenshot: ?theme=dark&density=compact&anno=on

const ICONS = {
  landmark: '<path d="M3 22h18"/><path d="M6 18v-7"/><path d="M10 18v-7"/><path d="M14 18v-7"/><path d="M18 18v-7"/><path d="M12 2 20 7H4z"/>',
  wallet: '<path d="M19 7V4a1 1 0 0 0-1-1H5a2 2 0 0 0 0 4h15a1 1 0 0 1 1 1v4h-3a2 2 0 0 0 0 4h3a1 1 0 0 0 1-1v-2a1 1 0 0 0-1-1"/><path d="M3 5v14a2 2 0 0 0 2 2h15a1 1 0 0 0 1-1v-4"/>',
  upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m17 8-5-5-5 5"/><path d="M12 3v12"/>',
  download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/>',
  coins: '<circle cx="8" cy="8" r="6"/><path d="M18.09 10.37A6 6 0 1 1 10.34 18"/><path d="M7 6h1v4"/><path d="m16.71 13.88.7.71-2.82 2.82"/>',
  dashboard: '<rect width="7" height="9" x="3" y="3" rx="1"/><rect width="7" height="5" x="14" y="3" rx="1"/><rect width="7" height="9" x="14" y="12" rx="1"/><rect width="7" height="5" x="3" y="16" rx="1"/>',
  file: '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M10 9H8"/><path d="M16 13H8"/><path d="M16 17H8"/>',
  sheet: '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M8 13h2"/><path d="M14 13h2"/><path d="M8 17h2"/><path d="M14 17h2"/>',
  search: '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
  plus: '<path d="M5 12h14"/><path d="M12 5v14"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
  right: '<path d="m9 18 6-6-6-6"/>',
  left: '<path d="m15 18-6-6 6-6"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>',
  moon: '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
  bell: '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>',
  filter: '<path d="M22 3H2l8 9.46V19l4 2v-8.54z"/>',
  more: '<circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/><circle cx="5" cy="12" r="1"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  alert: '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
  x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
  pencil: '<path d="M21.17 6.81a1 1 0 0 0-3.99-3.99L3.84 16.17a2 2 0 0 0-.5.83l-1.32 4.35a.5.5 0 0 0 .62.62l4.35-1.32a2 2 0 0 0 .83-.5z"/>',
  in: '<path d="M17 7 7 17"/><path d="M17 17H7V7"/>',
  out: '<path d="M7 7h10v10"/><path d="M7 17 17 7"/>',
  calendar: '<rect width="18" height="18" x="3" y="4" rx="2"/><path d="M16 2v4"/><path d="M8 2v4"/><path d="M3 10h18"/>',
  user: '<circle cx="12" cy="8" r="5"/><path d="M20 21a8 8 0 0 0-16 0"/>',
  shield: '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/>',
  star: '<path d="M12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26z"/>',
  list: '<path d="M3 12h.01"/><path d="M3 18h.01"/><path d="M3 6h.01"/><path d="M8 12h13"/><path d="M8 18h13"/><path d="M8 6h13"/>',
  grid: '<rect width="7" height="7" x="3" y="3" rx="1"/><rect width="7" height="7" x="14" y="3" rx="1"/><rect width="7" height="7" x="14" y="14" rx="1"/><rect width="7" height="7" x="3" y="14" rx="1"/>',
  trash: '<path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/>',
  book: '<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>',
  swap: '<path d="M8 3 4 7l4 4"/><path d="M4 7h16"/><path d="m16 21 4-4-4-4"/><path d="M20 17H4"/>',
  history: '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l4 2"/>',
  refresh: '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="m16 17 5-5-5-5"/><path d="M21 12H9"/>',
  clock: '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
  building: '<rect width="16" height="20" x="4" y="2" rx="2"/><path d="M9 22v-4h6v4"/><path d="M8 6h.01"/><path d="M16 6h.01"/><path d="M12 6h.01"/><path d="M12 10h.01"/><path d="M12 14h.01"/><path d="M16 10h.01"/><path d="M16 14h.01"/><path d="M8 10h.01"/><path d="M8 14h.01"/>',
  eye: '<path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/>',
  save: '<path d="M15.2 3a2 2 0 0 1 1.4.6l3.8 3.8a2 2 0 0 1 .6 1.4V19a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/><path d="M17 21v-7a1 1 0 0 0-1-1H8a1 1 0 0 0-1 1v7"/><path d="M7 3v4a1 1 0 0 0 1 1h7"/>',
  send: '<path d="M14.536 21.686a.5.5 0 0 0 .937-.024l6.5-19a.496.496 0 0 0-.635-.635l-19 6.5a.5.5 0 0 0-.024.937l7.93 3.18a2 2 0 0 1 1.112 1.11z"/><path d="m21.854 2.147-10.94 10.939"/>',
  info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
  banknote: '<rect width="20" height="12" x="2" y="6" rx="2"/><circle cx="12" cy="12" r="2"/><path d="M6 12h.01M18 12h.01"/>',
  lock: '<rect width="18" height="11" x="3" y="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
  layers: '<path d="m12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83Z"/><path d="m22 17.65-9.17 4.16a2 2 0 0 1-1.66 0L2 17.65"/><path d="m22 12.65-9.17 4.16a2 2 0 0 1-1.66 0L2 12.65"/>',
  density: '<path d="M3 5h18"/><path d="M3 10h18"/><path d="M3 15h18"/><path d="M3 20h18"/>',
  tag: '<path d="M12.586 2.586A2 2 0 0 0 11.172 2H4a2 2 0 0 0-2 2v7.172a2 2 0 0 0 .586 1.414l8.704 8.704a2.426 2.426 0 0 0 3.42 0l6.58-6.58a2.426 2.426 0 0 0 0-3.42z"/><circle cx="7.5" cy="7.5" r=".5"/>',
  first: '<path d="m11 17-5-5 5-5"/><path d="m18 17-5-5 5-5"/>',
  last: '<path d="m6 17 5-5-5-5"/><path d="m13 17 5-5-5-5"/>',
  hand: '<path d="M11 14h2a2 2 0 1 0 0-4h-3c-.6 0-1.1.2-1.4.6L3 16"/><path d="m7 20 1.6-1.4c.3-.4.8-.6 1.4-.6h4c1.1 0 2.1-.4 2.8-1.2l4.6-4.4a2 2 0 0 0-2.75-2.91l-4.2 3.9"/><path d="m2 15 6 6"/><path d="M19.5 8.5c.7-.7 1.5-1.6 1.5-2.7A2.73 2.73 0 0 0 16 4a2.78 2.78 0 0 0-5 1.8c0 1.2.8 2 1.5 2.8L16 12Z"/>',
}

function svg(name, cls = '') {
  const body = ICONS[name] || ICONS.info
  return `<svg class="i ${cls}" viewBox="0 0 24 24" aria-hidden="true">${body}</svg>`
}

function renderIcons(root = document) {
  root.querySelectorAll('i[data-i]').forEach((el) => {
    el.outerHTML = svg(el.dataset.i, el.className)
  })
}

const NAV = [
  { items: [{ key: 'dashboard', label: 'Dashboard', icon: 'dashboard' }] },
  { group: 'Master Data', items: [
    { key: 'coa', label: 'Chart of Accounts', icon: 'book', href: 'coa.html' },
    { key: 'kas', label: 'Kas', icon: 'wallet', href: 'kas.html' },
    { key: 'bank', label: 'Bank', icon: 'landmark', href: 'bank.html' },
    { key: 'kas-kecil', label: 'Kas Kecil', icon: 'banknote' },
  ] },
  { group: 'Transaksi', items: [
    { key: 'input-penghimpunan', label: 'Input Penghimpunan', icon: 'coins', href: 'input-penghimpunan.html' },
    { key: 'input-penyaluran', label: 'Input Penyaluran', icon: 'hand' },
    { key: 'transfer', label: 'Transfer Antar Rekening', icon: 'swap' },
    { key: 'umum', label: 'Transaksi Umum', icon: 'file' },
  ] },
  { group: 'Upload', items: [
    { key: 'upload-penghimpunan', label: 'Upload Penghimpunan', icon: 'upload', href: 'upload-penghimpunan.html' },
    { key: 'otorisasi-upload', label: 'Otorisasi Upload', icon: 'layers', count: 3 },
  ] },
  { group: 'Inquiry', items: [
    { key: 'inquiry-bank', label: 'Mutasi Bank', icon: 'history', href: 'inquiry-mutasi.html?type=bank' },
    { key: 'inquiry-kas', label: 'Mutasi Kas', icon: 'list', href: 'inquiry-mutasi.html?type=kas' },
  ] },
  { group: 'Monitoring', items: [
    { key: 'otorisasi', label: 'Otorisasi', icon: 'shield', count: 5 },
    { key: 'laporan', label: 'Laporan', icon: 'sheet', count: 17, soft: true },
  ] },
]

function renderSidebar() {
  const host = document.querySelector('[data-sidebar]')
  if (!host) return
  const page = document.body.dataset.page
  const nav = NAV.map((g) => `
    ${g.group ? `<div class="nav-group">${g.group}</div>` : ''}
    ${g.items.map((it) => `
      <a href="${it.href || '#'}" class="${it.key === page ? 'active' : ''}" ${it.key === page ? 'aria-current="page"' : ''}>
        ${svg(it.icon)}<span>${it.label}</span>
        ${it.count ? `<span class="count ${it.soft ? 'soft' : ''}">${it.count}</span>` : ''}
      </a>`).join('')}`).join('')

  host.outerHTML = `
  <aside class="sidebar" aria-label="Navigasi">
    <div class="brand">
      <div class="brand-mark">ISF</div>
      <div><div class="brand-name">Portal Zakat</div><div class="brand-sub">LAZ · ZISWAF Platform</div></div>
    </div>
    <button class="domain-switch" type="button" aria-label="Ganti domain">
      ${svg('layers', 'sm')}<span class="label">Keuangan</span><span class="hint">4 domain</span>${svg('down', 'sm')}
    </button>
    <div class="user-card">
      <div class="avatar">RA</div>
      <div><div class="name">Rahmat A.</div><div class="meta">SPV Keuangan</div></div>
      <button class="btn ghost sm icon bell" aria-label="Notifikasi (2)">${svg('bell', 'sm')}<span class="dot"></span></button>
    </div>
    <div class="ctx-row">
      <div class="ctx"><div class="k">Cabang</div><div class="v">001 · Pusat</div></div>
      <div class="ctx"><div class="k">Tgl sistem</div><div class="v num">10-12-2026</div></div>
    </div>
    <label class="menu-search">${svg('search', 'sm')}<input placeholder="Cari menu…" aria-label="Cari menu"><kbd>/</kbd></label>
    <nav class="nav">${nav}</nav>
    <div class="sidebar-foot">
      <a class="btn ghost sm" href="index.html">${svg('left', 'sm')} Galeri mockup</a>
      <button class="btn ghost sm icon ml-auto" aria-label="Keluar">${svg('logout', 'sm')}</button>
    </div>
  </aside>`
}

function setupSwitches() {
  const params = new URLSearchParams(location.search)
  const store = (k, v) => { try { localStorage.setItem('mock-' + k, v) } catch {} }
  const read = (k, d) => params.get(k) || (() => { try { return localStorage.getItem('mock-' + k) } catch { return null } })() || d
  const state = { theme: read('theme', 'light'), density: read('density', 'comfortable'), anno: read('anno', 'off') }
  const apply = () => {
    document.documentElement.dataset.theme = state.theme
    document.documentElement.dataset.density = state.density
    document.body.dataset.anno = state.anno
    bar.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String(state[b.dataset.k] === b.dataset.on)))
  }
  const bar = document.createElement('div')
  bar.className = 'mock-switch'
  bar.innerHTML = `
    <button data-k="theme" data-on="dark" data-off="light">${svg('moon', 'sm')} Gelap</button>
    <button data-k="density" data-on="compact" data-off="comfortable">${svg('density', 'sm')} Padat</button>
    <button data-k="anno" data-on="on" data-off="off">${svg('tag', 'sm')} Anotasi</button>`
  bar.addEventListener('click', (e) => {
    const b = e.target.closest('button'); if (!b) return
    const k = b.dataset.k
    state[k] = state[k] === b.dataset.on ? b.dataset.off : b.dataset.on
    store(k, state[k]); apply()
  })
  document.body.appendChild(bar)
  apply()
}


/* ───────── Helper simulasi (dipakai assets/page-*.js) ───────── */
const fmt = (n) => new Intl.NumberFormat('id-ID').format(Math.round(n || 0))
const parseNum = (s) => { const v = String(s ?? '').replace(/\./g, '').replace(/,/g, '.').replace(/[^\d.-]/g, ''); return v === '' ? NaN : Number(v) }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
const short = (n) => n >= 1e9 ? 'Rp ' + (n / 1e9).toFixed(2).replace('.', ',') + ' M' : n >= 1e6 ? 'Rp ' + (n / 1e6).toFixed(1).replace('.', ',') + ' jt' : 'Rp ' + fmt(n)

function terbilang(n) {
  n = Math.floor(Math.abs(n))
  const a = ['', 'satu', 'dua', 'tiga', 'empat', 'lima', 'enam', 'tujuh', 'delapan', 'sembilan', 'sepuluh', 'sebelas']
  const t = (x) => x < 12 ? a[x] : x < 20 ? t(x - 10) + ' belas' : x < 100 ? t(Math.floor(x / 10)) + ' puluh ' + t(x % 10)
    : x < 200 ? 'seratus ' + t(x - 100) : x < 1000 ? t(Math.floor(x / 100)) + ' ratus ' + t(x % 100)
    : x < 2000 ? 'seribu ' + t(x - 1000) : x < 1e6 ? t(Math.floor(x / 1000)) + ' ribu ' + t(x % 1000)
    : x < 1e9 ? t(Math.floor(x / 1e6)) + ' juta ' + t(x % 1e6) : t(Math.floor(x / 1e9)) + ' miliar ' + t(x % 1e9)
  return n === 0 ? 'nol rupiah' : t(n).replace(/\s+/g, ' ').trim() + ' rupiah'
}

function toast(title, msg = '', kind = 'info') {
  let box = document.querySelector('.toasts')
  if (!box) { box = document.createElement('div'); box.className = 'toasts'; box.setAttribute('role', 'status'); box.setAttribute('aria-live', 'polite'); document.body.appendChild(box) }
  const el = document.createElement('div')
  el.className = 'toast ' + kind
  el.innerHTML = svg(kind === 'pos' ? 'check' : kind === 'neg' ? 'alert' : kind === 'warn' ? 'alert' : 'info', 'sm') + `<div><b>${esc(title)}</b>${msg ? `<div class="muted">${msg}</div>` : ''}</div>`
  box.prepend(el)
  setTimeout(() => { el.classList.add('out'); setTimeout(() => el.remove(), 250) }, kind === 'neg' ? 5200 : 3800)
}

/* modal({ title, body(html), okText, cancelText, okClass, wide, onOk(root) → false = tetap terbuka }) → Promise<boolean> */
function modal({ title, body = '', okText = 'OK', cancelText = 'Batal', okClass = 'primary', wide = false, onOk } = {}) {
  return new Promise((resolve) => {
    const back = document.createElement('div')
    back.className = 'modal-back'
    back.innerHTML = `<div class="modal ${wide ? 'wide' : ''}" role="dialog" aria-modal="true" aria-label="${esc(title)}">
      <div class="modal-head"><h2>${esc(title)}</h2><button class="btn ghost sm icon ml-auto" data-x aria-label="Tutup">${svg('x', 'sm')}</button></div>
      <div class="modal-body">${body}</div>
      <div class="modal-foot">${cancelText ? `<button class="btn" data-x>${esc(cancelText)}</button>` : ''}<button class="btn ${okClass}" data-ok>${esc(okText)}</button></div></div>`
    renderIcons(back)
    const prev = document.activeElement
    const close = (v) => { back.remove(); document.removeEventListener('keydown', onKey); prev?.focus?.(); resolve(v) }
    const ok = back.querySelector('[data-ok]')
    const doOk = async () => {
      if (onOk) {
        const label = ok.innerHTML; ok.disabled = true; ok.innerHTML = '<span class="spin"></span> Memproses…'
        let r; try { r = await onOk(back) } finally { ok.disabled = false; ok.innerHTML = label }
        if (r === false) return
      }
      close(true)
    }
    const onKey = (e) => { if (e.key === 'Escape') close(false); if (e.key === 'Enter' && e.target.tagName !== 'TEXTAREA' && back.contains(e.target)) { e.preventDefault(); doOk() } }
    back.addEventListener('click', (e) => { if (e.target === back || e.target.closest('[data-x]')) close(false) })
    ok.addEventListener('click', doOk)
    document.addEventListener('keydown', onKey)
    document.body.appendChild(back)
    ;(back.querySelector('.modal-body input, .modal-body select') || ok).focus()
  })
}

/* Pager atas: info data + baris/halaman + First/Prev/nomor/Next/Last + lompat ke halaman.
 * const pg = createPager(hostEl, { size: 25, noun: 'akun', onChange: render }); pg.setTotal(n) */
function createPager(host, { size = 25, sizes = [10, 25, 50, 100], noun = 'data', onChange = () => {} } = {}) {
  const st = { page: 1, size, total: 0 }
  host.classList.add('pager2')
  const pages = () => Math.max(1, Math.ceil(st.total / st.size))
  const go = (p) => { const P = pages(); const n = Math.min(Math.max(1, p), P); if (n !== st.page) { st.page = n; render(); onChange() } else render() }
  function render() {
    const P = pages(); st.page = Math.min(st.page, P)
    const from = st.total ? (st.page - 1) * st.size + 1 : 0, to = Math.min(st.total, st.page * st.size)
    let a = Math.max(1, st.page - 2); const b = Math.min(P, a + 4); a = Math.max(1, b - 4)
    const nums = []; for (let i = a; i <= b; i++) nums.push(`<button data-go="${i}" class="${i === st.page ? 'on' : ''}" ${i === st.page ? 'aria-current="page"' : ''} aria-label="Halaman ${i}">${i}</button>`)
    const first = st.page === 1, last = st.page === P
    host.innerHTML = `<span>${st.total ? `Menampilkan <b class="num">${fmt(from)}–${fmt(to)}</b> dari <b class="num">${fmt(st.total)}</b> ${noun}` : `Tidak ada ${noun}`}</span>
      <span class="pp">
        <label class="row gap6">Baris per halaman <select data-size aria-label="Baris per halaman">${sizes.map((n) => `<option ${n === st.size ? 'selected' : ''}>${n}</option>`).join('')}</select></label>
        <span class="nav2" role="navigation" aria-label="Paginasi">
          <button data-go="first" title="Halaman pertama" aria-label="Halaman pertama" ${first ? 'disabled' : ''}>${svg('first', 'sm')}</button>
          <button data-go="prev" title="Sebelumnya" aria-label="Halaman sebelumnya" ${first ? 'disabled' : ''}>${svg('left', 'sm')}</button>
          ${a > 1 ? '<span class="gap">…</span>' : ''}${nums.join('')}${b < P ? '<span class="gap">…</span>' : ''}
          <button data-go="next" title="Berikutnya" aria-label="Halaman berikutnya" ${last ? 'disabled' : ''}>${svg('right', 'sm')}</button>
          <button data-go="last" title="Halaman terakhir" aria-label="Halaman terakhir" ${last ? 'disabled' : ''}>${svg('last', 'sm')}</button>
        </span>
        <span class="jump">Hal <input data-jump class="num" value="${st.page}" inputmode="numeric" aria-label="Lompat ke halaman"> dari <b class="num">${P}</b></span>
      </span>`
  }
  host.addEventListener('click', (e) => {
    const b = e.target.closest('[data-go]'); if (!b || b.disabled) return
    const g = b.dataset.go
    go(g === 'first' ? 1 : g === 'prev' ? st.page - 1 : g === 'next' ? st.page + 1 : g === 'last' ? pages() : Number(g))
  })
  host.addEventListener('change', (e) => {
    if (e.target.matches('[data-size]')) { const firstRow = (st.page - 1) * st.size; st.size = Number(e.target.value); st.page = Math.floor(firstRow / st.size) + 1; render(); onChange() }
    if (e.target.matches('[data-jump]')) {
      const n = parseInt(e.target.value, 10)
      if (!Number.isFinite(n) || n < 1 || n > pages()) { toast('Halaman tidak valid', `Isi angka 1 sampai ${pages()}.`, 'warn'); e.target.value = st.page; return }
      go(n)
    }
  })
  render()
  return {
    get page() { return st.page }, get size() { return st.size }, get offset() { return (st.page - 1) * st.size },
    setTotal(n, reset = false) { st.total = n; if (reset) st.page = 1; render() },
    goto: go, pages,
  }
}

/* Modal "Lihat" master data (read-only): tab Informasi + Riwayat perubahan (audit).
 * viewRecord({ title, head, sections: [{ title, rows: [[label, value], …] }], audit: [{ who, what, when, kind }], actions: [{ label, icon, cls, onClick }] }) */
function viewRecord({ title, head = '', sections = [], audit = [], actions = [] }) {
  const back = document.createElement('div')
  back.className = 'modal-back'
  back.innerHTML = `<div class="modal wide" role="dialog" aria-modal="true" aria-label="${esc(title)}">
    <div class="modal-head"><h2>${esc(title)}</h2><span class="badge b-mute">Hanya lihat</span><button class="btn ghost sm icon ml-auto" data-x aria-label="Tutup">${svg('x', 'sm')}</button></div>
    <div class="modal-body">
      ${head}
      <div class="tabs" role="tablist"><button class="tab active" data-vt="info">Informasi</button><button class="tab" data-vt="audit">Riwayat perubahan <span class="n">${audit.length}</span></button></div>
      <div data-vp="info">${sections.map((s) => `<div class="fw7 small mt8 mb8">${esc(s.title)}</div><dl class="dl">${s.rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${v ?? '—'}</dd>`).join('')}</dl>`).join('<div class="divider"></div>')}</div>
      <div data-vp="audit" class="hide"><ul class="audit">${audit.map((a) => `<li><span class="dot ${a.kind || ''}"></span><div><div><b>${esc(a.who)}</b> ${a.what}</div><div class="xs muted num">${esc(a.when)}</div></div></li>`).join('')}</ul></div>
    </div>
    <div class="modal-foot">${actions.map((a, i) => `<button class="btn ${a.cls || ''}" data-va="${i}" ${a.disabled ? 'disabled' : ''}>${a.icon ? svg(a.icon, 'sm') : ''} ${esc(a.label)}</button>`).join('')}<button class="btn" data-x>Tutup</button></div></div>`
  const prev = document.activeElement
  const close = () => { back.remove(); document.removeEventListener('keydown', onKey); prev?.focus?.() }
  const onKey = (e) => { if (e.key === 'Escape') close() }
  back.addEventListener('click', (e) => {
    if (e.target === back || e.target.closest('[data-x]')) return close()
    const t = e.target.closest('[data-vt]')
    if (t) { back.querySelectorAll('[data-vt]').forEach((x) => x.classList.toggle('active', x === t)); back.querySelectorAll('[data-vp]').forEach((p) => p.classList.toggle('hide', p.dataset.vp !== t.dataset.vt)) }
    const a = e.target.closest('[data-va]')
    if (a) { close(); actions[a.dataset.va].onClick() }
  })
  document.addEventListener('keydown', onKey)
  document.body.appendChild(back)
  back.querySelector('.modal-foot [data-x]').focus()
}

/* Riwayat perubahan fiktif untuk master data */
function fakeAudit(seedStr, createdAt, status) {
  let h = 0; for (const c of seedStr) h = (h * 31 + c.charCodeAt(0)) % 9973
  const who = ['Rahmat A.', 'Siti N.', 'Dimas P.', 'Rina M.'], spv = ['Wisnu P. (SPV)', 'Hadi S. (SPV)']
  const list = [{ who: who[h % 4], what: 'membuat data', when: createdAt + ' 09.12', kind: 'info' }, { who: spv[h % 2], what: 'menyetujui pembuatan', when: createdAt + ' 10.40', kind: 'pos' }]
  if (h % 3 !== 0) list.push({ who: who[(h + 1) % 4], what: 'mengubah <b>nama</b>', when: '14-0' + (1 + h % 9) + '-2025 15.02', kind: 'info' }, { who: spv[(h + 1) % 2], what: 'menyetujui perubahan', when: '14-0' + (1 + h % 9) + '-2025 16.20', kind: 'pos' })
  if (status === 'N') list.push({ who: who[(h + 2) % 4], what: 'menonaktifkan data', when: '15-04-2026 08.30', kind: 'warn' }, { who: spv[h % 2], what: 'menyetujui penonaktifan', when: '15-04-2026 09.05', kind: 'pos' })
  if (status === 'P') list.push({ who: 'Rahmat A.', what: 'mengajukan perubahan · <span class="badge b-warn">Menunggu otorisasi</span>', when: '10-12-2026 13.47', kind: 'warn' })
  return list.reverse()
}

const Mock = { svg, renderIcons, fmt, parseNum, sleep, esc, short, terbilang, toast, modal, createPager, viewRecord, fakeAudit }
window.Mock = Mock

// Interaksi kecil agar mockup terasa hidup (tanpa data nyata)
function setupInteractions() {
  document.querySelectorAll('[data-tabs]').forEach((g) => g.addEventListener('click', (e) => {
    const t = e.target.closest('.tab'); if (!t) return
    g.querySelectorAll('.tab').forEach((x) => x.classList.toggle('active', x === t))
  }))
  document.querySelectorAll('[data-seg]').forEach((g) => g.addEventListener('click', (e) => {
    const t = e.target.closest('button'); if (!t) return
    g.querySelectorAll('button').forEach((x) => x.classList.toggle('active', x === t))
  }))
  document.querySelectorAll('[data-select-rows]').forEach((tb) => tb.addEventListener('click', (e) => {
    const tr = e.target.closest('tr'); if (!tr) return
    tb.querySelectorAll('tr').forEach((x) => x.classList.toggle('selected', x === tr))
    const fill = tr.dataset.fill && document.querySelectorAll('[data-fill-target]')
    if (fill) { const d = JSON.parse(tr.dataset.fill); fill.forEach((el) => { if (d[el.dataset.fillTarget] != null) el.textContent = d[el.dataset.fillTarget] }) }
  }))
  document.querySelectorAll('[data-select-cards]').forEach((g) => g.addEventListener('click', (e) => {
    const c = e.target.closest('.cash-card'); if (!c) return
    g.querySelectorAll('.cash-card').forEach((x) => x.classList.toggle('selected', x === c))
  }))
}

/* Field wajib: hitung yang kosong per seksi, isi meter + daftar di ringkasan, ubah label tombol submit */
function setupRequired() {
  const form = document.querySelector('[data-req-form]'); if (!form) return
  const isEmpty = (i) => !i.value.trim()
  const update = () => {
    const req = [...form.querySelectorAll('.input[required]')]
    const empty = req.filter(isEmpty)
    form.querySelectorAll('section.card').forEach((sec) => {
      const b = sec.querySelector('[data-req-count]'); if (!b) return
      const n = [...sec.querySelectorAll('.input[required]')].filter(isEmpty).length
      b.textContent = n ? n + ' wajib belum diisi' : 'Lengkap'
      b.className = 'badge ' + (n ? 'b-warn' : 'b-pos') + (b.classList.contains('ml-auto') ? ' ml-auto' : '')
    })
    form.querySelectorAll('[data-req-done]').forEach((el) => { el.textContent = (req.length - empty.length) + '/' + req.length })
    form.querySelectorAll('[data-req-meter]').forEach((el) => {
      el.style.width = (100 * (req.length - empty.length) / (req.length || 1)) + '%'
      el.className = empty.length ? 'bg-warn' : 'bg-pos'
    })
    form.querySelectorAll('[data-req-missing]').forEach((ul) => {
      ul.replaceChildren(...empty.map((i) => {
        const li = document.createElement('li'); const b = document.createElement('button')
        b.type = 'button'; b.textContent = i.dataset.label || 'Field wajib'; b.addEventListener('click', () => i.focus())
        li.append(b); return li
      }))
    })
    form.querySelectorAll('[data-req-submit]').forEach((btn) => {
      // Tidak dikunci: klik tetap menjalankan validasi & menyorot field yang salah (page-input.js)
      btn.classList.toggle('incomplete', empty.length > 0)
      btn.querySelector('span').textContent = empty.length ? 'Lengkapi ' + empty.length + ' field wajib' : 'Simpan & submit'
    })
  }
  form.addEventListener('input', update); update()
}

renderSidebar()
renderIcons()
setupSwitches()
setupInteractions()
setupRequired()
