# TSD Enterprise / Pengaturan Akses — Manajemen User (`enterprise.userapp` + `isf_auth.users` · tulis langsung, tanpa otorisasi)

| Item | Nilai |
|---|---|
| Dokumen | TSD Enterprise 01 · Manajemen User + pemetaan login↔karyawan + limit transaksi + identity profile (review DB yang di-INSERT/UPDATE/DELETE & alur proses) |
| Fungsi | Daftar user, input user baru, koreksi user (nama/cabang/role/cabang diizinkan), reset password, aktif/nonaktif, paksa logout, limit otorisasi otomatis, pemetaan login ↔ karyawan HR |
| Portal Zakat | Ya (DB bisnis dev `mziss_laz_dev`, DB auth dev `isf_auth_zakat_dev`; prod `mziss_laz` / `isf_auth_zakat`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `appadmin.users` (daftar/detail/limit-baca/employee-baca), `appadmin.users.create` (POST user), `appadmin.users.edit` (semua PUT/PATCH/DELETE/force-logout) — `web-vue/src/shared/constants/menu-keys.ts:58-60`; aksi dicek BFF dari HTTP method (`bff-api/app/services/auth.py:98-120`) |
| `entity_type` otorisasi | **Tidak ada** — modul ini menulis langsung (tanpa maker-checker). Tabel utama: `enterprise.userapp` (bisnis) + `isf_auth.users` / `isf_auth.user_credentials` (auth) |
| Kode transaksi | – (bukan transaksi keuangan). Terkait: `enterprise.limittransaksi.jenis_limit='O'` dipakai mesin otorisasi sebagai batas auto-authorize ([`../finance/00-authorization.md`](../finance/00-authorization.md)) |
| File acuan FE | `web-vue/src/modules/appadmin/{routes.ts,views/users/UsersView.vue,components/users/*.vue}` |
| File acuan BFF | `bff-api/app/modules/appadmin/admin.py:264-747` (guard eskalasi, user, employee, limit), `bff-api/app/services/{auth.py,auth_db.py,audit.py}` |
| File acuan api-python | `api-python/app/modules/appadmin/user/{router,schema,service,employee_mapping}.py`, `appadmin/identity/{router,schema,service}.py`, `app/shared/{audit,actor,db}.py` |

**Ringkasan.**
1. Seluruh perubahan user **langsung** ke DB saat request selesai (tidak ada `otorisasi.submission`). Pengaman utama ada di **BFF**: `require_menu(key)` + guard eskalasi hak (`ADM`, larangan ubah akun sendiri) + audit ke `isf_auth.audit_log`.
2. Satu user tersimpan di **dua DB**: `enterprise.userapp` (+ `listperanuser`, `listcabangdiizinkan`, `limittransaksi`) di DB bisnis, dan `isf_auth.users` / `user_credentials` / `tenant_memberships` di DB auth. Penulisan lintas DB **tidak atomik** — urutannya: bisnis dulu, auth kemudian (`user/service.py:157-216`).
3. Password di-hash **di BFF** (`bcrypt`); api-python hanya menyimpan hash di `isf_auth.user_credentials` (kolom `enterprise.userapp.password` legacy tidak diisi).
4. Perubahan data, role, cabang, password, status, dan paksa-logout menaikkan `isf_auth.users.session_version` → semua sesi user itu menjadi 401 (`admin.py:376-391`).
5. Pemetaan login ↔ karyawan (`personalia.logincorporate`) memakai pola khusus: validasi → tulis bisnis (advisory lock) → audit WAJIB di auth DB → kompensasi bila audit gagal (`employee_mapping.py:1-27`).
6. Daftar menu & aksi user (`menus[]` sesi) dibentuk oleh `identity/service.py:get_profile` dari `enterprise.listperanuser` + `isf_auth.role_menu_permission` — dirinci di [02-role-menu.md](02-role-menu.md).

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue :5173"]
        F1["UsersView / UsersTable<br/>list + filter + paging"]
        F2["UserFormModal<br/>create: POST · edit: PUT user → PUT roles → PUT branches"]
        F3["Modal aksi: Password · Status · Force logout · Limit · Karyawan"]
    end
    subgraph BFF["BFF · bff-api :7000  (admin.py)"]
        B1["require_menu(appadmin.users[.create|.edit])"]
        B2["Guard eskalasi: ADM-only grant, block self-change,<br/>target ber-role ADM hanya oleh ADM"]
        B3["bcrypt hash password (create / reset)"]
        B4["_proxy_and_revoke → bump session_version<br/>+ invalidate_profile_cache"]
        B5["audit.log → isf_auth.audit_log"]
    end
    subgraph API["api-python :8000  (appadmin/user)"]
        A1["user/router.py → require_actor(created_by/updated_by)"]
        A2["user/service.py"]
        A3["user/employee_mapping.py<br/>advisory lock + audit fail-closed + kompensasi"]
    end
    subgraph DBB["DB bisnis · mziss_laz"]
        D1[("enterprise.userapp")]
        D2[("enterprise.listperanuser<br/>enterprise.listcabangdiizinkan")]
        D3[("enterprise.limittransaksi")]
        D4[("personalia.logincorporate")]
    end
    subgraph DBA["DB auth · isf_auth_zakat"]
        E1[("isf_auth.users<br/>(+ session_version)")]
        E2[("isf_auth.user_credentials")]
        E3[("isf_auth.tenant_memberships")]
        E4[("isf_auth.audit_log")]
    end
    F1 --> B1
    F2 --> B1
    F3 --> B1
    B1 --> B2 --> B3 --> A1 --> A2
    A2 -- "① TX bisnis (commit)" --> D1
    A2 --> D2
    A2 --> D3
    A2 -- "② TX auth (terpisah)" --> E1
    A2 --> E2
    A2 --> E3
    A1 --> A3 --> D4
    A3 -- "③ audit wajib; gagal → kompensasi D4" --> E4
    B2 --> B4 -- "UPDATE session_version" --> E1
    B2 --> B5 --> E4
```

Tidak ada fase "sebelum/sesudah approve". Urutan tulis pada operasi terpanjang (create user):

| Tahap | Apa | DB |
|---|---|---|
| ① guard BFF | menu, ADM-grant, panjang password, bcrypt | – |
| ② TX bisnis | `userapp` → `listperanuser` → `listcabangdiizinkan` → `limittransaksi` | `mziss_laz` |
| ③ TX auth | `isf_auth.users` (bila belum ada) → `tenant_memberships` → `user_credentials` | `isf_auth_zakat` |
| ④ audit BFF | `audit.log('user_created')` (best-effort, error ditelan) | `isf_auth_zakat` |

## Daftar cell

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | A3 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan: input user baru & koreksi user | FE → SIMPAN | A3 | B1 |
| [A5](#cell-a5) | Aksi lain (reset password, status, paksa logout, limit, karyawan, list) | FE | A2 | B1 |
| [B1](#cell-b1) | BFF route | SIMPAN | A4/A5 | B2 |
| [B2](#cell-b2) | Model input (pydantic) | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi & guard eskalasi | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Transaksi DB & urutan tulis | SIMPAN | B3 | B5 |
| [B5.1](#cell-b5-1) | `enterprise.userapp` (I/U) | POSTING | B4 | B5.2 |
| [B5.2](#cell-b5-2) | `enterprise.listperanuser` (I/D) | POSTING | B5.1 | B5.3 |
| [B5.3](#cell-b5-3) | `enterprise.listcabangdiizinkan` (I/D) | POSTING | B5.2 | B5.4 |
| [B5.4](#cell-b5-4) | `enterprise.limittransaksi` (I/U) | POSTING | B5.3 | B5.5 |
| [B5.5](#cell-b5-5) | `isf_auth.users` + `tenant_memberships` (I/U) | POSTING | B5.4 | B5.6 |
| [B5.6](#cell-b5-6) | `isf_auth.user_credentials` (I/U) | POSTING | B5.5 | B5.7 |
| [B5.7](#cell-b5-7) | `personalia.logincorporate` (I/U/D) + audit + kompensasi | POSTING | B3 | B5.8 |
| [B5.8](#cell-b5-8) | Revoke sesi (`session_version`) & `isf_auth.audit_log` | POSTING | B5.1–B5.7 | B5.9 |
| [B5.9](#cell-b5-9) | Baca: list, detail, limit, identity profile | READ | – | B6 |
| [B6](#cell-b6) | Hasil & error | HASIL | B3, B5 | – |

---

# Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Item | Nilai | Rujukan |
|---|---|---|
| Path / route name | `/appadmin/users` / `appadmin-users` | `modules/appadmin/routes.ts:10-15` |
| `meta.menu_key` / `meta.domain` | `appadmin.users` / `appadmin` | `routes.ts:14` |
| Sidebar | grup "Manajemen User" → "List User", `menu_key: 'appadmin.users'` | `modules/appadmin/menu.ts:45` |
| Guard route | `beforeEach`: bila `meta.menu_key` ada dan `!auth.hasMenu(menu_key)` → redirect ke `dashboard?denied=` | `app/router/guards.ts:25-28` |

```python
# Gating tombol (v-if berbasis Pinia auth; bukan CSS)
tombol "Input User Baru"      : auth.hasMenu('appadmin.users.create')              UsersView.vue:156
ikon Edit/Reset/Limit/Status  : auth.hasMenu('appadmin.users.edit')                UsersTable.vue:96,104,112,136
ikon Paksa Logout             : usePermission('appadmin.users.edit').canEdit       UsersTable.vue:24-26,128   # aksi 'edit' (sama dgn BFF)
ikon Karyawan (pemetaan)      : canEdit AND 'ADM' in auth.user.roles               UsersTable.vue:26,120
# auth.hasMenu(key) hanya memeriksa KEBERADAAN menu_key di menus[] — bukan aksinya (auth.store.ts:55-57)
```

> Output: layar terbuka bila `menus[]` sesi memuat `appadmin.users`. Penegakan sebenarnya (menu + **aksi** + guard ADM) ada di BFF ([B1](#cell-b1)/[B3](#cell-b3)). Catatan: `menus[]` hanya terbarui setelah login ulang / refresh profil.

---

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3)

| Komponen | Fungsi | Rujukan |
|---|---|---|
| `views/users/UsersView.vue` | Halaman daftar: toolbar (cari + filter status + tombol tambah), bar paginasi di atas tabel (25/50/100), 6 modal | `UsersView.vue:122-238` |
| `components/users/UsersTable.vue` | Tabel: ID, nama, role (maks 3 + "+n"), status, kunci, cabang, kolom aksi | `UsersTable.vue:1-153` |
| `UserFormModal.vue` | Input user baru / Koreksi user | `UserFormModal.vue:1-211` |
| `UserPasswordModal.vue` | Reset password | – |
| `UserStatusModal.vue` | Konfirmasi aktif/nonaktif | – |
| `UserForceLogoutModal.vue` | Konfirmasi paksa logout | – |
| `UserLimitModal.vue` | Ubah limit otorisasi otomatis | – |
| `UserEmployeeModal.vue` | Pemetaan login ↔ karyawan (SearchSelect) | – |
| Komponen shared | `Modal`, `Button`, `Input`, `Select`, `SearchSelect`, `TablePagination`, `PageHeader` | impor di tiap file |

**Field `UserFormModal`** (`UserFormModal.vue:26-54` state & validasi):

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| ID User Login (hanya create) | `form.user_id` | string (di-`toUpperCase()` saat kirim, `:71`) | Ya | tidak kosong (`:45`); **tanpa batas panjang** | `Input` |
| Nama Lengkap | `form.display_name` | string | Ya | tidak kosong (`:46`); **tanpa batas panjang** | `Input` |
| Password (hanya create) | `form.password` | string | Ya | wajib, ≥ 8 karakter (`:48-49`) | `Input type=password` |
| Konfirmasi Password (hanya create) | `form.confirm_password` | string | Ya | harus sama dengan password (`:50`) | `Input type=password` |
| Cabang Utama | `form.primary_branch` | kode cabang | Ya | wajib dipilih (`:52`) | `SearchSelect` — opsi dari `GET /branches/parents` (**hanya cabang induk**) |
| Tipe Akses Cabang | `form.branch_access` | `'single'` \| `'all'` | – (default `single`) | – | `Select` (Tunggal / Seluruh Cabang) |
| Role Pengguna | `form.selected_roles` | `string[]` | Tidak | – | checkbox per role aktif (dari `GET /roles?status=active`) |
| `selected_branches` | state saja, **tidak ada kontrol UI** di template | `string[]` | – | – | – (nilainya hanya berasal dari `detail.allowed_branches` saat edit) |

Field modal lain: Password (`new_password`, ≥ 8, konfirmasi sama — `UserPasswordModal.vue:20-28`); Limit (`nilai_limit` `type=number min=0 step=1000000` — `UserLimitModal.vue`); Karyawan (`selected` employee_id).

> Output: modal terisi; edit memuat `UserDetail` lewat `GET /users/{id}` ([A3](#cell-a3)).

---

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| # | Kapan | Request (BFF) | Fungsi | Rujukan |
|---|---|---|---|---|
| 1 | mount + tiap ganti halaman/filter/cari (debounce 300 ms) | `GET /api/appadmin/users?page&limit&keyword&status` | isi tabel | `UsersView.vue:61-77`, watch `:55-59` |
| 2 | mount | `GET /api/appadmin/roles?limit=100&status=active` | daftar role untuk checkbox | `UsersView.vue:79-86` |
| 3 | mount | `GET /api/appadmin/branches/parents` | opsi cabang utama | `UsersView.vue:79-86` |
| 4 | klik Edit | `GET /api/appadmin/users/{user_id}` | `UserDetail` (roles, allowed_branches) | `UsersView.vue:93-96` |
| 5 | klik Limit | `GET /api/appadmin/users/{user_id}/limits` (gagal → baris default `{O, 0}`) | isi modal limit | `UsersView.vue:106-115` |
| 6 | buka modal Karyawan | `GET /users/{id}/employee` lalu `GET /users/lookup/employees?search=` (saat mengetik) | pemetaan saat ini + opsi karyawan | `UserEmployeeModal.vue:58,69` |

`Promise.allSettled` pada #2/#3: bila salah satu gagal (mis. user tidak punya `appadmin.roles` / `appadmin.branch.list` → 403) opsi **diam-diam kosong**, tanpa toast (`UsersView.vue:79-86`).

> Output: tabel + daftar role/cabang di memori; `rows`, `totalRec`, `totalPages` terisi.

---

<a id="cell-a4"></a>
### Cell A4 · Simpan: input user baru & koreksi user

> 🧭 Tahap: FE → SIMPAN · Dari: [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
def saveUser():                                   # UserFormModal.vue:56-87
    if not validateForm(): return                  # A2
    saving = True
    try:
        if isEdit:
            PUT  /api/appadmin/users/{id}           {display_name, primary_branch, branch_access}
            PUT  /api/appadmin/users/{id}/roles     {roles}
            PUT  /api/appadmin/users/{id}/branches  {branches: unique([primary_branch, *selected_branches])}
            toast.success('Data user berhasil diperbarui')
        else:
            POST /api/appadmin/users                {...}
            toast.success('User berhasil dibuat')
        emit('saved')                               # tutup modal + reload list
    except ApiError as e:
        toast.error(e.message or 'Gagal menyimpan user')
    finally:
        saving = False                              # tombol "Menyimpan..." disabled selama saving
```

Payload **create** (`UserFormModal.vue:70-78`):

```json
{
  "user_id": "HUSAIN",
  "display_name": "Husain Nur",
  "password": "<min 8 karakter>",
  "primary_branch": "001",
  "branch_access": "single",
  "roles": ["KEU"],
  "branches": ["001"]
}
```

Payload **edit** — tiga request berurutan (`:61-67`): `{"display_name":"…","primary_branch":"001","branch_access":"all"}`, lalu `{"roles":["KEU","ACC"]}`, lalu `{"branches":["001","002"]}`.

| Kondisi | Perilaku FE |
|---|---|
| 401 | client.ts → sesi berakhir / ke login (handler global) |
| 403 `FORBIDDEN_ADMIN_ROLE` / `FORBIDDEN_SELF_CHANGE` / `FORBIDDEN_ADMIN_TARGET` / `MENU_DENIED` | `toast.error(e.message)` |
| 400 `WEAK_PASSWORD` | `toast.error('Password minimal 8 karakter')` |
| 409 `DUPLICATE_USER` | `toast.error("ID User 'X' sudah terdaftar")` |
| 422 | `toast.error(e.message)` (FE tidak memetakan error per field) |
| Edit gagal di request ke-2/3 | request ke-1 (dan ke-2) **sudah tersimpan** — tidak ada rollback; toast error, modal tetap terbuka |

> Output: sukses → modal tertutup, daftar dimuat ulang.

---

<a id="cell-a5"></a>
### Cell A5 · Aksi lain

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [B1](#cell-b1)

| Sub | Aksi | Request | Toast sukses / gagal | Rujukan |
|---|---|---|---|---|
| A5.1 | Reset password | `PUT /users/{id}/password` `{"new_password":"…"}` (cek ≥ 8 & konfirmasi di FE) | "Password berhasil direset" / "Gagal reset password" | `UserPasswordModal.vue:20-41` |
| A5.2 | Aktif/Nonaktif | `PATCH /users/{id}/status` `{"status":"inactive"\|"active"}` | "User berhasil dinonaktifkan/diaktifkan" / "Gagal mengubah status user" | `UserStatusModal.vue:17-29` |
| A5.3 | Paksa logout | `POST /users/{id}/force-logout` (tanpa body) | "Semua sesi user X berhasil diakhiri" / "Gagal memaksa logout user" | `UserForceLogoutModal.vue:17-28` |
| A5.4 | Ubah limit | `PUT /users/{id}/limits` `{"limits":[{"jenis_limit":"O","nilai_limit":50000000}]}` | "Limit transaksi berhasil disimpan" / "Gagal menyimpan limit" | `UserLimitModal.vue:24-37` |
| A5.5 | Pemetaan karyawan | `PUT /users/{id}/employee` `{"employee_id":"E001"}` atau `DELETE /users/{id}/employee` | "Pemetaan karyawan disimpan/dihapus" / pesan error server | `UserEmployeeModal.vue:79-93` |
| A5.6 | List / filter / paging | `GET /users` (cari: `ILIKE` id/nama; status: `active`/`inactive`) | – | `UsersView.vue:55-77` |

Semua modal: `loading`/`saving` true sebelum request, `finally` mereset; sukses/gagal lewat `useToast` (tidak ada `alert/confirm`). Tidak ada fitur hapus user (hanya nonaktifkan), tidak ada "buka kunci akun", tidak ada export.

---

# Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4)/[A5](#cell-a5) · Lanjut: [B2](#cell-b2)

Semua di `bff-api/app/modules/appadmin/admin.py`, prefix `/api/appadmin`. Tidak ada `resolve_branch`/`branch_scope` (modul ini bukan data cabang); aktor selalu diambil dari session (`require_menu` → `user_id`) dan di-inject sebagai `created_by` / `updated_by` — nilai dari klien tidak dipakai.

| Method + path | `require_menu` (aksi) | `_guard_target` | Diteruskan ke api-python | Revoke sesi | Audit BFF | Baris |
|---|---|---|---|---|---|---|
| `GET /users` | `appadmin.users` (view) | – | `GET /api/appadmin/users` | – | – | 426-444 |
| `POST /users` | `appadmin.users.create` (tambah) | – (cek ADM-grant + password sendiri) | `POST /api/appadmin/users` + `password_hash`, `created_by` | – | `user_created` | 447-487 |
| `GET /users/{id}` | `appadmin.users` (view) | – | `GET …/users/{ID}` | – | – | 490-497 |
| `PUT /users/{id}` | `appadmin.users.edit` (edit) | ya (block_self) | `PUT …/users/{ID}` + `updated_by` | ya | `user_updated` | 500-523 |
| `PATCH /users/{id}/status` | `appadmin.users.edit` (edit) | ya | `PATCH …/status` | ya | **tidak ada** | 526-539 |
| `PUT /users/{id}/password` | `appadmin.users.edit` (edit) | ya | `PUT …/password` `{password_hash}` | ya | `user_password_reset` | 542-566 |
| `POST /users/{id}/force-logout` | `appadmin.users.edit`, `action="edit"` | ya (block_self=False) | – (hanya `bump_session_version`) | ya (inti fungsi) | `user_force_logout` | 569-591 |
| `PUT /users/{id}/roles` | `appadmin.users.edit` (edit) | ya (+ cek ADM berubah) | `PUT …/roles` + `updated_by` | ya | `user_roles_updated` | 594-621 |
| `PUT /users/{id}/branches` | `appadmin.users.edit` (edit) | ya | `PUT …/branches` + `updated_by` | ya | `user_branches_updated` | 624-643 |
| `GET /users/lookup/employees` | `appadmin.users.edit`, `action="edit"` | – | `GET …/users/lookup/employees?search` (**`limit` tidak diteruskan**) | – | – | 657-667 |
| `GET /users/{id}/employee` | `appadmin.users` (view) | – | `GET …/employee` | – | – | 670-677 |
| `PUT /users/{id}/employee` · `DELETE /users/{id}/employee` | `appadmin.users.edit` (edit / `action="edit"`) | `_actor_is_admin` + `_guard_target` | `PUT …/employee` `{employee_id, updated_by}` | – | (audit ditulis **api-python**, B5.7) | 680-716 |
| `GET /users/{id}/limits` | `appadmin.users` (view) | – | `GET …/limits` | – | – | 723-730 |
| `PUT /users/{id}/limits` | `appadmin.users.edit` (edit) | ya | `PUT …/limits` + `updated_by` | **tidak** | **tidak ada** | 733-747 |

`require_menu(key, action)` (`auth.py:359-407`): 401 bila belum login; `get_menus_for_roles(session.roles)` (cache 300 s + versi global S13) → bila `menus_allow(menus, key, aksi)` salah → audit `menu_denied` + `403 MENU_DENIED` "Menu 'key' (aksi 'x') tidak diizinkan". Aksi default: GET→`view`, POST→`tambah`, PUT/PATCH→`edit`, DELETE→`hapus`.

> Output: request lolos ke api-python dengan identitas aktor dari session.

---

<a id="cell-b2"></a>
### Cell B2 · Model input (pydantic)

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

**BFF** (`admin.py:394-423,653-654,719-720`):

| Model | Field | Tipe | Wajib | Default / validator |
|---|---|---|---|---|
| `UserCreateIn` | `user_id`, `display_name`, `password`, `primary_branch` | str | Ya | – (panjang password dicek manual `≥ 8`) |
| | `branch_access` | str | – | `"single"` |
| | `roles`, `branches` | list[str] | – | `[]` |
| `UserUpdateIn` | `display_name`, `primary_branch` | str | Ya | – |
| | `branch_access` | str | – | `"single"` |
| `UserPasswordIn` | `new_password` | str | Ya | – |
| `UserStatusIn` | `status` | str | Ya | **tanpa validator** (nilai apa pun ≠ `active` dianggap `T`) |
| `UserRolesIn` / `UserBranchesIn` | `roles` / `branches` | list[str] | Ya | – |
| `UserEmployeeIn` | `employee_id` | str \| None | – | `max_length=20`, pola `^[A-Za-z0-9_-]{1,20}$` |
| `UserLimitsIn` | `limits` | list[dict] | Ya | – |

**api-python** (`user/schema.py`): `UserCreateRequest(user_id, display_name, password_hash, primary_branch, branch_access="single", roles=[], branches=[], created_by=None)` (`:27-35`); `UserUpdateRequest(display_name, primary_branch, branch_access="single", updated_by=None)` (`:38-42`); `UserPasswordRequest(password_hash)` (`:45-46`); `UserRolesRequest(roles, updated_by)` (`:49-51`); `UserBranchesRequest(branches, updated_by)` (`:54-56`); `UserStatusRequest(status, updated_by)` (`:59-61`); `UserLimitsUpdateRequest(limits: list[dict], updated_by)` (`:70-72`); `UserEmployeeRequest(employee_id=None, updated_by=None)` (`:75-77`). Tidak ada validator panjang/format pada model manapun.

> Output: body tervalidasi tipe saja; aturan bisnis ada di [B3](#cell-b3).

---

<a id="cell-b3"></a>
### Cell B3 · Validasi & guard eskalasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

```python
# --- BFF: helper (admin.py:264-391) -------------------------------------------
ADMIN_ROLE = "ADM"
def _guard_target(request, actor_id, target, block_self=True):          # :338-373
    if block_self and _is_self(request, target):                         # user_id / identity_key sesi
        audit('admin_escalation_blocked', reason='self_change')
        return tolak(403, 'FORBIDDEN_SELF_CHANGE',
                     'Tidak boleh mengubah akun sendiri lewat menu admin. Ganti password sendiri lewat menu Ubah Password.')
    if actor_is_admin(session.roles):                                    # ADM boleh ubah siapa pun (selain diri sendiri)
        return OK, roles=None
    roles = GET api-python /users/{target}  → set role target            # 404 → None ; error lain → 502 UPSTREAM_ERROR
    if 'ADM' in roles:
        audit('admin_escalation_blocked', reason='target_is_admin')
        return tolak(403, 'FORBIDDEN_ADMIN_TARGET', 'Hanya role ADM yang boleh mengubah user ber-role ADM.')
    return OK, roles

# --- BFF: per endpoint ----------------------------------------------------------
POST /users:                                                              # :447-487
    if 'ADM' in payload.roles and not actor_is_admin:
        audit('admin_escalation_blocked', reason='grant_admin_role')
        tolak(403, 'FORBIDDEN_ADMIN_ROLE', 'Hanya role ADM yang boleh memberi role ADM.')
    if len(password) < 8: tolak(400, 'WEAK_PASSWORD', 'Password minimal 8 karakter')
    password_hash = bcrypt.hashpw(password, bcrypt.gensalt())
    user_id = payload.user_id.strip().upper()
PUT /users/{id}/roles:                                                    # :594-621
    denied, current_roles = _guard_target(...)
    changed = set(payload.roles upper) XOR (current_roles or set())
    if 'ADM' in changed and not actor_is_admin:                           # grant/revoke ADM
        tolak(403, 'FORBIDDEN_ADMIN_ROLE', 'Hanya role ADM yang boleh memberi atau mencabut role ADM.')
PUT /users/{id}/password:  _guard_target ; len(new_password) < 8 → 400 WEAK_PASSWORD ; bcrypt
PUT|DELETE /users/{id}/employee:                                          # :680-697
    if not actor_is_admin: tolak(403, 'FORBIDDEN_ADMIN_ONLY',
        'Hanya role ADM yang boleh mengubah pemetaan login karyawan.')
    _guard_target(block_self=True)

# --- api-python: router (user/router.py) ----------------------------------------
create: payload.created_by = require_actor(created_by,'created_by')       # kosong → 400 VALIDATION_ERROR
        service.create_user → ValueError → 409 DUPLICATE_USER
get/put/patch/...: existing = service.get_user(UPPER(id)) ; None → 404 NOT_FOUND "User 'x' tidak ditemukan"
```

Validasi di service (`user/service.py`):

```sql
-- B3.a  duplikat ID  (service.py:160)
SELECT id_user FROM enterprise.userapp WHERE id_user = $1;        -- $1 = payload.user_id.strip().upper()
```
```python
existing → raise ValueError(f"ID User '{user_id}' sudah terdaftar")      # router → 409 DUPLICATE_USER
branch_access_code = 'S' if payload.branch_access == 'all' else 'T'      # nilai selain 'all' → 'T'
# TIDAK ada: cek panjang id (varchar 20) / nama (varchar 30), cek kode cabang ada di enterprise.cabang,
#            cek role ada & aktif di enterprise.peran, cek status ∈ {active,inactive}, cek nilai_limit ≥ 0
```

Validasi khusus pemetaan karyawan di [B5.7](#cell-b5-7). Pesan error asli: `FORBIDDEN_SELF_CHANGE`, `FORBIDDEN_ADMIN_TARGET`, `FORBIDDEN_ADMIN_ROLE`, `FORBIDDEN_ADMIN_ONLY`, `WEAK_PASSWORD`, `UPSTREAM_ERROR` ("Gagal memverifikasi role user target"), `DUPLICATE_USER`, `NOT_FOUND`, `USER_INACTIVE`, `EMPLOYEE_INACTIVE`, `EMPLOYEE_ALREADY_MAPPED`.

> Output: lolos → [B4](#cell-b4); ditolak → respons error, **tidak ada penulisan**.

---

<a id="cell-b4"></a>
### Cell B4 · Transaksi DB & urutan tulis

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B5.1](#cell-b5-1)

Tidak lewat otorisasi ([`../finance/00-authorization.md`](../finance/00-authorization.md) **tidak** dipakai). Batas transaksi per operasi:

| Operasi (api-python) | Tahap 1 — DB bisnis | Tahap 2 — DB auth | Atomik lintas DB? | Rujukan |
|---|---|---|---|---|
| `create_user` | **1 TX** (`conn.transaction()`): `userapp` → `listperanuser` → `listcabangdiizinkan` → `limittransaksi` | **1 TX**: `isf_auth.users`(bila belum ada) → `tenant_memberships` → `user_credentials` | **Tidak** (bisnis commit dulu) | `service.py:167-212` |
| `update_user` | 1 statement autocommit (`execute`): `userapp` | 1 statement autocommit: `isf_auth.users.display_name` | Tidak | `service.py:219-234` |
| `update_user_status` | 1 statement: `userapp.status_profil` | 1 statement: `isf_auth.users.status` | Tidak | `service.py:237-251` |
| `reset_user_password` | – | **1 TX**: `_ensure_auth_user` + `user_credentials` upsert | – | `service.py:254-265` |
| `update_user_roles` | **1 TX**: DELETE lalu INSERT `listperanuser` | – | – | `service.py:268-280` |
| `update_user_branches` | **1 TX**: DELETE lalu INSERT `listcabangdiizinkan` | – | – | `service.py:283-295` |
| `update_user_limits` | **1 TX**: per item UPDATE, fallback INSERT | – | – | `service.py:328-347` |
| `set_user_employee` | 1 TX + `pg_advisory_xact_lock(8004006)` + `FOR UPDATE` | audit di auth DB (statement tunggal) → kompensasi bila gagal | Kompensasi manual | `employee_mapping.py:105-195` |
| BFF revoke | – | `UPDATE isf_auth.users SET session_version = session_version+1` (autocommit) **setelah** api-python sukses (`status < 400`) | – | `admin.py:385-391`, `auth_db.py:83-95` |

Tidak ada sequence untuk user; satu-satunya sequence: `enterprise.seq_limittransaksi` ([B5.4](#cell-b5-4)). Idempotensi: `create_user` ditolak bila `id_user` sudah ada (sebelum transaksi — **bukan** dalam transaksi, jadi dua request bersamaan dengan ID sama: yang kedua kena `userapp_pkey` → error DB, bukan 409).

> Output: urutan eksekusi tetap per tabel di B5.x.

---

<a id="cell-b5-1"></a>
### Cell B5.1 · `enterprise.userapp` (INSERT/UPDATE)

> 🧭 Tahap: POSTING · Dari: [B4](#cell-b4) · Lanjut: [B5.2](#cell-b5-2)

```python
# create_user  (service.py:164-177)  — di dalam conn.transaction() bisnis
branch_access_code = 'S' if payload.branch_access == 'all' else 'T'
now = datetime.now()
sql("B5.1.a", ...)        # INSERT userapp
# update_user / update_user_status → sql("B5.1.b") / sql("B5.1.c")  (autocommit, tanpa transaksi)
```
```sql
-- B5.1.a  service.py:169-177
INSERT INTO enterprise.userapp
 (id_user, nama_user, status_profil, kunci_akses, kode_cabang,
  tipe_akses_cabang, level_user, maksimum_jumlah_login,
  tanggal_didaftarkan, user_input, terminal_input)
VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11);
-- B5.1.b  service.py:221-226  (PUT /users/{id})
UPDATE enterprise.userapp SET nama_user=$1, kode_cabang=$2, tipe_akses_cabang=$3,
       user_perbarui=$4, tanggal_perbarui=$5 WHERE id_user=$6;
-- B5.1.c  service.py:239-243  (PATCH /users/{id}/status)
UPDATE enterprise.userapp SET status_profil=$1, user_perbarui=$2, tanggal_perbarui=$3 WHERE id_user=$4;
```

| Tabel.kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `id_user` (varchar 20, PK) | `payload.user_id.strip().upper()` | payload (di-uppercase BFF & service) |
| `nama_user` (varchar **30**) | `payload.display_name` | payload |
| `status_profil` | `'A'` (create) / `'A'` bila `status=='active'` else `'T'` (B5.1.c) | konstanta / payload.status |
| `kunci_akses` | `'F'` | konstanta (tidak pernah diubah modul ini) |
| `kode_cabang` | `payload.primary_branch` | payload |
| `tipe_akses_cabang` | `'S'` bila `branch_access=='all'` else `'T'` | payload.branch_access |
| `level_user` / `maksimum_jumlah_login` | `1` / `1` | konstanta |
| `tanggal_didaftarkan` / `tanggal_input` (create) | `datetime.now()` | waktu server api-python |
| `user_input` | `payload.created_by` (= aktor session) | BFF |
| `terminal_input` | `'isf-app'` | konstanta |
| `user_perbarui` / `tanggal_perbarui` (update) | `payload.updated_by` / `datetime.now()` | BFF / waktu |
| Tidak diisi | `password`, `tanggal_kadaluarsa`, `tanggal_password_kadaluarsa`, `tanggal_ubah_password_terakhir`, `tanggal_aktif_terakhir`, `tipe_akses_terminal`, `hari_diperbolehkan_akses`, `status_restriksi_waktu`, `waktu_*`, `tipe_user`, `jumlah_login_*`, `jumlah_validasi_gagal`, `status_password`, `maksimum_tidak_aktif`, `maksimum_ganti_password`, `no_urut_teller`, `id_terminal`, `nomor_karyawan`, `employeeid`, `nolimitlocation`, `terminal_perbarui` | – (NULL) |

> Output: create → +1 baris `userapp`; update → 1 baris diperbarui (tanpa pengecekan jumlah baris).

---

<a id="cell-b5-2"></a>
### Cell B5.2 · `enterprise.listperanuser` (INSERT/DELETE)

> 🧭 Tahap: POSTING · Dari: [B5.1](#cell-b5-1) · Lanjut: [B5.3](#cell-b5-3)

```python
# create_user (service.py:178-183), dalam TX bisnis yang sama dengan B5.1
if payload.roles: executemany(B5.2.a, [(role, user_id, 1) for role in payload.roles])
# update_user_roles (service.py:268-280) — satu TX
DELETE (B5.2.b) lalu bila payload.roles: executemany(B5.2.c)
```
```sql
-- B5.2.a  service.py:180-181
INSERT INTO enterprise.listperanuser (id_peran, id_user, level_peranuser)
VALUES ($1, $2, $3) ON CONFLICT DO NOTHING;
-- B5.2.b  service.py:271
DELETE FROM enterprise.listperanuser WHERE id_user=$1;
-- B5.2.c  service.py:274-275
INSERT INTO enterprise.listperanuser (id_peran, id_user, level_peranuser)
VALUES ($1, $2, 1) ON CONFLICT DO NOTHING;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `id_peran` (varchar 30) | tiap elemen `payload.roles` **apa adanya** (tidak di-uppercase / tidak divalidasi ke `enterprise.peran`) | payload |
| `id_user` | `user_id` (upper) | path / payload |
| `level_peranuser` | `1` | konstanta |

PK `(id_peran, id_user)`; `\d` tidak menunjukkan FK ke `peran`/`userapp`. **Update roles = ganti total** (hapus semua lalu isi ulang) — bukan diff.

> Output: create → +N baris; update → N lama dihapus, N baru dimasukkan.

---

<a id="cell-b5-3"></a>
### Cell B5.3 · `enterprise.listcabangdiizinkan` (INSERT/DELETE)

> 🧭 Tahap: POSTING · Dari: [B5.2](#cell-b5-2) · Lanjut: [B5.4](#cell-b5-4)

```python
# create_user (service.py:184-190)
branches = list({payload.primary_branch, *payload.branches})      # selalu memuat cabang utama
if branches: executemany(B5.3.a, [(user_id, b) for b in branches])
# update_user_branches (service.py:283-295) — satu TX
DELETE (B5.3.b) lalu bila payload.branches: executemany(B5.3.c)    # TIDAK menambahkan primary_branch otomatis
```
```sql
-- B5.3.a  service.py:187-188
INSERT INTO enterprise.listcabangdiizinkan (id_user, kode_cabang) VALUES ($1, $2) ON CONFLICT DO NOTHING;
-- B5.3.b  service.py:286
DELETE FROM enterprise.listcabangdiizinkan WHERE id_user=$1;
-- B5.3.c  service.py:289-290
INSERT INTO enterprise.listcabangdiizinkan (id_user, kode_cabang) VALUES ($1, $2) ON CONFLICT DO NOTHING;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `id_user` | `user_id` (upper) | path / payload |
| `kode_cabang` (varchar 20) | elemen `payload.branches` (+ `primary_branch` pada create); tidak divalidasi ke `enterprise.cabang` | payload |

PK `(id_user, kode_cabang)`. `update_user_branches` di api-python tidak menyisipkan cabang utama — hal itu dilakukan **FE** (`Array.from(new Set([primary_branch, ...selected_branches]))`, `UserFormModal.vue:67`).

> Output: daftar cabang diizinkan user diganti total.

---

<a id="cell-b5-4"></a>
### Cell B5.4 · `enterprise.limittransaksi` (INSERT/UPDATE)

> 🧭 Tahap: POSTING · Dari: [B5.3](#cell-b5-3) · Lanjut: [B5.5](#cell-b5-5)

```python
# create_user (service.py:191-202) — meniru legacy CreateLimitTransaksi()
n = SELECT COUNT(*) FROM enterprise.limittransaksi WHERE id_user=$1 AND jenis_limit='O'     # B5.4.a
if not n: INSERT baris limit 'O' = 0                                                          # B5.4.b
# update_user_limits (service.py:328-347) — satu TX, per item payload.limits
for item in payload.limits:
    jenis = item.get('jenis_limit','O') ; nilai = float(item.get('nilai_limit',0))
    updated = execute(B5.4.c)                       # UPDATE ... WHERE id_user AND jenis_limit
    if updated == 'UPDATE 0': execute(B5.4.d)       # INSERT (sequence)
return get_user_limits(user_id)                      # SELECT di B5.9
```
```sql
-- B5.4.a  service.py:192-195
SELECT COUNT(*) FROM enterprise.limittransaksi WHERE id_user=$1 AND jenis_limit='O';
-- B5.4.b  service.py:197-201  (create user)
INSERT INTO enterprise.limittransaksi
 (id_limit_transaksi, id_user, jenis_limit, nilai_limit, nilai_limit_akumulasi, jumlah_item_limit)
VALUES (nextval('enterprise.seq_limittransaksi'), $1, 'O', 0, 0, 0);
-- B5.4.c  service.py:335-339
UPDATE enterprise.limittransaksi SET nilai_limit=$1 WHERE id_user=$2 AND jenis_limit=$3;
-- B5.4.d  service.py:341-346
INSERT INTO enterprise.limittransaksi
 (id_limit_transaksi, id_user, jenis_limit, nilai_limit, nilai_limit_akumulasi, jumlah_item_limit)
VALUES (nextval('enterprise.seq_limittransaksi'), $1, $2, $3, 0, 0);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `id_limit_transaksi` (integer, **tanpa default**) | `nextval('enterprise.seq_limittransaksi')` | sequence |
| `id_user` | `user_id` (upper) | path |
| `jenis_limit` (varchar **1**) | `'O'` (create) / `item.jenis_limit` (default `'O'`) | konstanta / payload (bebas) |
| `nilai_limit` (double precision) | `0` (create) / `float(item.nilai_limit)` | konstanta / payload |
| `nilai_limit_akumulasi`, `jumlah_item_limit` | `0`, `0` | konstanta (tidak diubah oleh UPDATE) |

Makna bisnis: `nilai_limit > 0` pada `jenis_limit='O'` → transaksi di bawah nilai itu **auto-authorize** (teks FE `UserLimitModal.vue`; pembacaan limit di `api-python/app/modules/finance/monitoring/authorization/repo.py:221`). `jenis_limit` ↔ `transaction.transactiontype.jenis_limit` ↔ `transactioncode` (untuk label di [B5.9](#cell-b5-9)). Tidak ada `UNIQUE (id_user, jenis_limit)` di tabel (`\d`: hanya PK `id_limit_transaksi`).

> Output: create → +1 baris limit `O` bernilai 0; update → UPDATE (bisa >1 baris bila duplikat) atau +1 baris.

---

<a id="cell-b5-5"></a>
### Cell B5.5 · `isf_auth.users` & `tenant_memberships` (INSERT/UPDATE)

> 🧭 Tahap: POSTING · Dari: [B5.4](#cell-b5-4) · Lanjut: [B5.6](#cell-b5-6)

```python
# create_user: SETELAH TX bisnis commit → TX auth (service.py:204-212)
async with get_isf_auth_pool().acquire() as conn, conn.transaction():
    auth_id = _ensure_auth_user(conn, user_id, display_name)      # B5.5.a-c
    sql(B5.6.a, ...)                                              # user_credentials
# update_user / update_user_status: UPDATE langsung tanpa _ensure_auth_user (B5.5.d / B5.5.e)
```
```sql
-- B5.5.a  service.py:141   (cari by username, BUKAN by id — user seed punya id 'usr_…')
SELECT id FROM isf_auth.users WHERE username = $1;
-- B5.5.b  service.py:144-148  (hanya bila belum ada)
INSERT INTO isf_auth.users (id, username, display_name, status) VALUES ($1, $2, $3, $4);
-- B5.5.c  service.py:149-153
INSERT INTO isf_auth.tenant_memberships (user_id, tenant_id, is_default)
VALUES ($1, $2, $3) ON CONFLICT DO NOTHING;
-- B5.5.d  service.py:228-231  (update_user)
UPDATE isf_auth.users SET display_name=$1 WHERE username=$2;
-- B5.5.e  service.py:246-248  (update_user_status)
UPDATE isf_auth.users SET status=$1 WHERE username=$2;
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `users.id` (varchar 20, PK) | `username` (upper) bila baris baru; bila sudah ada, id lama dipakai | `user_id` |
| `users.username` (UNIQUE) | `user_id` upper | payload |
| `users.display_name` (varchar 200) | `payload.display_name` | payload |
| `users.status` | `'active'` (create) / `'active'`\|`'inactive'` dari `payload.status` (B5.5.e) | konstanta / payload |
| `users.created_at`, `session_version` | default `now()`, `0` (naik via B5.8) | DB default |
| `tenant_memberships.user_id` | `auth_id` | hasil B5.5.a/b |
| `tenant_memberships.tenant_id` | `DEFAULT_TENANT = "perusahaan_a"` (hard-coded, `service.py:31`) | konstanta |
| `tenant_memberships.is_default` | `True` | konstanta |

> Output: create → +1 `users` (jika belum ada) + 1 `tenant_memberships`; update → 0..1 baris diperbarui (**0 baris tanpa error** bila username tidak ada di `isf_auth.users`).

---

<a id="cell-b5-6"></a>
### Cell B5.6 · `isf_auth.user_credentials` (INSERT/UPDATE)

> 🧭 Tahap: POSTING · Dari: [B5.5](#cell-b5-5) · Lanjut: [B5.7](#cell-b5-7)

```python
# create_user (service.py:208-212) ; reset_user_password (service.py:254-265) — keduanya dalam 1 TX auth
auth_id = _ensure_auth_user(conn, username, username_or_display_name)   # reset: display_name = username bila baris baru
INSERT ... ON CONFLICT (user_id) DO UPDATE SET password_hash = EXCLUDED.password_hash [, updated_at=NOW()]
```
```sql
-- B5.6.a  create  service.py:209-211
INSERT INTO isf_auth.user_credentials (user_id, password_hash)
VALUES ($1, $2) ON CONFLICT (user_id) DO UPDATE SET password_hash = EXCLUDED.password_hash;
-- B5.6.b  reset password  service.py:261-264
INSERT INTO isf_auth.user_credentials (user_id, password_hash)
VALUES ($1, $2) ON CONFLICT (user_id) DO UPDATE SET
password_hash=EXCLUDED.password_hash, updated_at=NOW();
```

| Kolom | Nilai | Asal |
|---|---|---|
| `user_id` (FK → `users.id`, PK) | `auth_id` | B5.5 |
| `password_hash` (text) | bcrypt hash | dibuat BFF `bcrypt.hashpw(password, gensalt())` (`admin.py:464,557`) |
| `updated_at` | default `now()` pada insert; `NOW()` eksplisit hanya di B5.6.b (**B5.6.a tidak memperbarui `updated_at`** saat conflict) | DB / SQL |

Plain password tidak pernah sampai ke api-python maupun audit (payload audit hanya metadata).

> Output: 1 baris kredensial dibuat/ditimpa.

---

<a id="cell-b5-7"></a>
### Cell B5.7 · `personalia.logincorporate` (INSERT/UPDATE/DELETE) + audit + kompensasi

> 🧭 Tahap: POSTING · Dari: [B3](#cell-b3) · Lanjut: [B5.8](#cell-b5-8)

Hanya `ADM` (BFF `_mutate_employee_mapping`, `admin.py:680-697`). `set_user_employee` (`employee_mapping.py:105-195`):

```python
actor_id = require_actor(actor, 'updated_by')
login = user_id.strip().upper()
emp = employee_id.strip() or None
if emp and not re.fullmatch(r'^[A-Za-z0-9_-]{1,20}$', emp): tolak(invalid, 'ID karyawan tidak valid.')

# 1. VALIDASI (baca saja)
biz_user = sql("B5.7.a")                                    # status_profil di enterprise.userapp
if not biz_user: tolak(404, 'User tidak ditemukan.')
auth_active = sql("B5.7.b")                                 # isf_auth.users.status == 'active' (None bila tak ada)
if emp and (biz_user.status_profil != 'A' or auth_active is not True):
    tolak(409, 'USER_INACTIVE', 'User harus aktif untuk dipetakan ke karyawan.')

# 2. TULIS bisnis — 1 TX + advisory lock
async with transaction() as conn:
    sql("B5.7.c")                                           # pg_advisory_xact_lock(8004006)
    cur = sql("B5.7.d")                                     # SELECT ... FOR UPDATE
    previous = cur.employeeid if cur else None
    if emp is None:
        if cur is None: return {changed: False}             # tidak ada yang dihapus
        sql("B5.7.e")                                       # DELETE
    else:
        employee = sql("B5.7.f")                            # personalia.employee.isactive
        if not employee: tolak(404, 'Karyawan tidak ditemukan.')
        if employee.isactive != 'T': tolak(409, 'EMPLOYEE_INACTIVE', 'Karyawan nonaktif tidak dapat dipetakan ke login.')
        if sql("B5.7.g"): tolak(409, 'EMPLOYEE_ALREADY_MAPPED', 'Karyawan sudah dipetakan ke login lain.')
        if cur is None: sql("B5.7.h")                       # INSERT
        else:           sql("B5.7.i")                       # UPDATE

# 3. TULIS auth — audit WAJIB (fail-closed)
try:
    write_audit('hr_login_mapping_removed' if emp is None else 'hr_login_mapping_set',
                user_id=actor_id,
                payload={target_user_id: login, employee_id: emp, previous_employee_id: previous})   # B5.7.j
except Exception:
    try: _restore(login, previous, emp)                     # KOMPENSASI (TX baru + lock lagi)  B5.7.k-m
    except Exception:
        logger.critical('KOMPENSASI pemetaan login GAGAL ...')
        tolak(500, 'MAPPING_SYNC_FAILED', 'Pemetaan tersimpan tetapi audit gagal dan pembatalan otomatis juga gagal; hubungi administrator.')
    tolak(503, 'AUDIT_UNAVAILABLE', 'Audit tidak tersedia; perubahan pemetaan dibatalkan. Coba lagi.')
return {user_id: login, employee_id: emp, changed: True}
```
```sql
-- B5.7.a  employee_mapping.py:116
SELECT status_profil FROM enterprise.userapp WHERE id_user = $1;
-- B5.7.b  :34-40
SELECT status FROM isf_auth.users WHERE username = $1;                       -- pool auth
-- B5.7.c  :125   (juga di _restore :86)
SELECT pg_advisory_xact_lock($1);                                            -- $1 = LOCK_LOGIN_MAPPING = 8_004_006
-- B5.7.d  :126-128
SELECT employeeid FROM personalia.logincorporate WHERE upper(login) = $1 FOR UPDATE;
-- B5.7.e  :135
DELETE FROM personalia.logincorporate WHERE upper(login) = $1;
-- B5.7.f  :139
SELECT isactive FROM personalia.employee WHERE employeeid = $1;
-- B5.7.g  :146-149
SELECT login FROM personalia.logincorporate WHERE employeeid = $1 AND upper(login) <> $2;
-- B5.7.h  :154-155
INSERT INTO personalia.logincorporate (login, employeeid) VALUES ($1, $2);
-- B5.7.i  :161-162
UPDATE personalia.logincorporate SET employeeid = $1 WHERE upper(login) = $2;
-- B5.7.j  shared/audit.py:18-22  (pool auth)
INSERT INTO isf_auth.audit_log (event, user_id, payload) VALUES ($1, $2, CAST($3 AS jsonb));
-- B5.7.k-m  _restore  employee_mapping.py:86-100  (kompensasi, TX baru)
--   previous IS NULL      → DELETE FROM personalia.logincorporate WHERE upper(login) = $1
--   current IS NULL       → INSERT INTO personalia.logincorporate (login, employeeid) VALUES ($1, $2)   -- ($2 = previous)
--   lainnya               → UPDATE personalia.logincorporate SET employeeid = $1 WHERE upper(login) = $2 -- ($1 = previous)
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `logincorporate.login` (varchar 20, PK) | `login` (upper dari path) | path |
| `logincorporate.employeeid` (varchar 20, UNIQUE parsial `uq_logincorporate_employeeid` bila NOT NULL) | `emp` (di-strip, regex di atas) | payload.employee_id |
| `audit_log.event` | `hr_login_mapping_set` / `hr_login_mapping_removed` | konstanta |
| `audit_log.user_id` (varchar 20) | `actor_id` (aktor session, via BFF `updated_by`) | BFF |
| `audit_log.payload` | `{target_user_id, employee_id, previous_employee_id}` | kode |
| `audit_log.ts` | default `now()` | DB |

Catatan: `lookup_employees` (`:62-80`) hanya SELECT (karyawan `isactive='T'`, `LIMIT` ≤ 200, default 50); pemetaan ini TIDAK menulis `enterprise.userapp.employeeid` (kolom integer lain yang tidak dipakai).

> Output: set → +1 / U1 baris `logincorporate`, +1 `audit_log`; hapus → D1, +1 `audit_log`; audit gagal → perubahan dibatalkan (503) atau `MAPPING_SYNC_FAILED` (500).

---

<a id="cell-b5-8"></a>
### Cell B5.8 · Revoke sesi (`session_version`) & `isf_auth.audit_log` (BFF)

> 🧭 Tahap: POSTING · Dari: [B5.1](#cell-b5-1)–[B5.7](#cell-b5-7) · Lanjut: [B5.9](#cell-b5-9)

```python
# _proxy_and_revoke (admin.py:385-391)
downstream = post_api_python(path, body, method)
if downstream.status_code < 400:
    _revoke_sessions(request, target_user_id)         # B5.8.a + invalidate_profile_cache(x2)  (admin.py:376-382)
return downstream.json()
# audit (admin.py:311-319 _audit_admin) — try/except: error audit DITELAN (best-effort)
if resp.status_code < 400: audit.log(event, user_id=actor, payload=metadata)    # B5.8.b
# force-logout (admin.py:569-591): _revoke_sessions → None ⇒ 404 NOT_FOUND "User tidak ditemukan"; lalu audit.log (TANPA try/except)
```
```sql
-- B5.8.a  auth_db.py:86-95
UPDATE isf_auth.users SET session_version = session_version + 1
WHERE id = $1 OR username = $2 RETURNING session_version;      -- $1 = target (apa adanya), $2 = normalize_username(target)
-- B5.8.b  services/audit.py:30-36
INSERT INTO isf_auth.audit_log (event, user_id, tenant_id, ip, ua, payload)
VALUES ($1, $2, $3, $4, $5, $6::jsonb);                        -- ip/ua/tenant_id: tidak diisi oleh jalur appadmin (NULL)
```

| Event audit (`audit_log.event`) | Dipicu | Payload (metadata, tanpa password) | Baris |
|---|---|---|---|
| `user_created` | POST user sukses | `target_user_id, roles, branches, primary_branch, branch_access` | 477-486 |
| `user_updated` | PUT user sukses | `target_user_id, primary_branch, branch_access` | 515-522 |
| `user_password_reset` | PUT password sukses | `target_user_id` | 563-565 |
| `user_roles_updated` | PUT roles sukses | `target_user_id, roles` | 617-620 |
| `user_branches_updated` | PUT branches sukses | `target_user_id, branches` | 639-642 |
| `user_force_logout` | POST force-logout | `target_user_id` | 586-590 |
| `admin_escalation_blocked` | guard menolak | `reason, target, endpoint` | 297-308 |
| `menu_denied` | `require_menu` menolak | `menu_key, action, endpoint` | `auth.py:387-397` |
| `hr_login_mapping_set/_removed` | api-python (B5.7) | lihat B5.7 | `employee_mapping.py:170` |
| *(tidak ada)* | **status aktif/nonaktif**, **limit** | – | `admin.py:526-539,733-747` |

Efek `session_version`: request berikutnya dari sesi lama membandingkan `session["sv"]` dengan nilai DB → beda → 401 "Sesi berakhir, silakan login kembali" (`auth.py:324,349`). `invalidate_profile_cache` hanya membersihkan cache **proses BFF ini** (TTL profil 60 s, `auth.py:DEFAULT_PROFILE_TTL`).

> Output: `session_version` +1 (1 baris `isf_auth.users`), +1 baris `audit_log` per event.

---

<a id="cell-b5-9"></a>
### Cell B5.9 · Baca: list, detail, limit, identity profile (read-only)

> 🧭 Tahap: READ · Dari: – · Lanjut: [B6](#cell-b6)

```sql
-- B5.9.a  list_users  service.py:64-75  (WHERE dinamis: ILIKE id/nama; status_profil 'A'/'T'; kunci_akses 'T'/'F')
SELECT u.id_user, u.nama_user, u.status_profil, u.kunci_akses, u.kode_cabang, u.tipe_akses_cabang
FROM enterprise.userapp u {WHERE} ORDER BY u.id_user ASC LIMIT $n OFFSET $m;
SELECT COUNT(*) AS cnt FROM enterprise.userapp u {WHERE};
-- B5.9.b  role per user (halaman ini)  service.py:79-83
SELECT id_user, id_peran FROM enterprise.listperanuser WHERE id_user = ANY($1::text[]) ORDER BY id_user, id_peran;
-- B5.9.c  get_user  service.py:103-121
SELECT u.id_user, u.nama_user, u.status_profil, u.kunci_akses, u.kode_cabang, u.tipe_akses_cabang FROM enterprise.userapp u WHERE u.id_user = $1;
SELECT lpu.id_peran, p.nama_peran FROM enterprise.listperanuser lpu LEFT JOIN enterprise.peran p USING (id_peran) WHERE lpu.id_user = $1 ORDER BY lpu.id_peran;
SELECT kode_cabang FROM enterprise.listcabangdiizinkan WHERE id_user = $1 ORDER BY kode_cabang;
-- B5.9.d  get_user_limits  service.py:307-317
SELECT lt.jenis_limit, lt.nilai_limit,
       COALESCE(ARRAY_AGG(tt.transactioncode ORDER BY tt.transactioncode) FILTER (WHERE tt.transactioncode IS NOT NULL), ARRAY[]::text[]) AS tx_codes
FROM enterprise.limittransaksi lt LEFT JOIN transaction.transactiontype tt USING (jenis_limit)
WHERE lt.id_user = UPPER($1) GROUP BY lt.jenis_limit, lt.nilai_limit ORDER BY lt.jenis_limit;
-- B5.9.e  identity get_profile  identity/service.py:53-91   (dipanggil BFF saat login & penyegaran profil)
SELECT id_user, status_profil, kode_cabang, tipe_akses_cabang FROM enterprise.userapp WHERE id_user = $1;
SELECT lpu.id_peran, p.nama_peran, lpu.level_peranuser FROM enterprise.listperanuser lpu JOIN enterprise.peran p USING (id_peran)
 WHERE lpu.id_user = $1 AND p.status_peran = 'A' ORDER BY lpu.level_peranuser DESC NULLS LAST, lpu.id_peran;
SELECT kode_cabang FROM enterprise.listcabangdiizinkan WHERE id_user = $1 ORDER BY kode_cabang;
SELECT menu_key, array_agg(DISTINCT action ORDER BY action) AS actions FROM isf_auth.role_menu_permission   -- pool auth
 WHERE role_id = ANY(CAST($1 AS text[])) GROUP BY menu_key ORDER BY menu_key;
```

Pemetaan `get_profile` → sesi: `roles[]` = peran **aktif** (`status_peran='A'`), `branches[]` = `listcabangdiizinkan`, `primary_branch` = `userapp.kode_cabang`, `branch_access` = `'all'` bila `tipe_akses_cabang='S'` else `'single'`, `menus[]` = `{menu_key, actions[]}` dari `role_menu_permission`. Endpoint: `GET /api/appadmin/identity/{user_id}/profile` (`identity/router.py:10-18`; 404 `USER_NOT_FOUND`). Perhatikan: profil **tidak** memeriksa `status_profil` (status dikembalikan, bukan ditolak) — penolakan user nonaktif bergantung pada pemanggil/BFF.

> Output: data baca; tidak ada penulisan.

---

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B3](#cell-b3), [B5](#cell-b5-1)

| Kondisi | HTTP / kode | Data DB | Catatan |
|---|---|---|---|
| Menu/aksi tidak diizinkan | 403 `MENU_DENIED` | tak ada (+ `audit_log: menu_denied`) | – |
| Ubah akun sendiri | 403 `FORBIDDEN_SELF_CHANGE` | tak ada (+ `admin_escalation_blocked`) | kecuali force-logout |
| Non-ADM menyentuh user/role ADM | 403 `FORBIDDEN_ADMIN_TARGET` / `FORBIDDEN_ADMIN_ROLE` | tak ada | – |
| Non-ADM ubah pemetaan karyawan | 403 `FORBIDDEN_ADMIN_ONLY` | tak ada | – |
| Password < 8 | 400 `WEAK_PASSWORD` | tak ada | – |
| Aktor kosong di api-python | 400 `VALIDATION_ERROR` (`MissingIdentityError`) | tak ada | – |
| `id_user` sudah ada | 409 `DUPLICATE_USER` | tak ada | – |
| User tidak ada | 404 `NOT_FOUND` | tak ada | – |
| Lookup role target gagal | 502 `UPSTREAM_ERROR` | tak ada | fail-closed |
| Pemetaan: user nonaktif / karyawan nonaktif / sudah dipetakan | 409 `USER_INACTIVE` / `EMPLOYEE_INACTIVE` / `EMPLOYEE_ALREADY_MAPPED` | tak ada | – |
| Audit pemetaan gagal, kompensasi OK | 503 `AUDIT_UNAVAILABLE` | `logincorporate` dikembalikan | – |
| Audit pemetaan gagal, kompensasi gagal | 500 `MAPPING_SYNC_FAILED` | `logincorporate` berubah, audit tidak ada | cek manual |
| Error DB (mis. nilai melebihi panjang kolom, PK ganda) | 500 `INTERNAL_ERROR` (pesan generik, `shared/errors.py`) | rollback transaksi aktif | create: bila gagal di tahap auth, DB bisnis **sudah commit** |
| Sukses | 200 `{data:…}` (detail user terbaru) | lihat [Matriks](#matriks) | sesi target dicabut (kecuali limit/employee/create) |

---

<a id="matriks"></a>
## Matriks skenario → data terbentuk

| # | Skenario | `userapp` | `listperanuser` | `listcabangdiizinkan` | `limittransaksi` | `isf_auth.users` | `tenant_memberships` | `user_credentials` | `logincorporate` | `audit_log` | `session_version` |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Input user baru, role 1, cabang = utama saja | +1 | +1 | +1 | +1 (`O`=0) | +1 | +1 | +1 | – | +1 `user_created` (BFF) | – |
| 2 | Input user baru, 2 role, 2 cabang | +1 | +2 | +2 (utama + 1) | +1 | +1 | +1 | +1 | – | +1 | – |
| 3 | Input user baru — baris `isf_auth.users` sudah ada (seed `usr_…`) | +1 | +N | +M | +1 | – (pakai id lama) | +1 / noop | +1 / U | – | +1 | – |
| 4 | Input user — ID sudah ada | – | – | – | – | – | – | – | – | – | – (409) |
| 5 | Koreksi user (nama/cabang/akses) | U1 (5 kolom) | – | – | – | U 0..1 (`display_name`) | – | – | – | +1 `user_updated` | +1 |
| 6 | Koreksi user dari FE (3 PUT) | U1 | D semua + I N | D semua + I M | – | U 0..1 | – | – | – | +3 (`user_updated`, `user_roles_updated`, `user_branches_updated`) | +3 |
| 7 | Reset password | – | – | – | – | +1 bila belum ada | +1 / noop | +1 / U1 | – | +1 `user_password_reset` | +1 |
| 8 | Nonaktifkan / aktifkan | U1 (`status_profil`) | – | – | – | U 0..1 (`status`) | – | – | – | **0** | +1 |
| 9 | Paksa logout | – | – | – | – | U1 (hanya `session_version`) | – | – | – | +1 `user_force_logout` | +1 |
| 10 | Ubah limit (baris `O` ada) | – | – | – | U ≥1 | – | – | – | – | **0** | – (tidak dicabut) |
| 11 | Ubah limit (baris belum ada) | – | – | – | +1 | – | – | – | – | 0 | – |
| 12 | Set pemetaan karyawan (baru) | – | – | – | – | – | – | – | +1 | +1 `hr_login_mapping_set` (api-python) | – |
| 13 | Ganti karyawan yang dipetakan | – | – | – | – | – | – | – | U1 | +1 (`previous_employee_id` terisi) | – |
| 14 | Hapus pemetaan | – | – | – | – | – | – | – | D1 | +1 `hr_login_mapping_removed` | – |
| 15 | Pemetaan, audit gagal → kompensasi sukses | – | – | – | – | – | – | – | I/U/D lalu dikembalikan (net 0) | 0 | – (503) |

---

## Keterlacakan

| Langkah | Cell | file:baris (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| Route & guard FE | A1 | `web-vue/src/modules/appadmin/routes.ts:10-15`, `app/router/guards.ts:25-28` | – |
| Daftar & filter | A3, A5.6 | `…/views/users/UsersView.vue:55-86` | B5.9.a-b |
| Form user & payload | A2, A4 | `…/components/users/UserFormModal.vue:26-87` | – |
| Aksi modal | A5 | `…/components/users/User{Password,Status,ForceLogout,Limit,Employee}Modal.vue` | – |
| BFF menu & guard eskalasi | B1, B3 | `bff-api/app/modules/appadmin/admin.py:264-391,426-747` | – |
| bcrypt hash | B3 | `admin.py:464,557` | – |
| Create user (bisnis) | B5.1–B5.4 | `api-python/app/modules/appadmin/user/service.py:157-202` | B5.1.a, B5.2.a, B5.3.a, B5.4.a-b |
| Create user (auth) | B5.5–B5.6 | `user/service.py:135-154,204-212` | B5.5.a-c, B5.6.a |
| Koreksi user | B5.1, B5.5 | `user/service.py:219-234` | B5.1.b, B5.5.d |
| Status | B5.1, B5.5 | `user/service.py:237-251` | B5.1.c, B5.5.e |
| Reset password | B5.6 | `user/service.py:254-265` | B5.6.b |
| Role / cabang diizinkan | B5.2, B5.3 | `user/service.py:268-295` | B5.2.b-c, B5.3.b-c |
| Limit | B5.4 | `user/service.py:298-347` | B5.4.c-d |
| Pemetaan karyawan | B5.7 | `user/employee_mapping.py:30-195`, `shared/audit.py:16-23` | B5.7.a-m |
| Revoke sesi & audit BFF | B5.8 | `admin.py:297-319,376-391`, `services/auth_db.py:83-95`, `services/audit.py:19-36` | B5.8.a-b |
| Identity profile | B5.9 | `api-python/app/modules/appadmin/identity/service.py:52-112` | B5.9.e |

---

## Catatan review

Struktur tabel diverifikasi read-only (`\d`) ke `mziss_laz_dev` dan `isf_auth_zakat_dev` pada 2026-12-07. Belum diuji E2E.

1. ⚠ **Create user tidak atomik lintas DB.** TX bisnis (`userapp`, `listperanuser`, `listcabangdiizinkan`, `limittransaksi`) commit **sebelum** TX auth (`service.py:167-212`). Bila TX auth gagal, user ada di `enterprise.userapp` tanpa `isf_auth.users`/`user_credentials` (tak bisa login) dan pembuatan ulang ditolak `409 DUPLICATE_USER` (`:160-162`). Pemulihan: reset password (memakai `_ensure_auth_user`, `:254-265`) akan melengkapi baris auth. Cek duplikat (`:160`) juga di luar transaksi → dua request paralel ber-ID sama berakhir `500` (PK) bukan `409`.
2. ⚠ **Update/status: dua DB tanpa transaksi, dan UPDATE auth bisa "0 baris" tanpa error.** `update_user` & `update_user_status` menulis `userapp` (autocommit) lalu `UPDATE isf_auth.users … WHERE username=$2` (`:221-231,239-248`) tanpa `_ensure_auth_user`; bila baris auth tidak ada, status/nama di auth tidak berubah tetapi respons sukses. Perlu verifikasi apakah login memeriksa `isf_auth.users.status` atau `userapp.status_profil` (jalur login tidak dibaca dalam dokumen ini).
3. ⚠ **Tidak ada validasi panjang/format, dan batas FE tidak ada.** DB: `userapp.id_user varchar(20)`, `nama_user varchar(30)`, `kode_cabang varchar(20)`; auth: `users.id varchar(20)` tetapi `display_name varchar(200)`. FE/BFF/pydantic tidak membatasi → nama > 30 karakter atau ID > 20 karakter menghasilkan `500 INTERNAL_ERROR` (pesan generik) — pada create, kegagalan di TX bisnis (aman) atau, bila hanya auth yang gagal, memicu temuan 1.
4. ⚠ **Role & cabang tidak divalidasi keberadaannya.** `payload.roles` dan `payload.branches`/`primary_branch` langsung di-INSERT (`service.py:178-190`); `\d` `listperanuser`/`listcabangdiizinkan` hanya PK, tanpa FK. Role tidak ada / nonaktif / cabang salah tersimpan diam-diam (role nonaktif tidak muncul di `get_profile`, `identity/service.py:66`). FE hanya menawarkan role aktif dan cabang induk, tetapi API bisa dipanggil langsung (BFF tidak memvalidasi). Konsekuensi FE: cabang non-induk tidak pernah bisa dipilih sebagai cabang utama/diizinkan karena opsi memakai `/branches/parents` (`UsersView.vue:82`).
5. ⚠ **Limit transaksi: tanpa audit, tanpa validasi nilai, tanpa pencabutan sesi.** `PUT /users/{id}/limits` tidak memanggil `_audit_admin` (`admin.py:733-747`) padahal nilai ini menentukan batas auto-authorize (`repo.py:221`). `nilai_limit` boleh negatif/besar sekali, `jenis_limit` bebas string (kolom `varchar(1)` → string lebih panjang = 500), tidak ada `UNIQUE (id_user, jenis_limit)` sehingga UPDATE bisa mengenai >1 baris. Perubahan status user (`:526-539`) juga tidak diaudit di BFF.
6. ⚠ **Koreksi user dari FE = 3 request berurutan non-atomik** (`UserFormModal.vue:61-67`): kegagalan di request ke-2/3 meninggalkan perubahan parsial; tiap request menaikkan `session_version` (3×) sehingga sesi target terputus berulang kali.
7. ⚠ **Seluruh kontrol hak ada di BFF; api-python menerima identitas apa adanya.** Guard ADM, larangan ubah diri sendiri, dan cek aksi menu tidak diulang di api-python (`user/router.py` hanya `require_actor`). Aman selama api-python hanya dapat dicapai BFF (X-Internal-Token); jangan diekspos langsung.
8. ⚠ **Kolom keamanan legacy tak terkelola:** `kunci_akses` selalu `'F'` dan tidak ada fitur buka-kunci (`is_locked` hanya dibaca), `jumlah_login_gagal`, `status_password`, `tanggal_kadaluarsa`, `password` (legacy) tidak diisi (B5.1). `DEFAULT_TENANT="perusahaan_a"` di-hardcode (`service.py:31`) — user hanya masuk satu tenant; tenant `perusahaan_b` ada di `isf_auth.tenants` tetapi tak ada UI untuk menetapkannya.
9. ⚠ **`lookup_employees` membatasi 50 baris** karena BFF tidak meneruskan `limit` (`admin.py:657-667` vs `user/router.py:52`); pencarian harus spesifik. FE juga menyaring `mapped_login` di sisi klien (`UserEmployeeModal.vue:43`).
10. ⚠ **`UserStatusIn.status` tanpa validator:** nilai apa pun selain `"active"` ditulis sebagai `status_profil='T'` dan `isf_auth.users.status='inactive'` (`service.py:238,244`).
