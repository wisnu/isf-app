/**
 * Uji simpan & cetak BSZ (tanpa dependensi baru): `npm run test:bsz`, dijalankan dari root web-vue.
 * `<script setup>` halaman asli dikompilasi lalu di-bundle bersama `shared/api/client.ts` asli;
 * hanya `fetch`, router, toast, dan komponen anak yang dipalsukan. Tidak menyentuh server/DB.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { dirname, join } from 'node:path'
import { beforeEach, test } from 'node:test'

const req = createRequire(join(process.cwd(), 'package.json'))
const { build } = req('esbuild') as typeof import('esbuild')
const { parse, compileScript } = req('vue/compiler-sfc') as typeof import('vue/compiler-sfc')

const calls: { toast: string[]; push: unknown[]; posts: unknown[] } = { toast: [], push: [], posts: [] }
let reply: () => Promise<Response>

Object.assign(globalThis, {
  __bsz: {
    toast: {
      success: (m: string) => calls.toast.push(`success: ${m}`),
      error: (m: string) => calls.toast.push(`error: ${m}`),
      warning: (m: string) => calls.toast.push(`warning: ${m}`),
    },
    router: { push: (to: unknown) => calls.push.push(to) },
    route: { params: { id: '64' } },
  },
  fetch: (url: string, init: { method: string; body?: string }) => {
    if (url.endsWith('/zakat-objects')) return Promise.resolve(Response.json({ data: [] }))
    if (init.method === 'POST') calls.posts.push(JSON.parse(init.body ?? '{}'))
    return reply()
  },
})

const STUBS: Record<string, string> = {
  'vue-router': 'export const useRouter = () => __bsz.router; export const useRoute = () => __bsz.route',
  '@/shared/composables/useToast': 'export const useToast = () => __bsz.toast',
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
async function setupPage(file: string): Promise<any> {
  const path = join(process.cwd(), 'src/modules/fundraising/views/bsz', file)
  const { descriptor } = parse(readFileSync(path, 'utf8'), { filename: path })
  const script = compileScript(descriptor, { id: 'bsz', inlineTemplate: false })
  const out = await build({
    stdin: { contents: script.content, loader: 'ts', resolveDir: dirname(path) },
    bundle: true, write: false, format: 'esm', platform: 'node', logLevel: 'error',
    alias: { '@': join(process.cwd(), 'src') },
    define: { 'import.meta.env': '{"VITE_API_BASE_URL":"http://uji"}', 'process.env.NODE_ENV': '"production"' },
    plugins: [{
      name: 'stub',
      setup(b) {
        b.onResolve({ filter: /^(vue-router|@\/shared\/composables\/useToast)$/ }, (a) => ({ path: a.path, namespace: 'stub' }))
        b.onLoad({ filter: /.*/, namespace: 'stub' }, (a) => ({ contents: STUBS[a.path] }))
        b.onLoad({ filter: /\.vue$/ }, () => ({ contents: 'export default {}' }))
      },
    }],
  })
  const mod = await import(`data:text/javascript;base64,${Buffer.from(out.outputFiles[0].text).toString('base64')}`)
  return mod.default.setup({}, { expose() {} })
}

const DETAIL = {
  bsz_id: 64, bsz_number: '001/XII/BPZIS/2026', donor_id: 7,
  items: [{ item: 1, zakah_value: 100 }, { item: 2, zakah_value: 50 }], transactions: [],
}

async function filledForm() {
  const f = await setupPage('BszFormPage.vue')
  f.selectedDonor.value = { donor_id: 7, donor_no: 'D-7', donor_name: 'UJI' }
  f.periodBegin.value = '2026-01-01'
  f.periodEnd.value = '2026-12-31'
  f.transactions.value = [{ transaction_item_id: 11, amount: 100, zakah_object: '1' }]
  f.detailItems.value = [{ item: 1, year: 2026, percentage: 2.5, basic_value: 4000, zakah_value: 100 }]
  return f
}

beforeEach(() => {
  calls.toast = []; calls.push = []; calls.posts = []
  reply = () => Promise.resolve(Response.json({ data: DETAIL }))
})

test('simpan berhasil → pesan sukses dan pindah ke halaman cetak', async () => {
  const f = await filledForm()
  await f.save()
  assert.deepEqual(calls.toast, ['success: BSZ 001/XII/BPZIS/2026 berhasil dibuat'])
  assert.deepEqual(calls.push, [{ name: 'fundraising-bsz-print', params: { id: 64 } }])
  assert.equal(f.saving.value, false)
})

test('klik Simpan dua kali → hanya satu permintaan', async () => {
  const f = await filledForm()
  await Promise.all([f.save(), f.save()])
  assert.equal(calls.posts.length, 1)
})

test('tombol Simpan terkunci selama menyimpan', () => {
  const src = readFileSync('src/modules/fundraising/views/bsz/BszFormPage.vue', 'utf8')
  const button = src.slice(src.indexOf('data-guide="bsz-form.save"'), src.indexOf('@click="save"'))
  assert.match(button, /:disabled="saving \|\|/) // Button tidak punya prop `loading`
})

test('penolakan server ditampilkan apa adanya, tetap di formulir', async () => {
  reply = () => Promise.resolve(Response.json(
    { error: { code: 'VALIDATION_ERROR', message: 'Transaksi sudah masuk BSZ 001' } }, { status: 400 }))
  const f = await filledForm()
  await f.save()
  assert.deepEqual(calls.toast, ['error: Transaksi sudah masuk BSZ 001'])
  assert.deepEqual(calls.push, [])
})

test('halaman cetak memuat BSZ dan total zakat', async () => {
  const p = await setupPage('BszPrintPage.vue')
  await p.loadBsz()
  assert.equal(p.errorMsg.value, null)
  assert.equal(p.bsz.value.bsz_number, DETAIL.bsz_number)
  assert.equal(p.totalZakat.value, 150)
})
