# isf-app ZISWAF — Panduan agent

## Sumber NUWIS

Sumber kanonik untuk domain skills, role dan workflow NUWIS adalah
`docs/nuwis-agents/claude/`. Skill di `.agents/skills/` adalah entry point
bersama Codex dan AGY. Baca sumber yang dirujuk skill pada saat digunakan.
Konvensi proyek, arsitektur, keamanan, UI dan operasi yang digunakan bersama
dijelaskan di `CLAUDE.md`. Gunakan bagian yang relevan dengan peran dan tugas.
Sintaks tool dan pembatasan peran Claude disesuaikan dengan platform dan cakupan
permintaan aktual.

Sinkronisasi setelah pembaruan sumber:
`python3 docs/nuwis-agents/sync.py`.
Untuk pemeriksaan tanpa perubahan gunakan `--check`.

## Pemilihan workflow

| Permintaan | Skill |
|---|---|
| Fitur baru | `nuwis-cmd-build` |
| Analisis atau migrasi legacy DAF | `nuwis-cmd-analyze` / `nuwis-cmd-migrate` |
| Dokumentasi, verifikasi, security review, panduan pengguna | `nuwis-cmd-doc`, `nuwis-cmd-verify`, `nuwis-cmd-security`, `nuwis-cmd-userguide` |
| Perubahan pada modul yang sudah ada | Skill domain relevan; gunakan role builder bila dibutuhkan |

Gunakan skill domain Vue, FastAPI, BFF, migration, seed atau test sesuai
layer yang disentuh. Untuk frontend, konvensi `vue-primevue-zakat-ui` dan
`nuwis-skill-vue-isf` berlaku. `ui-ux-pro-max` adalah referensi desain.
UI browser QA berada di `testing/ui-e2e/`, API E2E di `testing/api-e2e/`.

## Konvensi proyek

- Portal Zakat dan Wakaf terisolasi. Gunakan database dev untuk pengujian.
- Vue berkomunikasi dengan BFF, BFF dengan API Python/report API.
- Gunakan TypeScript, komponen bersama, `shared/api/client.ts`, registri
  `menu_key`, token tema dan pola pagination proyek.
- Terapkan authorization, branch scope, maker-checker, validasi dan handling
  error sesuai skill domain. Pertahankan kontrak caller dan perilaku existing.
- Ikuti konvensi naming, commit, testing dan deployment dari `CLAUDE.md`
  dan rule environment yang sesuai. Verifikasi host/runtime aktual terlebih dulu.

## Eksekusi dan pemilihan model di Codex

Gunakan strategi risiko dalam `docs/nuwis-agents/claude/MODEL-ROUTING.md`.
Untuk pekerjaan langsung, pilih tingkat reasoning sesuai kompleksitas.
Jika workflow mengizinkan delegasi, gunakan subagent native Codex yang
tersedia (misalnya `spawn_agent`) atau jalankan role langsung bila lebih tepat.
Delegasikan dengan brief jelas dan batas file; paralelkan pekerjaan independen.
Hormati preferensi lingkungan herdr dan kemampuan yang benar-benar tersedia.
Contoh Claude `Agent`, `Workflow`, `Skill`, `@nuwis-*` serta slash command
diterjemahkan sebagai role/skill dan tindakan platform yang sesuai.

Model subagent mengikuti pilihan user atau default sesi. Bila model override
diizinkan, pilih model yang tersedia berdasarkan tingkat risiko, misalnya:

| Tier sumber Claude | Pilihan Codex |
|---|---|
| haiku (templated) | model efisien seperti GPT-6 Luna; builder yang kompleks dapat memakai GPT-6.2 Sol |
| sonnet (reasoning) | GPT-6.2 Sol atau GPT-6.3 Astra untuk analisis dan validasi |
| opus (risiko/kompleksitas tinggi) | GPT-6.3 Astra dengan reasoning tinggi |

Daftar dan kemampuan model dapat berubah. Periksa pilihan model yang tersedia
sebelum menetapkan override. Agent utama bertanggung jawab atas integrasi dan
verifikasi hasil akhir.
