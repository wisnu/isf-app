"""FastAPI router for Penyaluran Dana (Fund Distribution) — sengaja kosong.

Lookup ashnaf/rekening/produk, list, detail, dan create DD001 dilayani router
`upload/collection` (`/api/finance/fund-distribution/...`); BFF memanggil ke sana dan
form FE membuat penyaluran lewat otorisasi `save-and-submit` (entity `penyaluran`).
Route lama di sini (`lookup/*`, list `''`, `/{id}`, `save-and-submit`) memanggil fungsi
service yang tidak ada / dengan argumen kurang (selalu 500) dan tidak dipanggil siapa
pun, sehingga dihapus. Router tetap di-mount `app/main.py` agar modul mudah diisi lagi.
"""
from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(prefix='/finance/transaction/fund-distribution', tags=['fund-distribution'])
