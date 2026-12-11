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
    { key: 'coa', label: 'Chart of Accounts', icon: 'book' },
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

renderSidebar()
renderIcons()
setupSwitches()
setupInteractions()
