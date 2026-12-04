-- Seed: otorisasi.entity_config — Anggaran tunggal: Tambah (TRANS038), Edit (TRANS037), Hapus
-- Target: mziss_laz / mziss_laz_dev (portal zakat, business DB)
--
-- URUTAN DEPLOY: jalankan SETELAH api-python versi baru (branch fix/budget-single) jalan.
--   Seed duluan + kode lama → approve submission berakhir AUTHORIZED TANPA menulis anggaran
--   (start_approve: entity tanpa dispatcher langsung AUTHORIZED).
--
-- Entity 'budget'        → dispatcher app.modules.finance.budget.service.create_from_payload
--                          (validasi ulang + create_budget atomik; duplikat kode → gagal, aman).
-- Entity 'budget_update' → dispatcher app.modules.finance.budget.service.update_from_payload
--                          (budget WAJIB milik cabang submission + edit_budget atomik).
-- Entity 'budget_delete' → dispatcher app.modules.finance.budget.service.delete_from_payload
--                          (branch fix/budget-delete-hold: hapus atomik, budget WAJIB milik
--                          cabang submission, budget berealisasi → gagal). Seed duluan + kode
--                          lama → approve AUTHORIZED tanpa menghapus (tidak berbahaya, tapi
--                          membingungkan) — tetap jalankan SETELAH kode baru.
-- Didaftarkan di monitoring/authorization/service.py::_register_defaults.
-- Nominal = payload.amount (ENTITY_AMOUNT_EXTRACTOR). Tanpa ENTITY_TRANSACTION_CODE → limit 0
-- → selalu PENDING (tidak pernah auto-AUTHORIZED; maker ≠ checker).
-- Idempoten.

INSERT INTO otorisasi.entity_config (entity_type, module, level_required, label, menu_key)
VALUES
  ('budget',        'keuangan', 1, 'Tambah Anggaran', 'finance.monitoring.authorization'),
  ('budget_update', 'keuangan', 1, 'Edit Anggaran',   'finance.monitoring.authorization'),
  ('budget_delete', 'keuangan', 1, 'Hapus Anggaran',  'finance.monitoring.authorization')
ON CONFLICT (entity_type) DO NOTHING;
