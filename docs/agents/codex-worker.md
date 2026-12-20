# Worker Codex lewat herdr (`hc`)

## Kapan dipakai

Codex CLI (`~/.npm-global/bin/codex`) boleh menggantikan worker Claude untuk tugas panjang
atau paralel. Sesi Claude Code tetap menjadi orkestrator untuk brief, pemantauan, review,
test, dan integrasi. Jalankan Codex lewat `hc` agar user bisa memantau dan mengarahkan worker.
Tool `Workflow` dan `Agent` tidak mendukung worker Codex.

## Persiapan dan peluncuran

Buat satu worktree per worker yang mengubah kode. Jalankan perintah berikut dari repo utama
dengan mengganti nilai variabel sesuai tugas. Simpan brief di scratchpad (path absolut).
`hc` tidak memakai PATH shell user, jadi panggil Codex dengan path absolut
(`codex` polos gagal dengan `spawn_failed`).

```bash
nama=nama-worker
base_branch=dev
prompt_file=/path/ke/brief.md
codex_bin=/home/ubuntu/.npm-global/bin/codex
git worktree add "../isf-app-wt/$nama" -b "fix/$nama" "$base_branch"

# Non-interaktif (exec), laporan akhir otomatis ditulis ke AGENT-REPORT.md
hc run --bg --name "$nama" --cwd "../isf-app-wt/$nama" -- \
  "$codex_bin" exec -s workspace-write --add-dir "$(git rev-parse --absolute-git-dir)" \
    -o AGENT-REPORT.md "$(cat "$prompt_file")"

# Interaktif, user bisa mengarahkan worker langsung melalui hc attach
hc run --bg --name "$nama" --cwd "../isf-app-wt/$nama" -- \
  "$codex_bin" -s workspace-write --add-dir "$(git rev-parse --absolute-git-dir)" \
    "$(cat "$prompt_file")"
```

Gunakan nama unik (a-z0-9-_). Codex membaca `AGENTS.md` dan `.agents/skills/`
(hasil `docs/nuwis-agents/sync.py`), sehingga `.claude/agents/` tidak perlu disalin.
Pilih model dengan `-m <model>` bila perlu, karena Codex tidak memiliki routing otomatis
haiku/sonnet seperti frontmatter nuwis.

## Isi brief wajib

- **Konteks tugas** mencakup temuan, file dan nomor baris terkait, serta batas perubahan.
- **Skill** yang harus digunakan, misalnya `nuwis-skill-vue-isf` dan `vue-primevue-zakat-ui`.
- **Kriteria selesai** yang konkret dan perintah test untuk dijalankan orkestrator.
- **Aturan commit** menggunakan format `[TAG] type(scope): subject` di branch worktree.
- **Larangan** mencakup mengubah `infra/.env`, push/merge, migrasi DB, dan restart container.
- **Laporan** di `AGENT-REPORT.md` pada root worktree, berisi hasil, hash atau error commit,
  perintah test, dan hal yang perlu diperiksa orkestrator. Laporan tidak di-commit.

Brief harus mandiri. Minta worker berhenti setelah pekerjaan dan laporan selesai.

## Sandbox

Default `codex exec` adalah read-only. Gunakan `-s workspace-write` dan `--add-dir`
untuk memberi akses tulis ke `.git` repo utama agar worker dapat melakukan commit.
Hindari `danger-full-access` dan `--dangerously-bypass-approvals-and-sandbox`.

## Pemantauan, review, dan integrasi

- Pantau worker dengan `hc ls`, `hc read <t>`, dan `hc wait <t>`. Beri user ID atau
  nama terminal agar bisa menjalankan `hc attach <t>`.
- Orkestrator membaca laporan, me-review diff, dan menjalankan test di worktree.
  Perintah seperti `sudo -n docker ...` untuk pytest atau `vue-tsc` umumnya gagal
  di sandbox Codex. Worker cukup mencantumkan perintah test di laporan.
- **Review lintas model (opsional)** menggunakan `codex exec review` di worktree
  untuk meninjau diff worker Claude, atau Claude untuk meninjau diff worker Codex.
- Setelah review dan test selesai, orkestrator mengintegrasikan branch lewat merge.

## Cleanup

Setelah merge, orkestrator membersihkan worktree dan terminal. Simpan laporan yang
masih diperlukan sebelum menghapus worktree.

```bash
git worktree remove "../isf-app-wt/$nama"
hc kill <t> && hc rm <t>   # terminal selesai tetap "live"; hc rm gagal tanpa kill
```
