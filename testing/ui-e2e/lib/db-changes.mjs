// Rekam baris DB yang di-INSERT/UPDATE selama satu run QA → SATU file Excel per run.
//
// Cara kerja (read-only ke DB, tanpa trigger/tabel bantu):
//  1. Awal run   : catat xid berikutnya (pg_snapshot_xmax) + statistik pg_stat_user_tables per DB.
//  2. Tiap skenario: catat xid awal & akhir (marks) → baris dengan xmin di jendela itu = milik skenario tsb.
//  3. Akhir run  : tabel yang statistiknya berubah = kandidat; baca baris kandidat dengan xmin >= xid awal run,
//                  kelompokkan per skenario, tulis report/db-changes/db-changes-<waktu>.xlsx.
// Keterbatasan: nilai SEBELUM update tidak tersedia (yang tampil versi baris terakhir); DELETE hanya
// berupa jumlah (statistik); aktivitas user/proses lain di DB dev pada jendela yang sama ikut tercatat.
//
// Koneksi DB: env QA_DB_<LABEL>=postgres://... (mis. QA_DB_BUSINESS, QA_DB_AUTH) di .env.local.
// Bila tidak diset dan ../../infra/.env ada (host dev), dipakai DATABASE_URL_ZAKAT + ISF_AUTH_DATABASE_URL_ZAKAT.
import fs from 'node:fs'
import path from 'node:path'
import { ROOT, parseEnv } from './config.mjs'

const TEXT = { getTypeParser: () => (v) => v } // semua nilai apa adanya (teks DB), tanpa konversi JS
const MAX_ROWS_PER_TABLE = 5000
const STATS_FLUSH_MS = 11_000 // PG15+: statistik backend lain di-flush paling lambat ~10 detik saat idle
const MASK = /(password|secret|token|hash|p256dh|public_key|credential_id|user_handle|endpoint)|^auth$|^isf_auth\.user_session\.data$/i
const CREATED_COLS = ['created_at', 'createdat', 'created_date', 'create_date', 'datecreate', 'inputdate', 'dateinput',
  'inputtime', 'time_create', 'tanggal_input', 'tgl_input', 'entry_date', 'logged_at', 'ts']

const dir = (cfg) => path.join(cfg.outputDirAbs, 'db-changes')
const stateFile = (cfg) => path.join(dir(cfg), '.state.json')
const marksFile = (cfg) => path.join(dir(cfg), '.marks.jsonl')

/** Target DB {label, url} dari env QA_DB_* atau fallback infra/.env (host dev). */
export function dbTargets(env = process.env) {
  const own = Object.entries(env).filter(([k, v]) => /^QA_DB_[A-Z0-9_]+$/.test(k) && v)
    .map(([k, url]) => ({ label: k.slice(6).toLowerCase(), url }))
  if (own.length) return own
  const infra = path.resolve(ROOT, '..', '..', 'infra', '.env')
  if (!fs.existsSync(infra)) return []
  const e = parseEnv(fs.readFileSync(infra, 'utf8'))
  const local = (u) => u.replace('host.containers.internal', 'localhost')
  return [['business', e.DATABASE_URL_ZAKAT], ['auth', e.ISF_AUTH_DATABASE_URL_ZAKAT]]
    .filter(([, u]) => u).map(([label, u]) => ({ label, url: local(u) }))
}

async function withClient(url, fn) {
  const { default: pg } = await import('pg')
  const client = new pg.Client({ connectionString: url, application_name: 'isf-qa-db-changes', connectionTimeoutMillis: 5000 })
  await client.connect()
  try {
    await client.query('SET default_transaction_read_only = on')
    return await fn(client)
  } finally {
    await client.end().catch(() => {})
  }
}

const nextXid = async (c) => (await c.query('SELECT pg_snapshot_xmax(pg_current_snapshot())::text AS x')).rows[0].x

async function stats(c) {
  const { rows } = await c.query({
    text: `SELECT schemaname AS s, relname AS t, n_tup_ins AS i, n_tup_upd AS u, n_tup_del AS d FROM pg_stat_user_tables`,
    types: TEXT,
  })
  return Object.fromEntries(rows.map((r) => [`${r.s}.${r.t}`, [Number(r.i), Number(r.u), Number(r.d)]]))
}

/** Dipanggil run.mjs sebelum Playwright. Mengembalikan pesan status untuk terminal. */
export async function startRun(cfg) {
  fs.rmSync(stateFile(cfg), { force: true })
  fs.rmSync(marksFile(cfg), { force: true })
  const targets = dbTargets()
  if (!targets.length) return 'Rekam perubahan DB: nonaktif (set QA_DB_BUSINESS / QA_DB_AUTH di .env.local)'
  const dbs = []
  for (const t of targets) {
    try {
      dbs.push(await withClient(t.url, async (c) => ({
        label: t.label,
        database: (await c.query('SELECT current_database() AS d')).rows[0].d,
        startXid: await nextXid(c),
        stats: await stats(c),
      })))
    } catch (e) {
      console.warn(`Rekam perubahan DB: ${t.label} dilewati (${e.message})`)
    }
  }
  if (!dbs.length) return 'Rekam perubahan DB: nonaktif (tidak ada DB yang bisa dihubungi)'
  fs.mkdirSync(dir(cfg), { recursive: true })
  fs.writeFileSync(stateFile(cfg), JSON.stringify({ startedAt: new Date().toISOString(), dbs }))
  return `Rekam perubahan DB: aktif → ${dbs.map((d) => `${d.label}=${d.database}`).join(', ')}`
}

/** Dipanggil worker di awal/akhir tiap skenario. Gagal → diam (tidak menggagalkan test). */
export async function markScenario(cfg, { id, title, phase, status }) {
  if (!fs.existsSync(stateFile(cfg))) return
  const { dbs } = JSON.parse(fs.readFileSync(stateFile(cfg), 'utf8'))
  const targets = dbTargets()
  const xids = {}
  for (const d of dbs) {
    const t = targets.find((x) => x.label === d.label)
    if (!t) continue
    try { xids[d.label] = await withClient(t.url, nextXid) } catch { /* abaikan */ }
  }
  fs.appendFileSync(marksFile(cfg), JSON.stringify({ id, title, phase, status, at: new Date().toISOString(), xids }) + '\n')
}

function readMarks(cfg) {
  if (!fs.existsSync(marksFile(cfg))) return []
  const byId = new Map()
  for (const line of fs.readFileSync(marksFile(cfg), 'utf8').split('\n').filter(Boolean)) {
    const m = JSON.parse(line)
    const s = byId.get(m.id) ?? { id: m.id, title: m.title, xids: {}, status: 'tidak selesai' }
    if (m.phase === 'start') { s.startedAt = m.at; for (const [k, v] of Object.entries(m.xids)) (s.xids[k] ??= {}).start = BigInt(v) }
    else { s.endedAt = m.at; s.status = m.status; for (const [k, v] of Object.entries(m.xids)) (s.xids[k] ??= {}).end = BigInt(v) }
    byId.set(m.id, s)
  }
  return [...byId.values()]
}

const qi = (s) => `"${s.replace(/"/g, '""')}"`
const OUTSIDE = '(di luar skenario: login/setup/proses lain)'

async function changedRows(c, table, startXid, endXid, startedAt) {
  const [schema, name] = table.split('.')
  const cols = (await c.query(
    `SELECT column_name AS n, data_type AS t FROM information_schema.columns
     WHERE table_schema = $1 AND table_name = $2 ORDER BY ordinal_position`, [schema, name])).rows
  const created = cols.find((x) => CREATED_COLS.includes(x.n.toLowerCase()) && /^(date|timestamp)/.test(x.t))
  const op = !created ? `'INSERT/UPDATE'`
    : `CASE WHEN t.${qi(created.n)} IS NULL THEN 'INSERT/UPDATE'
            WHEN t.${qi(created.n)} >= ${created.t === 'date' ? 'CAST($3 AS timestamptz)::date' : 'CAST($3 AS timestamptz)'}
            THEN 'INSERT' ELSE 'UPDATE' END`
  const s32 = startXid % 4294967296n
  const span = endXid - startXid
  const sql = `SELECT CAST(t.xmin AS text) AS "__xmin", ${op} AS "__op", t.*
    FROM ${qi(schema)}.${qi(name)} t
    WHERE ((CAST(CAST(t.xmin AS text) AS bigint) - $1) % 4294967296 + 4294967296) % 4294967296 < $2
    LIMIT ${MAX_ROWS_PER_TABLE + 1}`
  const started = new Date(new Date(startedAt).getTime() - 60_000).toISOString() // toleransi jam server/app
  const values = [s32.toString(), span.toString(), ...(created ? [started] : [])]
  const res = await c.query({ text: sql, values, types: TEXT })
  return {
    columns: res.fields.map((f) => f.name).filter((n) => !n.startsWith('__')),
    rows: res.rows.map((r) => ({ ...r, __xid: startXid + ((BigInt(r.__xmin) - s32 + 4294967296n) % 4294967296n) })),
    createdCol: created?.n,
  }
}

/** Dipanggil run.mjs setelah Playwright selesai. Mengembalikan path file xlsx (atau null). */
export async function finishRun(cfg) {
  if (!fs.existsSync(stateFile(cfg))) return null
  const state = JSON.parse(fs.readFileSync(stateFile(cfg), 'utf8'))
  const scenarios = readMarks(cfg)
  const targets = dbTargets()
  console.log(`\nRekam perubahan DB: menunggu statistik PostgreSQL (${STATS_FLUSH_MS / 1000} detik)…`)
  await new Promise((r) => setTimeout(r, STATS_FLUSH_MS))

  const tables = [] // {db, table, ins, upd, del, rows, columns, createdCol, truncated, error}
  const finishedAt = new Date().toISOString()
  for (const d of state.dbs) {
    const t = targets.find((x) => x.label === d.label)
    if (!t) continue
    try {
      await withClient(t.url, async (c) => {
        const endXid = BigInt(await nextXid(c))
        const now = await stats(c)
        for (const [table, [i, u, del]] of Object.entries(now).sort()) {
          const [i0, u0, d0] = d.stats[table] ?? [0, 0, 0]
          const delta = { ins: i - i0, upd: u - u0, del: del - d0 }
          if (delta.ins + delta.upd + delta.del <= 0) continue
          const entry = { db: d.label, database: d.database, table, ...delta, rows: [], columns: [] }
          try {
            Object.assign(entry, await changedRows(c, table, BigInt(d.startXid), endXid, state.startedAt))
          } catch (e) { entry.error = e.message }
          entry.truncated = entry.rows.length > MAX_ROWS_PER_TABLE
          entry.rows = entry.rows.slice(0, MAX_ROWS_PER_TABLE)
          tables.push(entry)
        }
      })
    } catch (e) {
      console.warn(`Rekam perubahan DB: ${d.label} gagal dibaca (${e.message})`)
    }
  }

  const owner = (db, xid) => scenarios.find((s) => s.xids[db]?.start <= xid && xid < (s.xids[db]?.end ?? -1n))?.id ?? OUTSIDE
  for (const t of tables) for (const r of t.rows) r.__scenario = owner(t.db, r.__xid)

  const file = path.join(dir(cfg), `db-changes-${finishedAt.slice(0, 19).replace(/[-:]/g, '').replace('T', '-')}.xlsx`)
  await writeWorkbook(file, { cfg, state, finishedAt, scenarios, tables })
  fs.rmSync(stateFile(cfg), { force: true })
  fs.rmSync(marksFile(cfg), { force: true })
  return file
}

const mask = (table, col, v) => (v != null && (MASK.test(col) || MASK.test(`${table}.${col}`)) ? '***' : v)
const cell = (v) => (v == null ? null : String(v).length > 32000 ? `${String(v).slice(0, 32000)}…(dipotong)` : v)

async function writeWorkbook(file, { cfg, state, finishedAt, scenarios, tables }) {
  const { default: ExcelJS } = await import('exceljs')
  const wb = new ExcelJS.Workbook()
  const bold = { bold: true }
  const head = (ws, row) => { const r = ws.addRow(row); r.font = bold; r.fill = { type: 'pattern', pattern: 'solid', fgColor: { argb: 'FFE5E7EB' } } }

  const sum = wb.addWorksheet('Ringkasan')
  sum.addRow(['Perubahan data DB selama run QA']).font = { bold: true, size: 14 }
  sum.addRow(['Target', cfg.baseUrl])
  sum.addRow(['Mulai', state.startedAt])
  sum.addRow(['Selesai', finishedAt])
  sum.addRow(['Database', state.dbs.map((d) => `${d.label}=${d.database}`).join(', ')])
  sum.addRow(['Catatan', 'Baris = versi terakhir setelah run (nilai sebelum UPDATE tidak tersedia). Operasi INSERT/UPDATE ditebak dari kolom waktu buat; "INSERT/UPDATE" = tidak bisa dibedakan. DELETE hanya berupa jumlah. Aktivitas lain di DB dev pada jam yang sama ikut tercatat. Kolom rahasia ditampilkan ***.'])
  sum.addRow([])
  head(sum, ['Skenario', 'Judul', 'Status', 'Mulai', 'Selesai', 'Tabel berubah', 'Baris'])
  const stat = (id) => {
    const per = tables.map((t) => [t, t.rows.filter((r) => r.__scenario === id).length]).filter(([, n]) => n)
    return [per.map(([t, n]) => `${t.table} (${n})`).join(', ') || '-', per.reduce((a, [, n]) => a + n, 0)]
  }
  for (const s of [...scenarios, { id: OUTSIDE, title: '', status: '' }]) {
    const [list, n] = stat(s.id)
    if (s.id === OUTSIDE && !n) continue
    sum.addRow([s.id, s.title, s.status, s.startedAt, s.endedAt, list, n])
  }
  sum.addRow([])
  head(sum, ['DB', 'Tabel', 'Sheet', 'INSERT (stat)', 'UPDATE (stat)', 'DELETE (stat)', 'Baris ditemukan', 'Keterangan'])

  const used = new Set(['Ringkasan'])
  for (const [i, t] of tables.entries()) {
    let name = t.table.replace(/[\\/?*[\]:]/g, '_').slice(0, 28)
    if (used.has(name)) name = `${name.slice(0, 24)}~${i}`
    used.add(name)
    const note = t.error ? `gagal dibaca: ${t.error}` : t.truncated ? `dipotong ${MAX_ROWS_PER_TABLE} baris` : t.rows.length ? '' : 'hanya DELETE / baris sudah berubah lagi'
    const r = sum.addRow([`${t.db} (${t.database})`, t.table, t.rows.length ? name : '-', t.ins, t.upd, t.del, t.rows.length, note])
    if (t.rows.length) r.getCell(3).value = { text: name, hyperlink: `#'${name}'!A1` }
    if (!t.rows.length) continue
    const ws = wb.addWorksheet(name)
    head(ws, ['skenario', 'operasi', 'xmin', ...t.columns])
    const order = (r) => scenarios.findIndex((s) => s.id === r.__scenario)
    for (const row of [...t.rows].sort((a, b) => order(a) - order(b) || (a.__xid < b.__xid ? -1 : 1))) {
      ws.addRow([row.__scenario, row.__op, row.__xmin, ...t.columns.map((c) => cell(mask(t.table, c, row[c])))])
    }
    ws.views = [{ state: 'frozen', xSplit: 2, ySplit: 1 }]
    ws.autoFilter = { from: { row: 1, column: 1 }, to: { row: 1, column: t.columns.length + 3 } }
    ws.columns.forEach((col) => { col.width = Math.min(40, Math.max(10, ...col.values.filter(Boolean).map((v) => String(v).length + 2))) })
  }
  sum.getColumn(1).width = 34; sum.getColumn(2).width = 40; sum.getColumn(6).width = 60
  for (const c of [3, 4, 5, 7, 8]) sum.getColumn(c).width = 18
  await wb.xlsx.writeFile(file)
}
