/**
 * Uji kunci tombol tulis & lookup cabang (tanpa dependensi baru): `npm run test:lock`, dari root web-vue.
 * `<script setup>` asli dikompilasi bersama `shared/api/client.ts` asli; hanya `fetch`, router,
 * toast, dan komponen anak yang dipalsukan. Tidak menyentuh server/DB.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { dirname, join } from 'node:path'
import { beforeEach, test } from 'node:test'

const req = createRequire(join(process.cwd(), 'package.json'))
const { build } = req('esbuild') as typeof import('esbuild')
const { parse, compileScript } = req('vue/compiler-sfc') as typeof import('vue/compiler-sfc')

const writes: string[] = []
const toasts: string[] = []
let respond: () => Promise<Response>
let lookup: unknown = []
let navigate: () => Promise<void>

Object.assign(globalThis, {
  __t: {
    toast: {
      add: (m: { severity: string }) => toasts.push(m.severity),
      success: () => toasts.push('success'), error: () => toasts.push('error'), warning: () => toasts.push('warning'),
    },
    router: { push: () => navigate() },
  },
  fetch: (url: string, init: { method: string }) => {
    if (init.method === 'GET') return Promise.resolve(Response.json({ data: lookup }))
    writes.push(`${init.method} ${url.replace('http://uji', '')}`)
    return respond()
  },
})

const NOOP = '() => {}'
const STUBS: [RegExp, string][] = [
  [/^vue-router$/, 'export const useRouter = () => __t.router; export const useRoute = () => ({ params: {}, query: {} })'],
  [/useToast$/, 'export const useToast = () => __t.toast'],
  [/usePermission$/, 'export const usePermission = () => ({})'],
  [/auth\.store$/, 'export const useAuthStore = () => ({ menus: [], user: null })'],
  // Isi form sah: validasi bukan yang diuji di sini.
  [/useMonitoringVisitForm$/, `export const useMonitoringVisitForm = () => ({ form: {}, resetForm: ${NOOP}, populateForm: ${NOOP}, validateForm: () => [], buildPayload: () => ({}) })`],
  [/useRealizationReturnForm$/, `export const useRealizationReturnForm = () => ({ form: {}, resetForm: ${NOOP}, validateForm: () => [], buildPayload: () => ({}) })`],
]

// eslint-disable-next-line @typescript-eslint/no-explicit-any
async function setup(file: string, props: Record<string, unknown> = {}): Promise<any> {
  const path = join(process.cwd(), 'src', file)
  const { descriptor } = parse(readFileSync(path, 'utf8'), { filename: path })
  const { content } = compileScript(descriptor, { id: 'uji', inlineTemplate: false, fs: { fileExists: () => false, readFile: () => undefined } })
  const out = await build({
    stdin: { contents: content, loader: 'ts', resolveDir: dirname(path) },
    bundle: true, write: false, format: 'esm', platform: 'node', logLevel: 'error',
    alias: { '@': join(process.cwd(), 'src') },
    define: {
      'import.meta.env': '{"VITE_API_BASE_URL":"http://uji"}', 'process.env.NODE_ENV': '"development"',
      __VUE_OPTIONS_API__: 'true', __VUE_PROD_DEVTOOLS__: 'false', __VUE_PROD_HYDRATION_MISMATCH_DETAILS__: 'false',
    },
    plugins: [{
      name: 'stub',
      setup(b) {
        b.onResolve({ filter: /.*/ }, (a) => (STUBS.some(([re]) => re.test(a.path)) ? { path: a.path, namespace: 'stub' } : undefined))
        b.onLoad({ filter: /.*/, namespace: 'stub' }, (a) => ({ contents: STUBS.find(([re]) => re.test(a.path))![1] }))
        b.onResolve({ filter: /^primevue\/|\.vue$/ }, (a) => ({ path: a.path, namespace: 'kosong' }))
        b.onLoad({ filter: /.*/, namespace: 'kosong' }, () => ({ contents: 'export default {}' }))
      },
    }],
  })
  const mod = await import(`data:text/javascript;base64,${Buffer.from(out.outputFiles[0].text).toString('base64')}`)
  const warn = console.warn
  console.warn = () => {} // setup di luar instance komponen: peringatan Vue tidak relevan
  try { return mod.default.setup(props, { expose() {}, emit() {}, attrs: {}, slots: {} }) } finally { console.warn = warn }
}

const doc = { id_jenis_dokumen: 1, work_unit_id: 1, pic: 'U', perihal: 'U', tujuan: 'U', pengirim: 'U', tanggal_dokumen: '2026-01-01', tanggal_terima: '2026-01-01' }

interface Case {
  name: string; file: string; fn: string; flag: string
  props?: Record<string, unknown>
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  fill?: (c: any) => void
  arg?: unknown
}
const DIST = 'modules/distribution/components'
const CASES: Case[] = [
  { name: 'Dokumen Masuk: simpan', file: 'modules/generalaffair/views/document/DokumenMasukFormView.vue', fn: 'save', flag: 'saving', fill: (c) => Object.assign(c.formData.value, doc) },
  { name: 'Dokumen Keluar: simpan', file: 'modules/generalaffair/views/document/DokumenKeluarFormView.vue', fn: 'save', flag: 'saving', fill: (c) => Object.assign(c.formData.value, doc) },
  { name: 'Monitoring Kunjungan: simpan', file: `${DIST}/monitoring/MonitoringVisitFormDialog.vue`, fn: 'saveVisit', flag: 'saving', props: { mode: 'create', detail: null }, fill: (c) => { c.visible.value = true } },
  { name: 'Pengembalian Realisasi: simpan', file: `${DIST}/realization-return/RealizationReturnFormDialog.vue`, fn: 'saveForm', flag: 'saving', props: { mode: 'create', detail: null }, fill: (c) => { c.visible.value = true } },
  { name: 'Cabang: simpan', file: 'modules/appadmin/components/branches/BranchFormModal.vue', fn: 'submitForm', flag: 'formLoading', props: { mode: 'create' }, fill: (c) => Object.assign(c.formData, { branch_code: '9', branch_name: 'U', branch_type: 'U', parent_branch_code: '1' }) },
  { name: 'Cabang: ubah status', file: 'modules/appadmin/components/branches/BranchStatusModal.vue', fn: 'confirm', flag: 'formLoading', props: { action: 'activate', target: { branch_code: '9' } } },
  { name: 'ZIS Rutin: ubah tanggal', file: 'modules/finance/views/upload/zis-routine/UploadZisRoutineListView.vue', fn: 'submitUpdateDate', flag: 'updateLoading', fill: (c) => { c.updateDateBatch.value = { batch_id: 1 }; c.newDate.value = '2026-01-01' } },
  { name: 'ZIS Rutin: hapus batch', file: 'modules/finance/views/upload/zis-routine/UploadZisRoutineListView.vue', fn: 'submitDelete', flag: 'deleteLoading', fill: (c) => { c.deleteBatch.value = { batch_id: 1 } } },
  { name: 'Monitoring Kunjungan: hapus', file: `${DIST}/monitoring/MonitoringVisitDeleteDialog.vue`, fn: 'deleteVisit', flag: 'loading', arg: 1 },
  { name: 'Pengembalian Realisasi: hapus', file: `${DIST}/realization-return/RealizationReturnDeleteModal.vue`, fn: 'confirmDelete', flag: 'loading', props: { data: { return_id: 1 } } },
  { name: 'Revisi Anggaran: simpan revisi', file: 'modules/finance/views/budget/revise/BudgetReviseListView.vue', fn: 'submitRevision', flag: 'saving', fill: (c) => { c.rows.value = [{ budget_id: 1, amount: 1 }]; c.changedItems.value.add(1) } },
  { name: 'BSZ: hapus', file: 'modules/fundraising/views/bsz/BszListPage.vue', fn: 'confirmDelete', flag: 'deleteLoading', fill: (c) => { c.deleteTarget.value = { bsz_id: 1 } } },
]

beforeEach(() => {
  writes.length = 0; toasts.length = 0; lookup = []
  respond = () => Promise.resolve(Response.json({ data: {} }))
  navigate = () => Promise.resolve()
})

for (const k of CASES) {
  test(`${k.name}: panggilan kedua ditolak, bisa diulang setelah gagal`, async () => {
    respond = () => Promise.resolve(Response.json({ error: { code: 'X', message: 'gagal' } }, { status: 500 }))
    const c = await setup(k.file, k.props)
    k.fill?.(c)
    const both = [c[k.fn](k.arg), c[k.fn](k.arg)]
    assert.equal(c[k.flag].value, true)
    await Promise.all(both)
    assert.equal(writes.length, 1, writes.join(' | '))
    assert.equal(c[k.flag].value, false)
    k.fill?.(c)
    await c[k.fn](k.arg)
    assert.equal(writes.length, 2, 'harus bisa dicoba lagi setelah gagal')
  })

  test(`${k.name}: tombolnya terikat ke :loading="${k.flag}"`, () => {
    const src = readFileSync(join('src', k.file), 'utf8')
    const tags = src.match(/<Button\b(?:"[^"]*"|[^>"])*>/g) ?? []
    const mine = tags.filter((t) => new RegExp(`@click="[^"]*\\b${k.fn}\\b`).test(t))
    assert.equal(mine.length, 1)
    assert.ok(mine[0].includes(`:loading="${k.flag}"`))
  })
}

for (const k of CASES.slice(0, 2)) {
  test(`${k.name}: tetap terkunci sampai pindah halaman`, async () => {
    let arrived = () => {}
    navigate = () => new Promise((r) => { arrived = r })
    const c = await setup(k.file, k.props)
    k.fill?.(c)
    const first = c[k.fn]()
    while (!toasts.length) await new Promise((r) => setTimeout(r, 5))
    await new Promise((r) => setTimeout(r, 5))
    c[k.fn]()
    assert.equal(writes.length, 1)
    arrived()
    await first
    assert.deepEqual(toasts, ['success'])
  })
}

for (const k of CASES.slice(2, 4)) {
  test(`${k.name}: klik saat dialog sedang menutup tidak menyimpan lagi`, async () => {
    const c = await setup(k.file, k.props)
    k.fill?.(c)
    await c[k.fn]()
    assert.equal(c.visible.value, false)
    await c[k.fn]()
    assert.equal(writes.length, 1)
  })
}

test('Button: `loading` mengunci tombol, tanpa `loading` tidak', async () => {
  const path = 'src/shared/components/Button.vue'
  const { descriptor } = parse(readFileSync(path, 'utf8'), { filename: path })
  const { content } = compileScript(descriptor, { id: 'uji', inlineTemplate: true, templateOptions: { ssr: true, ssrCssVars: [] } })
  const out = await build({
    stdin: {
      contents: `${content.replace('export default', 'const Button =')}
        import { createSSRApp, h } from 'vue'; import { renderToString } from 'vue/server-renderer'
        export const render = (p) => renderToString(createSSRApp({ render: () => h(Button, p, () => 'Simpan') }))`,
      loader: 'ts', resolveDir: dirname(join(process.cwd(), path)),
    },
    bundle: true, write: false, format: 'cjs', platform: 'node', logLevel: 'error',
    alias: { '@': join(process.cwd(), 'src') }, define: { 'process.env.NODE_ENV': '"production"' },
  })
  const mod = { exports: {} as { render: (p: object) => Promise<string> } }
  new Function('module', 'exports', 'require', out.outputFiles[0].text)(mod, mod.exports, req)
  const locked = async (p: object) => /<button[^>]*\sdisabled(?=[\s=>])/.test(await mod.exports.render(p))
  assert.equal(await locked({ loading: true }), true)
  assert.equal(await locked({ loading: false }), false)
  assert.equal(await locked({}), false)
  assert.equal(await locked({ disabled: true, loading: false }), true)
})

test('BranchSelect: lookup SDM (list langsung) dan modul lain ({ data }) sama-sama terisi', async () => {
  const rows = [{ branch_code: '001', branch_name: 'Uji' }]
  for (const shape of [rows, { data: rows }]) {
    lookup = shape
    const c = await setup('shared/components/BranchSelect.vue', { endpoint: '/api/hr/lookups/branches' })
    await c.loadBranches()
    assert.deepEqual(c.options.value.map((o: { value: string }) => o.value), ['001'])
  }
})
