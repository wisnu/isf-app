"""Terbilang (angka → kata) Bahasa Indonesia untuk kwitansi.

Contoh: 1_250_000 → "satu juta dua ratus lima puluh ribu rupiah".
Hanya bilangan bulat non-negatif (pecahan dibuang — kwitansi legacy memakai rupiah penuh).
"""

from __future__ import annotations

_UNITS = [
    "", "satu", "dua", "tiga", "empat", "lima", "enam", "tujuh", "delapan",
    "sembilan", "sepuluh", "sebelas",
]
_SCALES = [(10**12, "triliun"), (10**9, "miliar"), (10**6, "juta"), (10**3, "ribu")]


def _below_thousand(n: int) -> str:
    if n < 12:
        return _UNITS[n]
    if n < 20:
        return f"{_UNITS[n - 10]} belas"
    if n < 100:
        tens, rest = divmod(n, 10)
        return f"{_UNITS[tens]} puluh" + (f" {_UNITS[rest]}" if rest else "")
    hundreds, rest = divmod(n, 100)
    head = "seratus" if hundreds == 1 else f"{_UNITS[hundreds]} ratus"
    return head + (f" {_below_thousand(rest)}" if rest else "")


def terbilang(value: float | int, currency: str = "rupiah") -> str:
    """Angka dibulatkan ke bawah ke bilangan bulat; negatif → ValueError."""
    n = int(value)
    if n < 0:
        raise ValueError("Terbilang tidak mendukung bilangan negatif")
    if n == 0:
        words = "nol"
    else:
        parts: list[str] = []
        for scale, name in _SCALES:
            q, n = divmod(n, scale)
            if not q:
                continue
            if scale == 1000 and q == 1:
                parts.append("seribu")
            else:
                parts.append(f"{_below_thousand(q)} {name}")
        if n:
            parts.append(_below_thousand(n))
        words = " ".join(parts)
    return f"{words} {currency}".strip()
