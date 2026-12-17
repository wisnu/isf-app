// Konteks satu kali run: dikirim run.mjs lewat env QA_RUN (JSON tanpa secret).
// Bila dijalankan langsung via `npx playwright test`, dibangun ulang dari config + semua skenario.
import { loadConfig } from './config.mjs'
import { discoverScenarios } from './scenarios.mjs'

export async function readRun() {
  let cfg, ids
  if (process.env.QA_RUN) {
    ({ cfg, ids } = JSON.parse(process.env.QA_RUN))
  } else {
    cfg = loadConfig()
    ids = null
  }
  const all = await discoverScenarios()
  const selected = ids ? all.filter((s) => ids.includes(s.meta.id)) : all
  const profiles = [...new Set(selected.flatMap((s) => s.meta.users))]
  return { cfg, selected, profiles }
}
