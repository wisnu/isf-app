"""Kalkulator skor Penilaian Kinerja (PA) — murni, tanpa DB, mudah diuji.

Pohon parameter: daun (indikator, `isdetaillevel='T'`, nilai 0.0–5.0) → Level 1 → Level 0 → total.
Rumus (setia pada legacy `fPerformanceAppraisalNew_data.py:CekAnak/TambahInduk`, bug bobot diperbaiki
dengan memberi `weights` KHUSUS unit kerja karyawan oleh pemanggil):

- nilai node = rata-rata subtotal anak bila jumlah bobot anak == 0 (daun tak berbobot),
  selain itu = jumlah subtotal anak (anak sudah berbobot);
- bobot node = bobot unit kerja (`performanceworkunitparameter`), default 1 bila tak terdaftar (legacy);
- subtotal node = round(nilai * bobot * 0.01, 2); total = jumlah subtotal akar (tanpa pembulatan antara), round 2;
- skala: KR < 2.50, CK < 3.50, BA < 4.50, BS >= 4.50 (atas nilai yang sudah dibulatkan 2 desimal).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Mapping

_CENT = Decimal("0.01")
MAX_DEPTH = 10
MIN_VALUE = Decimal("0")
MAX_VALUE = Decimal("5")


class ScoringError(ValueError):
    """Struktur parameter tidak valid (siklus, daun yang juga induk, dsb.)."""


def q2(x: Decimal | float | int | str) -> Decimal:
    return Decimal(str(x)).quantize(_CENT, rounding=ROUND_HALF_UP)


def value_scale(value: Decimal | float | int | str) -> str:
    v = q2(value)
    if v < Decimal("2.50"):
        return "KR"
    if v < Decimal("3.50"):
        return "CK"
    if v < Decimal("4.50"):
        return "BA"
    return "BS"


@dataclass(frozen=True)
class ItemScore:
    parameter_id: str
    parent_parameter_id: str | None
    is_leaf: bool
    value: Decimal
    weight: int | None  # None untuk daun
    subtotal: Decimal
    scale: str


@dataclass(frozen=True)
class AppraisalScore:
    items: list[ItemScore]  # urutan: daun dulu, lalu bawah → atas (aman untuk insert)
    total: Decimal
    scale: str


def compute_scores(
    leaf_values: Mapping[str, Decimal | float | int | str],
    parents: Mapping[str, str | None],
    weights: Mapping[str, int | None],
) -> AppraisalScore:
    """Hitung seluruh pohon.

    `leaf_values`: parameter_id daun → nilai (0–5). `parents`: parameter_id → parent_id (None = akar) untuk
    SEMUA node (daun + leluhur). `weights`: bobot per parameter untuk UNIT KERJA karyawan saja.
    """
    leaves = {k: q2(v) for k, v in leaf_values.items()}
    if not leaves:
        raise ScoringError("Tidak ada nilai indikator.")
    for k, v in leaves.items():
        if v < MIN_VALUE or v > MAX_VALUE:
            raise ScoringError(f"Nilai {k} di luar rentang 0–5.")
    nodes = set(parents) | set(leaves) | {p for p in parents.values() if p is not None}
    children: dict[str, list[str]] = {}
    for n in nodes:
        p = parents.get(n)
        if p is not None:
            if p == n:
                raise ScoringError("Siklus parameter terdeteksi.")
            children.setdefault(p, []).append(n)
    for p in children:
        if p in leaves:
            raise ScoringError("Indikator daun tidak boleh menjadi induk.")

    def depth(n: str) -> int:
        d, cur = 0, n
        while parents.get(cur) is not None:
            cur = parents[cur]  # type: ignore[assignment]
            d += 1
            if d > MAX_DEPTH:
                raise ScoringError("Kedalaman/siklus parameter tidak valid.")
        return d

    results: dict[str, ItemScore] = {}
    raw_subtotal: dict[str, Decimal] = {}
    ordered: list[ItemScore] = []
    for pid in sorted(leaves):
        it = ItemScore(pid, parents.get(pid), True, leaves[pid], None, leaves[pid], value_scale(leaves[pid]))
        results[pid] = it
        raw_subtotal[pid] = leaves[pid]
        ordered.append(it)

    internal = sorted((n for n in nodes if n not in leaves), key=lambda n: (-depth(n), n))
    for n in internal:
        kids = children.get(n)
        if not kids:
            raise ScoringError("Node induk tanpa anak.")
        kid_items = [results[c] for c in sorted(kids)]  # anak lebih dalam → sudah dihitung
        weight_sum = sum((k.weight or 0) for k in kid_items)
        sub_sum = sum((k.subtotal for k in kid_items), Decimal(0))
        value = q2(sub_sum / len(kid_items)) if weight_sum == 0 else q2(sub_sum)
        weight = weights.get(n) or 1
        raw = value * weight * Decimal("0.01")
        it = ItemScore(n, parents.get(n), False, value, int(weight), q2(raw), value_scale(value))
        results[n] = it
        raw_subtotal[n] = raw
        ordered.append(it)

    roots = [n for n in nodes if parents.get(n) is None]
    total = q2(sum((raw_subtotal[r] for r in roots), Decimal(0)))
    return AppraisalScore(items=ordered, total=total, scale=value_scale(total))
