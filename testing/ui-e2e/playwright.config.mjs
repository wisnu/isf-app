import path from 'node:path'
import { defineConfig } from '@playwright/test'
import { ROOT, launchOptions } from './lib/config.mjs'
import { readRun } from './lib/run-context.mjs'

const { cfg } = await readRun()
const shot = { off: 'off', 'on-failure': 'only-on-failure', always: 'on' }
const video = { off: 'off', 'on-failure': 'retain-on-failure', always: 'on' }
const trace = { off: 'off', on: 'on', 'on-failure': 'retain-on-failure', 'on-first-retry': 'on-first-retry' }

export default defineConfig({
  testDir: path.join(ROOT, 'lib'),
  testMatch: 'runner.spec.mjs',
  outputDir: path.join(cfg.outputDirAbs, 'artifacts'),
  globalSetup: path.join(ROOT, 'lib', 'global-setup.mjs'),
  fullyParallel: false,
  workers: cfg.workers,
  retries: cfg.retries,
  timeout: cfg.timeouts.test,
  expect: { timeout: cfg.timeouts.expect },
  reporter: [
    [path.join(ROOT, 'lib', 'summary-reporter.mjs')],
    [path.join(ROOT, 'lib', 'dashboard-reporter.mjs'), { outputDir: cfg.outputDirAbs, baseUrl: cfg.baseUrl, browser: cfg.browser, headed: cfg.headed }],
    ['html', { outputFolder: path.join(cfg.outputDirAbs, 'html'), open: 'never' }],
  ],
  use: {
    baseURL: cfg.baseUrl,
    browserName: cfg.browser,
    launchOptions: launchOptions(cfg),
    viewport: cfg.viewport,
    locale: cfg.locale,
    timezoneId: cfg.timezoneId,
    ignoreHTTPSErrors: cfg.ignoreHTTPSErrors,
    actionTimeout: cfg.timeouts.action,
    navigationTimeout: cfg.timeouts.navigation,
    screenshot: shot[cfg.screenshot],
    video: video[cfg.video],
    trace: trace[cfg.trace],
  },
})
