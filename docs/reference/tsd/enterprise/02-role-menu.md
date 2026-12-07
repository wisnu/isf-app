# TSD Enterprise / Pengaturan Akses — Role & Matriks Izin Role-Menu (`enterprise.peran` + `isf_auth.role_menu_permission` · tulis langsung, tanpa otorisasi)

| Item | Nilai |
|---|---|
| Dokumen | TSD Enterprise 02 · Manajemen Role + Matriks Izin Role ↔ Menu ↔ Aksi (review DB yang di-INSERT/UPDATE/DELETE & alur proses) |
| Fungsi | (a) Daftar/input/koreksi/aktif-nonaktif **role** (peran); (b) atur matriks izin `role × menu_key × aksi (view/tambah/detail/edit/hapus)`; (c) export matriks ke XLSX |
| Portal Zakat | Ya (DB bisnis dev `mziss_laz_dev`, DB auth dev `isf_auth_zakat_dev`; prod `mziss_laz` / `isf_auth_zakat`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `appadmin.roles` (daftar/detail), `appadmin.roles.create` (POST), `appadmin.roles.edit` (PUT/PATCH) · `appadmin.role_menu` (matriks izin: GET/PUT/export) — `web-vue/src/shared/constants/menu-keys.ts:57,61-63` |
| `entity_type` otorisasi | **Tidak ada** — tulis langsung. Tabel utama: `enterprise.peran` (DB bisnis) dan `isf_auth.role_menu_permission` (DB auth) |
| Kode transaksi | – |
| File acuan FE | `web-vue/src/modules/appadmin/{routes.ts,views/roles/RolesView.vue,views/role-menu/RoleMenuView.vue}` |
| File acuan BFF | `bff-api/app/modules/appadmin/admin.py:51-147` (role-menu-permission), `:750-834` (role), `bff-api/app/services/{auth.py,auth_db.py}` (cache menu) |
| File acuan api-python | `api-python/app/modules/appadmin/role/{router,schema,service}.py`, `appadmin/{router,schema,service}.py` (role-menu-permission), `infra/db/migrations/isf_auth/add-menu-cache-version.sql` |

**Ringkasan.**
1. **Role** disimpan di DB **bisnis** (`enterprise.peran`; kolom legacy Indonesia, tanpa hapus — hanya aktif/nonaktif `status_peran 'A'/'T'`). **Izin** disimpan di DB **auth** (`isf_auth.role_menu_permission`, baris per `(role_id, menu_key, action)`); katalog menu di `isf_auth.menu` (hanya dibaca modul ini).
2. Simpan matriks = **ganti total per role** (DELETE semua baris role lalu INSERT set baru) dalam **satu transaksi DB auth** (`service.py:230-265`). FE mengirim satu `PUT` per role yang berubah, paralel (`Promise.all`) — antar-role **tidak atomik**.
3. Setelah `PUT` sukses BFF menaikkan versi cache menu global (`isf_auth.menu_cache_version`) sehingga semua worker BFF membuang cache `menus` ≤ 5 detik; trigger DB pada `role_menu_permission` melakukan hal yang sama untuk perubahan lewat SQL manual. Enforcement BFF (`require_menu`) segera mengikuti; `menus[]` di **sesi/FE user** baru berubah setelah profil disegarkan / login ulang.
4. Pengaman khusus hanya pada **PUT matriks**: non-`ADM` tidak boleh mengubah izin role miliknya sendiri maupun role `ADM`. **CRUD role tidak punya guard ADM dan tidak diaudit.**
5. Tabel `isf_auth.role_menu` (legacy, tanpa kolom aksi) **sudah tidak ada** di DB; fungsi `list_role_menu`/`replace_role_menu` di `service.py` adalah kode mati (tidak dirutekan).
6. Perubahan status/nama role langsung mempengaruhi profil semua user pemilik role itu ([01-user.md B5.9.e](01-user.md#cell-b5-9): `get_profile` hanya memuat role `status_peran='A'`).

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue :5173"]
        F1["RolesView<br/>list · Input Role · Koreksi · Aktif/Nonaktif"]
        F2["RoleMenuView<br/>matriks role × menu × aksi · Simpan Perubahan · Export"]
    end
    subgraph BFF["BFF · bff-api :7000 (admin.py)"]
        B1["require_menu(appadmin.roles[.create|.edit])<br/>tanpa guard ADM, tanpa audit"]
        B2["require_menu(appadmin.role_menu)<br/>guard: bukan role sendiri / ADM (bila actor bukan ADM)"]
        B3["bump_menu_cache_version + audit.log<br/>role_menu_permission_updated"]
    end
    subgraph API["api-python :8000"]
        A1["role/service.py<br/>create · update · status"]
        A2["appadmin/service.py<br/>list/replace_role_menu_permission · export"]
    end
    subgraph DBB["DB bisnis · mziss_laz"]
        D1[("enterprise.peran")]
        D2[("enterprise.listperanuser (baca user_count)")]
    end
    subgraph DBA["DB auth · isf_auth_zakat"]
        E1[("isf_auth.role_menu_permission<br/>DELETE role lalu INSERT")]
        E2[("isf_auth.menu (baca katalog)")]
        E3[("isf_auth.menu_cache_version<br/>(+ trigger statement-level)")]
        E4[("isf_auth.audit_log")]
    end
    F1 --> B1 --> A1 --> D1
    A1 -. "COUNT user_count" .-> D2
    F2 --> B2 --> A2
    A2 -- "validasi role aktif" --> D1
    A2 -- "validasi menu_key aktif" --> E2
    A2 -- "① 1 TX auth" --> E1
    E1 -. "trigger" .-> E3
    B2 --> B3
    B3 -- "② setelah PUT < 400" --> E3
    B3 --> E4
```

Tidak ada fase sebelum/sesudah approve. Urutan simpan matriks (satu role):

| Tahap | Apa | DB |
|---|---|---|
| ① guard BFF | menu `appadmin.role_menu` (aksi `edit`), guard role sendiri/ADM | – |
| ② validasi | role aktif (`enterprise.peran`), aksi ∈ VALID_ACTIONS | bisnis |
| ③ TX auth | validasi `menu_key` aktif → baca izin lama (diff) → `DELETE` role → `INSERT` set baru | auth |
| ④ pasca | `bump_menu_cache_version` + `audit.log('role_menu_permission_updated')` (error audit ditelan) | auth |

## Daftar cell

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | A3 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan: role & matriks izin | FE → SIMPAN | A3 | B1 |
| [A5](#cell-a5) | Aksi lain (aktif/nonaktif, export, discard, guard keluar) | FE | A2 | B1 |
| [B1](#cell-b1) | BFF route | SIMPAN | A4/A5 | B2 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi & guard | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Transaksi DB & urutan tulis | SIMPAN | B3 | B5 |
| [B5.1](#cell-b5-1) | `enterprise.peran` (I/U) | POSTING | B4 | B5.2 |
| [B5.2](#cell-b5-2) | `isf_auth.role_menu_permission` (D/I) | POSTING | B4 | B5.3 |
| [B5.3](#cell-b5-3) | Cache menu: `menu_cache_version` (trigger + BFF) | POSTING | B5.2 | B5.4 |
| [B5.4](#cell-b5-4) | `isf_auth.audit_log` | POSTING | B5.2 | B5.5 |
| [B5.5](#cell-b5-5) | Dampak ke sesi & enforcement | HASIL | B5.1–B5.3 | B5.6 |
| [B5.6](#cell-b5-6) | Baca & export XLSX | READ | – | B5.7 |
| [B5.7](#cell-b5-7) | Kode mati: `role_menu` legacy | Referensi | – | B6 |
| [B6](#cell-b6) | Hasil & error | HASIL | B3, B5 | – |

---

# Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Layar | Path (route name) | `meta.menu_key` | Rujukan |
|---|---|---|---|
| List Role | `/appadmin/roles` (`appadmin-roles`) | `appadmin.roles` | `routes.ts:22-27` |
| Role & Menu (matriks) | `/appadmin/role-menu` (`appadmin-role-menu`) | `appadmin.role_menu` | `routes.ts:4-9` |
| Sidebar | "List Role" `appadmin.roles`; "Role & Menu" `appadmin.role_menu` | – | `menu.ts:46-47` |

```python
# guards.ts:25-28 — route: bila not auth.hasMenu(meta.menu_key) → redirect dashboard?denied=
# Gating tombol (v-if Pinia auth; hasMenu hanya cek KEBERADAAN menu_key, bukan aksi — auth.store.ts:55-57)
RolesView:  "Input Role Baru"  → auth.hasMenu('appadmin.roles.create')   RolesView.vue:181
            ikon Edit          → auth.hasMenu('appadmin.roles.edit')     RolesView.vue:256
            ikon Aktif/Nonaktif→ auth.hasMenu('appadmin.roles.edit')     RolesView.vue:264
RoleMenuView: TIDAK ada v-if untuk "Simpan Perubahan" / "Export Excel" (hanya :disabled oleh state)
```

> Output: layar terbuka bila `menus[]` memuat key-nya; penegakan aksi di BFF ([B1](#cell-b1)).

---

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3)

**A2.1 `RolesView.vue`** — toolbar (cari ID/nama, filter status, tombol tambah), bar paginasi di atas tabel (25/50/100) memakai `TablePagination`, tabel (ID, nama, deskripsi, jumlah user, status, aksi), modal Input/Koreksi dan modal konfirmasi status. Komponen: `Button`, `Modal`, `PageHeader`, `TablePagination`, `Input`, `Select`.

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| ID Role (hanya create) | `form.role_id` | string (dikirim `.trim().toUpperCase()`, `RolesView.vue:108`) | Ya | tidak kosong (`:91`); **tanpa batas panjang** | `Input` |
| Nama Role | `form.role_name` | string | Ya | tidak kosong (`:92`); **tanpa batas panjang** | `Input` |
| Deskripsi | `form.description` | string → `null` bila kosong (`:103,110`) | Tidak | – | `Input` |

**A2.2 `RoleMenuView.vue`** — satu matriks besar: **kolom = role**, **baris = menu × 5 aksi** (`ACTION_ROWS`: `view` List, `tambah` Create, `detail` Read, `edit` Edit, `hapus` Delete — `:44-50`), dikelompokkan per domain (prefix `menu_key` sebelum titik: `finance, distribution, fundraising, hr, generalaffair, appadmin, dashboard` — `:25-35`).

| Elemen | Perilaku | Rujukan |
|---|---|---|
| State | `current` & `original`: `Map<role_id, Map<menu_key, Set<action>>>`; `isDirty`, `dirtyRoleIds` membandingkan keduanya | `:105-131` |
| Aturan centang (`toggleCell`) | hapus centang `view` → **seluruh aksi menu itu dikosongkan**; centang aksi lain → otomatis menambah `view` | `:201-220` |
| Filter | Domain & Role (hanya tampilan; `applyFilter`) — mempengaruhi kolom/baris yang terlihat dan parameter export | `:222-225` |
| Tombol | Export Excel, Refresh, Discard, **Simpan Perubahan** (`:disabled="!isDirty \|\| saving"`) | `:313-330` |
| Guard keluar | `beforeunload` + `onBeforeRouteLeave` dengan modal "Ada perubahan belum disimpan" | `:278-287` |

> Output: matriks tampil; tidak ada kontrol per-user (izin selalu per **role**).

---

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| # | Kapan | Request (BFF) | Fungsi | Rujukan |
|---|---|---|---|---|
| 1 | mount `RolesView` + tiap paging/filter/cari (debounce 300 ms) | `GET /api/appadmin/roles?page&limit&keyword&status` | isi tabel | `RolesView.vue:57-73` |
| 2 | mount `RoleMenuView` (`loadAll()` dipanggil di akhir skrip) | `GET /api/appadmin/roles?limit=100` — **tanpa filter status** | daftar kolom role | `RoleMenuView.vue:165` |
| 3 | sesudah #2 | `GET /api/appadmin/role-menu-permission?role_id=<id>` **untuk setiap role** (paralel); error per role ditelan (`.catch(() => null)`) | katalog menu (diambil dari hasil pertama yang sukses) + izin per role | `:168-177` |
| 4 | klik Export | `GET /api/appadmin/role-menu-permission/export?domain=&role_id=` → `api.downloadBlob(..., 'role-menu-permission.xlsx')` | unduh XLSX | `:257-275` |

Role nonaktif muncul di #2 tetapi #3 ditolak server (`INVALID_ROLE`, [B3](#cell-b3)) dan ditelan → role itu tidak punya entri di `current` ([Catatan review 9](#catatan-review)).

> Output: `allRoles`, `allMenus`, `current`/`original` terisi (menu tanpa izin diisi `Set()` kosong, `:188`).

---

<a id="cell-a4"></a>
### Cell A4 · Simpan: role & matriks izin

> 🧭 Tahap: FE → SIMPAN · Dari: [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

**A4.1 Input / koreksi role** (`RolesView.vue:96-121`):

```python
def saveRole():
    if not validate(): return                 # A2.1
    saving = True
    try:
        if isEdit: PUT  /api/appadmin/roles/{role_id}  {role_name, description|null}   ; toast.success('Role berhasil diperbarui')
        else:      POST /api/appadmin/roles            {role_id(UPPER), role_name, description|null} ; toast.success('Role berhasil dibuat')
        showModal = False ; await loadData()
    except ApiError as e: toast.error(e.message or 'Gagal menyimpan role')
    finally: saving = False
```
```json
{ "role_id": "SPVHRD", "role_name": "SUPERVISOR HRD", "description": "Supervisor kepegawaian" }
```

**A4.2 Simpan matriks** (`RoleMenuView.vue:233-255`):

```python
def onSave():
    if not isDirty: return
    saving = True ; error = success = ''
    try:
        await Promise.all([                                        # satu PUT per role yang berubah, PARALEL
            PUT /api/appadmin/role-menu-permission
                {role_id, permissions: [ {menu_key, actions:[...]} for menu, acts in current[role] if len(acts) > 0 ]}
            for role_id in dirtyRoleIds
        ])
        original = clone(current)
        success = f'Tersimpan: {len(dirtyRoleIds)} role diperbarui'     # tampil lewat <Alert>, bukan toast
    except ApiError as e: error = e.message or 'Gagal menyimpan'
    finally: saving = False
```
```json
{
  "role_id": "KEU",
  "permissions": [
    { "menu_key": "finance.bank", "actions": ["view", "detail"] },
    { "menu_key": "finance.cash", "actions": ["view", "tambah", "edit"] }
  ]
}
```
Menu tanpa aksi **tidak dikirim** — artinya server menghapusnya (replace total).

| Kondisi | Perilaku FE |
|---|---|
| 401 | handler global client.ts |
| 403 `MENU_DENIED` / `FORBIDDEN_OWN_ROLE` | `error` = pesan server (Alert merah); **`original` tidak diperbarui** |
| 400 `INVALID_ROLE` / `INVALID_ACTION` / `INVALID_MENU` | idem (`e.message` = pesan server) |
| Sebagian role sukses, sebagian gagal | `Promise.all` menolak pada kegagalan pertama; PUT yang sudah selesai **tetap tersimpan** (tidak ada rollback), tetapi FE menampilkan error dan `original` tidak diperbarui |
| 422 | pesan generik "Data yang dikirim tidak valid" |

> Output: sukses → Alert hijau; `isDirty=false`.

---

<a id="cell-a5"></a>
### Cell A5 · Aksi lain

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [B1](#cell-b1)

| Sub | Aksi | Request | Toast / feedback | Rujukan |
|---|---|---|---|---|
| A5.1 | Aktif/Nonaktif role | `PATCH /api/appadmin/roles/{role_id}/status` `{"status":"inactive"\|"active"}` | toast "Role berhasil diaktifkan/dinonaktifkan" / "Gagal mengubah status role" | `RolesView.vue:128-142` |
| A5.2 | Export Excel | `GET …/role-menu-permission/export` | tombol disabled saat `exporting`; error → Alert | `RoleMenuView.vue:257-275` |
| A5.3 | Discard | tanpa request; `current = clone(original)` | – | `:227-231` |
| A5.4 | Refresh | ulang `loadAll()` (A3 #2–#3) — **membuang perubahan belum disimpan tanpa konfirmasi** | – | `:160` |
| A5.5 | List/filter/paging role | `GET /roles` (A3 #1) | – | `RolesView.vue:51-73` |

Tidak ada fitur hapus role dan tidak ada detail role terpisah (GET `/roles/{id}` ada di API, tidak dipakai FE). Perubahan role yang telah diterapkan **tidak** mengeluarkan user yang sedang login (lihat [B5.5](#cell-b5-5)).

---

# Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4)/[A5](#cell-a5) · Lanjut: [B2](#cell-b2)

`bff-api/app/modules/appadmin/admin.py`, prefix `/api/appadmin`. Aktor (`user_id`) dari session; BFF mengisi `created_by` / `updated_by`. Tidak ada `resolve_branch`/`branch_scope`.

| Method + path | `require_menu` (aksi) | Guard | Diteruskan ke api-python | Efek samping BFF | Baris |
|---|---|---|---|---|---|
| `GET /roles` | `appadmin.roles` (view) | – | `GET /api/appadmin/roles` | – | 770-785 |
| `POST /roles` | `appadmin.roles.create` (tambah) | **tidak ada** | `POST` + `created_by` | **tidak ada audit** | 788-796 |
| `GET /roles/{id}` | `appadmin.roles` (view) | – | `GET …/roles/{ID}` | – | 799-806 |
| `PUT /roles/{id}` | `appadmin.roles.edit` (edit) | **tidak ada** | `PUT` + `updated_by` | tidak ada audit | 809-820 |
| `PATCH /roles/{id}/status` | `appadmin.roles.edit` (edit) | **tidak ada** | `PATCH …/status` + `updated_by` | tidak ada audit, tidak invalidasi cache/sesi | 823-834 |
| `GET /role-menu-permission?role_id=` | `appadmin.role_menu` (view) | – | `GET /api/appadmin/role-menu-permission` | – | 66-75 |
| `PUT /role-menu-permission` | `appadmin.role_menu` (edit) | role sendiri / `ADM` (hanya bila actor bukan ADM) | `PUT` `{role_id, permissions, updated_by}` | `bump_menu_cache_version` bila `< 400`; `audit.log('role_menu_permission_updated')` bila `== 200` | 78-122 |
| `GET /role-menu-permission/export?role_id&domain` | `appadmin.role_menu` (view) | – | `GET …/export` (`stream_api_python`) | meneruskan `.xlsx` | 125-147 |

> Output: lolos ke api-python dengan aktor session.

---

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

| Model (lokasi) | Field | Tipe | Wajib | Default / validator |
|---|---|---|---|---|
| `RoleCreateIn` (BFF `admin.py:755-758`) | `role_id`, `role_name` | str | Ya | – |
| | `description` | str \| None | – | `None` |
| `RoleUpdateIn` (`:761-763`) | `role_name` / `description` | str / str\|None | Ya / – | – |
| `RoleStatusIn` (`:766-767`) | `status` | str | Ya | **tanpa validator** (selain `"active"` → `'T'`) |
| `RoleMenuPermissionIn` (`:56-58`) | `menu_key`, `actions` | str, list[str] | Ya | – |
| `RoleMenuPermissionUpdateIn` (`:61-63`) | `role_id`, `permissions` | str, list[…] | Ya | – |
| `RoleCreateRequest` (api-python `role/schema.py:23-27`) | `role_id`, `role_name`, `description=None`, `created_by=None` | – | – | `created_by` wajib via `require_actor` |
| `RoleUpdateRequest` (`:30-33`) / `RoleStatusRequest` (`:36-38`) | `role_name`, `description`, `updated_by` / `status`, `updated_by` | – | – | `updated_by` wajib via `require_actor` |
| `MenuPermission` (`appadmin/schema.py:49-51`) | `menu_key: str`, `actions: list[str]` | – | Ya | aksi divalidasi di service |
| `RoleMenuPermissionUpdateRequest` (`:60-63`) | `role_id`, `permissions: list[MenuPermission]`, `updated_by: str` | – | Ya | – |
| `VALID_ACTIONS` (`appadmin/schema.py:46`) | `{"view","tambah","edit","hapus","detail"}` | frozenset | – | – |

> Output: tipe valid; tidak ada validator panjang/format.

---

<a id="cell-b3"></a>
### Cell B3 · Validasi & guard

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

```python
# --- BFF PUT /role-menu-permission (admin.py:78-98) -----------------------------
target_role = norm(payload.role_id)                       # strip().upper()
if not actor_is_admin(session.roles) and (target_role in actor_roles or target_role == 'ADM'):
    audit('admin_escalation_blocked', reason='own_or_admin_role_menu', target=target_role)
    tolak(403, 'FORBIDDEN_OWN_ROLE',
          'Tidak boleh mengubah izin menu role milik sendiri atau role ADM; hubungi administrator (ADM).')
# actor ber-role ADM: lolos tanpa batas (boleh mengubah role-nya sendiri & ADM)

# --- api-python role (role/router.py, role/service.py) --------------------------
create: payload.created_by = require_actor(...)            # kosong → 400 VALIDATION_ERROR
        role_id = payload.role_id.strip().upper()
        if SELECT 1 FROM enterprise.peran WHERE id_peran=role_id: raise ValueError(f"ID Role '{role_id}' sudah terdaftar")   # → 409 DUPLICATE_ROLE
update/status: existing = get_role(role_id.upper()) ; None → 404 NOT_FOUND "Role 'x' tidak ditemukan"

# --- api-python replace_role_menu_permission (appadmin/service.py:203-267) ------
if not SELECT id_peran FROM enterprise.peran WHERE id_peran=$1 AND status_peran='A':         # B3.a  (di luar TX)
    raise ValidationError('INVALID_ROLE', f"role_id '{role_id}' tidak ditemukan", [role_id])  # → 400
invalid_actions = [f'{menu}:{a}' for p in permissions for a in p.actions if a not in VALID_ACTIONS]
if invalid_actions: raise ValidationError('INVALID_ACTION', 'Action tidak valid', invalid_actions)   # → 400
input_menu_keys = {p.menu_key for p in permissions if p.actions}                              # menu tanpa aksi diabaikan
# di dalam TX auth:
valid_menus = SELECT menu_key FROM isf_auth.menu WHERE menu_key = ANY($1) AND status='A'      # B3.b
if input_menu_keys - valid_menus: raise ValidationError('INVALID_MENU', 'menu_key tidak valid', sorted(invalid))   # → rollback + 400
# TIDAK ada: syarat 'view' wajib bila ada aksi lain (hanya FE), pembatasan menu_key per domain, lock per role
```
```sql
-- B3.a  appadmin/service.py:172-176 / role-menu get :165-169
SELECT id_peran FROM enterprise.peran WHERE id_peran = $1 AND status_peran = 'A';
-- B3.b  appadmin/service.py:233-241
SELECT menu_key FROM isf_auth.menu WHERE menu_key = ANY($1) AND status = 'A';
-- B3.c  role dup  role/service.py:104
SELECT id_peran FROM enterprise.peran WHERE id_peran=$1;
```

Respons validasi `ValidationError` di `appadmin/router.py:26-47`: `JSONResponse(400, err(code, message, details=[…]))`.

> Output: lolos → [B4](#cell-b4); ditolak → tanpa penulisan.

---

<a id="cell-b4"></a>
### Cell B4 · Transaksi DB & urutan tulis

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B5.1](#cell-b5-1)

Tidak lewat otorisasi ([`../finance/00-authorization.md`](../finance/00-authorization.md) tidak dipakai).

| Operasi | Pool / batas transaksi | Urutan | Lock / sequence | Rujukan |
|---|---|---|---|---|
| Create role | pool bisnis, 1 statement autocommit (`execute`) | cek duplikat (di luar TX) → INSERT `peran` → SELECT detail | – | `role/service.py:101-117` |
| Update role / status | pool bisnis, 1 statement autocommit | UPDATE `peran` → SELECT detail | – | `:120-139` |
| Replace izin 1 role | validasi role di pool bisnis (di luar TX) → **1 TX pool auth** | validasi menu → SELECT izin lama (diff) → `DELETE` role → `executemany INSERT` | tidak ada `FOR UPDATE`/advisory lock; sequence `isf_auth.role_menu_permission_id_seq` (kolom `id`) | `appadmin/service.py:230-265` |
| Pasca-simpan | BFF, autocommit | `bump_menu_cache_version` (UPSERT `menu_cache_version`) → `audit.log` | – | `admin.py:102-120` |
| FE multi-role | N request paralel → N TX terpisah | – | – | `RoleMenuView.vue:241-247` |

Trigger DB `trg_role_menu_permission_cache_version` (AFTER INSERT/DELETE/UPDATE/TRUNCATE, **FOR EACH STATEMENT**) menaikkan `menu_cache_version` pada **tiap eksekusi statement** DELETE dan INSERT, **di dalam TX yang sama** → versi naik 1× (DELETE) + N× (`executemany` mengeksekusi INSERT sekali per baris; N = jumlah pasangan baru) + 1× oleh BFF setelahnya.

> Output: urutan eksekusi detail ada di B5.x.

---

<a id="cell-b5-1"></a>
### Cell B5.1 · `enterprise.peran` (INSERT/UPDATE)

> 🧭 Tahap: POSTING · Dari: [B4](#cell-b4) · Lanjut: [B5.2](#cell-b5-2)

```python
# create_role  (role/service.py:101-117)
role_id = payload.role_id.strip().upper()
if exists: raise ValueError(...)                              # B3.c
sql("B5.1.a", role_id, role_name, description, created_by, now(), 'isf-app')
return get_role(role_id)                                      # SELECT di B5.6
# update_role  (:120-128)   → sql("B5.1.b")
# update_role_status (:131-139) → status_code = 'A' if payload.status == 'active' else 'T' ; sql("B5.1.c")
```
```sql
-- B5.1.a  role/service.py:109-114
INSERT INTO enterprise.peran (id_peran, nama_peran, deskripsi, status_peran,
                              user_input, tanggal_input, terminal_input)
VALUES ($1, $2, $3, 'A', $4, $5, $6);
-- B5.1.b  :121-125
UPDATE enterprise.peran SET nama_peran=$1, deskripsi=$2, user_perbarui=$3, tanggal_perbarui=$4 WHERE id_peran=$5;
-- B5.1.c  :133-137
UPDATE enterprise.peran SET status_peran=$1, user_perbarui=$2, tanggal_perbarui=$3 WHERE id_peran=$4;
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `id_peran` (varchar **30**, PK) | `payload.role_id.strip().upper()` (create) / path `.upper()` (update) | payload / path |
| `nama_peran` (varchar **30**) | `payload.role_name` | payload |
| `deskripsi` (varchar **50**) | `payload.description` (nullable) | payload |
| `status_peran` (char 1) | `'A'` (create); `'A'`/`'T'` dari `payload.status` (B5.1.c) | konstanta / payload |
| `user_input` / `tanggal_input` / `terminal_input` | `payload.created_by` (aktor) / `datetime.now()` / `'isf-app'` | BFF / waktu / konstanta |
| `user_perbarui` / `tanggal_perbarui` | `payload.updated_by` / `datetime.now()` | BFF / waktu |
| Tidak diisi | `terminal_perbarui` | – |

Tidak ada DELETE role. `id_peran` tidak bisa diubah. Mengganti `nama_peran` tidak memengaruhi `role_id` di `isf_auth.role_menu_permission` / `listperanuser` (kunci = `id_peran`).

> Output: create → +1 baris `peran` (status `A`); update → 1 baris diperbarui.

---

<a id="cell-b5-2"></a>
### Cell B5.2 · `isf_auth.role_menu_permission` (DELETE + INSERT)

> 🧭 Tahap: POSTING · Dari: [B4](#cell-b4) · Lanjut: [B5.3](#cell-b5-3)

```python
# replace_role_menu_permission  (appadmin/service.py:230-265) — satu TX pool auth
async with isf_pool.acquire() as conn, conn.transaction():
    [validasi menu_key B3.b]
    old_pairs = {(menu_key, action) for r in sql("B5.2.a")}
    new_pairs = {(p.menu_key, a) for p in permissions for a in p.actions}          # menu tanpa aksi → tidak ada pasangan
    added = len(new_pairs - old_pairs) ; removed = len(old_pairs - new_pairs)      # hanya dihitung (untuk respons & audit count)
    sql("B5.2.b")                                                                   # DELETE seluruh baris role
    if new_pairs: executemany(B5.2.c, [(role_id, mk, a, updated_by) for mk, a in sorted(new_pairs)])
return {updated: True, role_id, total_pairs: len(new_pairs), added_count: added, removed_count: removed}
```
```sql
-- B5.2.a  appadmin/service.py:244-247
SELECT menu_key, action FROM isf_auth.role_menu_permission WHERE role_id = $1;
-- B5.2.b  :258-260
DELETE FROM isf_auth.role_menu_permission WHERE role_id = $1;
-- B5.2.c  :262-265
INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action, updated_by) VALUES ($1, $2, $3, $4);
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `id` (serial PK) | `nextval('isf_auth.role_menu_permission_id_seq')` | default DB |
| `role_id` (varchar 50) | `payload.role_id` **apa adanya** (tidak di-uppercase di PUT; validasi `id_peran` bersifat case-sensitive) | payload |
| `menu_key` (varchar 100) | `p.menu_key` (sudah lolos B3.b) | payload |
| `action` (varchar 20, CHECK ∈ `view/tambah/edit/hapus/detail`) | tiap elemen `p.actions` (sudah lolos `VALID_ACTIONS`) | payload |
| `updated_by` (varchar 100) | aktor session (BFF `user_id`) | BFF |
| `updated_at` | default `now()` pada INSERT (selalu baru karena DELETE+INSERT) | DB default |

Constraint: `uq_role_menu_action UNIQUE (role_id, menu_key, action)`; tidak ada FK ke `enterprise.peran` (lintas DB) maupun ke `isf_auth.menu`. Karena **replace total**, riwayat pasangan lama hilang; hanya hitungan `added/removed` yang masuk audit ([B5.4](#cell-b5-4)).

> Output: baris lama role dihapus, baris baru `|new_pairs|` dibuat (satu role per request).

---

<a id="cell-b5-3"></a>
### Cell B5.3 · Cache menu — `isf_auth.menu_cache_version` (trigger + BFF)

> 🧭 Tahap: POSTING · Dari: [B5.2](#cell-b5-2) · Lanjut: [B5.4](#cell-b5-4)

```python
# BFF setelah PUT sukses (admin.py:102-104):
if downstream.status_code < 400:
    bump_menu_cache_version(request.app.state.auth_db)
        # services/auth.py:80-94 → invalidate_menu_cache() (cache proses ini) lalu sql("B5.3.a"); _menu_version = hasil
# Worker lain: get_menus_for_roles() → _sync_menu_cache_version() membaca versi paling sering tiap 5 detik;
#   berbeda → _menu_cache.clear()  (auth.py:34-77, TTL fallback 300 detik)
```
```sql
-- B5.3.a  services/auth_db.py:222-234   (BFF)
INSERT INTO isf_auth.menu_cache_version (id, version, updated_at) VALUES (1, 1, NOW())
ON CONFLICT (id) DO UPDATE SET version = isf_auth.menu_cache_version.version + 1, updated_at = NOW()
RETURNING version;
-- B5.3.b  trigger (infra/db/migrations/isf_auth/add-menu-cache-version.sql:28-48)
--   fungsi isf_auth.bump_menu_cache_version(): upsert yang sama; dipicu
--   trg_role_menu_permission_cache_version AFTER INSERT OR DELETE OR UPDATE OR TRUNCATE ON isf_auth.role_menu_permission FOR EACH STATEMENT
```

| Kolom | Nilai | Asal |
|---|---|---|
| `menu_cache_version.id` (CHECK `id=1`) | `1` | konstanta |
| `version` (bigint) | `+1` per panggilan | SQL |
| `updated_at` | `NOW()` | SQL |

> Output: versi naik 1 + N (trigger) + 1 (BFF) per simpan role; efek fungsional hanya "buang cache".

---

<a id="cell-b5-4"></a>
### Cell B5.4 · `isf_auth.audit_log`

> 🧭 Tahap: POSTING · Dari: [B5.2](#cell-b5-2) · Lanjut: [B5.5](#cell-b5-5)

```python
audit = request.app.state.audit
if audit is not None and downstream.status_code == 200:
    try: audit.log('role_menu_permission_updated', user_id=user_id,
                   payload={role_id, added_count, removed_count})        # admin.py:106-120 ; error ditelan
```
```sql
-- services/audit.py:30-36
INSERT INTO isf_auth.audit_log (event, user_id, tenant_id, ip, ua, payload) VALUES ($1, $2, $3, $4, $5, $6::jsonb);
```

| Event | Dipicu | Payload |
|---|---|---|
| `role_menu_permission_updated` | PUT matriks sukses (200) | `{role_id, added_count, removed_count}` — **tanpa rincian menu/aksi yang berubah** |
| `admin_escalation_blocked` | guard role sendiri/ADM menolak | `{reason:'own_or_admin_role_menu', target, endpoint}` |
| `menu_denied` | `require_menu` menolak | `{menu_key, action, endpoint}` |
| *(tidak ada)* | create/update/status **role** | – |

> Output: +1 baris `audit_log` per PUT sukses.

---

<a id="cell-b5-5"></a>
### Cell B5.5 · Dampak ke sesi & enforcement

> 🧭 Tahap: HASIL · Dari: [B5.1](#cell-b5-1)–[B5.3](#cell-b5-3) · Lanjut: [B5.6](#cell-b5-6)

```python
# BFF enforcement (require_menu, services/auth.py:359-407): memakai session['roles'] → get_menus_for_roles(roles)
#   → db.get_menus_by_roles(roles) = SELECT menu_key, array_agg(DISTINCT action) FROM isf_auth.role_menu_permission WHERE role_id = ANY($1) GROUP BY menu_key
#   ⇒ perubahan matriks berlaku di BFF ≤ ~5 detik (versi cache) pada request berikutnya, TANPA login ulang.
# Frontend: auth.user.menus (snapshot saat login / refreshProfile) ⇒ sidebar, v-if hasMenu(), usePermission() baru berubah
#   setelah profil disegarkan / login ulang  (CLAUDE.md §10).
# Role dinonaktifkan ('T'): identity.get_profile hanya memuat role status 'A' (identity/service.py:66) ⇒
#   pada penyegaran profil berikutnya (TTL 60 dtk, auth.py DEFAULT_PROFILE_TTL) role itu hilang dari sesi user.
#   session['roles'] yang sudah ada tidak dicabut oleh PATCH status (tidak ada revoke).
```

| Perubahan | BFF (`require_menu`) | FE (`menus[]` / `hasMenu`) | `role_id` di sesi |
|---|---|---|---|
| Edit matriks role X | efektif ≤ ~5 dtk | setelah refresh profil / login ulang | tetap |
| Nonaktifkan role X | izin role X masih dihitung sampai sesi disegarkan (karena `session.roles` lama) | idem | hilang pada penyegaran profil |
| Ganti nama role X | tak berpengaruh | tak berpengaruh | – |

> Output: tidak ada penulisan; penjelasan perilaku.

---

<a id="cell-b5-6"></a>
### Cell B5.6 · Baca & export XLSX (read-only)

> 🧭 Tahap: READ · Dari: – · Lanjut: [B5.7](#cell-b5-7)

```sql
-- list_roles  role/service.py:45-58
SELECT p.id_peran, p.nama_peran, p.deskripsi, p.status_peran, COUNT(lpu.id_user) AS user_count
FROM enterprise.peran p LEFT JOIN enterprise.listperanuser lpu USING (id_peran)
{WHERE: (id_peran ILIKE $n OR nama_peran ILIKE $n) AND status_peran 'A'/'T'}
GROUP BY p.id_peran, p.nama_peran, p.deskripsi, p.status_peran ORDER BY p.id_peran ASC LIMIT $x OFFSET $y;
SELECT COUNT(*) AS cnt FROM enterprise.peran p {WHERE};
-- get_role  role/service.py:75-90   (+ menu_keys dari auth DB)
SELECT DISTINCT menu_key FROM isf_auth.role_menu_permission WHERE role_id=$1 ORDER BY menu_key;
-- list_role_menu_permission  appadmin/service.py:172-187
SELECT p.id_peran AS role_id, p.nama_peran AS role_name,
       (SELECT count(DISTINCT id_user) FROM enterprise.listperanuser WHERE id_peran = p.id_peran) AS user_count
FROM enterprise.peran p WHERE p.status_peran = 'A' ORDER BY user_count DESC, p.id_peran;
SELECT menu_key, label, group_label, sort_order FROM isf_auth.menu WHERE status = 'A' ORDER BY sort_order, menu_key;
SELECT role_id, menu_key, action FROM isf_auth.role_menu_permission WHERE role_id = $1 ORDER BY menu_key, action;
```
```python
# list_role_menu_permission (service.py:162-198): role harus aktif (else 400 INVALID_ROLE) ;
#   permissions = [MenuPermission(menu_key, actions=perm_map.get((role, mk), [])) for SEMUA menu aktif]   # menu tanpa izin → actions=[]
# export_role_menu_permission_excel (service.py:296-400): query role aktif (opsional 1 role), menu aktif (opsional LIKE 'domain.%'),
#   perm = SELECT role_id, menu_key, action FROM isf_auth.role_menu_permission WHERE role_id = ANY($1)
#   workbook 'Permission Matrix': kolom = role, baris = menu × 5 aksi, '✓' bila ada; sel dilewatkan safe_cell() (cegah formula injection)
#   BFF mengembalikan Content-Disposition: attachment; filename=role-menu-permission.xlsx
```

> Output: data baca; file XLSX.

---

<a id="cell-b5-7"></a>
### Cell B5.7 · Kode mati: pemetaan `role_menu` legacy

> 🧭 Tahap: Referensi · Dari: – · Lanjut: [B6](#cell-b6)

`appadmin/service.py:38-145` (`list_role_menu`, `replace_role_menu`) dan model `RoleMenuUpdateRequest`/`RoleMenuSnapshot` (`schema.py:22-43`) merujuk `isf_auth.role_menu (id_peran, menu_key, created_by)`:

```sql
SELECT id_peran AS role_id, menu_key FROM isf_auth.role_menu ORDER BY id_peran, menu_key;     -- service.py:52
DELETE FROM isf_auth.role_menu;                                                                -- service.py:131 (seluruh tabel!)
INSERT INTO isf_auth.role_menu (id_peran, menu_key, created_by) VALUES ($1, $2, $3);           -- service.py:134
```

`router.py` **tidak** mengimpor/menyambungkan keduanya (hanya `list_role_menu_permission`, `replace_role_menu_permission`, `export_…`), dan `\d isf_auth.role_menu` di DB dev: *"Did not find any relation named"*. Bila suatu saat dipanggil → `UndefinedTableError`; jika tabel dibuat ulang, `DELETE FROM isf_auth.role_menu` menghapus **semua** role sekaligus.

> Output: tidak ada penulisan (tak terjangkau).

---

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B3](#cell-b3), [B5](#cell-b5-1)

| Kondisi | HTTP / kode | Data DB | Catatan |
|---|---|---|---|
| Menu/aksi tidak diizinkan | 403 `MENU_DENIED` | – (+ `menu_denied`) | – |
| Non-ADM ubah izin role sendiri / `ADM` | 403 `FORBIDDEN_OWN_ROLE` | – (+ `admin_escalation_blocked`) | – |
| Role tidak ada / **nonaktif** (PUT/GET matriks) | 400 `INVALID_ROLE` (`details:[role_id]`) | – | `router.py` appadmin |
| Aksi di luar 5 aksi | 400 `INVALID_ACTION` (`details:["menu:aksi",…]`) | – | – |
| `menu_key` tidak ada / nonaktif | 400 `INVALID_MENU` | rollback TX (belum ada DELETE terjadi) | – |
| Role: ID sudah ada | 409 `DUPLICATE_ROLE` | – | – |
| Role tidak ada (PUT/PATCH) | 404 `NOT_FOUND` "Role 'x' tidak ditemukan" | – | – |
| Aktor kosong | 400 `VALIDATION_ERROR` | – | – |
| Nilai melebihi panjang kolom (`nama_peran` 30, `deskripsi` 50, `id_peran` 30) | 500 `INTERNAL_ERROR` generik | tak ada perubahan (statement gagal) | FE tidak membatasi |
| Dua PUT bersamaan pada role yang sama | salah satu mungkin 500 (`uq_role_menu_action`) atau "last writer wins" | tergantung interleave | tanpa lock |
| Sukses PUT matriks | 200 `{updated, role_id, total_pairs, added_count, removed_count}` | lihat Matriks | cache menu naik versi |
| Sukses role create/update/status | 200 `RoleDetail` (`role_id, role_name, description, status, user_count, menu_keys[]`) | lihat Matriks | tanpa audit |

---

## Matriks skenario → data terbentuk

| # | Skenario | `enterprise.peran` | `role_menu_permission` | `menu_cache_version` | `audit_log` |
|---|---|---|---|---|---|
| 1 | Input role baru | +1 (`status A`) | – | – | **0** |
| 2 | Koreksi nama/deskripsi role | U1 | – | – | 0 |
| 3 | Nonaktifkan / aktifkan role | U1 (`status_peran`) | – (izin tetap tersimpan) | – | 0 |
| 4 | Simpan matriks 1 role: tambah 3 pasangan, cabut 1 | – | D semua baris role; +N (`N = pasangan baru total`) | +1 (trigger DELETE) +N (trigger per INSERT) +1 (BFF) | +1 `role_menu_permission_updated` (`added=3, removed=1`) |
| 5 | Simpan matriks 1 role, semua aksi dicabut (permissions `[]`) | – | D semua baris role; +0 | +2 (trigger DELETE + BFF; tak ada INSERT) | +1 (`added=0, removed=n`) |
| 6 | Simpan matriks 3 role (FE paralel) | – | 3× (D+I), 3 TX terpisah | 3×(1+N+1) | +3 |
| 7 | Non-ADM mengubah role sendiri / ADM | – | – | – | +1 `admin_escalation_blocked` |
| 8 | Simpan role nonaktif | – | – | – | – (400 `INVALID_ROLE`) |
| 9 | Export XLSX | – | – (SELECT) | – | – |

---

## Keterlacakan

| Langkah | Cell | file:baris (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| Route & gating FE | A1 | `web-vue/src/modules/appadmin/routes.ts:4-27`, `views/roles/RolesView.vue:181,256,264`, `app/router/guards.ts:25-28` | – |
| Form role & payload | A2.1, A4.1 | `views/roles/RolesView.vue:75-121` | – |
| Matriks & simpan | A2.2, A4.2 | `views/role-menu/RoleMenuView.vue:105-131,160-255` | – |
| Status role | A5.1 | `views/roles/RolesView.vue:123-142` | – |
| BFF role | B1 | `bff-api/app/modules/appadmin/admin.py:750-834` | – |
| BFF matriks + guard + audit | B1, B3, B5.4 | `admin.py:51-147` | – |
| Validasi matriks | B3 | `api-python/app/modules/appadmin/service.py:162-170,203-241` | B3.a-b |
| Role create/update/status | B5.1 | `api-python/app/modules/appadmin/role/service.py:101-139` | B5.1.a-c |
| Replace izin | B5.2 | `appadmin/service.py:230-265` | B5.2.a-c |
| Cache menu | B5.3 | `bff-api/app/services/auth.py:34-94`, `auth_db.py:214-234`, `infra/db/migrations/isf_auth/add-menu-cache-version.sql` | B5.3.a-b |
| Audit | B5.4 | `bff-api/app/services/audit.py:19-36` | – |
| Profil & enforcement | B5.5 | `bff-api/app/services/auth.py:359-407`, `api-python/app/modules/appadmin/identity/service.py:52-112` | – |
| Baca & export | B5.6 | `role/service.py:21-98`, `appadmin/service.py:162-198,296-400` | – |

---

<a id="catatan-review"></a>
## Catatan review

Struktur tabel diverifikasi read-only (`\d`, `isf_auth.menu`, `role_menu_permission`) ke dev pada 2026-12-07. Belum diuji E2E.

1. ⚠ **CRUD role tanpa guard ADM dan tanpa audit.** Hanya PUT matriks yang memiliki guard eskalasi (`admin.py:84-93`); `POST/PUT/PATCH /roles` hanya `require_menu` (`:788-834`) dan tidak memanggil `_audit_admin`. Siapa pun dengan `appadmin.roles.edit` dapat menonaktifkan role `ADM` (`status_peran='T'`) → `get_profile` membuang role itu (`identity/service.py:66`) sehingga seluruh user `ADM` kehilangan menu admin pada penyegaran profil berikutnya. Di data dev saat ini hanya `ADM` yang memegang `appadmin.roles.edit` (query `role_menu_permission`), jadi risiko praktis rendah tetapi tidak dijaga kode.
2. ⚠ **Guard matriks bisa dikelilingi oleh non-ADM yang memegang `appadmin.role_menu`.** Di dev, `SPVADM` memiliki `appadmin.role_menu` (semua aksi). Guard hanya melarang role sendiri & `ADM`; `SPVADM` masih boleh memberi **role lain** izin apa pun (termasuk kunci `appadmin.*`), lalu (via user lain/ADM) menaikkan hak. Tidak ada daftar `menu_key`/aksi yang dikecualikan, dan payload audit hanya jumlah (`added_count`, `removed_count`), tanpa rincian pasangan yang berubah (`admin.py:106-120`).
3. ⚠ **Simpan matriks multi-role tidak atomik.** FE mengirim PUT paralel per role (`RoleMenuView.vue:241-247`); tiap PUT = 1 TX. Bila satu gagal, role lain tetap tersimpan, FE menampilkan error dan tidak memperbarui `original` → tampilan tidak sinkron dengan DB sampai Refresh.
4. ⚠ **Replace total tanpa lock.** `DELETE` lalu `INSERT` tanpa `FOR UPDATE`/advisory lock (`appadmin/service.py:244-265`); dua admin menyimpan role yang sama bersamaan berpotensi `500` (`uq_role_menu_action`) atau salah satu perubahan hilang. Validasi role (`:212-218`) berlangsung di luar TX.
5. ⚠ **Panjang kolom tidak divalidasi.** `peran.id_peran varchar(30)`, `nama_peran varchar(30)`, `deskripsi varchar(50)`; FE/BFF/pydantic tidak membatasi → `500 INTERNAL_ERROR` generik bila terlampaui.
6. ⚠ **Penonaktifan role tidak mencabut sesi/izin yang sedang berjalan** dan tidak membersihkan `role_menu_permission` (izin tetap ada; role aktif kembali = izin kembali). `session.roles` lama tetap dipakai `require_menu` sampai profil disegarkan (TTL 60 dtk) atau login ulang. Tidak ada `bump_session_version`/`invalidate_profile_cache` di jalur role.
7. ⚠ **FE hanya memakai keberadaan `menu_key` (`hasMenu`) untuk tombol**, sementara BFF menegakkan aksi per method (`view/tambah/edit`). User ber-izin `view` saja tetap melihat tombol Edit/Simpan dan baru ditolak `403 MENU_DENIED`. `RoleMenuView` bahkan tanpa `v-if` sama sekali pada Simpan/Export.
8. ⚠ **Aksi `hapus` dan `detail` praktis tidak dipakai di modul ini:** tidak ada endpoint DELETE di BFF appadmin, dan menu `appadmin.branch.detail` ada di `isf_auth.menu` tetapi tidak pernah diminta route/FE (detail cabang memakai `appadmin.branch.list`, lihat 03). Aturan "centang aksi lain → otomatis `view`" hanya di FE; server menerima kombinasi tanpa `view`.
9. ⚠ **Role nonaktif di layar matriks.** `GET /roles?limit=100` tanpa filter status (`RoleMenuView.vue:165`) memuat role nonaktif, namun `GET role-menu-permission` menolaknya (`INVALID_ROLE`, error ditelan `:171-176`). Role itu tidak punya entri `current`; mencentang sel membuat entri baru sehingga `dirtyRoleIds` memuatnya dan PUT berakhir `400 INVALID_ROLE` yang menggagalkan **seluruh** `Promise.all` (perlu verifikasi perilaku UI persisnya). Selain itu `limit=100` membatasi daftar role maksimum 100.
10. ⚠ **Kode mati yang menyentuh tabel yang sudah tidak ada** (`list_role_menu`, `replace_role_menu`, `service.py:38-145`; `DELETE FROM isf_auth.role_menu` tanpa WHERE). Sebaiknya dihapus agar tidak terpanggil tidak sengaja di masa depan.
