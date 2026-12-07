# TSD General Affair — Hubungan Eksternal (Perwakilan Wilayah · Organisasi Islam · Kantor Berita)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul General Affair · review DB & alur proses |
| Fungsi | Master hubungan eksternal: (1) Wilayah/Kanwil + Perwakilan, (2) Organisasi Islam (BAZNAS, FOZ, FORSIMTA) + Contact Person, (3) Kantor Berita + Wartawan — **direct write**, tanpa maker-checker |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`), schema `personalia` |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `generalaffair.external-relations.region`, `generalaffair.external-relations.islamic-org`, `generalaffair.external-relations.news-agency` (aksi `view` / `tambah` / `edit` / `hapus`) |
| entity_type | **Tidak ada** — tidak terdaftar di registry otorisasi (lihat [Catatan review](#catatan-review) #9) |
| Tabel utama | `personalia.regionarea`, `regionrepresentation`, `externalorganization`, `externalcontact`, `individu` |
| File acuan FE | `web-vue/src/modules/generalaffair/routes.ts:196-229`; `views/external-relations/{RegionAreaListView,IslamicOrgListView,NewsAgencyListView}.vue`; `components/external-relations/{ExternalOrgTableModal,ContactDrawer}.vue` |
| File acuan BFF | `bff-api/app/modules/generalaffair/external_relations.py` |
| File acuan api-python | `api-python/app/modules/generalaffair/external_relations/{router,schema,service}.py` |

> Semua path `file:baris` relatif ke `apps_zakat/`. Dokumen **tidak untuk dieksekusi**. Struktur & notasi mengikuti
> [`../finance/README.md` §4](../finance/README.md#cara-membaca). Tanpa otorisasi → **Cell B4 = "Transaksi DB & urutan tulis"**.

Ringkasan:

1. Tiga layar, satu kode: Wilayah memakai `RegionAreaListView.vue` (milik sendiri); Organisasi Islam & Kantor Berita memakai komponen generik `ExternalOrgTableModal.vue` (hanya beda *props*). Kontak/perwakilan dikelola di `ContactDrawer.vue`.
2. **Satu tabel organisasi untuk dua jenis** (single-table inheritance): `externalorganization.extorgtype` = `'I'` (Islamic org) / `'N'` (News agency). Kontak: `externalcontact.extcontacttype='O'` + `extorgcontacttype` = `'I'` / `'J'`.
3. Orang (perwakilan/kontak/wartawan) disimpan di `personalia.individu` (hanya 8 kolom diisi) dan **ditautkan** lewat `regionrepresentation` / `externalcontact`.
4. Semua tulis satu transaksi DB (`transaction()` dari `app.shared.db`); PK dialokasikan lewat `pg_advisory_xact_lock` + `nextval('personalia.seq_*')` yang disinkronkan ke `MAX(pk)`.
5. Hapus perwakilan/kontak juga menghapus baris `individu` **bila tidak lagi dipakai** employee / perwakilan / kontak lain.
6. BFF mencatat metadata non-PII ke `isf_auth.audit_log` (best-effort) untuk setiap mutasi sukses.

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        A1["A1 Route + meta.menu_key"]
        A2["A2 RegionAreaListView · ExternalOrgTableModal · ContactDrawer"]
        A4["A4 Simpan / Hapus (api.post/put/delete)"]
        A5["A5 List · cari · paging"]
    end
    subgraph BFF["BFF · bff-api  external_relations.py"]
        B1["B1 require_menu(key) aksi=method<br/>session_json(branch_field=None) · resolve_branch (kontak baru)"]
        B7["B7a _audit → isf_auth.audit_log"]
    end
    subgraph API["api-python  generalaffair/external_relations"]
        B2["B2 Pydantic RegionAreaBody · ExternalOrgBody · ContactBody"]
        B3["B3 Validasi: unik kode/nama · in_use · not_found"]
        B4["B4 async with transaction() as conn"]
        B5["B5 Tulis: regionarea · externalorganization · individu · regionrepresentation · externalcontact"]
    end
    subgraph DB["PostgreSQL"]
        T[("mziss_laz.personalia.*")]
        AU[("isf_auth.audit_log (DB auth)")]
    end
    A1 --> A2 --> A4 --> B1 --> B2 --> B3 --> B4 --> B5 --> T
    B1 --> B7 --> AU
    A2 --> A5 -. GET .-> B1
```

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen (field form) | FE | A1 | A3, A4 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan & hapus (payload) | FE → SIMPAN | A2 | [B1](#cell-b1) |
| [A5](#cell-a5) | List, cari, paging, drawer kontak | FE | A1 | B1 (GET) |
| [B1](#cell-b1) | BFF route | SIMPAN | A4 | B2 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Transaksi DB & urutan tulis | SIMPAN | B3 | B5 |
| [B5](#cell-b5) | Tulis tabel (B5.1–B5.7) | SIMPAN | B4 | B6 |
| [B6](#cell-b6) | Hasil & error | HASIL | B5 | – |
| [B7](#cell-b7) | Audit BFF & query baca | Referensi | B1, A5 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Route | Name | Komponen | `meta.menu_key` | Rujukan |
|---|---|---|---|---|
| `/generalaffair/external-relations/regions` | `generalaffair-external-relations-region` | `RegionAreaListView.vue` | `generalaffair.external-relations.region` | `routes.ts:197-207` |
| `/generalaffair/external-relations/islamic-organizations` | `generalaffair-external-relations-islamic-org` | `IslamicOrgListView.vue` → `ExternalOrgTableModal` | `generalaffair.external-relations.islamic-org` | `routes.ts:208-218` |
| `/generalaffair/external-relations/news-agencies` | `generalaffair-external-relations-news-agency` | `NewsAgencyListView.vue` → `ExternalOrgTableModal` | `generalaffair.external-relations.news-agency` | `routes.ts:219-229` |

Ketiganya juga memiliki `meta.title`, `meta.breadcrumb`, `meta.domain: 'generalaffair'`. Menu key terdaftar di `shared/constants/menu-keys.ts:146-148`; sidebar `modules/generalaffair/menu.ts:74-76`.

Gating aksi (berbeda dengan modul Dokumen — di sini **per aksi**): `usePermission(menuKey)` membaca `auth.menuActions[menuKey]` (`shared/composables/usePermission.ts`) →
`canAdd` = `tambah`, `canEdit` = `edit`, `canDelete` = `hapus`.

```python
# RegionAreaListView.vue:41-46 ; ExternalOrgTableModal.vue:49-54 ; ContactDrawer.vue:56-62
hasViewMenu = auth.hasMenu(menuKey)
showAdd    = hasViewMenu and canAdd      # tombol Tambah        v-if="showAdd"
showEdit   = hasViewMenu and canEdit     # ikon pensil          v-if="showEdit"
showDelete = hasViewMenu and canDelete   # ikon tempat sampah   v-if="showDelete"
# BFF tetap memeriksa lagi: require_menu(key) dgn aksi dari method HTTP (B1)
```

Props yang membedakan dua layar generik (`IslamicOrgListView.vue:6-12`, `NewsAgencyListView.vue:6-12`):

| Prop | Organisasi Islam | Kantor Berita |
|---|---|---|
| `menu-key` | `generalaffair.external-relations.islamic-org` | `generalaffair.external-relations.news-agency` |
| `api-base` | `/api/generalaffair/external-relations/islamic-organizations` | `/api/generalaffair/external-relations/news-agencies` |
| `contacts-segment` | `contacts` | `journalists` |
| `entity-label` / `contact-label` | "Organisasi Islam" / "Contact Person" | "Kantor Berita" / "Wartawan" |

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

**A2.1 Form Wilayah** (modal, `RegionAreaListView.vue:113-122,153-180`)

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Kode Wilayah | `form.region_area_code` | string | ya | `.trim().toUpperCase()`; `maxlength="10"` | `Input` |
| Nama Wilayah | `form.region_area_name` | string | ya | `.trim()`; `maxlength="100"`; Enter = simpan | `Input` |

Pesan FE bila kosong: "Kode wilayah dan nama wilayah wajib diisi".

**A2.2 Form Organisasi / Kantor Berita** (modal, `ExternalOrgTableModal.vue:129-137,167-200`; maxlength `:383-429`)

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Kode | `form.code` | string | tidak | `maxlength=20`; kosong → `null` | `Input` |
| Nama | `form.name` | string | ya | `maxlength=150`; "Nama {entityLabel} wajib diisi" | `Input` |
| Alamat | `form.address` | string | tidak | `maxlength=100` | `Input` |
| Kota | `form.city` | string | tidak | `maxlength=100` | `Input` |
| Keterangan | `form.description` | string | tidak | `maxlength=200` | textarea |

**A2.3 Form Kontak / Perwakilan / Wartawan** (drawer + modal, `ContactDrawer.vue:174-245`; maxlength `:419-475`)

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Nama | `form.name` | string | ya | `maxlength=50`; "Nama {contactLabel} wajib diisi" | `Input` |
| Telepon | `form.phone_number` | string | tidak | `maxlength=20` | `Input` |
| Alamat | `form.address_street` | string | tidak | `maxlength=200` | `Input` |
| Kelurahan | `form.address_kelurahan` | string | tidak | `maxlength=50` | `Input` |
| Kecamatan | `form.address_kecamatan` | string | tidak | `maxlength=50` | `Input` |
| Kota | `form.address_city` | string | tidak | `maxlength=50` | `Input` |

Semua field kosong dikirim sebagai `null` (`.trim() || null`).

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

Tidak ada lookup dropdown. Satu-satunya data awal:

| Endpoint BFF | Kapan | Dipakai untuk | Rujukan FE |
|---|---|---|---|
| `GET …/external-relations/regions` | mount (`onMounted(loadData)`) & saat cari/paging | tabel wilayah + `representative_count` | `RegionAreaListView.vue:70-89` |
| `GET …/{islamic-organizations\|news-agencies}` | mount & cari/paging | tabel organisasi + `contact_count` | `ExternalOrgTableModal.vue:78-97` |
| `GET …/regions/{id}/representatives` · `…/{org}/{id}/{contacts\|journalists}` | saat drawer dibuka (`watch [open, endpoint]`) & setelah simpan/hapus | daftar kontak | `ContactDrawer.vue:111-131` |

Detail `GET …/regions/{id}` dan `GET …/{org}/{id}` tersedia di BFF/api-python tetapi tidak dipanggil layar ini.

<a id="cell-a4"></a>
### Cell A4 · Simpan & hapus

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2) · Lanjut: [B1](#cell-b1)

```python
# pola sama pada saveRegion / saveOrg / saveContact (RegionAreaListView.vue:153-180, ExternalOrgTableModal.vue:167-200, ContactDrawer.vue:210-245)
if not nama_wajib: formError = 'Nama … wajib diisi'; return
formLoading = True; formError = None
try:
    if formMode == 'create': await api.post(base, payload); toast.success('… berhasil ditambahkan')
    else:                    await api.put(f'{base}/{id}', payload); toast.success('… berhasil diperbarui')
    formOpen = False; await loadData()            # drawer: await loadContacts(); emit('changed')
except ApiError as e: formError = e.message or 'Gagal menyimpan …'; toast.error(formError)
finally: formLoading = False
# hapus: confirmDelete → await api.delete(f'{base}/{id}') ; toast.success('… berhasil dihapus'); loadData();  error → deleteError + toast.error
```

Contoh payload:

```json
// POST /api/generalaffair/external-relations/regions   (PUT …/regions/{region_area_id} identik)
{ "region_area_code": "JKT", "region_area_name": "KANWIL JAKARTA" }

// POST /api/generalaffair/external-relations/islamic-organizations   (news-agencies identik)
{ "code": "BAZNAS", "name": "BAZNAS Pusat", "address": "Jl. Matraman Raya", "city": "Jakarta", "description": null }

// POST …/regions/{id}/representatives | …/islamic-organizations/{id}/contacts | …/news-agencies/{id}/journalists
{ "name": "Siti Aminah", "phone_number": "0812345678", "address_street": "Jl. Melati 1",
  "address_kelurahan": "Menteng", "address_kecamatan": "Menteng", "address_city": "Jakarta Pusat" }
```

| Kondisi | Penanganan FE |
|---|---|
| 200/201 | toast sukses, tutup modal, muat ulang |
| 401 | redirect login (`client.ts`) |
| 403 `MENU_DENIED` | `formError`/`deleteError` + `toast.error(e.message)` |
| 404 `NOT_FOUND` | idem (mis. "Wilayah tidak ditemukan") |
| 409 `DUPLICATE_CODE` / `DUPLICATE_NAME` / `IN_USE` | idem — pesan server ditampilkan di modal |
| 422 `VALIDATION_ERROR` | idem (pesan umum; tanpa pemetaan per-field) |

<a id="cell-a5"></a>
### Cell A5 · List, cari, paging, drawer kontak

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B1](#cell-b1) (GET)

- Cari: debounce 300 ms → `page = 1` → `loadData()` (`RegionAreaListView.vue:57-66`); parameter `page`, `page_size` (default 25), `search`.
- Paginasi di atas tabel (`TablePagination`), `prevPage`/`nextPage`/`changePageSize` (`:91-109`).
- Tombol "Kelola perwakilan"/ikon Users membuka `ContactDrawer` dengan `endpoint` = `{apiBase}/{id}/{representatives|contacts|journalists}` dan `id-field` = `region_representation_id` (wilayah) atau `ext_contact_id` (organisasi) — `RegionAreaListView.vue:201-209,415-423`, `ExternalOrgTableModal.vue:221-231`.

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4) · Lanjut: [B2](#cell-b2)

`bff-api/app/modules/generalaffair/external_relations.py` (prefix `/api/generalaffair/external-relations`). `require_menu(key)` tanpa `action` ⇒ aksi dari method (`app/services/auth.py:359-404`): GET→`view`, POST→`tambah`, PUT→`edit`, DELETE→`hapus`.
Semua route juga memanggil `current_user_id_or_401`. Tulis memakai `session_json(request, branch_field=None)` (menimpa key identitas di body dengan user session; `session_ctx.py:112-130`).

| Method + path BFF | Menu key | Aksi | Yang ditimpa/ditambah BFF | api-python | Baris |
|---|---|---|---|---|---|
| `GET /regions` | `…region` | view | – | `GET /regions` | `:69-84` |
| `GET /regions/{id}` | idem | view | – | `GET /regions/{id}` | `:87-97` |
| `POST /regions` | idem | tambah | – | `POST /regions` | `:100-121` |
| `PUT /regions/{id}` | idem | edit | – | `PUT` | `:124-145` |
| `DELETE /regions/{id}` | idem | hapus | body `{}` | `DELETE` | `:148-168` |
| `GET /regions/{id}/representatives` | idem | view | – | idem | `:171-187` |
| `POST /regions/{id}/representatives` | idem | tambah | **`body["branch_code"] = resolve_branch(request)`** | idem | `:190-214` |
| `PUT /regions/{id}/representatives/{rep}` | idem | edit | – (tanpa branch) | idem | `:217-244` |
| `DELETE /regions/{id}/representatives/{rep}` | idem | hapus | – | idem | `:247-276` |
| `GET\|POST\|PUT\|DELETE /{islamic-organizations\|news-agencies}[/{id}]` | `…islamic-org` / `…news-agency` | view/tambah/edit/hapus | – | `/islamic-organizations`, `/news-agencies` | factory `:279-497`, terdaftar `:500-514` |
| `GET /{org}/{id}/{contacts\|journalists}` | idem | view | – | idem | `:392-411` |
| `POST /{org}/{id}/{contacts\|journalists}` | idem | tambah | **`body["branch_code"] = resolve_branch(request)`** | idem | `:413-440` |
| `PUT /{org}/{id}/{contacts\|journalists}/{cid}` | idem | edit | – | idem | `:442-469` |
| `DELETE /{org}/{id}/{contacts\|journalists}/{cid}` | idem | hapus | – | idem | `:471-497` |

```python
# session_ctx.py:resolve_branch(request, requested=None)   dipakai hanya pada POST kontak/perwakilan
primary = session.primary_branch
if session.branch_access == 'all': return primary or '001'          # requested kosong
if not primary:                    raise 403 BRANCH_DENIED 'User tidak memiliki cabang utama'
return primary
```

⚠ Tidak ada pembatasan cabang pada baca/ubah/hapus (master global); `branch_code` hanya dicatat pada baris `individu` baru ([B5.4](#cell-b5-4)).

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

`api-python/.../external_relations/schema.py`. Validator `mode="before"`: `_strip_required` (trim, `None`→`""`), `_strip_optional` (trim, kosong→`None`).

**RegionAreaBody** (`:21-34`)

| Field | Tipe | Wajib | Constraint / validator | Kolom DB |
|---|---|---|---|---|
| `region_area_code` | str | ya | `min_length=1,max_length=10`; strip + **UPPERCASE** | `regionarea.regionareacode` varchar(10) |
| `region_area_name` | str | ya | `min_length=1,max_length=100`; strip | `regionareaname` varchar(100) |

**ExternalOrgBody** (`:36-51`)

| Field | Tipe | Wajib | Constraint | Kolom DB |
|---|---|---|---|---|
| `code` | str? | tidak | `max_length=20`; kosong→None | `externalorganization.extorgcode` varchar(20) |
| `name` | str | ya | `min_length=1,max_length=150` | `extorgname` varchar(150) |
| `address` | str? | tidak | `max_length=100` | `extorgaddress` varchar(100) |
| `city` | str? | tidak | `max_length=100` | `extorgcity` varchar(100) |
| `description` | str? | tidak | `max_length=200` | `extorgdescription` varchar(200) |

**ContactBody** (`:54-79`)

| Field | Tipe | Wajib | Constraint | Kolom DB (`individu`) |
|---|---|---|---|---|
| `name` | str | ya | `min_length=1,max_length=50` | `individuname` varchar(50) |
| `address_street` | str? | tidak | `max_length=200` | `addressstreet` varchar(200) |
| `address_kecamatan` | str? | tidak | `max_length=50` | `addresskecamatan` varchar(50) |
| `address_kelurahan` | str? | tidak | `max_length=50` | `addresskelurahan` varchar(50) |
| `address_city` | str? | tidak | `max_length=50` | `addresscity` varchar(50) |
| `phone_number` | str? | tidak | `max_length=20` | `phonenumber` varchar(20) |
| `branch_code` | str? | tidak | `max_length=5` | `individu.branchcode` varchar(5) |

Panjang model selaras dengan DDL (diverifikasi `\d personalia.*` di dev).

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

```python
# router.py (pola semua endpoint tulis, mis. :61-72)
if not await ping(): return 503 DB_UNAVAILABLE 'Database not ready'
try:    return ok(await service.<fn>(...))
except ExternalRelationsError as e: return JSONResponse(e.status, err(e.code, e.message))   # 404 NOT_FOUND | 409 DUPLICATE_CODE/DUPLICATE_NAME/IN_USE
except ValueError as e:             return 400 VALIDATION_ERROR safe_error(e)
except Exception as e:              return 500 INTERNAL_ERROR   safe_error(e)
# (delete_* tidak menangkap ValueError; hanya ExternalRelationsError & Exception)
```

```sql
-- B3.a  _assert_region_unique  service.py:241-275  (dipanggil di create_region & update_region; $2 = id yang dikecualikan atau NULL)
SELECT regionareaid FROM personalia.regionarea
WHERE LOWER(TRIM(COALESCE(regionareacode, ''))) = LOWER($1) AND regionareaid <> COALESCE($2, -1) LIMIT 1;   -- → 409 DUPLICATE_CODE  'Kode wilayah "X" sudah digunakan'
SELECT regionareaid FROM personalia.regionarea
WHERE LOWER(TRIM(COALESCE(regionareaname, ''))) = LOWER($1) AND regionareaid <> COALESCE($2, -1) LIMIT 1;   -- → 409 DUPLICATE_NAME  'Nama wilayah "X" sudah digunakan'

-- B3.b  _assert_external_org_code_unique  :693-717  (hanya bila code terisi; unik per extorgtype)
SELECT extorgid FROM personalia.externalorganization
WHERE extorgtype = $1 AND extorgcode IS NOT NULL AND LOWER(TRIM(extorgcode)) = LOWER($2) AND extorgid <> COALESCE($3, -1) LIMIT 1;  -- → 409 DUPLICATE_CODE 'Kode "X" sudah digunakan'

-- B3.c  keberadaan induk / entitas (404 NOT_FOUND)
SELECT regionareaid FROM personalia.regionarea WHERE regionareaid = $1;                                    -- 'Wilayah tidak ditemukan'  (:307,:335,:430)
SELECT extorgid FROM personalia.externalorganization WHERE extorgid = $1 AND extorgtype = $2;              -- '{label} tidak ditemukan' (:763,:803,:923)

-- B3.d  in-use (409 IN_USE)
SELECT 1 AS x FROM personalia.regionrepresentation WHERE regionareaid = $1 LIMIT 1;   -- 'Wilayah tidak dapat dihapus karena masih memiliki perwakilan'  (:342-348)
SELECT 1 AS x FROM personalia.externalcontact WHERE extorgid = $1 LIMIT 1;            -- '{label} tidak dapat dihapus karena masih memiliki {kontak|wartawan}' (:811-817)
```

Nama organisasi (`extorgname`) **tidak** dicek unik; hanya `code` per jenis.

<a id="cell-b4"></a>
### Cell B4 · Transaksi DB & urutan tulis

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B5](#cell-b5)

Tanpa otorisasi. Setiap fungsi tulis = `async with transaction() as conn:` (`app.shared.db`); rollback bila exception. Urutan lock tetap: advisory lock entitas → cek → INSERT/UPDATE.

```python
create_region (:278-301):          lock(LOCK_REGION_AREA) → nextval → B3.a → INSERT regionarea
update_region (:304-329):          lock(LOCK_REGION_AREA) → exists → B3.a → UPDATE regionarea
delete_region (:332-350):          lock(LOCK_REGION_AREA) → exists → B3.d → DELETE regionarea
create_representative (:428-492):  exists(region) → [lock(LOCK_INDIVIDU) → nextval] INSERT individu → [lock(LOCK_REGION_REP) → nextval] INSERT regionrepresentation
update_representative (:495-545):  SELECT rep (+region) → UPDATE individu
delete_representative (:548-562):  DELETE regionrepresentation RETURNING individuid → _cleanup_individu_if_unused
create_external_org (:720-753):    lock(LOCK_EXTERNAL_ORG) → nextval → B3.b → INSERT externalorganization
update/delete_external_org:        lock(LOCK_EXTERNAL_ORG) → exists → [B3.b | B3.d] → UPDATE | DELETE
create_external_contact (:917-988): exists(org) → INSERT individu → [lock(LOCK_EXTERNAL_CONTACT) → nextval] INSERT externalcontact
update_external_contact (:991-1050): SELECT contact JOIN org → UPDATE individu
delete_external_contact (:1053-1081): DELETE externalcontact … RETURNING individuid → _cleanup_individu_if_unused
```

<a id="cell-b5"></a>
### Cell B5 · Tulis tabel

> 🧭 Tahap: SIMPAN · Dari: [B4](#cell-b4) · Lanjut: [B6](#cell-b6)

<a id="cell-b5-1"></a>
#### Cell B5.1 · Alokasi PK (`_next_seq_id`)

```python
# service.py:97-112
sql("B5.1a", lock_key)                       # advisory lock transaksi
max_id   = sql("B5.1b", pk_col, table)
next_val = sql("B5.1c", seq_name)
if next_val <= max_id:                       # sequence tertinggal dari data legacy
    next_val = max_id + 1
    sql("B5.1d", seq_name, next_val)
return next_val
```

```sql
-- B5.1a  :106
SELECT pg_advisory_xact_lock($1);
-- B5.1b  :107   ({pk_col}/{table} konstanta internal)
SELECT COALESCE(MAX(regionareaid), 0) FROM personalia.regionarea;
-- B5.1c  :108
SELECT nextval('personalia.seq_regionarea');
-- B5.1d  :111
SELECT setval('personalia.seq_regionarea', $1, true);
```

| Entitas | `lock_key` | Sequence (ada di dev) | Tabel / PK |
|---|---|---|---|
| Wilayah | `LOCK_REGION_AREA` 8002001 | `personalia.seq_regionarea` | `regionarea.regionareaid` |
| Perwakilan | `LOCK_REGION_REP` 8002002 | `seq_regionrepresentation` | `regionrepresentation.regionrepresentionid` |
| Organisasi | `LOCK_EXTERNAL_ORG` 8002003 | `seq_externalorganization` | `externalorganization.extorgid` |
| Kontak | `LOCK_EXTERNAL_CONTACT` 8002004 | `seq_externalcontact` | `externalcontact.extcontactid` |
| Individu | `LOCK_INDIVIDU` 8002005 | `seq_individu` | `individu.individuid` |

Advisory lock bersifat transaksi (dilepas saat commit/rollback). Nilai `nextval` yang terpakai pada transaksi yang di-rollback tidak dikembalikan (celah ID normal).

<a id="cell-b5-2"></a>
#### Cell B5.2 · Wilayah (`personalia.regionarea`)

```sql
-- B5.2a  create_region  :288-292
INSERT INTO personalia.regionarea (regionareaid, regionareacode, regionareaname) VALUES ($1, $2, $3);
-- B5.2b  update_region  :315-320
UPDATE personalia.regionarea SET regionareacode = $1, regionareaname = $2 WHERE regionareaid = $3;
-- B5.2c  delete_region  :349
DELETE FROM personalia.regionarea WHERE regionareaid = $1;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `regionareaid` | `_next_seq_id(...)` | B5.1 |
| `regionareacode` | `body.region_area_code` (trim, UPPER) | payload |
| `regionareaname` | `body.region_area_name` (trim) | payload |

<a id="cell-b5-3"></a>
#### Cell B5.3 · Organisasi (`personalia.externalorganization`)

```sql
-- B5.3a  create_external_org  :730-737
INSERT INTO personalia.externalorganization
  (extorgid, extorgcode, extorgname, extorgaddress, extorgcity, extorgdescription, extorgtype)
VALUES ($1, $2, $3, $4, $5, $6, $7);
-- B5.3b  update_external_org  :772-781
UPDATE personalia.externalorganization
SET extorgcode = $1, extorgname = $2, extorgaddress = $3, extorgcity = $4, extorgdescription = $5
WHERE extorgid = $6 AND extorgtype = $7;
-- B5.3c  delete_external_org  :818-822
DELETE FROM personalia.externalorganization WHERE extorgid = $1 AND extorgtype = $2;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `extorgid` ($1) | `_next_seq_id(...)` | B5.1 |
| `extorgcode`, `extorgname`, `extorgaddress`, `extorgcity`, `extorgdescription` | `body.code/name/address/city/description` | payload |
| `extorgtype` ($7) | `cfg.org_type` = `'I'` (Organisasi Islam) / `'N'` (Kantor Berita) | konstanta `_OrgConfig` (`:50-64`) |

<a id="cell-b5-4"></a>
#### Cell B5.4 · Individu (`personalia.individu`)

```sql
-- B5.4a  create_representative :445-452  &  create_external_contact :939-946  (SQL sama)
INSERT INTO personalia.individu
  (individuid, individuname, addressstreet, addresskecamatan, addresskelurahan, addresscity, phonenumber, branchcode)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8);
-- B5.4b  update_representative :515-525  &  update_external_contact :1020-1030
UPDATE personalia.individu
SET individuname = $1, addressstreet = $2, addresskecamatan = $3, addresskelurahan = $4, addresscity = $5, phonenumber = $6
WHERE individuid = $7;
-- B5.4c  _cleanup_individu_if_unused  :115-149
SELECT pg_advisory_xact_lock($1);                                   -- LOCK_INDIVIDU
SELECT individuid FROM personalia.individu WHERE individuid = $1 FOR UPDATE;
SELECT 1 AS used FROM personalia.employee WHERE individuid = $1 LIMIT 1;
SELECT 1 AS used FROM personalia.regionrepresentation WHERE individuid = $1 LIMIT 1;
SELECT 1 AS used FROM personalia.externalcontact WHERE individuid = $1 LIMIT 1;
DELETE FROM personalia.individu WHERE individuid = $1;              -- hanya bila ketiga cek di atas kosong
```

| Kolom | Nilai | Asal |
|---|---|---|
| `individuid` ($1) | `_next_seq_id` (LOCK_INDIVIDU) | B5.1 |
| `individuname` | `body.name` | payload |
| `addressstreet`/`addresskecamatan`/`addresskelurahan`/`addresscity` | `body.address_street/kecamatan/kelurahan/city` | payload |
| `phonenumber` | `body.phone_number` | payload |
| `branchcode` | `body.branch_code` | **BFF** `resolve_branch(request)` (B1); update tidak mengubahnya |
| tidak diisi (NULL) | `individuno`, `individutype`, `individustatus`, `birthdate`, `gender`, `identitytype/number`, email, dsb. | – |

<a id="cell-b5-5"></a>
#### Cell B5.5 · Perwakilan wilayah (`personalia.regionrepresentation`)

```sql
-- B5.5a  create_representative  :470-476
INSERT INTO personalia.regionrepresentation (regionrepresentionid, individuid, regionareaid) VALUES ($1, $2, $3);
-- B5.5b  delete_representative  :550-558
DELETE FROM personalia.regionrepresentation WHERE regionrepresentionid = $1 AND regionareaid = $2 RETURNING individuid;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `regionrepresentionid` | `_next_seq_id` (LOCK_REGION_REP) | B5.1 |
| `individuid` | id individu baru | B5.4a |
| `regionareaid` | `region_id` | path |

<a id="cell-b5-6"></a>
#### Cell B5.6 · Kontak organisasi (`personalia.externalcontact`)

```sql
-- B5.6a  create_external_contact  :964-970
INSERT INTO personalia.externalcontact (extcontactid, individuid, extcontacttype, extorgid, extorgcontacttype)
VALUES ($1, $2, $3, $4, $5);
-- B5.6b  delete_external_contact  :1059-1071
DELETE FROM personalia.externalcontact
WHERE extcontactid = $1 AND extorgid = $2 AND extcontacttype = $3 AND extorgcontacttype = $4
  AND EXISTS (SELECT 1 FROM personalia.externalorganization WHERE extorgid = $2 AND extorgtype = $5)
RETURNING individuid;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `extcontactid` | `_next_seq_id` (LOCK_EXTERNAL_CONTACT) | B5.1 |
| `individuid` | id individu baru | B5.4a |
| `extcontacttype` | `'O'` | `cfg.contact_type` (konstanta) |
| `extorgid` | `org_id` | path |
| `extorgcontacttype` | `'I'` (Organisasi Islam) / `'J'` (Wartawan) | `cfg.org_contact_type` |

Dev read-only (2026-12-07): `externalorganization` = 3 baris `I` + 3 baris `N`; `externalcontact` = 4 baris `('O','J')`, belum ada kontak `I`.

<a id="cell-b5-7"></a>
#### Cell B5.7 · Audit BFF (`isf_auth.audit_log`, DB auth)

Bukan di DB bisnis. Setelah downstream sukses (`status < 300`), BFF memanggil `request.app.state.audit.log(event, user_id, payload)` dalam `try/except` (kegagalan hanya di-log `warning`, tidak memblok) — `external_relations.py:37-63`.

| `event` | Dipicu oleh | `payload` (tanpa PII) |
|---|---|---|
| `ga_region_created` / `_updated` / `_deleted` | CRUD wilayah (`:112,136,159`) | `{menu_key, action: create\|update\|delete, resource: "region", entity_id}` |
| `ga_representative_created` / `_updated` / `_deleted` | perwakilan | `+ contact_id` (id perwakilan), `resource: "representative"` |
| `ga_islamic_org_*` · `ga_news_agency_*` | CRUD organisasi (`:316-390`) | `resource: islamic_org \| news_agency`, `entity_id = ext_org_id` |
| `ga_islamic_org_contact_*` · `ga_journalist_*` | kontak/wartawan (`:413-497`) | `resource: islamic_org_contact \| journalist`, `entity_id = org_id`, `contact_id` |

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B5](#cell-b5)

| Kondisi | HTTP / kode | Data DB | Respons |
|---|---|---|---|
| Create sukses | 201 | INSERT sesuai B5 (orang: `individu` + penaut) | `{data: {…id…, field}}` |
| Update / delete sukses | 200 | UPDATE / DELETE | `{data: {…}}` / `{deleted: true[, individu_deleted]}` |
| Kode/nama wilayah ganda | 409 `DUPLICATE_CODE` / `DUPLICATE_NAME` | rollback (tidak ada INSERT) | pesan Indonesia |
| Kode organisasi ganda (per jenis) | 409 `DUPLICATE_CODE` | rollback | `Kode "X" sudah digunakan` |
| Hapus wilayah yang punya perwakilan | 409 `IN_USE` | tidak berubah | – |
| Hapus organisasi yang punya kontak | 409 `IN_USE` | tidak berubah | – |
| Induk / entitas tidak ada atau beda jenis | 404 `NOT_FOUND` | rollback | `Wilayah/Organisasi/Kantor berita/Perwakilan wilayah/kontak/wartawan tidak ditemukan` |
| Pelanggaran Pydantic | 422 (FastAPI) | – | – |
| `ValueError` | 400 `VALIDATION_ERROR` | rollback | – |
| Exception lain | 500 `INTERNAL_ERROR` | rollback | `safe_error(e)` |
| DB tidak siap | 503 `DB_UNAVAILABLE` | – | – |
| Tanpa menu / aksi | 403 `MENU_DENIED` (BFF) | – | `Menu '<key>' (aksi '<aksi>') tidak diizinkan` |

<a id="cell-b7"></a>
### Cell B7 · Query baca

> 🧭 Tahap: Referensi · Dari: [A3](#cell-a3), [A5](#cell-a5)

`page` min 1, `page_size` dibatasi 1–200; pencarian memakai `ILIKE … ESCAPE '\'` dengan `_escape_like` (`service.py:89-90`).

```sql
-- B7.a  list_regions  :177-194  (search: kode|nama)
SELECT r.regionareaid AS region_area_id, COALESCE(r.regionareacode,'') AS region_area_code, COALESCE(r.regionareaname,'') AS region_area_name,
       CAST(COUNT(rr.regionrepresentionid) AS INTEGER) AS representative_count
FROM personalia.regionarea r LEFT JOIN personalia.regionrepresentation rr ON rr.regionareaid = r.regionareaid
[WHERE …] GROUP BY r.regionareaid, r.regionareacode, r.regionareaname ORDER BY r.regionareacode, r.regionareaid LIMIT $n OFFSET $m;

-- B7.b  list_external_orgs  :612-635  (search: kode|nama|kota|alamat|keterangan; contact_count hanya kontak ('O', org_contact_type))
SELECT o.extorgid AS ext_org_id, o.extorgcode AS code, COALESCE(o.extorgname,'') AS name, o.extorgaddress AS address,
       o.extorgcity AS city, o.extorgdescription AS description, CAST(COUNT(c.extcontactid) AS INTEGER) AS contact_count
FROM personalia.externalorganization o
LEFT JOIN personalia.externalcontact c ON c.extorgid = o.extorgid AND c.extcontacttype = $2 AND c.extorgcontacttype = $3
WHERE o.extorgtype = $1 [AND (…ILIKE $4…)] GROUP BY … ORDER BY o.extorgname, o.extorgid LIMIT $n OFFSET $m;

-- B7.c  list_representatives :401-415 ; list_external_contacts :887-904  (JOIN individu i ON i.individuid = rr|c.individuid; search nama|jalan|kota|telepon; ORDER BY id)
```

---

## Matriks skenario → data terbentuk

| Skenario | `regionarea` | `regionrepresentation` | `externalorganization` | `externalcontact` | `individu` | `audit_log` (auth DB) |
|---|---|---|---|---|---|---|
| Tambah wilayah | I 1 | – | – | – | – | I 1 (`ga_region_created`) |
| Ubah wilayah | U 1 | – | – | – | – | I 1 |
| Hapus wilayah tanpa perwakilan | D 1 | – | – | – | – | I 1 |
| Hapus wilayah dengan perwakilan | tidak berubah (409) | – | – | – | – | – |
| Tambah perwakilan | – | I 1 | – | – | I 1 | I 1 |
| Ubah perwakilan | – | – | – | – | U 1 | I 1 |
| Hapus perwakilan (individu tidak dipakai lain) | – | D 1 | – | – | D 1 | I 1 |
| Hapus perwakilan (individu juga dipakai employee/kontak) | – | D 1 | – | – | tidak dihapus (`individu_deleted:false`) | I 1 |
| Tambah Organisasi Islam / Kantor Berita | – | – | I 1 (`extorgtype` `I`/`N`) | – | – | I 1 |
| Ubah organisasi | – | – | U 1 | – | – | I 1 |
| Hapus organisasi tanpa kontak | – | – | D 1 | – | – | I 1 |
| Hapus organisasi dengan kontak | – | – | tidak berubah (409) | – | – | – |
| Tambah kontak/wartawan | – | – | – | I 1 (`O`+`I`/`J`) | I 1 | I 1 |
| Ubah kontak | – | – | – | – | U 1 | I 1 |
| Hapus kontak (individu tidak dipakai lain) | – | – | – | D 1 | D 1 | I 1 |

## Keterlacakan

| Langkah | Cell | File:baris | SQL label |
|---|---|---|---|
| Gating FE per aksi | A1 | `RegionAreaListView.vue:41-46`, `usePermission.ts` | – |
| Simpan form | A4 | `RegionAreaListView.vue:153-180`, `ExternalOrgTableModal.vue:167-200`, `ContactDrawer.vue:210-245` | – |
| BFF route + audit | B1, B5.7 | `external_relations.py:69-514`, `:37-63` | – |
| Model | B2 | `schema.py:21-79` | – |
| Validasi unik / in-use / 404 | B3 | `service.py:241-275,693-717,342-348,811-817` | B3.a–d |
| Alokasi PK | B5.1 | `service.py:97-112` | B5.1a–d |
| Tulis wilayah | B5.2 | `service.py:278-350` | B5.2a–c |
| Tulis organisasi | B5.3 | `service.py:720-823` | B5.3a–c |
| Tulis individu + cleanup | B5.4 | `service.py:445-452,515-525,939-946,1020-1030,115-149` | B5.4a–c |
| Tulis perwakilan | B5.5 | `service.py:470-476,550-558` | B5.5a,b |
| Tulis kontak | B5.6 | `service.py:964-970,1059-1071` | B5.6a,b |
| Baca | B7 | `service.py:155-425,568-914` | B7.a–c |

<a id="catatan-review"></a>
## Catatan review

Fakta dari kode; **belum** diuji E2E. Skema dicek read-only di `mziss_laz_dev`.

| # | Temuan | Bukti |
|---|---|---|
| 1 | ⚠ **Tidak ada FK/UNIQUE di DB** untuk seluruh tabel modul ini (hanya PK; DDL `regionrepresentation`, `externalcontact`, `externalorganization`, `regionarea`). Integritas (kode unik, induk ada, tidak yatim) sepenuhnya bergantung pada kode aplikasi dan advisory lock. | `\d personalia.*` di dev |
| 2 | ⚠ **Race create perwakilan vs hapus wilayah**: `delete_region` mengunci `LOCK_REGION_AREA` lalu mengecek perwakilan, tetapi `create_representative` hanya mengecek `regionarea` ada **tanpa** lock yang sama → perwakilan yatim (tanpa FK) bila terjadi bersamaan. Hal serupa untuk `create_external_contact` vs `delete_external_org`. | `service.py:332-350,428-436,917-930` |
| 3 | ⚠ **Hapus `individu` hanya mengecek 3 tabel** (`employee`, `regionrepresentation`, `externalcontact`). Bila `individu` juga direferensikan tabel lain di `personalia` (tidak dicek), baris bisa terhapus walau masih dipakai. Perlu verifikasi relasi `individuid` lintas tabel. | `service.py:115-149` |
| 4 | ⚠ `update_representative` & `update_external_contact` tidak memakai lock dan tidak mengubah `individu.branchcode`; `branchcode` hanya diisi saat create dari cabang user pembuat. Baca/ubah/hapus tidak dibatasi cabang (data master global). | `service.py:495-545,991-1050`; `external_relations.py:190-244` |
| 5 | ⚠ `delete_external_org` memblokir bila ada kontak **jenis apa pun** (`WHERE extorgid = $1`), sedangkan `contact_count` pada daftar hanya menghitung kontak `('O', I/J)`. Kontak legacy dengan tipe lain tak terlihat di UI tetapi menahan penghapusan. | `service.py:811-817` vs `:621-626` |
| 6 | ⚠ Nama organisasi tidak dicek duplikat (hanya `code` per jenis, dan hanya bila `code` terisi) → entri kembar mudah terbentuk. Wilayah sudah dicek kode **dan** nama. | `service.py:693-717` |
| 7 | ⚠ `individu` baru hanya mengisi 8 kolom; `individutype`, `individustatus` dst. NULL — baris ini tak dapat dibedakan dari individu lain berdasarkan jenis, dan filter lain di aplikasi lain yang mengandalkan kolom tersebut dapat mengabaikannya. | `service.py:445-452` |
| 8 | Nilai sequence yang dipakai transaksi gagal tidak dikembalikan (celah ID); `_next_seq_id` menyelaraskan sequence ke `MAX(pk)` sehingga aman terhadap data legacy. Bukan bug — dicatat agar reviewer tidak heran. | `service.py:97-112` |
| 9 | Fitur tidak terdaftar di `otorisasi.entity_config`/registry (direct write); audit hanya metadata di `isf_auth.audit_log` best-effort. Bila kebijakan ADR-0003 O8 diperluas ke master hubungan eksternal, perlu didaftarkan. | `external_relations.py:37-63` |
