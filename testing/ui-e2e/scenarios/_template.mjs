// Template skenario baru. Salin ke scenarios/<id>.mjs (file berawalan "_" diabaikan runner).
import { gotoApp } from '../lib/helpers.mjs'

export const meta = {
  id: 'contoh-skenario',            // unik, kebab-case — dipakai di --scenario
  title: 'Judul singkat skenario',
  tags: ['smoke'],                  // smoke|dashboard|report|crud|upload|... ; "write" = menulis data; "needs-fixture" = butuh file
  user: 'hadi',                     // profil di qa.config.json "users" (string atau array)
  // endsSession: true,           // set bila skenario logout/login ulang user yang sama (dijalankan terakhir)
  description: 'Apa yang diverifikasi, dalam satu kalimat.',
}

/** @param {{qa: any, expect: import('@playwright/test').Expect, test: any}} t */
export async function run({ qa, expect, test }) {
  const { page, guard } = await qa.open('hadi')   // sesi ter-login; skip otomatis bila password tak ada
  // guard.allow(/401/)                            // izinkan error tertentu bila memang diharapkan

  await test.step('buka halaman', async () => {
    await gotoApp(page, '/')
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  })
  // Skip karena prasyarat tak ada:  test.skip(true, 'alasan jelas')
  // Guard console/5xx dicek otomatis di akhir skenario.
}
