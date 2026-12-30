#!/usr/bin/env python3
"""Gabungkan langkah SQL (+ semua \\ir) menjadi satu skrip psql dalam SATU transaksi.

File di infra/db/migrations/ dipakai apa adanya oleh database lain, jadi TIDAK diubah. Yang
disesuaikan hanya salinan sementara yang dijalankan runner:
  - BEGIN / COMMIT milik file dibuang (di luar $$...$$, string, dan komentar). Tanpa ini COMMIT di
    tengah menutup transaksi runner: sisa langkah autocommit dan --dry-run tersimpan permanen.
  - CONCURRENTLY pada CREATE/DROP INDEX dibuang (tidak boleh di dalam transaksi). Index dibuat biasa:
    tabel terkunci untuk tulis sampai selesai, tetapi gagal di tengah = rollback penuh, tanpa index INVALID.
  - Perintah yang tidak bisa dijamin ikut rollback (ROLLBACK, VACUUM, \\!, \\c, COPY ... FROM stdin, ...) ditolak.

Pemakaian: render_sql.py --mode commit|rollback --out FILE langkah1.sql [langkah2.sql ...]
"""
import argparse
import re
import sys
from pathlib import Path

DOLLAR = re.compile(r"\$(?:[A-Za-z_]\w*)?\$")
META = re.compile(r"^[ \t]*\\.*$", re.M)
INCLUDE = re.compile(r"^\s*\\ir\s+(\S+)\s*$")
TX_DROP = re.compile(r"(BEGIN|COMMIT|END|START)(\s+(WORK|TRANSACTION))?\s*$", re.I)
FORBIDDEN = re.compile(
    r"(BEGIN|COMMIT|END|START|ROLLBACK|ABORT|SAVEPOINT|RELEASE|PREPARE\s+TRANSACTION|VACUUM|ALTER\s+SYSTEM|"
    r"(CREATE|DROP)\s+(DATABASE|TABLESPACE)|REINDEX\s.*CONCURRENTLY|COPY\s.*(STDIN|PROGRAM))\b", re.I | re.S)
CONCURRENT = re.compile(r"\b((?:CREATE\s+(?:UNIQUE\s+)?|DROP\s+)INDEX\s+)CONCURRENTLY\b", re.I)
META_OK = re.compile(r"^\s*\\(echo|if|elif|else|endif|set|unset|quit)\b")


def mask(sql: str) -> str:
    """Ganti komentar, string, identifier berkutip, dan badan $$...$$ dengan spasi (panjang tetap)."""
    out, i, n = list(sql), 0, len(sql)

    def blank(a, b):
        for k in range(a, b):
            if out[k] != "\n":
                out[k] = " "

    while i < n:
        two = sql[i:i + 2]
        if two == "--":
            j = sql.find("\n", i); j = n if j < 0 else j
        elif two == "/*":
            depth, j = 1, i + 2
            while j < n and depth:
                if sql[j:j + 2] == "/*": depth += 1; j += 2
                elif sql[j:j + 2] == "*/": depth -= 1; j += 2
                else: j += 1
        elif sql[i] in "'\"":
            quote, esc, j = sql[i], sql[i] == "'" and i > 0 and sql[i - 1] in "eE", i + 1
            while j < n:
                if esc and sql[j] == "\\": j += 2; continue
                if sql[j] == quote:
                    if sql[j + 1:j + 2] == quote: j += 2; continue
                    break
                j += 1
            j += 1
        elif sql[i] == "$" and (m := DOLLAR.match(sql, i)) and not (i and (sql[i - 1].isalnum() or sql[i - 1] == "_")):
            j = sql.find(m[0], m.end())
            if j < 0:
                raise ValueError(f"dollar-quote {m[0]} tidak ditutup")
            j += len(m[0])
        else:
            i += 1
            continue
        blank(i, min(j, n))
        i = j
    return "".join(out)


def clean(path: Path, sql: str) -> str:
    masked = mask(sql)
    for m in META.finditer(masked):
        if not META_OK.match(m[0]):
            raise ValueError(f"{path}: meta-command psql tidak didukung: {m[0].strip()}")
    # Meta-command berakhir di ujung baris, bukan ';' → samakan agar batas statement benar.
    masked = META.sub(lambda m: " " * (len(m[0]) - 1) + ";", masked)
    cuts, start = [], 0
    for part in masked.split(";"):
        end = start + len(part)
        body = part.strip()
        if TX_DROP.match(body) and body.upper() != "START":
            first = start + len(part) - len(part.lstrip())
            cuts.append((first, min(end + 1, len(sql)), f"/* runner: {body} dibuang */"))
        elif FORBIDDEN.match(body):
            raise ValueError(f"{path}: perintah tidak aman untuk satu transaksi: {' '.join(body.split())[:80]}")
        for m in CONCURRENT.finditer(part):
            cuts.append((start + m.start(), start + m.end(), sql[start + m.start(1):start + m.end(1)]))
        start = end + 1
    for a, b, new in sorted(cuts, reverse=True):
        sql = sql[:a] + new + sql[b:]
    return sql


def expand(path: Path, stack=()) -> str:
    path = path.resolve()
    if path in stack:
        raise ValueError(f"\\ir berputar: {path}")
    text, chunk, out = path.read_text(encoding="utf-8"), [], []

    def flush():
        if "".join(chunk).strip():
            out.append(clean(path, "".join(chunk)).rstrip("\n") + "\n")
        chunk.clear()

    for line in text.splitlines(keepends=True):
        m = INCLUDE.match(line)
        if m:
            flush()
            child = path.parent / m[1]
            out.append(f"\\echo '   - {child.resolve().parent.name}/{child.name}'\n" + expand(child, stack + (path,)))
        else:
            chunk.append(line)
    flush()
    return "".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("commit", "rollback"), required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("steps", nargs="+")
    a = ap.parse_args()
    guard = Path(__file__).with_name("sql") / "guard_sequences.sql"
    try:
        parts = ["\\set ON_ERROR_STOP on\nBEGIN;\nSELECT txid_current() AS isf_tx \\gset\n", expand(guard)]
        for s in a.steps:
            p = Path(s)
            show = "postcheck" in p.name  # hanya ringkasan postcheck yang ditampilkan; NOTICE selalu tampil
            parts += [f"\\echo '>> {p.name}'\n", "" if show else "\\o /dev/null\n", expand(p), "" if show else "\\o\n"]
    except (ValueError, OSError) as exc:
        print(f"ERROR render: {exc}", file=sys.stderr)
        return 1
    # Pengaman terakhir: transaksi yang ditutup harus transaksi yang dibuka di atas.
    parts.append("SELECT txid_current() = :isf_tx AS isf_tx_ok \\gset\n\\if :isf_tx_ok\n\\else\n"
                 "DO $$ BEGIN RAISE EXCEPTION 'RUNNER: transaksi terputus di tengah; sebagian langkah sudah tersimpan'; END $$;\n"
                 "\\endif\n")
    parts.append("COMMIT;\n" if a.mode == "commit" else "ROLLBACK;\n")
    Path(a.out).write_text("".join(parts), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
