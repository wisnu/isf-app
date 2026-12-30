#!/usr/bin/env python3
"""Pastikan setiap infra/db/migrations/**/*.sql terdaftar di tools portal ini.

Terdaftar = dipanggil lewat \\ir dari salah satu langkah portal, ATAU tercantum di
<portal>/migrations_excluded.tsv: path <TAB> sha256 (12 digit) <TAB> alasan.
Hash membuat file yang DIUBAH setelah dikecualikan (mis. view yang sudah ada di snapshot 03)
ikut terdeteksi, bukan hanya file baru.

Pemakaian: check_registry.py <portal_dir>       (exit 1 bila ada yang belum terdaftar)
"""
import hashlib
import re
import sys
from pathlib import Path


def main() -> int:
    portal = Path(sys.argv[1]).resolve()
    root = portal.parents[1] / "migrations"
    listing = portal / "migrations_excluded.tsv"
    files = {str(p.relative_to(root)): p for p in root.rglob("*.sql")}
    if not files:
        print(f"ERROR registry: tidak ada migration di {root}", file=sys.stderr)
        return 1
    errors, called, excluded = [], set(), {}
    for step in portal.rglob("*.sql"):
        for ref in re.findall(r"^\s*\\ir\s+(\S+)", step.read_text(encoding="utf-8"), re.M):
            target = (step.parent / ref).resolve()
            if not target.is_file():
                errors.append(f"{step.name}: \\ir ke file yang tidak ada: {ref}")
            elif root in target.parents:
                called.add(str(target.relative_to(root)))
    for no, line in enumerate(listing.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        cols = line.split("\t")
        if len(cols) != 3 or not cols[2].strip():
            errors.append(f"{listing.name}:{no}: format harus path<TAB>hash<TAB>alasan")
            continue
        excluded[cols[0]] = cols[1]
    for name, path in sorted(files.items()):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
        if name in called and name in excluded:
            errors.append(f"{name}: dipanggil sekaligus dikecualikan")
        elif name in excluded and excluded[name] != digest:
            errors.append(f"{name}: BERUBAH sejak dikecualikan (hash sekarang {digest}) — tinjau, lalu panggil dengan \\ir atau perbarui hash")
        elif name not in called and name not in excluded:
            errors.append(f"{name}: BELUM TERDAFTAR (hash {digest}) — tambahkan \\ir, atau kecualikan dengan alasan")
    errors += [f"{listing.name}: {n} sudah tidak ada" for n in sorted(set(excluded) - set(files))]
    if errors:
        print("ERROR registry migration:\n  " + "\n  ".join(errors), file=sys.stderr)
        return 1
    print(f">> registry OK: {len(files)} migration ({len(called)} dipanggil, {len(excluded)} dikecualikan)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
