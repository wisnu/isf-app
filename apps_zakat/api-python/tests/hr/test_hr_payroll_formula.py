"""Mesin formula penggajian (AST whitelist, tanpa eval/exec): valid, invalid, jahat, parity dialek legacy."""

from __future__ import annotations

import ast
import inspect

import pytest

from app.modules.hr.payroll import formula as fx

# Variabel sintetis (ANGKA ANONIM — bukan data karyawan nyata).
ENV = {
    "GP": 4_000_000.0, "bk": 30.0, "tk": 2.0, "mk": 12.0, "HE": 20.0, "HTE": 22.0, "Rk": 3.0,
    "OT1": 1.0, "OT2": 2.0, "OT3": 0.0, "OT4": 0.0, "OT5": 0.0, "OTT": 3.5, "UML": 4.0,
    "SPK": "K0", "KS": "T", "JBT": "STAFF",
}


def ev(text: str, **over) -> int:
    return fx.evaluate(text, {**ENV, **over})


# ── Valid: dialek legacy yang ada di data dev ─────────────────────────────────

@pytest.mark.parametrize("text,expected", [
    ("GP", 4_000_000),
    ("GP*1", 4_000_000),
    ("OTT*8Rb", 28_000),                       # 3.5 * 8000
    ("HE*40Rb", 800_000),                      # 20 * 40000
    ("KS=T:250Rb;KS=K:0", 250_000),
    ("KS=K:250Rb;KS=T:100Rb", 100_000),
    ("SPK=K0:225Rb;SPK=KN:225Rb;SPK=TK:175Rb", 225_000),
    ("KS=T:UML*12500;KS=K:0", 50_000),
    ("KS=T:100Rb", 100_000),                   # kondisi tunggal tanpa ';'
    ("KS=M:100Rb", 0),                         # tak ada cabang cocok → 0
    ("GP*10/100", 400_000),
    ("-GP+GP", 0),
    ("(GP+500Rb)*2", 9_000_000),
    ("Rk<4:20Rb*20;Rk=4:40Rb*20", 400_000),
    ("Rk>=3:1Rb", 1_000),
    ("Rk<=2:1Rb;Rk>2:2Rb", 2_000),
    ("Rk=3:5;Rk=3:7", 7),                      # cabang terakhir yang benar menang
    ("5;Rk=9:7", 5),                           # cabang tanpa syarat
    ("JBT=STAFF:10", 10),
    ("int(GP/3)", 1_333_333),
    ("min(GP,3Rb)", 3_000),
    ("max(HE,HTE)", 22),
    ("1.5*2", 3),
    ("KS=T:5;", 5),                            # ';' penutup diabaikan
])
def test_valid_formulas(text, expected):
    assert ev(text) == expected


def test_result_truncates_toward_zero_like_int_eval():
    assert ev("GP/3") == 1_333_333
    assert ev("0-7/2") == -3  # int() legacy memotong ke nol


def test_rb_only_after_integer():
    assert fx.parse("40Rb")
    for bad in ("Rb", "GP*Rb", "1.5Rb", "Rb40", "GP+Rbx"):
        with pytest.raises(fx.FormulaError):
            fx.parse(bad)


def test_division_by_zero_is_safe_error():
    with pytest.raises(fx.FormulaError, match="nol"):
        ev("GP/HE", HE=0.0)
    with pytest.raises(fx.FormulaError, match="nol"):
        fx.parse("GP/0")


def test_result_must_be_finite_and_bounded():
    with pytest.raises(fx.FormulaError):
        ev("GP*GP*GP*GP", GP=1e9)
    with pytest.raises(fx.FormulaError):
        fx.parse("1e999")


# ── Invalid ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text", [
    "", "   ", ";", "GP+", "GP GP", "(GP", "GP)", "KS=:5", ":5", "=T:5", "KS=T=K:5", "KS=T:5:6",
    "KS<T:5",              # teks hanya boleh '='
    "KS=5:1",              # teks vs angka
    "Rk=T:1",              # angka vs teks
    "KS",                  # hasil teks
    "KS*2",                # variabel teks dalam aritmetika
    "Cuti*2", "reimburse", "PLAFOND", "plafond",   # variabel nonaktif
    "FOO+1", "gp",         # nama tak terdaftar (case-sensitive)
    "GP**2", "GP//2", "GP%2", "GP<<1",
    "int()", "int(1,2)", "min()", "abs(GP)", "round(GP)",
    "0123",
    "1j",
    "GP > 1 > 0:5",
])
def test_invalid_formulas_rejected(text):
    with pytest.raises(fx.FormulaError):
        fx.parse(text)


# ── Jahat ─────────────────────────────────────────────────────────────────────

MALICIOUS = [
    "__import__('os').system('id')",
    "__import__(\"os\")",
    "().__class__.__bases__",
    "GP.__class__",
    "a.b",
    "GP.real",
    "a[0]",
    "[x for x in (1,2)]",
    "{1:2}",
    "(lambda: 1)()",
    "lambda x: x",
    "f'{GP}'",
    "'abc'",
    "exec('1')",
    "eval('1')",
    "compile('1','x','eval')",
    "open('/etc/passwd')",
    "GP if 1 else 2",
    "GP and 1",
    "not GP",
    "GP is None",
    "GP in (1,2)",
    "await x",
    "x := 1",
    "*a",
    "GP;import os",
    "KS=T:__import__('os')",
    "__builtins__",
    "True",
    "None",
    "GP\n+1",
    "GP\t+1",
    "GP#comment",
    "GP`1`",
    "GP\\1",
    "GP@1",
    "GP!=1:5",
    "G" * 201,
    "(" * 60 + "GP" + ")" * 60 + "+" + "(" * 60 + "1" + ")" * 60,
]


@pytest.mark.parametrize("text", MALICIOUS)
def test_malicious_formulas_rejected_without_leak(text):
    with pytest.raises(fx.FormulaError) as ei:
        fx.parse(text)
    msg = str(ei.value)
    assert "__" not in msg and "import" not in msg and "os" not in msg.split()  # tak membocorkan input


def test_too_long_deep_and_complex():
    with pytest.raises(fx.FormulaError, match="panjang"):
        fx.parse("1+" * 101 + "1")
    deep = "-" * 25 + "GP"  # unary bersarang → pohon AST dalam (kurung tidak menambah kedalaman)
    with pytest.raises(fx.FormulaError, match="dalam"):
        fx.parse(deep)
    many = ";".join(["Rk=1:GP*2"] * 20)  # 20 cabang × ~8 node > 100, panjang < 200
    assert len(many) < fx.MAX_LENGTH
    with pytest.raises(fx.FormulaError, match="kompleks"):
        fx.parse(many)
    with pytest.raises(fx.FormulaError, match="cabang"):
        fx.parse(";".join(f"Rk={i}:1" for i in range(25)))


def test_node_whitelist_blocks_dangerous_ast_nodes_directly():
    """Lapisan 2: walau lolos pra-normalisasi, validator node menolak node di luar whitelist."""
    for src in ("().__class__", "a.b", "a[0]", "(lambda: 1)()", "[1 for _ in (1,)]", "f'{1}'", "x if y else z",
                "-(~1)", "1 if 1 else 2", "(1).real", "GP.__class__", "__import__('os')"):
        node = ast.parse(src, mode="eval").body
        with pytest.raises(fx.FormulaError):
            fx._type_of(node)


def test_engine_has_no_dynamic_execution():
    """Modul tidak memanggil eval/exec/compile bawaan, __import__, getattr, dsb (cek pada AST modul)."""
    tree = ast.parse(inspect.getsource(fx))
    banned = {"eval", "exec", "compile", "__import__", "getattr", "setattr", "globals", "locals", "open"}
    called = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    assert not (called & banned)


def test_error_messages_do_not_echo_input():
    for text in ("SECRET_TOKEN_X+", "RAHASIA.attr", "bad??"):
        with pytest.raises(fx.FormulaError) as ei:
            fx.parse(text)
        assert "SECRET_TOKEN_X" not in str(ei.value) and "RAHASIA" not in str(ei.value)


def test_missing_variable_is_safe_error():
    with pytest.raises(fx.FormulaError):
        fx.evaluate("GP", {})


def test_parse_once_evaluate_many():
    prog = fx.parse("KS=T:HE*40Rb;KS=K:0")
    assert fx.evaluate(prog, {**ENV, "KS": "T", "HE": 10.0}) == 400_000
    assert fx.evaluate(prog, {**ENV, "KS": "K"}) == 0
