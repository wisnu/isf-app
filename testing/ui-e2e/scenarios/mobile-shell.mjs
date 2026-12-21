import { gotoApp } from '../lib/helpers.mjs'

export const meta = {
  id: 'mobile-shell',
  title: 'App shell responsif: drawer + navigasi bawah di HP, rail + sidebar di desktop',
  tags: ['smoke', 'mobile', 'pwa'],
  user: ['hadi'],
  description: 'Viewport 375×812: hamburger membuka drawer, navigasi menutup drawer, navigasi bawah tampil, tanpa scroll horizontal. Viewport 1280×800: rail + sidebar tampil, navigasi bawah tidak ada. Read-only.',
}

export async function run({ qa, expect, test }) {
  const { page } = await qa.open('hadi')
  const rail = page.getByRole('navigation', { name: 'Modul aplikasi' })
  const bottomNav = page.getByRole('navigation', { name: 'Navigasi bawah' })
  const drawer = page.getByRole('dialog', { name: 'Menu navigasi' })

  await test.step('HP 375×812: shell ringkas, tanpa scroll horizontal', async () => {
    await page.setViewportSize({ width: 375, height: 812 })
    await page.goto('/')
    await expect(bottomNav).toBeVisible()
    await expect(rail).toBeHidden()
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    expect(overflow, 'halaman tidak boleh scroll horizontal di 375px').toBeLessThanOrEqual(0)
    for (const name of ['Menu', 'Profil']) {
      await expect(bottomNav.getByRole('button', { name }).or(bottomNav.getByRole('link', { name }))).toBeVisible()
    }
  })

  await test.step('HP: hamburger membuka drawer, Esc menutup', async () => {
    const burger = page.getByRole('button', { name: 'Buka menu navigasi' })
    await expect(burger).toHaveAttribute('aria-expanded', 'false')
    await burger.click()
    await expect(drawer).toBeVisible()
    await expect(drawer.getByRole('navigation', { name: 'Modul aplikasi' })).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(drawer).toBeHidden()
  })

  await test.step('HP: tombol Menu membuka drawer, navigasi menutup drawer', async () => {
    await bottomNav.getByRole('button', { name: 'Menu' }).click()
    await expect(drawer).toBeVisible()
    const link = drawer.locator('aside nav a[href^="/"]:visible').first()
    if (await link.count() === 0) {
      // grup sidebar tertutup: buka grup pertama
      await drawer.locator('aside nav button').first().click()
    }
    const target = drawer.locator('aside nav a[href^="/"]:visible').first()
    const href = await target.getAttribute('href')
    await target.click()
    await expect(page).toHaveURL(new RegExp(`${href.replace(/[.*+?^${}()|[\]\\/]/g, '\\$&')}$`))
    await expect(drawer).toBeHidden()
  })

  await test.step('Desktop 1280×800: rail + sidebar tampil, tanpa navigasi bawah', async () => {
    await page.setViewportSize({ width: 1280, height: 800 })
    await gotoApp(page, '/')
    await expect(rail).toBeVisible()
    await expect(page.locator('aside')).toBeVisible()
    await expect(bottomNav).toHaveCount(0)
    await expect(drawer).toHaveCount(0)
  })
}
