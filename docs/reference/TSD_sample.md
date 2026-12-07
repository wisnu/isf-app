# TSD Back End DKU — Alur Proses (DKU1–DKU4)

| Item | Nilai |
|---|---|
| Dokumen | TSD Back End (analysis) · modul core |
| Fungsi | Pendebetan / Pengkreditan Umum — DKU1, DKU2, DKU3, DKU4 (termasuk Valas & rekening core TM) |
| Target | BDS (Web Apps) |
| Versi / tanggal | 1.0 / 2026-10-02 |
| Acuan FSD | `FSD_FE_DKU.md` v2.0, `FSD_BE_DKU4.md` v2.0, `FSD_BE_DKU1_DKU3.md` v1.0 |
| Acuan SQL | `design/sql/` (00a–00c DDL & stored procedure, 01, 03, 05–10) |
| Format lama | `TSD_DKU.md` (as-is, sebelum BRD) — tidak diubah, untuk perbandingan |

> Dokumen teknis sisi server BDS untuk **semua kode DKU**. Setiap langkah ditulis sebagai
> "cell" berisi penjelasan, **pseudo-code dengan if/else**, **SQL** yang dijalankan, dan **output** yang terbentuk.
> Dokumen ini **tidak untuk dieksekusi**; pseudo-code hanya notasi alur keputusan.
> Aturan fungsional (kode BE-xx, BR-xx, keputusan, pertanyaan) tetap bersumber dari FSD; dokumen ini menunjukkan
> **di langkah mana** aturan dijalankan dan **SQL apa** yang dipakai.

---

<a id="cell-0"></a>
### Cell 0 · Cara membaca

| Elemen | Arti |
|---|---|
| `### Cell n · Judul` | Satu langkah alur. Nomor menunjukkan urutan eksekusi. Setiap cell punya anchor `cell-n` (sub-cell: `cell-9-2`). |
| `[Cell n](#cell-n)` | Link ke cell (VS Code / GitHub). Di Obsidian gunakan kolom ↗ pada tabel "Daftar cell" atau panel Outline. |
| Blok `python` | Pseudo-code alur keputusan. Bukan kode produksi; nama fungsi bebas diganti saat implementasi. |
| Blok `sql` | SQL Oracle dengan bind variable `:nama`, schema `ibankcore` (core ISI) dan `ibankent` (enterprise). Versi lengkap ada di file `design/sql/` yang disebut di sel. |
| `> 🧭` | Navigasi sel: tahap (SIMPAN / APPROVE / HASIL / Referensi), cell sebelumnya, cell berikutnya, dan tujuan bila gagal. |
| `> Output:` | Data/tabel yang terbentuk setelah sel dijalankan. |
| ⚠ | Perlu verifikasi ke DDL/data aktual. |
| Schema | Nama tabel & kolom dicek terhadap `90_knowledge/schema/_generated` (metadata `.mdt`). Catatan: kolom `GLACCOUNT` (akun, cabang, valuta, status) ada di tabel induk `REKENINGTRANSAKSI`; `ACCESS_TOKEN_XIP` ada di DB tetapi tidak tercatat di metadata. |
| [Q-nn] / X-Kn | Pertanyaan terbuka / keputusan usulan (lihat FSD). |

Notasi helper di pseudo-code:

| Helper | Arti |
|---|---|
| `sql(nama, **bind)` | Menjalankan SQL bernama di sel yang sama, mengembalikan baris/nilai. |
| `tolak(kode, pesan)` | Menghentikan proses dengan error validasi (kode aturan FSD). |
| `gagal(pesan)` | Saat approve/posting: rollback, status transaksi BDS = GAGAL. |
| `ovr.tambah(kode)` | Menambah alasan override (disetujui supervisor saat otorisasi); teks alasan = `KODE_OVERRIDE[kode]`. Setiap pengecekan diawali `override_aktif(kode)` (kode nonaktif di `PARAMETEROVERRIDE` tidak dicek) — definisi di [Cell 1](#cell-1). |
| `db.begin() / commit() / rollback()` | Batas transaksi database core ISI. |

Peta besar alur — dipartisi per **fase** (sebelum / sesudah approve) dan per **lapisan** (FE layar / BE layanan).
Sebelum approve, **core ISI belum disentuh**: data hanya tersimpan sebagai transaksi BDS pending.
Posting ke core ISI (TRANSAKSI, DETILTRANSAKSI, saldo, core TM, jurnal) hanya terjadi **sesudah approve**.

```mermaid
flowchart TD
    subgraph F1["① SEBELUM APPROVE — tidak ada perubahan data di core ISI"]
        direction TB
        subgraph FE1["FE · Layar input DKU (operator)"]
            FA(["Isi form & klik Simpan"])
            FX(["Tampil pesan error"])
            FR(["Tampil No. BDS + alasan override"])
        end
        subgraph BE1["BE · Layanan simpan"]
            P["Konstanta & parameter<br/>[Cell 1]"] -.-> A
            A["Terima request<br/>[Cell 2]"] --> B["Inquiry & klasifikasi sisi<br/>[Cell 3]"]
            B --> C["Validasi simpan<br/>[Cell 4 · 4.1 RCC]"]
            C --> D["Valuta, kurs & ekuivalen<br/>[Cell 5]"]
            D --> E["Alasan override<br/>[Cell 6]"]
            E --> F[("Simpan transaksi BDS<br/>MENUNGGU_OTORISASI<br/>[Cell 7]")]
        end
        FA --> A
        B -- gagal --> FX
        C -- gagal --> FX
        D -- gagal --> FX
        F --> FR
    end

    subgraph WF["Service workflow · Menu Otorisasi (FE supervisor)"]
        G{"Supervisor<br/>approve / reject"}
    end
    F -. antrian otorisasi .-> G

    subgraph F2["② SESUDAH APPROVE — posting ke core ISI (satu transaksi DB)"]
        direction TB
        subgraph BE2["BE · Layanan approve & posting"]
            H["Validasi ulang & lock<br/>[Cell 8]"] --> I["Posting core ISI<br/>[Cell 9.1 header · 9.2 detil · 9.3 saldo · 9.4 info]"]
            I --> J{"Ada sisi core TM?"}
            J -- Ya --> K["Kirim ke core TM<br/>[Cell 10]"]
            J -- Tidak --> L["Jurnal via antrian<br/>[Cell 11]"]
            K --> L
            H -- gagal --> RB["Rollback<br/>status GAGAL"]
            K -- gagal --> RB
        end
        subgraph FE2["FE · Hasil (supervisor / operator)"]
            M(["BERHASIL + slip<br/>(jurnal suspense / tertunda = catatan)<br/>[Cell 12]"])
            XG(["GAGAL + alasan<br/>[Cell 12]"])
        end
        L --> M
        RB --> XG
    end

    G -- Approve --> H
    G -- Reject --> R(["DITOLAK — tanpa data di core ISI<br/>[Cell 12]"])
```

| Fase | FE | BE | Data yang terbentuk |
|---|---|---|---|
| ① Sebelum approve | Layar input operator: isi, simpan, lihat error / No. BDS & alasan override | [Cell 2](#cell-2)–[Cell 7](#cell-7): inquiry, validasi, kurs, override, simpan pending | Transaksi BDS status MENUNGGU_OTORISASI (**core ISI belum berubah**) |
| Otorisasi | Menu Otorisasi supervisor (service workflow): approve / reject | – | Reject → DITOLAK, selesai |
| ② Sesudah approve | Hasil: BERHASIL (slip) / GAGAL | [Cell 8](#cell-8)–[Cell 11](#cell-11): validasi ulang, posting, core TM, jurnal | TRANSAKSI, DETILTRANSAKSI, mutasi saldo, INFOTRANSAKSI, LISTOVERRIDE, (TRANSAKSIEXTINFO), JOURNAL |

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke | Obsidian |
|---|---|---|---|---|---|
| [0](#cell-0) | Cara membaca | Referensi | – | – | [[#Cell 0 · Cara membaca\|↗]] |
| [1](#cell-1) | Konstanta & parameter | Referensi (dipakai semua cell) | – | – | [[#Cell 1 · Konstanta & parameter\|↗]] |
| [2](#cell-2) | Model input | SIMPAN | request layar | [3](#cell-3) | [[#Cell 2 · Model input (request simpan)\|↗]] |
| [3](#cell-3) | Inquiry & klasifikasi sisi | SIMPAN | [2](#cell-2) | [4](#cell-4) (gagal → [12](#cell-12)) | [[#Cell 3 · Inquiry & klasifikasi sisi\|↗]] |
| [4](#cell-4) · [4.1](#cell-4-1) | Validasi simpan · aturan RCC | SIMPAN | [3](#cell-3) | [5](#cell-5) (gagal → [12](#cell-12)) | [[#Cell 4 · Validasi simpan\|↗]] |
| [5](#cell-5) | Valuta, kurs, ekuivalen, nominal IDR | SIMPAN | [4](#cell-4) | [6](#cell-6) (gagal → [12](#cell-12)) | [[#Cell 5 · Valuta, kurs, ekuivalen, nominal IDR\|↗]] |
| [6](#cell-6) | Alasan override | SIMPAN | [5](#cell-5) | [7](#cell-7) | [[#Cell 6 · Alasan override\|↗]] |
| [7](#cell-7) | Simpan transaksi BDS pending | SIMPAN | [6](#cell-6) | [8](#cell-8) (lewat service workflow) | [[#Cell 7 · Simpan transaksi BDS (menunggu otorisasi)\|↗]] |
| [8](#cell-8) | Approve: validasi ulang | APPROVE | [7](#cell-7) | [9](#cell-9) (gagal / reject → [12](#cell-12)) | [[#Cell 8 · Approve — validasi ulang\|↗]] |
| [9](#cell-9) · [9.1](#cell-9-1)–[9.4](#cell-9-4), contoh valas [9.2f](#cell-9-2f) | Posting core ISI | APPROVE | [8](#cell-8) | [10](#cell-10) bila ada sisi core TM, selain itu [11](#cell-11) | [[#Cell 9 · Posting core ISI\|↗]] |
| [10](#cell-10) | Kirim ke core TM | APPROVE | [9](#cell-9) | [11](#cell-11) (gagal → [12](#cell-12)) | [[#Cell 10 · Kirim ke core TM (hanya bila ada sisi core TM)\|↗]] |
| [11](#cell-11) | Jurnal via antrian | APPROVE | [9](#cell-9) / [10](#cell-10) | [12](#cell-12) | [[#Cell 11 · Jurnal via antrian\|↗]] |
| [12](#cell-12) | Hasil & error | HASIL | [3](#cell-3), [4](#cell-4), [5](#cell-5), [8](#cell-8), [10](#cell-10), [11](#cell-11) | – | [[#Cell 12 · Hasil & error\|↗]] |
| [13](#cell-13) | Matriks skenario | Referensi | – | – | [[#Cell 13 · Matriks skenario → data terbentuk\|↗]] |
| [14](#cell-14) | Keterlacakan aturan → sel → SQL | Referensi | – | – | [[#Cell 14 · Keterlacakan aturan → sel → SQL\|↗]] |

Peta skenario (dirinci di [Cell 13](#cell-13)):

| Kode | Debet | Kredit | Jenis sisi yang mungkin |
|---|---|---|---|
| DKU1 | Rekening | Rekening | REK_ISI / REK_TM × REK_ISI / REK_TM |
| DKU2 | Rekening | GL | REK_ISI / REK_TM × GL |
| DKU3 | GL | Rekening | GL × REK_ISI / REK_TM |
| DKU4 | GL | GL | GL × GL |

---

<a id="cell-1"></a>
### Cell 1 · Konstanta & parameter

> 🧭 Tahap: Referensi · Dipakai oleh semua cell

Nilai tetap dan parameter yang dibaca sekali per request. Nilai di komentar = nilai environment log.

```python
KODE_FORM          = "DKU"                 # parameter transaksi saat layar dibuka
KODE_JURNAL_DETIL  = "11"                  # parameter jurnal: 1 item per detil
CABANG_TM          = "888"                 # cabang rekening core TM
VALUTA_TM          = "IDR"                 # GL perantara core TM
JENIS_REK_BOLEH    = {"CA", "SAV", "RAB"}  # Giro, Tabungan, Rekening Perantara (K9)
DEVIASI_KURS_PCT   = param_global("MAX_DEV_KURS")      # persen (BCAS: 2) — IBANKCORE.PARAMETERGLOBAL; CURRENCY.DEVIASI_MAKSIMAL tidak dipakai

POD   = param_global("POD")                # tanggal proses -> TANGGAL_TRANSAKSI, JOURNAL_DATE
KVD   = param_global("KVD")                # valuta default (IDR)
GL_TM = global_gl_interface("TTP_TMCORE")  # 2172305 -> GL perantara 2172305-888-IDR "Kewajiban Antar Core"
GL_RAK= global_gl_interface("RAK_OTO")     # 2251001 -> item RAK jurnal lintas cabang
TM_URL= param_global("TMGTWURL")           # gateway core TM

class Status:                              # status transaksi BDS
    MENUNGGU_OTORISASI, DITOLAK, DIPROSES, BERHASIL, GAGAL = range(5)

# Kode & alasan override — mengikuti daftar kode override core ISI existing (kecuali teks 01 disingkat).
KODE_OVERRIDE = {
    "01" : "Perubahan kurs transaksi melebihi deviasi maksimal",   # disingkat dari existing (keputusan user)
    "02" : "User melebihi limit transaksi",
    "03a": "Status rekening tidak aktif",
    "03g": "Status rekening dormant",
    "03b": "Rekening di blokir",
    "03c": "Rekening tidak boleh didebet",
    "03d": "Rekening tidak boleh dikredit",
    "03e": "Status kelengkapan tidak lengkap (TBO)",
    "03f": "Rekening baru belum 30 hari",
    "04" : "Melebihi saldo minimum",
    "05a": "Melebihi batas maksimum debet rekening per hari",
    "05b": "Melebihi batas transaksi per hari",
    "06" : "Biaya tidak sama dengan parameter",
    "07" : "Rekening milik cabang lain",
}

# Kode override yang aktif (BE-K9), dibaca sekali per request. BCAS: "07" nonaktif.
OVERRIDE_AKTIF = {r.kode_override for r in sql("1.d_override_aktif")}

def override_aktif(kode):                  # dipakai sebagai syarat pertama setiap pengecekan override (Cell 6)
    return kode in OVERRIDE_AKTIF

class DaftarOverride:                      # penampung alasan override satu transaksi (dipakai Cell 6)
    def __init__(self):
        self.items = []                    # [(kode, alasan)]

    def tambah(self, kode):                # alasan = KODE_OVERRIDE[kode] (tidak dikarang)
        if kode not in [k for k, _ in self.items]:   # satu kode dicatat sekali
            self.items.append((kode, KODE_OVERRIDE[kode]))

    def list(self):
        return self.items
```

```sql
-- 1.a Parameter global & transaksi
SELECT kode_parameter, nilai_parameter FROM ibankcore.parameterglobal
WHERE  kode_parameter IN ('POD','KVD','NVD','TMGTWURL','MAX_DEV_KURS');   -- MAX_DEV_KURS: NILAI_PARAMETER (persen), lihat 00b bagian 5
SELECT * FROM ibankcore.parametertransaksiumum WHERE kode_transaksi = :kode_transaksi;   -- 'DKU' / 'DKU1'..'DKU4'

-- 1.b GL interface global
SELECT kode_interface, kode_account FROM ibankcore.globalglinterface
WHERE  kode_interface IN ('TTP_TMCORE','RAK_OTO');

-- 1.c Parameter jurnal kode 11
SELECT pj.id_parameter, pj.is_rak_diproses, pji.id_parameter_item
FROM   ibankcore.parameterjournal pj
JOIN   ibankcore.parameterjournalitem pji ON pji.id_parameter = pj.id_parameter
WHERE  pj.kode_journal = '11';

-- 1.d Kode override aktif (BE-K9). Kolom IS_AKTIF baru (⚠ DDL, lihat 00b_ddl_parameter_override.sql); NULL = aktif
SELECT kode_override, deskripsi FROM ibankcore.parameteroverride WHERE NVL(is_aktif, 'T') = 'T';
```

> Output: `POD = 2026-03-17`, `KVD = IDR`, `GL_TM = 2172305`, `GL_RAK = 2251001`, parameter jurnal 11 = ID 28 / item 85.
> Rujukan SQL: `02_parameter.sql`, `05_dku4_gl_gl_reference.sql` bagian 1.1 & 1.6.

---

<a id="cell-2"></a>
### Cell 2 · Model input (request simpan)

> 🧭 Tahap: SIMPAN · Dari: request layar · Lanjut: [Cell 3](#cell-3)

Data yang dikirim layar. **Hanya identitas & angka input yang dipercaya**; nama, jenis akun, cabang rekening,
produk, kurs tengah BI, ekuivalen, dan nominal IDR selalu **dimuat/dihitung ulang server** (BE-K7, BE4-18).

```python
@dataclass
class InputSisi:                 # data input sisi debet atau sisi kredit
    tipe: str                    # "REK" | "GL"   (ditentukan oleh jenis transaksi)
    nomor_rekening: str = None   # bila REK
    akun: str = None             # bila GL: kode akun
    cabang: str = None           # bila GL: cabang GL
    valuta: str = None           # bila GL: valuta GL (bila REK: dari master rekening)
    rcc: str = None              # bila GL: kode RC

@dataclass
class RequestDKU:
    jenis: int                   # 1..4
    debet: InputSisi
    kredit: InputSisi
    nomor_referensi: str
    valuta_transaksi: str        # harus = valuta sisi kredit (BE-11 / BR-09)
    nilai: Decimal               # nominal dalam valuta DEBET
    kurs: Decimal = None         # hanya IDR <-> Valas; default kurs tengah BI
    keterangan: str = ""
    # konteks dari sesi, bukan dari body request:
    user_input, terminal, cabang_user, nomor_karyawan, kode_departemen

TIPE_SISI = {                    # jenis -> (tipe debet, tipe kredit)
    1: ("REK", "REK"),
    2: ("REK", "GL"),
    3: ("GL",  "REK"),
    4: ("GL",  "GL"),
}

def kode_transaksi(req):
    return f"DKU{req.jenis}"     # kode simpan; kode form = "DKU"
```

> Output: objek `req` dengan `kode_transaksi ∈ {DKU1, DKU2, DKU3, DKU4}`.

---

<a id="cell-3"></a>
### Cell 3 · Inquiry & klasifikasi sisi

> 🧭 Tahap: SIMPAN · Dari: [Cell 2](#cell-2) · Lanjut: [Cell 4](#cell-4) · Gagal: [Cell 12](#cell-12)

Sisi debet dan sisi kredit masing-masing diklasifikasikan menjadi **satu dari tiga jenis sisi**. Klasifikasi ini menentukan seluruh cabang
if/else di sel berikutnya.

| Jenis sisi | Arti | Ciri |
|---|---|---|
| `GL` | GL account core ISI | sisi bertipe GL |
| `REK_ISI` | Rekening di core ISI | ada di `REKENINGTRANSAKSI` |
| `REK_TM` | Rekening di core TM (Tough Machine) | tidak ada di `REKENINGTRANSAKSI`, ditemukan via API core TM |

```python
def klasifikasi_sisi(inp, posisi):            # posisi = "D" | "K"
    if inp.tipe == "GL":
        g = sql("3.c_cek_gl", akun=inp.akun, cabang=inp.cabang, valuta=inp.valuta)
        if not g:
            tolak("BE-05" if posisi == "D" else "BE-06",
                  f"Data GLAccount untuk akun {inp.akun} cabang {inp.cabang} valuta {inp.valuta} tidak ditemukan")
        return Sisi(jenis="GL", posisi=posisi, norek=g.nomor_rekening, akun=g.kode_account,
                   cabang=g.kode_cabang, valuta=g.kode_valuta, nama=g.account_name,
                   jenis_akun=g.account_type, status=g.status_rekening,
                   rcc=inp.rcc)

    # sisi bertipe REK
    if len(inp.nomor_rekening) < 10:
        tolak("BR-01", "Nomor Rekening Harus 10 Digit")

    if sql("3.a_lokasi", norek=inp.nomor_rekening).ada:          # core ISI
        r = sql("3.b_info_rek_isi", norek=inp.nomor_rekening)
        if r.kode_jenis not in JENIS_REK_BOLEH:
            tolak("BR-02", "Jenis rekening tidak diperbolehkan untuk transaksi ini")
        return Sisi(jenis="REK_ISI", posisi=posisi, norek=r.nomor_rekening, nama=r.nama_rekening,
                   cabang=r.kode_cabang, valuta=r.kode_valuta, produk=r.kode_produk,
                   akun=r.akun_saldo_plus, flags=r, saldo_transaksi=r.saldo_transaksi)
    else:                                                          # coba core TM
        tm = api_core_tm.account_info(inp.nomor_rekening)         # info + saldo + status
        if tm is None:
            tolak("BR-01", "Rekening tidak ditemukan")
        nasabah = sql("3.d_nasabah_tm", nomor_nasabah=tm.nomor_nasabah)   # nasabah tetap di core ISI
        gl = sql("3.e_gl_perantara_tm")                              # 2172305-888-IDR
        return Sisi(jenis="REK_TM", posisi=posisi, norek=inp.nomor_rekening,
                   nama=nasabah.nama or tm.nama, cabang=CABANG_TM, valuta=tm.valuta,
                   flags=tm, saldo_efektif=tm.saldo_efektif,
                   gl_perantara=gl.nomor_rekening, akun=gl.kode_account)

tipe_d, tipe_k = TIPE_SISI[req.jenis]
assert req.debet.tipe == tipe_d and req.kredit.tipe == tipe_k, tolak("BE-01", "Jenis transaksi tidak valid")
D = klasifikasi_sisi(req.debet,  "D")
K = klasifikasi_sisi(req.kredit, "K")
ADA_TM   = "REK_TM" in (D.jenis, K.jenis)
BEDA_CAB = D.cabang != K.cabang
```

```sql
-- 3.a Lokasi rekening (0 baris = bukan core ISI -> cek core TM)
SELECT nomor_rekening FROM ibankcore.rekeningtransaksi WHERE nomor_rekening = :norek;

-- 3.b Info rekening core ISI (inquiry + data validasi + akun sisi)
SELECT rt.nomor_rekening, rt.nama_rekening, rt.kode_cabang, rt.kode_valuta, rt.kode_jenis, rt.status_rekening,
       rt.saldo, rl.saldo_transaksi, rl.kode_produk, rl.nomor_nasabah,
       rl.is_blokir, rl.is_blokir_debet, rl.is_blokir_kredit, rl.is_boleh_debet, rl.is_boleh_kredit,
       'F' is_freeze /* belum ada kolom freeze di core ISI: default 'F' */, NVL(rl.is_sedang_ditutup,'F') is_sedang_ditutup, NVL(rl.is_boleh_saldo_minus,'F') is_boleh_saldo_minus,
       rl.setoran_belum_otorisasi,
       rt.saldo - (NVL(rl.saldo_float,0)+NVL(rl.saldo_deposito,0)+NVL(rl.saldo_ditahan,0)
                   +NVL(p.saldo_minimum,0)+NVL(rl.saldo_tunggakan,0))                      saldo_efektif,
       rt.saldo - (NVL(rl.saldo_float,0)+NVL(rl.saldo_deposito,0)+NVL(rl.saldo_ditahan,0)) saldo_override,
       p.saldo_minimum, gi.kode_account                                                     akun_saldo_plus
FROM   ibankcore.rekeningtransaksi rt
JOIN   ibankcore.rekeningliabilitas rl ON rl.nomor_rekening = rt.nomor_rekening
LEFT   JOIN ibankcore.produk p         ON p.kode_produk = rl.kode_produk
LEFT   JOIN ibankcore.glinterface gi   ON gi.kode_produk = rl.kode_produk AND gi.kode_interface = 'Saldo_Plus'
WHERE  rt.nomor_rekening = :norek;
-- Flag blokir: IS_BLOKIR + IS_BLOKIR_DEBET / IS_BLOKIR_KREDIT (sesuai metadata). Varian _INTERNAL / _EKSTERNAL
-- (IS_BLOKIR_DEBET_INTERNAL, dst.) belum dipakai ⚠. IS_FREEZE tidak ada di core ISI (alias default 'F').

-- 3.c GL account (akun, cabang, valuta) + status (saldo GL tidak dibaca)
SELECT g.nomor_rekening, rt.kode_account, rt.kode_cabang, rt.kode_valuta, g.accountinstance_id,
       rt.status_rekening, acc.account_name, acc.account_type
FROM   ibankcore.glaccount g
JOIN   ibankcore.rekeningtransaksi rt ON rt.nomor_rekening = g.nomor_rekening     -- akun/cabang/valuta/status ada di REKENINGTRANSAKSI
JOIN   ibankcore.account acc          ON acc.account_code  = rt.kode_account
WHERE  rt.kode_account = :akun AND rt.kode_cabang = :cabang AND rt.kode_valuta = :valuta;

-- 3.d Nasabah rekening core TM (data nasabah tetap di core ISI)
SELECT nomor_nasabah, nama_nasabah FROM ibankcore.nasabah WHERE nomor_nasabah = :nomor_nasabah;

-- 3.e GL perantara core TM
SELECT g.nomor_rekening, rt.kode_account, rt.nama_rekening
FROM   ibankcore.globalglinterface gi
JOIN   ibankcore.rekeningtransaksi rt ON rt.kode_account = gi.kode_account AND rt.kode_cabang = '888' AND rt.kode_valuta = 'IDR'
JOIN   ibankcore.glaccount g          ON g.nomor_rekening = rt.nomor_rekening
WHERE  gi.kode_interface = 'TTP_TMCORE';
```

> Output: `D`, `K` (objek sisi), `ADA_TM`, `BEDA_CAB`.
> Contoh log: DKU1 `REK_ISI(0010016871, 001)` → `REK_ISI(0010018422, 001)`; DKU1 core TM `REK_TM(8880000001, 888)` →
> `REK_TM(8880000002, 888)`; DKU4 `GL(1110003-999-IDR)` → `GL(1110003-999-IDR)`.
> Rujukan SQL: `01_lookup.sql`, `03_validasi.sql` (V-TM, V-GL), `08_dku1_rek_rek_reference.sql` bagian 1.2–1.3 & 4.1.

---

<a id="cell-4"></a>
### Cell 4 · Validasi simpan

> 🧭 Tahap: SIMPAN · Dari: [Cell 3](#cell-3) · Lanjut: [Cell 5](#cell-5) · Gagal: [Cell 12](#cell-12) · Sub: [4.1](#cell-4-1)

Validasi dijalankan **per sisi** sesuai jenisnya, lalu validasi **lintas sisi** dan **data transaksi**.
Urutan pesan mengikuti urutan sel ini.

```python
def validasi_sisi_gl(L):
    if L.status == 3:
        tolak("BE-07", f"Rekening {L.norek} telah ditutup!")
    validasi_rcc(L)                                   # Cell 4.1
    # sisi GL tidak dicek saldonya (BE-K6)

def validasi_sisi_rek(L):                              # REK_ISI dan REK_TM
    f = L.flags
    if f.status_rekening == 3 or f.is_sedang_ditutup == "T":
        tolak("BR-03", f"Rekening {L.norek} telah ditutup! / Rekening dalam proses penutupan")
    if f.is_freeze == "T":
        tolak("BR-04", f"Rekening {L.norek} berstatus Freeze!")
    if L.posisi == "D":
        if f.is_blokir == "T" or f.is_blokir_debet == "T":            # termasuk blokir debet-kredit
            tolak("BR-10", "Rekening debet diblokir, transaksi tidak dapat diproses")   # BE-R-K1 / FE-K8 [Q-17]
        # cek saldo dilakukan di Cell 5 setelah nominal valuta rekening diketahui

for L in (D, K):
    if L.jenis == "GL":
        validasi_sisi_gl(L)
    else:
        validasi_sisi_rek(L)

# --- lintas sisi ---
if req.jenis == 4 and (D.akun, D.cabang, D.valuta) == (K.akun, K.cabang, K.valuta):
    tolak("BE-12", "PERINGATAN. GL debet dan GL kredit tidak boleh sama!")              # BE-K1
if req.jenis == 1:
    if D.norek == K.norek:
        tolak("BR-05", "Nomor rekening debet dan kredit tidak boleh sama!")
    if is_rtjh(D) and is_rtjh(K):                                                       # ⚠ penanda RTJH [Q-19]
        tolak("BR-06", "Sesama rekening RTJH tidak boleh transaksi pindah buku!")

# --- data transaksi ---
if not req.nomor_referensi:
    tolak("BE-13", "PERINGATAN. Nomor referensi belum diisi!")
if sql("4.b_ref_bds", ref=req.nomor_referensi, pod=POD) + sql("4.b_ref_core", ref=req.nomor_referensi, pod=POD) > 0:
    tolak("BE-14", "Nomor referensi sudah digunakan pada hari ini")
if req.nilai <= 0:
    tolak("BE-15", "PERINGATAN. Nilai transaksi harus lebih besar dari 0")
if not punya_akses_fungsi(req.user_input, "DKU"):
    tolak("BE-19", "Tidak memiliki akses")
for L in (D, K):
    if L.jenis == "GL" and not cabang_aktif_dan_diizinkan(L.cabang, req.user_input):
        tolak("BE-04", "Cabang tidak aktif / tidak memiliki akses")
```

<a id="cell-4-1"></a>
#### Cell 4.1 · Aturan RCC (hanya sisi GL)

> 🧭 Bagian dari [Cell 4](#cell-4) · dipanggil oleh `validasi_sisi_gl`

```python
def validasi_rcc(L):
    sisi = "Debet" if L.posisi == "D" else "Kredit"
    kode = "BE-08" if L.posisi == "D" else "BE-09"
    rcc  = (L.rcc or "").strip()
    if L.jenis_akun in ("X", "I"):
        if rcc == "":
            tolak(kode, f"Field Kode RCC {sisi} wajib diisi, minimal 0000/Default")
        if L.jenis_akun == "X" and cabang_wajib_rcc(L.cabang) and rcc == "0000":     # tipe PO, termasuk 999 [Q-04]
            tolak(kode, f"Field Kode RCC {sisi} tidak boleh diisi 0000 / Default")
        if rcc != "0000" and sql("4.a_rcc_ada", rc=rcc) == 0:
            tolak("BE-17", "Kode RCC tidak ditemukan")
    else:                                             # A / L / E
        if rcc not in ("", "0000"):
            tolak(kode, f"Field Kode RCC {sisi} harus kosong atau 0000/Default untuk jenis akun Aset/Liabilitas/Ekuitas")
        L.rcc = "0000"                                # disimpan sebagai 0000 (log: KODE_RC '0000')
```

> **[KEPUTUSAN] BE-K6 — Sisi GL tidak dicek saldonya** (berlaku saat simpan dan approve, semua jenis akun).
> Cek saldo hanya untuk sisi rekening debet ([Cell 5](#cell-5), [Cell 8](#cell-8)). Saldo rekening GL di `REKENINGTRANSAKSI`
> tidak dipelihara, sehingga tidak dibaca untuk keperluan apa pun (lihat juga BE-K8 di [Cell 9.2](#cell-9-2)).

```sql
-- 4.a RCC terdaftar
SELECT COUNT(*) FROM ibankcore.project WHERE project_no = :rc;

-- 4.a' Cabang wajib RCC (tipe PO)
SELECT tipe_cabang, status_aktif FROM ibankent.cabang WHERE kode_cabang = :kode_cabang;

-- 4.b Referensi unik per hari (core ISI; ditambah cek di tabel transaksi BDS status ≠ DITOLAK/GAGAL)
SELECT COUNT(*) FROM ibankcore.transaksi
WHERE  nomor_referensi = :ref AND tanggal_transaksi = :pod;

-- 4.c Cabang diizinkan untuk user
SELECT COUNT(*) FROM ibankent.cabang c
JOIN   ibankent.listcabangdiizinkan lc ON lc.kode_cabang = c.kode_cabang AND lc.id_user = :id_user
WHERE  c.kode_cabang = :kode_cabang AND c.status_aktif = 'T';
```

> Output: lolos atau error dengan kode aturan.
> Rujukan: FSD BE DKU4 bab 5.3–5.5, FSD BE DKU1–DKU3 bab 5.1; SQL `03_validasi.sql` (V-RCC, V-REF, V-STATUS).

---

<a id="cell-5"></a>
### Cell 5 · Valuta, kurs, ekuivalen, nominal IDR

> 🧭 Tahap: SIMPAN · Dari: [Cell 4](#cell-4) · Lanjut: [Cell 6](#cell-6) · Gagal: [Cell 12](#cell-12)

Menentukan **nilai mutasi & kurs per sisi** dan **nominal IDR** (untuk limit). `Vd` = valuta sisi debet,
`Vk` = valuta sisi kredit (sisi REK_TM selalu IDR).

```python
Vd, Vk = D.valuta, K.valuta

if req.valuta_transaksi != Vk:
    tolak("BE-11", "PERINGATAN. Valuta transaksi harus sama dengan valuta rekening/GL kredit")

if Vd == KVD and Vk == KVD:                           # IDR -> IDR
    kurs = 1
    D.nilai_mutasi, D.kurs = req.nilai, 1
    K.nilai_mutasi, K.kurs = req.nilai, 1
    nominal_idr = req.nilai

elif Vd == Vk:                                        # Valas X -> Valas X
    kurs = sql("5.a_kurs_tengah_bi", valuta=Vd)
    if kurs is None: tolak("BE-16", f"Kurs tengah BI {Vd} belum tersedia")
    D.nilai_mutasi, D.kurs = req.nilai, kurs
    K.nilai_mutasi, K.kurs = req.nilai, kurs
    nominal_idr = req.nilai * kurs

elif Vd == KVD:                                       # IDR -> Valas
    kt   = sql("5.a_kurs_tengah_bi", valuta=Vk)
    if kt is None: tolak("BE-16", f"Kurs tengah BI {Vk} belum tersedia")
    kurs = req.kurs or kt
    if kurs <= 0: tolak("BE-16", "Kurs transaksi wajib diisi")
    D.nilai_mutasi, D.kurs = req.nilai, 1
    K.nilai_mutasi, K.kurs = round_half_up(req.nilai / kurs, 2), kurs     # ⚠ pembulatan
    nominal_idr = req.nilai

elif Vk == KVD:                                       # Valas -> IDR
    kt   = sql("5.a_kurs_tengah_bi", valuta=Vd)
    if kt is None: tolak("BE-16", f"Kurs tengah BI {Vd} belum tersedia")
    kurs = req.kurs or kt
    if kurs <= 0: tolak("BE-16", "Kurs transaksi wajib diisi")
    D.nilai_mutasi, D.kurs = req.nilai, kurs
    K.nilai_mutasi, K.kurs = round_half_up(req.nilai * kurs, 2), 1
    nominal_idr = K.nilai_mutasi

else:                                                 # Valas X -> Valas Y
    tolak("BE-10", "PERINGATAN. Transaksi hanya dapat dilakukan untuk valuta yang sama atau dengan IDR")   # BR-08

for L in (D, K):
    L.ekuivalen_idr = L.nilai_mutasi * L.kurs         # -> DETILTRANSAKSI.NILAI_EKUIVALEN
nilai_ekuivalen = K.nilai_mutasi                      # nominal valuta kredit (data transaksi BDS)
deviasi = abs(kurs - kt) / kt * 100 if Vd != Vk else 0

# --- cek saldo sisi rekening debet (sisi GL tidak dicek, BE-K6) ---
if D.jenis in ("REK_ISI", "REK_TM"):
    boleh_minus = D.flags.kode_jenis == "RAB" and D.flags.is_boleh_saldo_minus == "T"   # FE-K7 / K10
    if not boleh_minus and D.nilai_mutasi - D.flags.saldo_efektif > Decimal("0.01"):
        if D.nilai_mutasi > D.flags.saldo_efektif + (D.flags.saldo_minimum or 0):
            tolak("BR-07", "Saldo tidak cukup!")
        # selisih masih dalam saldo minimum -> alasan override 04 (Cell 6)
```

```sql
-- 5.a Kurs tengah BI (langsung dari CURRENCY.KURS_TENGAH_BI; IDR = 1)
SELECT kurs_tengah_bi FROM ibankcore.currency WHERE currency_code = :valuta;   -- NULL / 0 => BE-16
```

> Output (contoh FSD BE DKU4 bab 5.2):
>
> | Kombinasi | Nilai input | Kurs | D.nilai_mutasi / kurs | K.nilai_mutasi / kurs | Nominal IDR |
> |---|---|---|---|---|---|
> | IDR → IDR | 1.000.000 | 1 | 1.000.000 / 1 | 1.000.000 / 1 | 1.000.000 |
> | USD → USD | 5.000 | 16.500 (tengah BI) | 5.000 / 16.500 | 5.000 / 16.500 | 82.500.000 |
> | IDR → USD | 1.650.000 | 16.500 | 1.650.000 / 1 | 100 / 16.500 | 1.650.000 |
> | USD → IDR | 100 | 16.500 | 100 / 16.500 | 1.650.000 / 1 | 1.650.000 |
>
> Kurs tengah BI dari `CURRENCY.KURS_TENGAH_BI` (menjawab Q-13 sebagian); jurnal IDR↔Valas menunggu lampiran BRD [Q-07].

---

<a id="cell-6"></a>
### Cell 6 · Alasan override

> 🧭 Tahap: SIMPAN · Dari: [Cell 5](#cell-5) · Lanjut: [Cell 7](#cell-7)

Override **tidak memblokir simpan**; alasannya disimpan dan disetujui supervisor saat otorisasi.

```python
ovr = DaftarOverride()
# Setiap pengecekan diawali override_aktif(kode) (BE-K9): kode yang dinonaktifkan di PARAMETEROVERRIDE.IS_AKTIF
# tidak dicek sama sekali. BCAS: "07" nonaktif.

# --- berlaku semua kode ---
if override_aktif("01") and Vd != Vk and deviasi > DEVIASI_KURS_PCT:          # tepat = batas tidak override (BE4-20)
    ovr.tambah("01")
if override_aktif("02") and nominal_idr > limit_transaksi(req.user_input, jenis_limit="ND"):
    ovr.tambah("02")

# --- per sisi rekening liabilitas (untuk GL tidak punya logik untuk override jadi diabaikan) ---
for L in (D, K):
    if L.jenis == "GL":
        continue
    f = L.flags
    if override_aktif("03g") and f.status_rekening == 2:
        ovr.tambah("03g")
    if override_aktif("07") and f.kode_cabang_rekening != req.cabang_user:   # BCAS: nonaktif. REK_TM: cabang 888 [Q-10]
        ovr.tambah("07")

    if L.posisi == "D":
        if override_aktif("03a") and f.status_rekening == 7:
            ovr.tambah("03a")
        if override_aktif("03c") and f.is_boleh_debet != "T":
            ovr.tambah("03c")
        if override_aktif("04") and L.nilai_mutasi > f.saldo_efektif:     # lolos BR-07 => dalam saldo minimum
            ovr.tambah("04")
        if L.jenis == "REK_ISI" and (override_aktif("05a") or override_aktif("05b")):
            c = sql("6.a_counter_harian", norek=L.norek)
            if override_aktif("05a") and c.limit_nilai is not None and c.nilai + L.nilai_mutasi > c.limit_nilai:
                ovr.tambah("05a")
            if override_aktif("05b") and c.limit_jumlah is not None and c.jumlah + 1 > c.limit_jumlah:
                ovr.tambah("05b")
        # blokir sisi debet sudah ditolak di Cell 4 (BR-10)
    else:  # posisi K
        if override_aktif("03b") and f.is_blokir == "T":                # blokir sisi kredit (debet ditolak BR-10)
            ovr.tambah("03b")
        if override_aktif("03d") and f.is_boleh_kredit != "T":
            ovr.tambah("03d")
# Kode 03e (kelengkapan TBO), 03f (rekening baru < 30 hari), 06 (biaya): tidak dicek, sama dengan existing DKU.
```

```sql
-- 6.a Counter & limit debet harian (rekening debet core ISI)
SELECT NVL(c.jumlah_transaksi,0) jumlah, NVL(c.nilai_transaksi,0) nilai,
       k.nilai_transaksi limit_nilai, k.jumlah_transaksi limit_jumlah      -- kolom limit KETENTUAN: NILAI_TRANSAKSI / JUMLAH_TRANSAKSI
FROM   ibankcore.rekeningliabilitas rl
LEFT   JOIN ibankcore.ketentuan k ON k.kode_produk = rl.kode_produk AND k.periode = 'H'
                                 AND k.kode_limit = 'TD' AND k.jenis_limitasi = 'Mx'
LEFT   JOIN ibankcore.countertransaksirekening c ON c.nomor_rekening = rl.nomor_rekening
                                 AND c.periode = 'H' AND c.kode_limit = 'TD'
WHERE  rl.nomor_rekening = :norek;

-- 6.b Limit transaksi user (override 02)
SELECT lt.nilai_limit FROM ibankent.limittransaksi lt WHERE lt.id_user = :id_user AND lt.jenis_limit = 'ND';
```

> **[KEPUTUSAN] BE-K9 — Override dapat diaktifkan / dinonaktifkan per kode** lewat `PARAMETEROVERRIDE.IS_AKTIF`.
> Di BCAS kode **07 (Rekening milik cabang lain) nonaktif**; pengecekan tetap ditulis agar bisa diaktifkan kembali
> tanpa perubahan kode (cukup `IS_AKTIF = 'T'`). Pengecekan aktif ditulis eksplisit di setiap kondisi lewat
> `override_aktif(kode)`; definisi `override_aktif` & `DaftarOverride`: [Cell 1](#cell-1).

> Output: `ovr` = daftar (kode, alasan); kosong bila tidak ada.
> Kemungkinan per kode: DKU4 → 01, 02 · DKU1 → semua · DKU2 → 01, 02, sisi debet · DKU3 → 01, 02, sisi kredit.
> Rujukan: FSD BE DKU1–DKU3 bab 6, FSD BE DKU4 bab 6.1; SQL `03_validasi.sql` (V-STATUS, V-LIMIT, V-HARIAN).

---

<a id="cell-7"></a>
### Cell 7 · Simpan transaksi BDS (menunggu otorisasi)

> 🧭 Tahap: SIMPAN · Dari: [Cell 6](#cell-6) · Lanjut: [Cell 8](#cell-8) (lewat service workflow)

Tidak ada tulisan ke core ISI pada tahap ini (tanpa INBOX). Data disimpan di penyimpanan BDS dan diteruskan ke
service workflow otorisasi [Q-15].

```python
trx = TransaksiBDS(
    no_bds        = generate_no_bds(),
    kode          = kode_transaksi(req),
    tanggal_proses= POD, waktu_input = now(),
    cabang        = req.cabang_user, user_input = req.user_input, terminal = req.terminal,
    nomor_karyawan= req.nomor_karyawan, kode_departemen = req.kode_departemen,
    debet         = snapshot(D), kredit = snapshot(K),       # termasuk jenis sisi, flag status saat simpan
    nomor_referensi = req.nomor_referensi, valuta_transaksi = Vk,
    nilai = req.nilai, kurs = kurs, kurs_tengah_bi = kt if Vd != Vk else None, deviasi = deviasi,
    nilai_ekuivalen = nilai_ekuivalen, nominal_idr = nominal_idr,
    keterangan = req.keterangan or ptu(kode_transaksi(req)).keterangan_default,
    override = ovr.list(), status = Status.MENUNGGU_OTORISASI,
)
simpan_bds(trx)
workflow.ajukan_otorisasi(trx.no_bds)
return {"no_bds": trx.no_bds, "status": "TERSIMPAN", "override": ovr.list()}
```

> Output: 1 baris transaksi BDS status MENUNGGU_OTORISASI + daftar override. Struktur data: FSD BE DKU4 bab 4,
> FSD BE DKU1–DKU3 bab 4.

---

<a id="cell-8"></a>
### Cell 8 · Approve — validasi ulang

> 🧭 Tahap: APPROVE · Dari: [Cell 7](#cell-7) · Lanjut: [Cell 9](#cell-9) · Gagal / reject: [Cell 12](#cell-12)

Dijalankan oleh service workflow saat supervisor menekan Approve. Reject cukup mengubah status BDS menjadi DITOLAK
(tanpa data di core ISI).

```python
def approve(no_bds, spv):
    trx = lock_bds(no_bds)                                      # SELECT ... FOR UPDATE di penyimpanan BDS
    if trx.status != Status.MENUNGGU_OTORISASI:
        raise Error("Transaksi sudah diproses")
    if spv.user == trx.user_input:
        raise Error("Tidak dapat mengotorisasi transaksi sendiri")
    if not (spv.peran_otorisator and spv.akses_cabang(trx.cabang)):
        raise Error("Tidak berhak")
    if trx.override and limit_override(spv) < trx.nominal_idr:
        raise Error("Limit override tidak mencukupi")
    # error di atas: transaksi tetap MENUNGGU_OTORISASI

    db.begin()                                                  # transaksi DB core ISI
    try:
        rek_isi = sorted(L.norek for L in (trx.debet, trx.kredit) if L.jenis == "REK_ISI")
        if rek_isi:
            sql("8.a_lock_rek", daftar=rek_isi)                 # urut nomor rekening, NOWAIT
        for L in (trx.debet, trx.kredit):
            if L.jenis == "GL":
                g = sql("3.c_cek_gl", akun=L.akun, cabang=L.cabang, valuta=L.valuta)
                if not g or g.status_rekening == 3:
                    gagal(f"GL {L.norek} tidak tersedia / telah ditutup")
            elif L.jenis == "REK_ISI":
                r = sql("8.b_validasi_posting", norek=L.norek)
                if r.status_rekening == 3 or r.is_sedang_ditutup == "T":
                    gagal(f"Rekening {L.norek} telah ditutup")
                if L.posisi == "D":
                    if r.is_blokir == "T":
                        gagal("Rekening sedang diblokir!")
                    if r.is_boleh_saldo_minus == "F" and L.nilai_mutasi > r.saldo_override:
                        gagal("Saldo override tidak cukup")
                L.saldo_transaksi = r.saldo_transaksi           # dipakai SALDO_AWAL detil
            else:  # REK_TM: status & saldo diperiksa ulang via API core TM
                tm = api_core_tm.account_info(L.norek)
                if tm.tutup or (L.posisi == "D" and (tm.blokir or tm.saldo_efektif < L.nilai_mutasi)):
                    gagal(f"Rekening core TM {L.norek} tidak valid")
        if sql("4.b_ref_core", ref=trx.nomor_referensi, pod=trx.tanggal_proses) > 0:
            gagal("Nomor referensi sudah digunakan pada hari ini")       # BE-14 ulang
        set_status_bds(trx, Status.DIPROSES, user_otorisasi=spv.user, waktu_otorisasi=now())
        posting(trx, spv)                                       # Cell 9 -> 10 -> 11
    except Gagal as e:
        db.rollback(); set_status_bds(trx, Status.GAGAL, pesan=str(e)); return
```

```sql
-- 8.a Lock rekening core ISI (urut nomor rekening untuk mencegah deadlock)
SELECT nomor_rekening, saldo, status_rekening FROM ibankcore.rekeningtransaksi
WHERE  nomor_rekening IN (:rek_1, :rek_2) AND jenis_rekening_transaksi <> 'G'
ORDER  BY nomor_rekening
FOR UPDATE NOWAIT;

-- 8.b Validasi posting rekening core ISI
SELECT rt.nomor_rekening, rt.status_rekening, rl.is_blokir, NVL(rl.is_sedang_ditutup,'F') is_sedang_ditutup,
       NVL(rl.is_boleh_saldo_minus,'F') is_boleh_saldo_minus,
       rt.saldo - (NVL(rl.saldo_float,0)+NVL(rl.saldo_deposito,0)+NVL(rl.saldo_ditahan,0)) saldo_override,
       rl.saldo_transaksi
FROM   ibankcore.rekeningtransaksi rt JOIN ibankcore.rekeningliabilitas rl ON rl.nomor_rekening = rt.nomor_rekening
WHERE  rt.nomor_rekening = :norek;
```

> Output: transaksi BDS status DIPROSES, koneksi DB core ISI terbuka dengan rekening ter-lock.
> Tabel BRD saldo × status: hanya "saldo cukup & bukan tutup" yang diproses.
> Rujukan: FSD BE DKU4 bab 7, FSD BE DKU1–DKU3 bab 7; SQL `08_dku1_rek_rek_reference.sql` bagian 3.1–3.2.

---

<a id="cell-9"></a>
### Cell 9 · Posting core ISI

> 🧭 Tahap: APPROVE · Dari: [Cell 8](#cell-8) · Sub: [9.1](#cell-9-1) → [9.2](#cell-9-2) → [9.3](#cell-9-3) → [9.4](#cell-9-4) · Lanjut: [Cell 10](#cell-10) bila ada sisi core TM, selain itu [Cell 11](#cell-11)

> Kandidat implementasi generik: posting cukup mengisi tabel staging (`STG_TRANSAKSI` / `STG_DETILTRANSAKSI`, jenis sisi
> FUND_ISI, FUND_TM, GL, …) lalu SP `GENERATE_TRANSAKSI` membentuk baris di cell ini — lihat `KONSEP_STAGING_TRANSAKSI.md` (draf).

Semua baris dibentuk **sekaligus dengan nilai akhir** (status otorisasi 1). INSERT dan UPDATE ke tabel yang sama
digabung menjadi satu INSERT. Mutasi saldo selalu **relatif** (`± nominal`).

<a id="cell-9-1"></a>
#### Cell 9.1 · Batch, ID, header TRANSAKSI

> 🧭 Bagian dari [Cell 9](#cell-9) · Lanjut: [9.2](#cell-9-2)

```python
id_batch = sql("9.1a_batch", user=trx.user_input, tag=ptu(trx.kode).tag_batch,
               pod=trx.tanggal_proses, cabang=trx.cabang) or buat_batch_baru()     # 9.1b
id_trx   = nextval("SEQ_TRANSAKSI")
D.id_detil, K.id_detil = nextval("SEQ_DETILTRANSAKSI"), nextval("SEQ_DETILTRANSAKSI")
nomor_seri = lpad(lower(hex((id_trx * 0x4ABCDEF1) % 0x8000000)), 8, "0")
user_override = spv.user if trx.override else None
is_send_ext   = "T" if ADA_TM else None
sql("9.1c_insert_transaksi", ...)
```

```sql
-- 9.1a Batch user (per user + tag PTU + POD + cabang, jenis 'C')
SELECT id_batch_transaksi FROM ibankcore.batchtransaksi
WHERE  tag_batch = :tag AND user_pembuat = :user_input AND kode_cabang = :cabang_user AND tanggal_buat = :pod;

-- 9.1b Batch baru (bila 9.1a kosong): nomor '<tag>.<yyyy>.<hari ke-n>.<counter>.0'
UPDATE ibankcore.counterharian SET nilai_counter = nilai_counter + 1 WHERE kode_counter = 'BATCH';
INSERT INTO ibankcore.batchtransaksi (ID_BATCH_TRANSAKSI, NOMOR_BATCH, STATUS_BATCH, TANGGAL_BUAT, USER_PEMBUAT,
  TERMINAL_PEMBUAT, TEMP_TOTAL_DEBET, TEMP_TOTAL_KREDIT, TAG_BATCH, IS_AUTOSELECT, KODE_CABANG, JENIS_BATCH, COUNTER_TRANSAKSI)
VALUES (:id_batch, :nomor_batch, 'O', :pod, :user_input, :ip_input, 0, 0, :tag, 'F', :cabang_user, 'C', 0);

-- 9.1c TRANSAKSI
INSERT INTO ibankcore.transaksi (
  ID_TRANSAKSI, KODE_TRANSAKSI, TANGGAL_TRANSAKSI, TANGGAL_INPUT, JAM_INPUT, NOMOR_REFERENSI, JENIS_APLIKASI,
  KETERANGAN, USER_INPUT, TERMINAL_INPUT, NOMOR_KARYAWAN, KODE_DEPARTEMEN, KODE_CABANG_TRANSAKSI,
  ID_BATCH_TRANSAKSI, KODE_VALUTA_TRANSAKSI, NILAI_TRANSAKSI, KURS_MANUAL, NILAI_EKUIVALEN, BIAYA,
  USER_OVERIDE, TERMINAL_OVERIDE, STATUS_OTORISASI, USER_OTORISASI, TERMINAL_OTORISASI, TANGGAL_OTORISASI,
  JAM_OTORISASI, IS_SUDAH_DIJURNAL, JOURNAL_NO, ID_BLOK_JURNAL /* NULL: tanpa JOURNALBLOCK */, NOMOR_SERI, IS_SEND_EKSTERNAL)
VALUES (
  :id_transaksi, :kode_transaksi, :pod, TRUNC(:jam_input), :jam_input, :nomor_referensi, 'A',
  :keterangan, :user_input, :ip_input, :nomor_karyawan, :kode_departemen, :cabang_user,
  :id_batch, :valuta_transaksi, :nilai, NVL(:kurs,1), NULL /* existing tidak diisi */, 0,
  :user_override, CASE WHEN :user_override IS NOT NULL THEN :ip_spv END, 1, :user_spv, :ip_spv, TRUNC(:now),
  :now, 'F', NULL, NULL, :nomor_seri, :is_send_ext /* 'T' bila ada sisi core TM */);
```

<a id="cell-9-2"></a>
#### Cell 9.2 · Detil per sisi

> 🧭 Bagian dari [Cell 9](#cell-9) · Dari: [9.1](#cell-9-1) · Lanjut: [9.4](#cell-9-4) (memanggil [9.3](#cell-9-3) untuk sisi REK_ISI)

Satu INSERT `DETILTRANSAKSI` per sisi; isi kolom ditentukan jenis sisi.

```python
valuta_rak = valuta_rak_untuk(D, K)          # lihat tabel di bawah
for L in (D, K):
    ref_detil = None if L.posisi == "D" else trx.nomor_referensi      # perilaku existing (BE-R-K3)
    mutasi    = "D" if L.posisi == "D" else "C"

    if L.jenis == "REK_ISI":
        sql("9.2a_detil_rek_isi", L, mutasi, ref_detil, valuta_rak)  # jenis 'L', saldo awal/akhir = saldo transaksi
        sql("9.2b_transaksiliabilitas", id_detil=L.id_detil)          # parent
        sql("9.2b_dtransaksicounter", id_detil=L.id_detil)            # child
        mutasi_saldo(L)                                             # Cell 9.3 (9.3a / 9.3b)
        if L.posisi == "D":
            sql("9.3c_counter_harian", L)                     # Cell 9.3

    elif L.jenis == "GL":
        sql("9.2c_detil_gl", L, mutasi, ref_detil, valuta_rak)       # RC = RCC, saldo awal / akhir NULL

    elif L.jenis == "REK_TM":
        sql("9.2d_detil_tm", L, mutasi, ref_detil, valuta_rak)       # GL perantara 888, jenis 'X'
        sql("9.2e_detil_ext", L)                                     # nomor & nama rekening core TM
        # tanpa TRANSAKSILIABILITAS/DTRANSAKSICOUNTER, tanpa mutasi saldo & counter di core ISI

def valuta_rak_untuk(D, K):
    if D.cabang == K.cabang:
        return None                                   # log DKU1/DKU4 sama cabang: NULL
    if D.valuta == K.valuta:
        return K.valuta                               # log DKU2/DKU3 lintas cabang: 'IDR' di kedua sisi
    return D.valuta if D.valuta != KVD else K.valuta  # beda cabang & beda valuta: valuta non-default (kedua sisi)

def kode_kurs_untuk(L, D, K):
    return None if D.valuta == K.valuta else ("TT" if L.valuta != KVD else None)   # hanya sisi valas pada transaksi beda valuta
```

> **[KEPUTUSAN] BE-K8 — SALDO_AWAL / SALDO_AKHIR sisi GL & sisi core TM = NULL.** Saldo tidak diambil hanya untuk
> mengisi kolom ini bila menambah langkah; saldo rekening GL di `REKENINGTRANSAKSI` juga tidak dipelihara.
> Sisi rekening core ISI tetap mengisi dari `SALDO_TRANSAKSI` karena terbaca dalam INSERT…SELECT yang sama.
> Berbeda dengan golden data existing (log: saldo GL) — ⚠ pastikan kolom boleh NULL (bila NOT NULL: isi 0).

Kolom yang berbeda per jenis sisi:

| Kolom DETILTRANSAKSI | REK_ISI | GL | REK_TM |
|---|---|---|---|
| NOMOR_REKENING | nomor rekening | `<akun>-<cabang>-<valuta>` | GL perantara `2172305-888-IDR` |
| KODE_ACCOUNT | GLINTERFACE produk `Saldo_Plus` | akun GL | 2172305 (`TTP_TMCORE`) |
| KODE_CABANG / KODE_VALUTA | cabang & valuta rekening | cabang & valuta GL | 888 / IDR |
| SALDO_AWAL / SALDO_AKHIR | SALDO_TRANSAKSI sebelum / sesudah (±n), dibaca dalam INSERT…SELECT yang sama | NULL (saldo GL tidak dibaca) | NULL (saldo GL perantara tidak dibaca) |
| KODE_RC | NULL | RCC (`0000` default) | NULL |
| JENIS_DETIL_TRANSAKSI | `L` | NULL | `X` |
| ID_PARAMETER_TRANSAKSI / JENIS_TRANSAKSI_LIABILITAS | `10` / `C` | NULL | NULL |
| KODE_PRODUK / KODE_POSTING | produk / 0 (D), 2 (C) | NULL | NULL |
| Subtipe | 1 baris `TRANSAKSILIABILITAS` (parent) + 1 baris `DTRANSAKSICOUNTER` (child) | – | 1 baris `DETILTRANSAKSIEXT` |
| Semua sisi | `KODE_JURNAL '11'`, `NILAI_MUTASI` = nilai valuta sisi, `NILAI_KURS_MANUAL` = kurs sisi, `NILAI_EKUIVALEN` = nilai × kurs, `FLAG_PROSES 'F'`, `SEQUENCE 1`, `TANGGAL_TRANSAKSI` = POD |||

```sql
-- 9.2a Sisi rekening core ISI (D: saldo_transaksi - :nilai_sisi, kode posting 0; C: + :nilai_sisi, kode posting 2)
INSERT INTO ibankcore.detiltransaksi (ID_DETIL_TRANSAKSI, ID_TRANSAKSI, TANGGAL_TRANSAKSI, JENIS_MUTASI, NOMOR_REKENING,
  KODE_ACCOUNT, KODE_CABANG, KODE_VALUTA, KODE_VALUTA_RAK, KODE_JURNAL, NILAI_MUTASI, NILAI_KURS_MANUAL,
  NILAI_EKUIVALEN, SALDO_AWAL, SALDO_AKHIR, KETERANGAN, NOMOR_REFERENSI, KODE_KURS, KODE_RC, FLAG_PROSES,
  SEQUENCE, JENIS_DETIL_TRANSAKSI, ID_PARAMETER_TRANSAKSI, JENIS_TRANSAKSI_LIABILITAS, KODE_PRODUK, KODE_POSTING)
SELECT :id_detil, :id_transaksi, :pod, :mutasi, rt.nomor_rekening,
       gi.kode_account, rt.kode_cabang, rt.kode_valuta, :valuta_rak, '11', :nilai_sisi, :kurs_sisi,
       :nilai_sisi * :kurs_sisi, rl.saldo_transaksi,
       rl.saldo_transaksi + CASE :mutasi WHEN 'D' THEN -:nilai_sisi ELSE :nilai_sisi END,
       :keterangan, :ref_detil, :kode_kurs, NULL, 'F',
       1, 'L', '10', 'C', rl.kode_produk, CASE :mutasi WHEN 'D' THEN 0 ELSE 2 END
FROM   ibankcore.rekeningtransaksi rt
JOIN   ibankcore.rekeningliabilitas rl ON rl.nomor_rekening = rt.nomor_rekening
JOIN   ibankcore.glinterface gi        ON gi.kode_produk = rl.kode_produk AND gi.kode_interface = 'Saldo_Plus'
WHERE  rt.nomor_rekening = :norek;

-- 9.2b Subtipe sisi rekening
INSERT INTO ibankcore.transaksiliabilitas (ID_DETIL_TRANSAKSI) VALUES (:id_detil);                                   -- parent
INSERT INTO ibankcore.dtransaksicounter (ID_DETIL_TRANSAKSI, JENIS_TRANSAKSI_COUNTER) VALUES (:id_detil, NULL);

-- 9.2c Sisi GL
INSERT INTO ibankcore.detiltransaksi (ID_DETIL_TRANSAKSI, ID_TRANSAKSI, TANGGAL_TRANSAKSI, JENIS_MUTASI, NOMOR_REKENING,
  KODE_ACCOUNT, KODE_CABANG, KODE_VALUTA, KODE_VALUTA_RAK, KODE_JURNAL, NILAI_MUTASI, NILAI_KURS_MANUAL,
  NILAI_EKUIVALEN, SALDO_AWAL, SALDO_AKHIR, KETERANGAN, NOMOR_REFERENSI, KODE_KURS, KODE_RC, FLAG_PROSES, SEQUENCE)
VALUES (:id_detil, :id_transaksi, :pod, :mutasi, :norek_gl,
  :akun, :cabang, :valuta_sisi, :valuta_rak, '11', :nilai_sisi, :kurs_sisi,
  :nilai_sisi * :kurs_sisi, NULL, NULL /* saldo GL tidak dibaca */, :keterangan, :ref_detil, :kode_kurs, :rcc, 'F', 1);

-- 9.2d Sisi rekening core TM -> GL perantara
INSERT INTO ibankcore.detiltransaksi (ID_DETIL_TRANSAKSI, ID_TRANSAKSI, TANGGAL_TRANSAKSI, JENIS_MUTASI, NOMOR_REKENING,
  KODE_ACCOUNT, KODE_CABANG, KODE_VALUTA, KODE_VALUTA_RAK, KODE_JURNAL, NILAI_MUTASI, NILAI_KURS_MANUAL,
  NILAI_EKUIVALEN, SALDO_AWAL, SALDO_AKHIR, KETERANGAN, NOMOR_REFERENSI, KODE_KURS, KODE_RC, FLAG_PROSES,
  SEQUENCE, JENIS_DETIL_TRANSAKSI)
SELECT :id_detil, :id_transaksi, :pod, :mutasi, g.nomor_rekening,
       rt.kode_account, '888', 'IDR', :valuta_rak, '11', :nilai_sisi, 1,
       :nilai_sisi, NULL, NULL /* saldo GL perantara tidak dibaca */, :keterangan, :ref_detil, NULL, NULL, 'F',
       1, 'X'
FROM   ibankcore.globalglinterface gi
JOIN   ibankcore.rekeningtransaksi rt ON rt.kode_account = gi.kode_account AND rt.kode_cabang = '888' AND rt.kode_valuta = 'IDR'
JOIN   ibankcore.glaccount g          ON g.nomor_rekening = rt.nomor_rekening
WHERE  gi.kode_interface = 'TTP_TMCORE';

-- 9.2e Detil eksternal sisi core TM
INSERT INTO ibankcore.detiltransaksiext (ID_DETIL_TRANSAKSI, NOMOR_REKENING_EXT, NAMA_REKENING_EXT, KODE_SISTEM_EXT)
VALUES (:id_detil, :norek_tm, :nama_tm, 'TM');
```

> Catatan: file SQL reference per kode (05/08/09/10) memakai satu bind `:nilai` / `:kurs` karena golden data IDR→IDR.
> Untuk valas, `:nilai_sisi` / `:kurs_sisi` diambil dari [Cell 5](#cell-5) (`L.nilai_mutasi`, `L.kurs`); contoh lengkap di [Cell 9.2f](#cell-9-2f).

<a id="cell-9-2f"></a>
#### Cell 9.2f · Contoh DETILTRANSAKSI rekening valas

> 🧭 Bagian dari [Cell 9.2](#cell-9-2) · nilai per sisi dari [Cell 5](#cell-5) · mutasi saldo di [Cell 9.3](#cell-9-3)

Aturan kolom valas per sisi (sama dengan perilaku existing core ISI untuk transaksi pair):

| Kolom | Aturan |
|---|---|
| `KODE_ACCOUNT` | Sisi rekening: `GLINTERFACE` produk rekening, interface `Saldo_Plus` (produk valas punya akun sendiri). Sisi GL: akun GL yang dipilih (`GLACCOUNT` dicari per akun + cabang + valuta, akunnya sama untuk IDR maupun valas). Sisi core TM: `TTP_TMCORE` |
| `KODE_VALUTA` | Valuta rekening / GL sisi itu (sisi core TM selalu IDR) |
| `NILAI_MUTASI` | Nilai dalam **valuta sisi**: `L.nilai_mutasi` dari [Cell 5](#cell-5) (IDR→Valas: kredit = nilai ÷ kurs; Valas→IDR: kredit = nilai × kurs) |
| `NILAI_KURS_MANUAL` | Sisi IDR = 1; sisi valas = kurs transaksi (Valas X→X = kurs tengah BI) |
| `NILAI_EKUIVALEN` | `NILAI_MUTASI × NILAI_KURS_MANUAL` (selalu IDR) |
| `KODE_KURS` | Valuta kedua sisi sama → NULL di kedua sisi. Beda valuta → `'TT'` **hanya di sisi valas**, sisi IDR NULL (`kode_kurs_untuk`) |
| `KODE_VALUTA_RAK` | Cabang sama → NULL. Cabang beda & valuta sama → valuta itu. Cabang beda & valuta beda → **valuta non-IDR** di kedua sisi (`valuta_rak_untuk`) |
| Mutasi saldo & counter debet harian | Memakai `NILAI_MUTASI` dalam **valuta rekening** (bukan ekuivalen IDR) — [Cell 9.3](#cell-9-3) |

Contoh (kurs 16.500, IDR = KVD):

**A. DKU1 rekening IDR (cabang 001) → rekening USD (cabang 002)**, nilai input 1.650.000, kurs 16.500

| Kolom | Sisi debet (rek IDR) | Sisi kredit (rek USD) |
|---|---|---|
| JENIS_MUTASI | D | C |
| NOMOR_REKENING | nomor rekening IDR | nomor rekening USD |
| KODE_ACCOUNT | `GLINTERFACE(produk rek IDR, 'Saldo_Plus')` | `GLINTERFACE(produk rek USD, 'Saldo_Plus')` |
| KODE_CABANG / KODE_VALUTA | 001 / IDR | 002 / USD |
| NILAI_MUTASI | 1.650.000,00 | 100,00 |
| NILAI_KURS_MANUAL | 1 | 16.500 |
| NILAI_EKUIVALEN | 1.650.000,00 | 1.650.000,00 |
| KODE_KURS | NULL | `TT` |
| KODE_VALUTA_RAK | USD | USD |
| SALDO_AWAL → SALDO_AKHIR | saldo transaksi − 1.650.000 | saldo transaksi + 100 |
| KODE_POSTING / JENIS_DETIL | 0 / L | 2 / L |

**B. DKU2 rekening USD → GL USD, cabang sama**, nilai input 100, kurs tengah BI 16.500

| Kolom | Sisi debet (rek USD) | Sisi kredit (GL USD) |
|---|---|---|
| NOMOR_REKENING | nomor rekening | `<akun>-<cabang>-USD` |
| KODE_ACCOUNT | `GLINTERFACE(produk rek USD, 'Saldo_Plus')` | akun GL kredit |
| KODE_VALUTA | USD | USD |
| NILAI_MUTASI | 100,00 | 100,00 |
| NILAI_KURS_MANUAL | 16.500 | 16.500 |
| NILAI_EKUIVALEN | 1.650.000,00 | 1.650.000,00 |
| KODE_KURS | NULL | NULL |
| KODE_VALUTA_RAK | NULL | NULL |
| SALDO_AWAL → SALDO_AKHIR | saldo transaksi − 100 | NULL / NULL (BE-K8) |
| KODE_RC | NULL | RCC (`0000` default) |

**C. DKU3 GL USD → rekening IDR, cabang sama**, nilai input 100, kurs 16.500

| Kolom | Sisi debet (GL USD) | Sisi kredit (rek IDR) |
|---|---|---|
| NOMOR_REKENING | `<akun>-<cabang>-USD` | nomor rekening |
| KODE_ACCOUNT | akun GL debet | `GLINTERFACE(produk rek IDR, 'Saldo_Plus')` |
| KODE_VALUTA | USD | IDR |
| NILAI_MUTASI | 100,00 | 1.650.000,00 |
| NILAI_KURS_MANUAL | 16.500 | 1 |
| NILAI_EKUIVALEN | 1.650.000,00 | 1.650.000,00 |
| KODE_KURS | `TT` | NULL |
| KODE_VALUTA_RAK | NULL | NULL |
| SALDO_AWAL → SALDO_AKHIR | NULL / NULL (BE-K8) | saldo transaksi + 1.650.000 |

> Jurnal transaksi beda valuta (contoh A dan C) menambah item RPV valas & RPV primer di procedure `GENERATE_PENDING_JOURNAL`
> ([Cell 11](#cell-11)); contoh B (valuta sama) tidak membentuk RPV.
>
> ⚠ **Pembulatan** `NILAI_MUTASI` sisi hasil konversi (nilai ÷ kurs): existing tidak membulatkan di aplikasi (mengikuti presisi kolom);
> BDS memakai `round_half_up(…, 2)` ([Cell 5](#cell-5)) — perlu konfirmasi BA bersama lampiran jurnal valas [Q-07].
>
> ⚠ **`TRANSAKSI.NILAI_TRANSAKSI`**: di existing nilainya dalam `KODE_VALUTA_TRANSAKSI`. BDS mengisi `KODE_VALUTA_TRANSAKSI` = valuta kredit
> (BE-11) sedangkan nilai input dalam valuta debet ([Cell 9.1](#cell-9-1) memakai `:nilai`). Untuk IDR↔Valas keduanya berbeda valuta
> (contoh A: 1.650.000 tercatat sebagai USD). Usulan: `NILAI_TRANSAKSI` = `K.nilai_mutasi` (nilai valuta kredit) — perlu keputusan.

<a id="cell-9-3"></a>
#### Cell 9.3 · Mutasi saldo & counter (hanya REK_ISI)

> 🧭 Bagian dari [Cell 9](#cell-9) · dipanggil dari [9.2](#cell-9-2) (hanya sisi REK_ISI)

```python
def mutasi_saldo(L):
    if L.posisi == "D":
        sql("9.3a_debet", norek=L.norek, nilai=L.nilai_mutasi)
    else:
        sql("9.3b_kredit", norek=L.norek, nilai=L.nilai_mutasi)    # setoran belum otorisasi tidak berubah (netto)
```

```sql
-- 9.3a Debet rekening (relatif)
UPDATE ibankcore.rekeningtransaksi  SET saldo = saldo - :nilai, tanggal_aktifitas_terakhir = :now, locked = 'T'
WHERE  nomor_rekening = :norek;                                   -- LOCKED: perilaku existing ⚠ BE-R-K4
UPDATE ibankcore.rekeningliabilitas SET saldo_transaksi = saldo_transaksi - :nilai, tgl_trans_echannel_terakhir = :pod
WHERE  nomor_rekening = :norek;

-- 9.3b Kredit rekening (relatif)
UPDATE ibankcore.rekeningtransaksi  SET saldo = saldo + :nilai, tanggal_aktifitas_terakhir = :now, locked = 'T'
WHERE  nomor_rekening = :norek;
UPDATE ibankcore.rekeningliabilitas SET saldo_transaksi = saldo_transaksi + :nilai, tgl_trans_echannel_terakhir = :pod
WHERE  nomor_rekening = :norek;

-- 9.3c Counter debet harian (increment; insert bila belum ada)
MERGE INTO ibankcore.countertransaksirekening c
USING (SELECT :norek nomor_rekening FROM dual) s
ON    (c.nomor_rekening = s.nomor_rekening AND c.periode = 'H' AND c.kode_limit = 'TD')
WHEN MATCHED THEN UPDATE SET c.jumlah_transaksi = c.jumlah_transaksi + 1, c.nilai_transaksi = c.nilai_transaksi + :nilai
WHEN NOT MATCHED THEN INSERT (id_counter, jumlah_transaksi, nilai_transaksi, jenis_mutasi, periode, nomor_rekening, id_parameter_transaksi, kode_limit)
                      VALUES (ibankcore.seq_countertransaksirekening.NEXTVAL, 1, :nilai, NULL, 'H', :norek, NULL, 'TD');
```

<a id="cell-9-4"></a>
#### Cell 9.4 · INFOTRANSAKSI & daftar override

> 🧭 Bagian dari [Cell 9](#cell-9) · Dari: [9.2](#cell-9-2) · Lanjut: [Cell 10](#cell-10) / [Cell 11](#cell-11)

```python
def info_sisi(L):
    if L.jenis == "GL":     return L.norek, L.nama          # nomor rekening GL, nama akun
    if L.jenis == "REK_TM": return L.norek, L.nama          # rekening core TM (bukan GL perantara)
    return L.norek, L.nama                                  # rekening core ISI, nama nasabah
norek_d, nama_d = info_sisi(D)
norek_k, nama_k = info_sisi(K)
sql("9.4a_info", ...)
for o in trx.override:
    sql("9.4b_override", kode=o.kode, alasan=o.alasan, user_override=spv.user)   # sumber TRAN021
```

```sql
-- 9.4a INFOTRANSAKSI
INSERT INTO ibankcore.infotransaksi (ID_TRANSAKSI, NOMOR_REKENING_TRANSAKSI, NAMA_REKENING_TRANSAKSI, NOMOR_REKENING_DEBET,
  NAMA_REKENING_DEBET, NOMOR_REKENING_PAIR, NAMA_REKENING_PAIR, NOMOR_REKENING_KREDIT, NAMA_REKENING_KREDIT,
  JENIS_MUTASI_TRANSAKSI, JENIS_MUTASI_PAIR, NOMINAL_TRANSAKSI, IS_TUNAI, COUNTER_CETAK_VALIDASI)
VALUES (:id_transaksi, :norek_d, :nama_d, :norek_d, :nama_d, :norek_k, :nama_k, :norek_k, :nama_k,
        'D', 'K', :nilai, 'F', NULL /* diisi 1,2,.. saat cetak validasi */);

-- 9.4b Daftar override (⚠ struktur kolom LISTOVERRIDE)
INSERT INTO ibankcore.listoverride (ID_TRANSAKSI, KODE_OVERRIDE, ALASAN_OVERRIDE, USER_OVERRIDE)
VALUES (:id_transaksi, :kode_override, :alasan_override, :user_override);
```

> Output [Cell 9](#cell-9): 1 TRANSAKSI (status 1, `IS_SUDAH_DIJURNAL 'F'`), 2 DETILTRANSAKSI, subtipe per sisi,
> mutasi saldo sisi REK_ISI, INFOTRANSAKSI, LISTOVERRIDE (bila ada). Belum commit.
> Rujukan SQL: `05` bagian 3.1–3.3, `08` bagian 3.3–3.7 & 4.3, `09` bagian 3, `10` bagian 3.

---

<a id="cell-10"></a>
### Cell 10 · Kirim ke core TM (hanya bila ada sisi core TM)

> 🧭 Tahap: APPROVE · Dari: [Cell 9](#cell-9) · Lanjut: [Cell 11](#cell-11) · Gagal: [Cell 12](#cell-12)

Dijalankan **setelah** seluruh baris core ISI tersimpan dan **sebelum** jurnal & commit (BE-R-K5).

```python
if ADA_TM:
    if D.jenis == "REK_TM" and K.jenis == "REK_TM":
        kode_tm, tipe_tm = "DKU1",  "external_dku_overbooking"
    elif req.jenis == 1 and D.jenis == "REK_TM":
        kode_tm, tipe_tm = "DKU1a", "external_dku_overbooking_outgoing"     # ⚠ belum ada log
    elif req.jenis == 1 and K.jenis == "REK_TM":
        kode_tm, tipe_tm = "DKU1b", "external_dku_overbooking_incoming"     # ⚠
    elif req.jenis == 2:
        kode_tm, tipe_tm = "DKU2",  "external_dku_to_gl"                    # ⚠
    elif req.jenis == 3:
        kode_tm, tipe_tm = "DKU3",  "external_dku_from_gl"                  # ⚠

    sql("10.a_extinfo", source=D.norek if D.jenis == "REK_TM" else None,
                        benef =K.norek if K.jenis == "REK_TM" else None,
                        kode_ext=trx.kode)                                  # KODE_TRANSAKSI_EXT = kode DKU (bukan 1a/1b)
    token = sql("10.b_token")
    hasil = api_core_tm.post_transaksi(kode=kode_tm, tipe=tipe_tm, payment_type="external_overbooking",
                                       source=..., benef=..., nominal=trx.nilai, referensi=trx.no_bds,
                                       token=token, timeout=T)
    if hasil.sukses:
        sql("10.c_simpan_uuid", id_ext=hasil.id)
    elif hasil.timeout:
        ada = api_core_tm.cari_transaksi(referensi=trx.no_bds)             # rekonsiliasi (K7)
        if ada: sql("10.c_simpan_uuid", id_ext=ada.id)
        else:   gagal("Timeout core TM, transaksi tidak tercatat")
    else:
        gagal(f"core TM menolak: {hasil.pesan}")                           # rollback seluruh transaksi core ISI
```

```sql
-- 10.a TRANSAKSIEXTINFO
INSERT INTO ibankcore.transaksiextinfo (ID_TRANSAKSI, KODE_SISTEM_EXT, REKENING_SOURCE, REKENING_BENEF, NOMINAL,
                                        NOMINAL_BIAYA, KODE_TRANSAKSI_EXT, ID_TRANSAKSI_EXT)
VALUES (:id_transaksi, 'TM', :rek_source /* NULL bila debet bukan core TM */, :rek_benef /* NULL bila kredit bukan core TM */,
        :nilai, 0, :kode_transaksi, NULL);

-- 10.b Token gateway core TM (tabel ada di DB, tidak tercatat di metadata ODL)
SELECT access_token FROM ibankcore.access_token_xip;

-- 10.c Simpan ID transaksi core TM (UUID)
UPDATE ibankcore.transaksiextinfo SET id_transaksi_ext = :id_core_tm WHERE id_transaksi = :id_transaksi;
```

> Output (log dku1_tm): `TRANSAKSIEXTINFO (70658383, 'TM', '8880000001', '8880000002', 40, 0, 'DKU1', 'cfa9e4c4-0de9-4348-ba23-0a170986ac02')`.
> ⚠ Bila core TM sukses tetapi commit core ISI gagal, diperlukan pembalikan/rekonsiliasi di core TM (belum diatur FSD).
> Rujukan SQL: `08_dku1_rek_rek_reference.sql` bagian 4.2–4.3; FSD BE DKU1–DKU3 bab 8.4.

---

<a id="cell-11"></a>
### Cell 11 · Jurnal via antrian

> 🧭 Tahap: APPROVE · Dari: [Cell 9](#cell-9) / [Cell 10](#cell-10) · Lanjut: [Cell 12](#cell-12)

Jurnal **dibentuk dari TRANSAKSI + DETILTRANSAKSI** oleh stored procedure generik (batch, set-based), bukan disusun di
aplikasi. Saat approve dipanggil **by id** (batch berisi 1 transaksi) di dalam transaksi DB posting; procedure **tidak
melakukan COMMIT/ROLLBACK** — posting service yang commit. Masalah data tidak menggagalkan posting:
item bermasalah dibukukan ke **suspense account** (`GLOBALGLINTERFACE 'SUSPENSE_ACC'`), atau transaksi
**dikecualikan** dari jurnal (antrian `IS_ERR = 1`) bila memang tidak bisa disuspense.

```python
sql("11.a_antrian", id_transaksi=id_trx)
r = sql("11.b_generate", id_transaksi=id_trx)          # GENERATE_PENDING_JOURNAL (batch 1 transaksi)
db.commit()                                             # commit posting + jurnal (atau penanda antrian)
jurnal_dikecualikan = r.fail > 0                        # diproses ulang lewat batch (job / ops, retry)
jurnal_suspense     = r.suspense > 0                    # jurnal terbentuk, ada item suspense -> tindak lanjut akuntansi
```

Langkah di dalam procedure (set-based untuk seluruh transaksi di batch):

```python
def generate_pending_journal(filter):                  # tanpa COMMIT / ROLLBACK, tanpa JOURNALBLOCK
    batch = tandai_antrian(filter)                      # PENDINGTRANSACTIONJOURNAL.SESSION_ID = batch_id
    lock(TRANSAKSI in batch)
    kecualikan(batch, jika = belum_otorisasi | sudah_dijurnal | tanpa_detil
                             | detil_tidak_valid)        # IS_ERR = 1 + ERR_MESSAGE; transaksi lain lanjut
                                                        # (cek "jurnal sudah ada" sementara di-comment di procedure)
    normalisasi_kurs(batch)
    items = []
    for d in DETILTRANSAKSI(batch):                     # 1 item per detil (kode jurnal 11)
        if d.kode_account is None or not account_instance(d):
            items += item(SUSPENSE_ACC, d, alasan="AKUN KOSONG" / "ACCOUNT INSTANCE TIDAK ADA")
        else:
            items += item(d.kode_account, d, rc=d.kode_rc, sub_akun=d.nomor_rekening)
    for it in items valas pada transaksi beda valuta (IDR<->Valas):      # RPVACCOUNTDETAIL RPV_NAME 'TT', cabang & valuta item
        items += item(RPV valas,  valuta item, D/K dibalik, nilai valas, kurs item)
        items += item(RPV primer, IDR,         D/K sama,    ROUND(nilai valas x kurs, 2), kurs 1)
        # Valas X<->Valas X sudah seimbang per valuta -> tanpa RPV; RPV tidak tersedia -> selisih ke suspense
    for (trx, valuta) tidak balance:   items += item(SUSPENSE_ACC, selisih, cabang=cabang_transaksi, alasan="TIDAK BALANCE")
    for (trx, cabang, valuta) tidak seimbang:           # lintas cabang
        items += item(RAK_OTO if account_instance(RAK) else SUSPENSE_ACC, selisih)
    kecualikan(batch, jika = account_instance_suspense_tidak_ada)
    nomor_jurnal(batch)                                 # '<kode>.<yyyy>.<mm sistem>.<7 digit>'
    insert JOURNAL, JOURNALITEM (dari items)
    cek_seimbang_akhir()                                # gagal = defect -> raise, pemanggil rollback
    set LASTITEMNO; update TRANSAKSI (JOURNAL_NO, IS_SUDAH_DIJURNAL='T')
    pindahkan antrian -> COMPLETEDTRANSACTIONJOURNAL
```

```sql
-- 11.a Daftarkan ke antrian (PENDINGTRANSACTIONJOURNAL di IBANKCORE, struktur sama dengan financing; disiapkan bila belum ada —
--      lihat 00a_ddl_antrian_jurnal.sql)
INSERT INTO ibankcore.pendingtransactionjournal (ID_TRANSAKSI, SESSION_ID, LAST_ATTEMPT_TIME, LAST_ATTEMPT_USER)
VALUES (:id_transaksi, NULL, SYSTIMESTAMP, :user_proses);

-- 11.b Bentuk jurnal (batch 1 transaksi; commit oleh pemanggil)
DECLARE
  v_batch VARCHAR2(25); v_ok NUMBER; v_susp NUMBER; v_fail NUMBER; v_msg VARCHAR2(254);
BEGIN
  ibankcore.generate_pending_journal(p_id_transaksi => :id_transaksi, p_user => :user_proses,
                                     p_batch_id => v_batch, p_ok => v_ok, p_suspense => v_susp,
                                     p_fail => v_fail, p_message => v_msg);
  :journal_ok := v_ok; :journal_suspense := v_susp; :journal_fail := v_fail; :journal_msg := v_msg;
END;

-- 11.c Proses ulang antrian yang dikecualikan (job / operasional; commit di blok pemanggil)
-- generate_pending_journal(p_tanggal => :pod, p_kode_transaksi => 'DKU%', p_retry_error => 'Y', ...); COMMIT;
```

> Output per kode (golden data):
>
> | Kode | Item jurnal |
> |---|---|
> | DKU4 999→999 | 1110003/999 D 1 · 1110003/999 K 1 (RC 0000) — tanpa RAK |
> | DKU1 001→001 | 2122001/001 D 10 (0010016871) · 2122001/001 K 10 (0010018422) — tanpa RAK |
> | DKU2 001→999 | 2122001/001 D 29 · 1110003/999 K 29 · RAK 001 K 29 · RAK 999 D 29 |
> | DKU3 999→001 | 1110003/999 D 20 · 2122001/001 K 20 · RAK 001 D 20 · RAK 999 K 20 |
> | DKU1 TM→TM | 2172305/888 D 40 · 2172305/888 K 40 (sub-akun 2172305-888-IDR "Kewajiban Antar Core") — tanpa RAK |
>
> Item suspense (bila ada) tampil sebagai item tambahan berakun `SUSPENSE_ACC` dengan deskripsi `<kode>:SUSPENSE:<alasan>:<keterangan>`.
> Rujukan SQL: `00c_sp_generate_pending_journal.sql` (bagian 1–3), `00a_ddl_antrian_jurnal.sql` (antrian & tabel kerja).

---

<a id="cell-12"></a>
### Cell 12 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [Cell 3](#cell-3), [4](#cell-4), [5](#cell-5), [8](#cell-8), [10](#cell-10), [11](#cell-11)

```python
if jurnal_dikecualikan:
    set_status_bds(trx, Status.BERHASIL, id_core=id_trx, catatan=f"Jurnal tertunda: {r.message}")   # BERHASIL + catatan
elif jurnal_suspense:
    set_status_bds(trx, Status.BERHASIL, id_core=id_trx, journal_no=journal_no(id_trx),
                   catatan="Jurnal memakai suspense account", id_core_tm=hasil.id if ADA_TM else None)
else:
    set_status_bds(trx, Status.BERHASIL, id_core=id_trx, journal_no=journal_no(id_trx),
                   id_core_tm=hasil.id if ADA_TM else None)
```

| Kondisi | Status BDS | Data core ISI | Respons |
|---|---|---|---|
| Validasi simpan gagal ([Cell 4](#cell-4)–[5](#cell-5)) | – (tidak tersimpan) | – | error + kode aturan |
| Tersimpan | MENUNGGU_OTORISASI | – | No. BDS + alasan override |
| Reject | DITOLAK | – | – |
| Error approve sebelum validasi ulang ([Cell 8](#cell-8) awal) | tetap MENUNGGU_OTORISASI | – | error |
| Validasi ulang gagal / posting gagal / core TM menolak | GAGAL | rollback | pesan |
| Timeout posting / core TM tidak pasti | DIPROSES | cek referensi eksternal | rekonsiliasi (FSD BE DKU4 bab 8.4) |
| Sukses, jurnal dikecualikan (data tidak bisa disuspense) | BERHASIL (catatan jurnal tertunda) | transaksi ada, antrian `IS_ERR=1` | ID core + catatan |
| Sukses, jurnal dengan item suspense | BERHASIL (catatan suspense) | transaksi + jurnal (item `SUSPENSE_ACC`) | ID core, nomor jurnal + catatan |
| Sukses | BERHASIL | transaksi + jurnal | ID core, nomor jurnal, (UUID core TM) |

> Output: status akhir transaksi BDS; slip validasi hanya untuk BERHASIL (FSD BE DKU4 bab 9).

---

<a id="cell-13"></a>
### Cell 13 · Matriks skenario → data terbentuk

> 🧭 Tahap: Referensi · merangkum cabang if/else [Cell 3](#cell-3), [5](#cell-5), [9.2](#cell-9-2), [9.3](#cell-9-3), [10](#cell-10), [11](#cell-11)

| # | Kode | Debet | Kredit | Cabang | Valuta | Detil (D / C) | Subtipe | Mutasi saldo | Counter debet | TM | Item jurnal | Target validasi |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | DKU4 | GL | GL | sama | IDR→IDR | GL / GL | – | – | – | – | 2 | `06` (golden) |
| 2 | DKU4 | GL | GL | beda | IDR→IDR | GL / GL + valuta RAK | – | – | – | – | 4 (RAK) | `06` bagian G (pembanding DB) |
| 3 | DKU4 | GL | GL | – | USD→USD / IDR↔USD | GL / GL (kurs per sisi) | – | – | – | – | 2 (+RAK) ⚠ Q-07 | – |
| 4 | DKU1 | REK_ISI | REK_ISI | sama | IDR | L / L | 2 DTC | D −n, K +n | +1/+n | – | 2 | `08` (golden) |
| 5 | DKU1 | REK_ISI | REK_ISI | beda | IDR | L / L + valuta RAK | 2 DTC | D −n, K +n | +1/+n | – | 4 | `08` bagian H2 |
| 6 | DKU1 | REK_TM | REK_TM | 888 | IDR | X / X | 2 EXT | – | – | DKU1 | 2 (888, tanpa RAK) | `08` bagian I (golden) |
| 7 | DKU1 | REK_TM | REK_ISI | 888 vs ISI | IDR | X / L | EXT + DTC | K +n | – | DKU1a ⚠ | 2 (+RAK) | – |
| 8 | DKU1 | REK_ISI | REK_TM | ISI vs 888 | IDR | L / X | DTC + EXT | D −n | +1/+n | DKU1b ⚠ | 2 (+RAK) | – |
| 9 | DKU2 | REK_ISI | GL | beda | IDR | L / GL | DTC | D −n | +1/+n | – | 4 | `09` (golden) |
| 10 | DKU2 | REK_TM | GL | 888 vs GL | IDR | X / GL | EXT | – | – | DKU2 ⚠ | 2 (+RAK) | – |
| 11 | DKU3 | GL | REK_ISI | beda | IDR | GL / L | DTC | K +n | – | – | 4 | `10` (golden) |
| 12 | DKU3 | GL | REK_TM | GL vs 888 | IDR | GL / X | EXT | – | – | DKU3 ⚠ | 2 (+RAK) | – |
| 13 | DKU1–3 | REK | REK/GL | – | Valas | sesuai [Cell 5](#cell-5), contoh [9.2f](#cell-9-2f) | sesuai sisi | ±nilai valuta rekening | debet | – | 2 + RPV (beda valuta) ⚠ Q-07 | – |

Keterangan: L = sisi rekening core ISI, X = sisi GL perantara core TM, GL = sisi GL, DTC = `TRANSAKSILIABILITAS` + `DTRANSAKSICOUNTER`,
EXT = `DETILTRANSAKSIEXT`. Nama file target: `06_dku4_gl_gl_sample_target.sql`, `08_dku1_rek_rek_sample_target.sql`,
`09_dku2_rek_gl_sample_target.sql`, `10_dku3_gl_rek_sample_target.sql`.

Cabang if/else yang menghasilkan setiap baris: [Cell 3](#cell-3) (jenis sisi) → [Cell 5](#cell-5) (valuta) → [Cell 9.2](#cell-9-2) (kolom per sisi,
`valuta_rak_untuk`) → [Cell 9.3](#cell-9-3) (hanya REK_ISI) → [Cell 10](#cell-10) (pemetaan kode TM) → [Cell 11](#cell-11) (RAK bila cabang beda).

---

<a id="cell-14"></a>
### Cell 14 · Keterlacakan aturan → sel → SQL

> 🧭 Tahap: Referensi

| Aturan FSD | Sel | SQL |
|---|---|---|
| BE-01 jenis transaksi | [3](#cell-3) | – |
| BE-02/03 GL terisi, BE-05/06 GL tersedia | [3](#cell-3) | 3.c · `03_validasi.sql` V-GL |
| BE-04 cabang aktif & akses | [4](#cell-4) | 4.c · `01_lookup.sql` |
| BE-07 GL tutup | [4](#cell-4), [8](#cell-8) | 3.c |
| BE-08/09 RCC, BE-17 RCC terdaftar | [4.1](#cell-4-1) | 4.a · `03_validasi.sql` V-RCC |
| BE-10 / BR-08 kombinasi valuta, BE-11 / BR-09 valuta transaksi | [5](#cell-5) | – |
| BE-12 GL sama (BE-K1) | [4](#cell-4) | – |
| BE-13/14 No. Referensi per hari | [4](#cell-4), [8](#cell-8) | 4.b · `03_validasi.sql` V-REF (disesuaikan per hari) |
| BE-15 nilai > 0, BE-16 kurs | [4](#cell-4), [5](#cell-5) | 5.a (`CURRENCY.KURS_TENGAH_BI`) |
| ~~BE-18 saldo GL debet~~ — dihapus (BE-K6: sisi GL tidak dicek) | [4](#cell-4) (catatan keputusan) | – |
| BE-19 akses fungsi | [4](#cell-4) | – |
| BR-01 rekening ditemukan, BR-02 jenis CA/SAV/RAB | [3](#cell-3) | 3.a, 3.b · `08` bagian 1.2–1.3 |
| BR-03 tutup, BR-04 freeze | [4](#cell-4), [8](#cell-8) | 3.b, 8.b |
| BR-05 rekening sama, BR-06 RTJH | [4](#cell-4) | ⚠ Q-19 |
| BR-07 saldo (K10 perantara minus) | [5](#cell-5), [8](#cell-8) | 3.b, 8.b · `03_validasi.sql` V-SALDO |
| BR-10 / BE-R-K1 blokir debet | [4](#cell-4), [8](#cell-8) | 3.b, 8.b |
| Override 01, 02 | [6](#cell-6) | 1.d, 6.b · `03_validasi.sql` V-LIMIT |
| Override 03a–03d, 03g, 04, 05a/05b, 07 (07 nonaktif, BE-K9) | [6](#cell-6) | 1.d, 3.b, 6.a · `03_validasi.sql` V-STATUS, V-HARIAN |
| Approve: supervisor, limit override, lock | [8](#cell-8) | 8.a |
| BE-K5 idempoten, rekonsiliasi | [8](#cell-8), [10](#cell-10), [12](#cell-12) | – |
| Header transaksi, batch, nomor seri | [9.1](#cell-9-1) | 9.1a–c · `05` bagian 1.4 & 3.1, `08` bagian 3.3 |
| Sisi rekening core ISI (BE-R-K2, BE-R-K3) | [9.2](#cell-9-2) | 9.2a–b · `08` bagian 3.4 |
| Sisi GL | [9.2](#cell-9-2) | 9.2c · `05` bagian 3.2, `09`/`10` bagian 3 |
| BE-K8 saldo awal/akhir sisi GL & core TM = NULL | [9.2](#cell-9-2) | 9.2c, 9.2d |
| Sisi core TM | [9.2](#cell-9-2), [10](#cell-10) | 9.2d–e, 10.a–c · `08` bagian 4.3 |
| Mutasi saldo relatif & counter | [9.3](#cell-9-3) | 9.3a–c · `08` bagian 3.5–3.6 |
| Info transaksi, override TRAN021 | [9.4](#cell-9-4) | 9.4a–b · `05` bagian 3.3 |
| Kode ke core TM (DKU1/1a/1b/2/3), BE-R-K5 | [10](#cell-10) | `08` bagian 4 |
| Jurnal batch, RAK, suspense, nomor jurnal | [11](#cell-11) | 11.a–c · `00c_sp_generate_pending_journal.sql`, `00a` |
| Status hasil | [12](#cell-12) | – |

---

## Lampiran. Perbedaan dengan format lama (`TSD_DKU.md`)

| Aspek | TSD lama | TSD ini |
|---|---|---|
| Struktur | per topik (API, data model, SQL, flowchart) | per langkah eksekusi (sel berurutan) |
| Alur bersyarat | flowchart terpisah dari SQL | pseudo-code if/else tepat di atas SQL yang dipanggil |
| Cakupan | as-is core ISI (sebelum BRD) | BDS sesuai BRD: valas, supervisor, tanpa INBOX, core TM dari log |
| Jurnal | INSERT jurnal manual | antrian + `GENERATE_PENDING_JOURNAL` |
| Saldo | – | update relatif, saldo awal/akhir sesuai golden data |
| Keterlacakan | – | aturan → sel → SQL ([Cell 14](#cell-14)) |
