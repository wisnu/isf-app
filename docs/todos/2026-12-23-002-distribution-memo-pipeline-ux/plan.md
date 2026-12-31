# Plan: Perbaikan UX Kanban Posisi Penyaluran per Memo

Portal: zakat · Spesifikasi: `specs.md` · Urutan: api-python → BFF → UI → test → security.
**Tidak ada** layer DB/DWH dan seed (menu key existing). Larangan semua builder: jangan sentuh `infra/.env`,
jangan tulis secret/DSN, jangan push/merge, jangan migrasi DB, jangan restart container, commit `[DIST-PIPELINE] type(scope): subject`.

## Layer 1 — api-python (nuwis-python-builder)
- [ ] `schema.py`: field baru `MemoPipelineCard` (remaining_amount, realized_pct, over_realized, lpj_pending_days), `MemoPipelineStage` (remaining_amount, aged_count, default_sort), `MemoPipelineSummary`, `MemoPipelineResponse.mode/summary`, model list per tahap.
- [ ] `service.py`: `_build_query` dengan `mode/search/aged_only/over_realized_only`, allowlist `ORDER BY`, summary sebelum flag, `get_memo_pipeline_stage(...)` paginasi; `classify_stage` tetap sinkron.
- [ ] `router.py`: validasi param baru + `GET /memo-pipeline/stage/{stage}`.
- [ ] Tests di `tests/test_distribution_memo_pipeline.py` (lihat specs "Test").

## Layer 2 — BFF (nuwis-bff-builder)
- [ ] `modules/distribution/dashboard.py`: helper `_build_params`, teruskan param baru, route `stage/{stage}` dengan RBAC/branch identik.
- [ ] Test BFF bila ada pola (`apps_zakat/bff-api/tests/`).

## Layer 3 — UI (nuwis-ui-builder) — setelah L1+L2 terkonfirmasi (curl via BFF)
- [ ] `types.ts`, `useMemoPipeline.ts`, `MemoPipelineSummary.vue`, `MemoPipelineCard.vue`, `MemoPipelineStageModal.vue`, `MemoPipelineKanban.vue`, `MemoPipelineDetailModal.vue` (specs "UI").
- [ ] `vue-tsc --noEmit` bersih.

## Layer 4 — Test (nuwis-test-gen)
- [ ] `testing/api-e2e/e2e-distribution-memo-pipeline-ux.sh` (mode open vs range, summary, sort, stage paginasi, 422, single-branch lock).

## Layer 5 — Security (nuwis-security-reviewer)
- [ ] Review diff L1–L4 (SQLi via sort/search/stage, RBAC/branch parity endpoint stage). HIGH = blocker.

## Verifikasi orkestrator
- [ ] pytest: `sudo -n docker exec isf-zakat-api-python python -m pytest tests/test_distribution_memo_pipeline.py -v` (worktree: pola docker run, lihat memory worktree-test-commands)
- [ ] `sudo -n docker exec isf-zakat-web-vue npx vue-tsc --noEmit`
- [ ] E2E script + QA browser dashboard `/distribution` (desktop + mobile).
