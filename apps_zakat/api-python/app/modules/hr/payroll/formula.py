"""Mesin formula penggajian — pengganti `eval()` legacy (`ParameterHitunganGaji.Rumus`, B10).

Dialek legacy yang didukung:
  * cabang dipisah `;`          → `KS=T:250Rb;KS=K:0` (cabang TERAKHIR yang kondisinya benar menang; default 0)
  * cabang tanpa `:`            → ekspresi tanpa syarat
  * `kondisi:ekspresi`          → kondisi `=`/`<`/`>` (+ `<=`, `>=`, `==`)
  * sufiks `Rb`                 → ribuan: `40Rb` = 40000 (hanya setelah bilangan bulat)
  * kata telanjang di kondisi   → konstanta teks (`KS=T`, `SPK=K0`, `JBT=STAFF`)

Keamanan: TIDAK ada `eval`/`exec`/`compile`. Teks → pra-normalisasi (whitelist karakter) → `ast.parse(mode="eval")`
→ validator node whitelist (+ tipe statis) → dievaluasi oleh interpreter pohon milik sendiri.
Batas: panjang ≤ 200, kedalaman ≤ 20, node ≤ 100, hasil harus finite. Pesan error tidak membocorkan input/internal.
"""

from __future__ import annotations

import ast
import math
import re
from dataclasses import dataclass
from typing import Any, Mapping

MAX_LENGTH = 200
MAX_DEPTH = 20
MAX_NODES = 100
MAX_BRANCHES = 20
MAX_ABS = 1e15  # batas nominal hasil/antara (rupiah) — cegah angka raksasa

NUMERIC_VARS = frozenset({
    "GP", "HE", "HTE", "mk", "bk", "tk", "Rk", "OT1", "OT2", "OT3", "OT4", "OT5", "OTT", "UML",
})
STRING_VARS = frozenset({"SPK", "KS", "JBT"})
ALL_VARS = NUMERIC_VARS | STRING_VARS
SAFE_FUNCS = frozenset({"int", "min", "max"})

_ALLOWED_CHARS = re.compile(r"^[A-Za-z0-9_ .+\-*/();:=<>,]*$")
_RB = re.compile(r"(?<![\d.])(\d+)Rb\b")
_STRAY_RB = re.compile(r"Rb")
_BARE_WORD = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,19}$")
_CMP_SPLIT = re.compile(r"^([^<>=]*)(<=|>=|==|=|<|>)([^<>=]*)$")

_BIN_OPS = (ast.Add, ast.Sub, ast.Mult, ast.Div)
_UNARY_OPS = (ast.UAdd, ast.USub)
_CMP_OPS = (ast.Eq, ast.Lt, ast.Gt, ast.LtE, ast.GtE)


class FormulaError(ValueError):
    """Pesan aman untuk user (lolos `safe_error`); TIDAK memuat teks rumus/input."""


@dataclass(frozen=True)
class Branch:
    cond: ast.Compare | None
    expr: ast.expr


@dataclass(frozen=True)
class Program:
    branches: tuple[Branch, ...]


def _bad(msg: str = "Rumus tidak valid.") -> FormulaError:
    return FormulaError(msg)


# ── Parsing ───────────────────────────────────────────────────────────────────

def _normalize_rb(text: str) -> str:
    out = _RB.sub(lambda m: m.group(1) + "000", text)
    if _STRAY_RB.search(out):
        raise _bad("Sufiks 'Rb' hanya boleh setelah bilangan bulat (contoh: 40Rb).")
    return out


def _parse_expr(src: str) -> ast.expr:
    src = src.strip()
    if not src:
        raise _bad("Rumus tidak valid: ekspresi kosong.")
    try:
        tree = ast.parse(src, mode="eval")
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        raise _bad("Rumus tidak valid: sintaks tidak dikenali.") from None
    return tree.body


def parse(text: str) -> Program:
    """Teks rumus → `Program` tervalidasi. Gagal → `FormulaError`."""
    if not isinstance(text, str) or not text.strip():
        raise _bad("Rumus kosong.")
    raw = text.strip()
    if len(raw) > MAX_LENGTH:
        raise _bad(f"Rumus terlalu panjang (maksimal {MAX_LENGTH} karakter).")
    if not _ALLOWED_CHARS.fullmatch(raw):
        raise _bad("Rumus mengandung karakter yang tidak diizinkan.")
    raw = _normalize_rb(raw)
    parts = [p.strip() for p in raw.split(";")]
    parts = [p for p in parts if p]
    if not parts:
        raise _bad("Rumus kosong.")
    if len(parts) > MAX_BRANCHES:
        raise _bad(f"Rumus memiliki terlalu banyak cabang (maksimal {MAX_BRANCHES}).")
    branches: list[Branch] = []
    total_nodes = 0
    for part in parts:
        if part.count(":") > 1:
            raise _bad("Rumus tidak valid: lebih dari satu ':' pada satu cabang.")
        cond: ast.Compare | None = None
        if ":" in part:
            cond_src, expr_src = part.split(":", 1)
            m = _CMP_SPLIT.fullmatch(cond_src.strip())
            if not m or not m.group(1).strip() or not m.group(3).strip():
                raise _bad("Kondisi tidak valid (gunakan satu operator =, <, >, <=, >=).")
            op = "==" if m.group(2) == "=" else m.group(2)
            node = _parse_expr(f"({m.group(1).strip()}) {op} ({m.group(3).strip()})")
            if not isinstance(node, ast.Compare):
                raise _bad("Kondisi tidak valid.")
            cond = node
            expr = _parse_expr(expr_src)
        else:
            expr = _parse_expr(part)
        total_nodes += _check_tree(cond, expr)
        branches.append(Branch(cond, expr))
    if total_nodes > MAX_NODES:
        raise _bad(f"Rumus terlalu kompleks (maksimal {MAX_NODES} elemen).")
    return Program(tuple(branches))


# ── Validasi node (whitelist) + tipe statis ───────────────────────────────────

def _check_tree(cond: ast.Compare | None, expr: ast.expr) -> int:
    count = 0
    if cond is not None:
        count += _count_nodes(cond)
        _type_of_compare(cond)
        _depth(cond, 0)
    count += _count_nodes(expr)
    t = _type_of(expr)
    if t != "num":
        raise _bad("Hasil rumus harus berupa angka.")
    _depth(expr, 0)
    return count


def _count_nodes(node: ast.AST) -> int:
    return sum(1 for _ in ast.walk(node))


def _depth(node: ast.AST, level: int) -> None:
    if level > MAX_DEPTH:
        raise _bad(f"Rumus terlalu dalam (maksimal {MAX_DEPTH} tingkat).")
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.operator, ast.unaryop, ast.cmpop, ast.expr_context)):
            continue
        _depth(child, level + 1)


def _type_of_compare(node: ast.Compare) -> None:
    if len(node.ops) != 1 or len(node.comparators) != 1 or not isinstance(node.ops[0], _CMP_OPS):
        raise _bad("Kondisi tidak valid.")
    lt = _type_of(node.left, in_compare=True)
    rt = _type_of(node.comparators[0], in_compare=True)
    if lt != rt:
        raise _bad("Kondisi membandingkan angka dengan teks.")
    if lt == "str" and not isinstance(node.ops[0], ast.Eq):
        raise _bad("Teks hanya dapat dibandingkan dengan '='.")


def _type_of(node: ast.AST, *, in_compare: bool = False) -> str:
    """'num' | 'str'. Node di luar whitelist → FormulaError."""
    if isinstance(node, ast.Constant):
        v = node.value
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise _bad("Konstanta tidak diizinkan.")
        if isinstance(v, float) and not math.isfinite(v):
            raise _bad("Konstanta tidak valid.")
        return "num"
    if isinstance(node, ast.Name):
        if node.id in NUMERIC_VARS:
            return "num"
        if node.id in STRING_VARS:
            if not in_compare:
                raise _bad("Variabel teks hanya boleh dipakai pada kondisi.")
            return "str"
        if in_compare and _BARE_WORD.fullmatch(node.id) and node.id not in {"int", "min", "max"}:
            return "str"  # kata telanjang = konstanta teks (KS=T)
        raise _bad("Terdapat nama variabel yang tidak dikenal.")
    if isinstance(node, ast.BinOp):
        if not isinstance(node.op, _BIN_OPS):
            raise _bad("Operator tidak diizinkan (hanya + - * /).")
        if _type_of(node.left) != "num" or _type_of(node.right) != "num":
            raise _bad("Operasi aritmetika hanya untuk angka.")
        if (
            isinstance(node.op, ast.Div)
            and isinstance(node.right, ast.Constant)
            and node.right.value == 0
        ):
            raise _bad("Pembagian dengan nol pada rumus.")
        return "num"
    if isinstance(node, ast.UnaryOp):
        if not isinstance(node.op, _UNARY_OPS):
            raise _bad("Operator tidak diizinkan.")
        if _type_of(node.operand) != "num":
            raise _bad("Operasi aritmetika hanya untuk angka.")
        return "num"
    if isinstance(node, ast.Call):
        if (
            not isinstance(node.func, ast.Name)
            or node.func.id not in SAFE_FUNCS
            or node.keywords
            or not (1 <= len(node.args) <= 4)
            or any(isinstance(a, ast.Starred) for a in node.args)
        ):
            raise _bad("Pemanggilan fungsi tidak diizinkan.")
        if node.func.id == "int" and len(node.args) != 1:
            raise _bad("Pemanggilan fungsi tidak diizinkan.")
        for a in node.args:
            if _type_of(a) != "num":
                raise _bad("Argumen fungsi harus angka.")
        return "num"
    raise _bad("Rumus mengandung elemen yang tidak diizinkan.")


def validate(text: str) -> None:
    """Validasi struktur rumus (dipakai guard/dispatcher saat simpan). Gagal → `FormulaError`."""
    parse(text)


# ── Evaluasi ──────────────────────────────────────────────────────────────────

def _chk(x: float) -> float:
    if not math.isfinite(x) or abs(x) > MAX_ABS:
        raise FormulaError("Hasil perhitungan rumus di luar batas.")
    return x


def _ev(node: ast.AST, env: Mapping[str, Any]) -> Any:
    if isinstance(node, ast.Constant):
        return _chk(float(node.value))
    if isinstance(node, ast.Name):
        if node.id in ALL_VARS:
            if node.id not in env:
                raise FormulaError("Variabel penggajian belum tersedia.")
            v = env[node.id]
            return _chk(float(v)) if node.id in NUMERIC_VARS else str(v if v is not None else "")
        return node.id  # kata telanjang (konstanta teks) — hanya lolos validasi di kondisi
    if isinstance(node, ast.UnaryOp):
        v = _ev(node.operand, env)
        return _chk(-v if isinstance(node.op, ast.USub) else v)
    if isinstance(node, ast.BinOp):
        a, b = _ev(node.left, env), _ev(node.right, env)
        if isinstance(node.op, ast.Add):
            return _chk(a + b)
        if isinstance(node.op, ast.Sub):
            return _chk(a - b)
        if isinstance(node.op, ast.Mult):
            return _chk(a * b)
        if b == 0:
            raise FormulaError("Pembagian dengan nol pada rumus.")
        return _chk(a / b)
    if isinstance(node, ast.Call):
        args = [_ev(a, env) for a in node.args]
        name = node.func.id  # type: ignore[attr-defined]
        if name == "int":
            return _chk(float(math.trunc(args[0])))
        return _chk(min(args) if name == "min" else max(args))
    if isinstance(node, ast.Compare):
        a, b = _ev(node.left, env), _ev(node.comparators[0], env)
        op = node.ops[0]
        if isinstance(op, ast.Eq):
            return a == b
        if isinstance(op, ast.Lt):
            return a < b
        if isinstance(op, ast.Gt):
            return a > b
        if isinstance(op, ast.LtE):
            return a <= b
        return a >= b
    raise FormulaError("Rumus mengandung elemen yang tidak diizinkan.")


def evaluate(formula: str | Program, variables: Mapping[str, Any]) -> int:
    """Hitung rumus → bilangan bulat (dipotong ke nol, seperti `int(eval(...))` legacy). Default 0."""
    program = formula if isinstance(formula, Program) else parse(formula)
    chosen: ast.expr | None = None
    for br in program.branches:
        if br.cond is None or _ev(br.cond, variables):
            chosen = br.expr  # cabang terakhir yang benar menang (parity legacy)
    if chosen is None:
        return 0
    value = _ev(chosen, variables)
    return int(math.trunc(_chk(float(value))))
