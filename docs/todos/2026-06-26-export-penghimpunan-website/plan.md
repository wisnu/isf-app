# Plan: Export Penghimpunan Website

**Dibuat**: 2026-06-26
**Target Portal**: zakat
**Status**: Ready for Implementation

## Ringkasan

Migrasi dua fitur export donasi dari legacy DAF ke isf-app:
1. **Export HC Batch** — filter dropdown batch_id, output 9 kolom (DonationList.xls)
2. **Export Website New** — filter date_from + date_to, output 32 kolom dengan pivot produk (DonorTransactionList.xls)

Kedua fitur menggunakan DWH view (read-only) dan FastAPI export service yang generate XLSX via openpyxl, diproxy oleh BFF.

---

## Urutan Eksekusi

Layer 1 (DB/DWH) dan Layer 2 (API) bisa paralel jika tidak ada blocking dependency.
Layer 3 (BFF), 4 (Seed), 5 (UI), 6 (Test) mengikuti secara sekuensial setelah layer 2 selesai.

---

## Layer 1 — DB/DWH (nuwis-db-migrator)

**Estimasi**: 30-45 min
**Dependencies**: None
**Dapat dijalankan paralel dengan**: Layer 2 (api-python)

### Tasks

- [ ] **Create migration file**: `infra/db/migrations/V{NNN}__export_penghimpunan_website.sql`
  
  **Isi migration**:
  ```sql
  -- DWH View: Export HC Batch (9 kolom)
  CREATE VIEW dwh.v_export_penghimpunan_hc_batch AS
  SELECT
    bu.id AS batch_id,
    bu.batchname AS batch_name,
    CAST(bu.batchdate AS DATE) AS batch_date,
    d.donornumber AS donor_number,
    d.donorname AS donor_name,
    dl.productcode AS product_code,
    f.fundname AS product_name,
    dl.donationamount AS donation_amount,
    CAST(dl.donationdate AS DATE) AS donation_date
  FROM transaction.batchupload bu
  JOIN transaction.donationlist dl ON bu.id = dl.batchid
  JOIN transaction.donation d ON dl.donationid = d.id
  JOIN fund.fund f ON dl.productcode = f.fundcode
  WHERE bu.deleted_at IS NULL
    AND dl.deleted_at IS NULL
    AND d.deleted_at IS NULL
  ORDER BY bu.id, dl.id;
  
  -- DWH View: Export Website Date Range (32 kolom dengan pivot 8 produk)
  CREATE VIEW dwh.v_export_penghimpunan_website AS
  SELECT
    d.donornumber AS donor_number,
    d.donorname AS donor_name,
    d.gender,
    CASE WHEN d.gender = 'P' THEN 'Perempuan'
         WHEN d.gender = 'L' THEN 'Laki-laki'
         ELSE NULL END AS gender_display,
    d.maritalstate,
    CASE WHEN d.maritalstate = 'K' THEN 'Menikah'
         WHEN d.maritalstate = 'B' THEN 'Belum Menikah'
         WHEN d.maritalstate = 'J' THEN 'Cerai'
         ELSE NULL END AS marital_display,
    d.address,
    d.phonenumber AS phone_number,
    d.email,
    d.organizationname AS organization_name,
    d.isinternalemployee,
    CASE WHEN d.isinternalemployee = 'T' THEN 'Ya'
         WHEN d.isinternalemployee = 'F' THEN 'Tidak'
         ELSE NULL END AS employee_display,
    COALESCE(SUM(dl.donationamount), 0) AS total_donation,
    MIN(CAST(dl.donationdate AS DATE)) AS first_donation_date,
    MAX(CAST(dl.donationdate AS DATE)) AS last_donation_date,
    -- Pivot per product code (8 produk)
    COALESCE(SUM(CASE WHEN dl.productcode = 'ZIS' THEN dl.donationamount ELSE 0 END), 0) AS zis_amount,
    COUNT(CASE WHEN dl.productcode = 'ZIS' THEN 1 END) AS zis_count,
    COALESCE(SUM(CASE WHEN dl.productcode = 'INFAQ' THEN dl.donationamount ELSE 0 END), 0) AS infaq_amount,
    COUNT(CASE WHEN dl.productcode = 'INFAQ' THEN 1 END) AS infaq_count,
    COALESCE(SUM(CASE WHEN dl.productcode = 'WAKAF' THEN dl.donationamount ELSE 0 END), 0) AS wakaf_amount,
    COUNT(CASE WHEN dl.productcode = 'WAKAF' THEN 1 END) AS wakaf_count,
    COALESCE(SUM(CASE WHEN dl.productcode = 'QURAN' THEN dl.donationamount ELSE 0 END), 0) AS quran_amount,
    COUNT(CASE WHEN dl.productcode = 'QURAN' THEN 1 END) AS quran_count,
    COALESCE(SUM(CASE WHEN dl.productcode = 'SADAQAH' THEN dl.donationamount ELSE 0 END), 0) AS sadaqah_amount,
    COUNT(CASE WHEN dl.productcode = 'SADAQAH' THEN 1 END) AS sadaqah_count,
    COALESCE(SUM(CASE WHEN dl.productcode = 'QURBAN' THEN dl.donationamount ELSE 0 END), 0) AS qurban_amount,
    COUNT(CASE WHEN dl.productcode = 'QURBAN' THEN 1 END) AS qurban_count,
    COALESCE(SUM(CASE WHEN dl.productcode = 'TAHSIN' THEN dl.donationamount ELSE 0 END), 0) AS tahsin_amount,
    COUNT(CASE WHEN dl.productcode = 'TAHSIN' THEN 1 END) AS tahsin_count,
    COALESCE(SUM(CASE WHEN dl.productcode = 'OTHER' THEN dl.donationamount ELSE 0 END), 0) AS other_amount,
    COUNT(CASE WHEN dl.productcode = 'OTHER' THEN 1 END) AS other_count
  FROM transaction.donation d
  LEFT JOIN transaction.donationlist dl ON d.id = dl.donationid
  WHERE d.deleted_at IS NULL
    AND (dl.deleted_at IS NULL OR dl.id IS NULL)
  GROUP BY d.id, d.donornumber, d.donorname, d.gender, d.maritalstate, d.address, 
           d.phonenumber, d.email, d.organizationname, d.isinternalemployee
  ORDER BY d.donornumber;
  ```

- [ ] **Create indexes** (optional, tapi recommended untuk performance):
  ```sql
  CREATE INDEX idx_batchupload_deleted_at ON transaction.batchupload(deleted_at);
  CREATE INDEX idx_donationlist_batchid_deleted_at ON transaction.donationlist(batchid, deleted_at);
  CREATE INDEX idx_donationlist_donationdate ON transaction.donationlist(CAST(donationdate AS DATE));
  CREATE INDEX idx_donation_deleted_at ON transaction.donation(deleted_at);
  ```

**Apply setelah selesai**:
```bash
cd /home/wishnew/workshop/isf-app
psql -U transaction -d mziss_laz -f infra/db/migrations/V{NNN}__export_penghimpunan_website.sql

# Verify
psql -U transaction -d mziss_laz -c "SELECT * FROM dwh.v_export_penghimpunan_hc_batch LIMIT 1;"
psql -U transaction -d mziss_laz -c "SELECT * FROM dwh.v_export_penghimpunan_website LIMIT 1;"
```

---

## Layer 2 — Python API (nuwis-python-builder)

**Estimasi**: 45-60 min
**Dependencies**: Layer 1 (DWH views exist)
**Dapat dijalankan paralel dengan**: Layer 1
**Dapat dijalankan setelah**: Layer 4 (seed tergantung menu_key, tapi bisa defer)

### Tasks

- [ ] **Create module structure**:
  ```
  apps_zakat/api-python/app/modules/fundraising/
  ├── __init__.py
  ├── router.py                    (← create atau update)
  ├── export_service.py            (← NEW)
  ├── export_schema.py             (← NEW)
  └── export.py                    (← NEW, main endpoint handler)
  ```

- [ ] **`export_schema.py`** — Pydantic schemas
  ```python
  from pydantic import BaseModel, Field
  from datetime import date
  
  class ExportHcBatchRequest(BaseModel):
      batch_id: int = Field(..., gt=0, description="ID batch donasi")
  
  class ExportDateRangeRequest(BaseModel):
      date_from: date = Field(..., description="Tanggal mulai (ISO format)")
      date_to: date = Field(..., description="Tanggal selesai (ISO format)")
  ```

- [ ] **`export_service.py`** — Business logic (export ke XLSX)
  ```python
  from io import BytesIO
  import openpyxl
  from openpyxl.styles import Font, PatternFill
  from datetime import date
  
  class ExportService:
      def __init__(self, pool):
          self.pool = pool
      
      async def export_hc_batch(self, batch_id: int) -> BytesIO:
          """
          Query dwh.v_export_penghimpunan_hc_batch, 
          generate XLSX dengan header style, return BytesIO
          """
          # 1. Query database
          async with self.pool.acquire() as conn:
              rows = await conn.fetch(
                  """
                  SELECT batch_id, batch_name, batch_date, donor_number, 
                         donor_name, product_code, product_name, 
                         donation_amount, donation_date
                  FROM dwh.v_export_penghimpunan_hc_batch
                  WHERE batch_id = $1
                  ORDER BY donor_number, donation_date
                  """,
                  batch_id
              )
          
          if not rows:
              raise ValueError(f"Batch {batch_id} not found")
          
          # 2. Generate XLSX
          wb = openpyxl.Workbook()
          ws = wb.active
          ws.title = "Donation List"
          
          # Header
          headers = [
              "Batch ID", "Batch Name", "Batch Date",
              "Donor Number", "Donor Name", "Product Code",
              "Product Name", "Donation Amount", "Donation Date"
          ]
          for col_idx, header in enumerate(headers, 1):
              cell = ws.cell(row=1, column=col_idx, value=header)
              cell.font = Font(bold=True)
              cell.fill = PatternFill(start_color="D3D3D3", end_color="D3D3D3", fill_type="solid")
          
          # Data rows
          for row_idx, row in enumerate(rows, 2):
              ws.cell(row=row_idx, column=1, value=row['batch_id'])
              ws.cell(row=row_idx, column=2, value=row['batch_name'])
              ws.cell(row=row_idx, column=3, value=row['batch_date'])
              ws.cell(row=row_idx, column=4, value=row['donor_number'])
              ws.cell(row=row_idx, column=5, value=row['donor_name'])
              ws.cell(row=row_idx, column=6, value=row['product_code'])
              ws.cell(row=row_idx, column=7, value=row['product_name'])
              ws.cell(row=row_idx, column=8, value=row['donation_amount'])
              ws.cell(row=row_idx, column=9, value=row['donation_date'])
          
          # Adjust column widths
          ws.column_dimensions['A'].width = 12
          ws.column_dimensions['B'].width = 20
          ws.column_dimensions['C'].width = 12
          ws.column_dimensions['D'].width = 15
          ws.column_dimensions['E'].width = 25
          ws.column_dimensions['F'].width = 12
          ws.column_dimensions['G'].width = 20
          ws.column_dimensions['H'].width = 18
          ws.column_dimensions['I'].width = 12
          
          # Save to BytesIO
          output = BytesIO()
          wb.save(output)
          output.seek(0)
          return output
      
      async def export_date_range(self, date_from: date, date_to: date) -> BytesIO:
          """
          Query dwh.v_export_penghimpunan_website (filtered by date),
          generate XLSX dengan 32 kolom + pivot, return BytesIO
          """
          # Validasi
          if date_from > date_to:
              raise ValueError("date_from harus <= date_to")
          
          # 1. Query database
          async with self.pool.acquire() as conn:
              rows = await conn.fetch(
                  """
                  SELECT * FROM dwh.v_export_penghimpunan_website
                  WHERE first_donation_date >= $1 AND last_donation_date <= $2
                  ORDER BY donor_number
                  """,
                  date_from, date_to
              )
          
          if not rows:
              rows = []  # Empty result OK — export hanya header
          
          # 2. Generate XLSX
          wb = openpyxl.Workbook()
          ws = wb.active
          ws.title = "Donor Transactions"
          
          # Header (32 kolom)
          headers = [
              "Donor Number", "Donor Name", "Gender", "Gender Display",
              "Marital State", "Marital Display", "Address", "Phone Number",
              "Email", "Organization Name", "Is Internal Employee", "Employee Display",
              "Total Donation", "First Donation Date", "Last Donation Date",
              "ZIS Amount", "ZIS Count",
              "Infaq Amount", "Infaq Count",
              "Wakaf Amount", "Wakaf Count",
              "Quran Amount", "Quran Count",
              "Sadaqah Amount", "Sadaqah Count",
              "Qurban Amount", "Qurban Count",
              "Tahsin Amount", "Tahsin Count",
              "Other Amount", "Other Count"
          ]
          for col_idx, header in enumerate(headers, 1):
              cell = ws.cell(row=1, column=col_idx, value=header)
              cell.font = Font(bold=True)
              cell.fill = PatternFill(start_color="D3D3D3", end_color="D3D3D3", fill_type="solid")
          
          # Data rows
          for row_idx, row in enumerate(rows, 2):
              col = 1
              for header in headers:
                  col_name = header.lower().replace(' ', '_')
                  value = row.get(col_name, None) if isinstance(row, dict) else getattr(row, col_name, None)
                  ws.cell(row=row_idx, column=col, value=value)
                  col += 1
          
          # Adjust column widths
          for col_idx in range(1, len(headers) + 1):
              ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = 16
          
          # Save to BytesIO
          output = BytesIO()
          wb.save(output)
          output.seek(0)
          return output
  ```

- [ ] **`export.py`** — FastAPI router endpoints
  ```python
  from fastapi import APIRouter, Depends, HTTPException, Query
  from datetime import date
  from io import BytesIO
  
  from .export_service import ExportService
  from .export_schema import ExportHcBatchRequest, ExportDateRangeRequest
  
  router = APIRouter(prefix="/api/fundraising/export-penghimpunan-website", tags=["fundraising"])
  
  @router.get("/hc-batch")
  async def export_hc_batch(
      batch_id: int = Query(..., gt=0),
      current_user = Depends(require_menu("fundraising.report.export-penghimpunan-website-hc-batch")),
      pool = Depends(get_pool)
  ):
      """Export donasi HC batch ke XLSX"""
      try:
          service = ExportService(pool)
          xlsx_bytes = await service.export_hc_batch(batch_id)
          
          return StreamingResponse(
              iter([xlsx_bytes.getvalue()]),
              media_type="application/vnd.ms-excel",
              headers={
                  "Content-Disposition": f"attachment; filename=DonationList_BATCH_{batch_id:03d}.xlsx"
              }
          )
      except ValueError as e:
          raise HTTPException(status_code=404, detail=str(e))
  
  @router.get("/date-range")
  async def export_date_range(
      date_from: date = Query(...),
      date_to: date = Query(...),
      current_user = Depends(require_menu("fundraising.report.export-penghimpunan-website-new")),
      pool = Depends(get_pool)
  ):
      """Export donasi periode tanggal ke XLSX"""
      try:
          service = ExportService(pool)
          xlsx_bytes = await service.export_date_range(date_from, date_to)
          
          return StreamingResponse(
              iter([xlsx_bytes.getvalue()]),
              media_type="application/vnd.ms-excel",
              headers={
                  "Content-Disposition": f"attachment; filename=DonorTransactionList_{date_from}_{date_to}.xlsx"
              }
          )
      except ValueError as e:
          raise HTTPException(status_code=422, detail=str(e))
  ```

- [ ] **Daftarkan router di `apps_zakat/api-python/app/main.py`**:
  ```python
  from app.modules.fundraising.export import router as fundraising_export_router
  app.include_router(fundraising_export_router)
  ```

**Test sebelum lanjut ke BFF**:
```bash
cd apps_zakat/api-python

# Start container atau development server
python -m pytest tests/test_fundraising_export.py -v

# Or curl manual
curl -X GET "http://localhost:8000/api/fundraising/export-penghimpunan-website/hc-batch?batch_id=1" \
  -H "Authorization: Bearer <token>" \
  -o test_output.xlsx
```

---

## Layer 3 — BFF (nuwis-bff-builder)

**Estimasi**: 20-30 min
**Dependencies**: Layer 2 (api-python endpoints exist)
**Dapat dijalankan setelah**: Layer 2 selesai

### Tasks

- [ ] **Create/update `apps_zakat/bff-api/app/routers/fundraising.py`** (atau yang sudah ada):
  ```python
  from fastapi import APIRouter, Depends, Query
  from datetime import date
  
  router = APIRouter(prefix="/api/fundraising", tags=["fundraising"])
  
  @router.get("/export-penghimpunan-website/hc-batch")
  async def export_hc_batch(
      batch_id: int = Query(..., gt=0),
      current_user = Depends(require_menu("fundraising.report.export-penghimpunan-website-hc-batch")),
      http_client = Depends(get_http_client)
  ):
      """Proxy export HC batch ke api-python"""
      return await stream_report_api(
          http_client,
          f"http://api-python:8000/api/fundraising/export-penghimpunan-website/hc-batch?batch_id={batch_id}"
      )
  
  @router.get("/export-penghimpunan-website/date-range")
  async def export_date_range(
      date_from: date = Query(...),
      date_to: date = Query(...),
      current_user = Depends(require_menu("fundraising.report.export-penghimpunan-website-new")),
      http_client = Depends(get_http_client)
  ):
      """Proxy export date range ke api-python"""
      return await stream_report_api(
          http_client,
          f"http://api-python:8000/api/fundraising/export-penghimpunan-website/date-range?date_from={date_from}&date_to={date_to}"
      )
  ```

- [ ] **Daftarkan router di `apps_zakat/bff-api/app/main.py`**:
  ```python
  from app.routers.fundraising import router as fundraising_router
  app.include_router(fundraising_router)
  ```

**Test**:
```bash
curl -X GET "http://localhost:7000/api/fundraising/export-penghimpunan-website/hc-batch?batch_id=1" \
  -H "Authorization: Bearer <session_token>" \
  -o test_bff.xlsx
```

---

## Layer 4 — Seed (nuwis-seed-gen)

**Estimasi**: 15-20 min
**Dependencies**: None (bisa paralel dengan Layer 2-3, tapi biasanya sebelum UI)
**Dapat dijalankan setelah**: Tidak ada dependency teknis, tapi sebaiknya sebelum testing

### Tasks

- [ ] **Create `infra/db/migrations/seed/export-penghimpunan-website-seed.sql`**:
  ```sql
  -- Menu entries untuk export penghimpunan website
  
  -- 1. Insert menu parents (jika belum ada)
  INSERT INTO isf_auth.menu (menu_key, label, uri, icon, sequence, parent_key, is_active)
  VALUES
    ('fundraising.report', 'Laporan', '/fundraising/report', 'FileText', 20, 'fundraising', TRUE),
    ('fundraising.report.export-penghimpunan-website', 'Export Penghimpunan Website', '/fundraising/report/export-penghimpunan-website', 'Download', 1, 'fundraising.report', TRUE)
  ON CONFLICT (menu_key) DO UPDATE SET is_active = TRUE;
  
  -- 2. Insert specific menu keys
  INSERT INTO isf_auth.menu (menu_key, label, uri, icon, sequence, parent_key, is_active)
  VALUES
    ('fundraising.report.export-penghimpunan-website-hc-batch', 'HC Batch', '', NULL, 1, 'fundraising.report.export-penghimpunan-website', TRUE),
    ('fundraising.report.export-penghimpunan-website-new', 'Website New (Range)', '', NULL, 2, 'fundraising.report.export-penghimpunan-website', TRUE)
  ON CONFLICT (menu_key) DO UPDATE SET is_active = TRUE;
  
  -- 3. Assign role_menu_permission untuk kedua menu keys
  -- ADM (Admin)
  INSERT INTO isf_auth.role_menu_permission (role_code, menu_key, permission_code)
  VALUES
    ('ADM', 'fundraising.report.export-penghimpunan-website-hc-batch', 'read'),
    ('ADM', 'fundraising.report.export-penghimpunan-website-new', 'read')
  ON CONFLICT (role_code, menu_key, permission_code) DO NOTHING;
  
  -- PHP (Pengurus Harian Penuh)
  INSERT INTO isf_auth.role_menu_permission (role_code, menu_key, permission_code)
  VALUES
    ('PHP', 'fundraising.report.export-penghimpunan-website-hc-batch', 'read'),
    ('PHP', 'fundraising.report.export-penghimpunan-website-new', 'read')
  ON CONFLICT (role_code, menu_key, permission_code) DO NOTHING;
  
  -- SPVPHP (Supervisor Pengurus Harian Penuh)
  INSERT INTO isf_auth.role_menu_permission (role_code, menu_key, permission_code)
  VALUES
    ('SPVPHP', 'fundraising.report.export-penghimpunan-website-hc-batch', 'read'),
    ('SPVPHP', 'fundraising.report.export-penghimpunan-website-new', 'read')
  ON CONFLICT (role_code, menu_key, permission_code) DO NOTHING;
  ```

**Apply setelah selesai**:
```bash
psql -U transaction -d isf_auth_zakat -f infra/db/migrations/seed/export-penghimpunan-website-seed.sql

# Verify
psql -U transaction -d isf_auth_zakat -c "SELECT menu_key, label FROM isf_auth.menu WHERE menu_key LIKE 'fundraising.report.export%';"
```

---

## Layer 5 — UI (nuwis-ui-builder)

**Estimasi**: 60-90 min
**Dependencies**: Layer 3 (BFF endpoints exist) + Layer 4 (menu keys seeded)
**Dapat dijalankan setelah**: Layers 2-4 selesai

### Tasks

- [ ] **Register menu keys** di `apps_zakat/web-vue/src/shared/constants/menu-keys.ts`:
  ```typescript
  export const MENU_KEYS = {
    // ... existing keys ...
    FUNDRAISING_REPORT_EXPORT_HC_BATCH: 'fundraising.report.export-penghimpunan-website-hc-batch',
    FUNDRAISING_REPORT_EXPORT_DATE_RANGE: 'fundraising.report.export-penghimpunan-website-new',
  } as const;
  ```

- [ ] **Create route entry** di `apps_zakat/web-vue/src/modules/fundraising/routes.ts`:
  ```typescript
  {
    path: '/fundraising/report/export-penghimpunan-website',
    component: () => import('./views/reports/ExportPenghimpunanWebsitePage.vue'),
    meta: {
      title: 'Export Penghimpunan Website',
      menu_key: MENU_KEYS.FUNDRAISING_REPORT_EXPORT_DATE_RANGE, // Use primary key
    },
  }
  ```

- [ ] **Create page component** `apps_zakat/web-vue/src/modules/fundraising/views/reports/ExportPenghimpunanWebsitePage.vue`:
  ```vue
  <template>
    <div class="p-6 max-w-6xl mx-auto">
      <div class="mb-6">
        <h1 class="text-2xl font-bold text-slate-900">Export Penghimpunan Website</h1>
        <p class="text-sm text-slate-600 mt-1">Unduh data donasi dalam format Excel</p>
      </div>

      <TabView class="mb-8">
        <!-- Tab 1: HC Batch -->
        <TabPanel header="HC Batch" :headerStyle="{ padding: '0.5rem' }">
          <div class="space-y-4">
            <Card>
              <template #content>
                <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div>
                    <label class="block text-sm font-medium text-slate-700 mb-2">
                      Batch Donasi
                    </label>
                    <SearchSelect
                      v-model="hcBatchForm.batch_id"
                      :options="batchOptions"
                      option-label="batchname"
                      option-value="id"
                      :filter="true"
                      :loading="loadingBatches"
                      placeholder="Pilih batch..."
                      @change="onBatchSelected"
                    />
                  </div>
                </div>

                <div class="mt-6 flex gap-2">
                  <Button
                    label="Unduh"
                    icon="pi pi-download"
                    :loading="exportingHcBatch"
                    :disabled="!hcBatchForm.batch_id"
                    @click="downloadHcBatch"
                  />
                </div>
              </template>
            </Card>

            <Alert
              v-if="!showHcBatchData"
              severity="info"
              icon="pi pi-info-circle"
              class="bg-blue-50 border border-blue-200"
              :closable="false"
            >
              Pilih batch di atas untuk mengunduh data donasi.
            </Alert>
          </div>
        </TabPanel>

        <!-- Tab 2: Date Range -->
        <TabPanel header="Website New (Range Tanggal)" :headerStyle="{ padding: '0.5rem' }">
          <div class="space-y-4">
            <Card>
              <template #content>
                <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div>
                    <label class="block text-sm font-medium text-slate-700 mb-2">
                      Tanggal Mulai
                    </label>
                    <DateField
                      v-model="dateRangeForm.date_from"
                      placeholder="DD-MM-YYYY"
                    />
                  </div>
                  <div>
                    <label class="block text-sm font-medium text-slate-700 mb-2">
                      Tanggal Selesai
                    </label>
                    <DateField
                      v-model="dateRangeForm.date_to"
                      placeholder="DD-MM-YYYY"
                    />
                  </div>
                </div>

                <div class="mt-6 flex gap-2">
                  <Button
                    label="Unduh"
                    icon="pi pi-download"
                    :loading="exportingDateRange"
                    :disabled="!dateRangeForm.date_from || !dateRangeForm.date_to"
                    @click="downloadDateRange"
                  />
                </div>
              </template>
            </Card>

            <Alert
              v-if="!showDateRangeData"
              severity="info"
              icon="pi pi-info-circle"
              class="bg-blue-50 border border-blue-200"
              :closable="false"
            >
              Pilih periode tanggal di atas untuk mengunduh data donasi.
            </Alert>
          </div>
        </TabPanel>
      </TabView>
    </div>
  </template>

  <script setup lang="ts">
  import { ref, computed, onMounted } from 'vue'
  import { GET, blob } from '@/shared/api/client'
  import { useToast } from '@/shared/composables/useToast'
  import Button from '@/shared/components/Button.vue'
  import Card from '@/shared/components/Card.vue'
  import Alert from '@/shared/components/Alert.vue'
  import DateField from '@/shared/components/DateField.vue'
  import SearchSelect from '@/shared/components/SearchSelect.vue'
  import TabView from 'primevue/tabview'
  import TabPanel from 'primevue/tabpanel'
  import { downloadBlob } from '@/shared/utils/download'

  const toast = useToast()

  // HC Batch
  const hcBatchForm = ref({
    batch_id: null,
  })
  const batchOptions = ref([])
  const loadingBatches = ref(false)
  const exportingHcBatch = ref(false)
  const showHcBatchData = ref(false)

  // Date Range
  const dateRangeForm = ref({
    date_from: null,
    date_to: null,
  })
  const exportingDateRange = ref(false)
  const showDateRangeData = computed(() => !!dateRangeForm.value.date_from && !!dateRangeForm.value.date_to)

  // Load batches on mount
  onMounted(async () => {
    loadingBatches.value = true
    try {
      const response = await GET('/api/fundraising/batch')
      batchOptions.value = response.data || []
    } catch (err) {
      toast.error('Gagal memuat daftar batch')
      console.error(err)
    } finally {
      loadingBatches.value = false
    }
  })

  const onBatchSelected = () => {
    showHcBatchData.value = !!hcBatchForm.value.batch_id
  }

  const downloadHcBatch = async () => {
    if (!hcBatchForm.value.batch_id) return

    exportingHcBatch.value = true
    try {
      const data = await blob(
        `/api/fundraising/export-penghimpunan-website/hc-batch?batch_id=${hcBatchForm.value.batch_id}`
      )
      const filename = `DonationList_BATCH_${String(hcBatchForm.value.batch_id).padStart(3, '0')}.xlsx`
      downloadBlob(data, filename)
      toast.success('File berhasil diunduh')
    } catch (err) {
      toast.error('Gagal mengunduh file')
      console.error(err)
    } finally {
      exportingHcBatch.value = false
    }
  }

  const downloadDateRange = async () => {
    if (!dateRangeForm.value.date_from || !dateRangeForm.value.date_to) return

    exportingDateRange.value = true
    try {
      const data = await blob(
        `/api/fundraising/export-penghimpunan-website/date-range?date_from=${dateRangeForm.value.date_from}&date_to=${dateRangeForm.value.date_to}`
      )
      const filename = `DonorTransactionList_${dateRangeForm.value.date_from}_${dateRangeForm.value.date_to}.xlsx`
      downloadBlob(data, filename)
      toast.success('File berhasil diunduh')
    } catch (err) {
      toast.error('Gagal mengunduh file')
      console.error(err)
    } finally {
      exportingDateRange.value = false
    }
  }
  </script>
  ```

- [ ] **Update sidebar menu** di `apps_zakat/web-vue/src/layouts/AppSidebar.vue` (jika ada perubahan struktur menu):
  ```typescript
  {
    label: 'Laporan',
    key: 'fundraising.report',
    icon: 'FileText',
    children: [
      {
        label: 'Export Penghimpunan Website',
        key: 'fundraising.report.export-penghimpunan-website',
        route: '/fundraising/report/export-penghimpunan-website',
      },
    ],
  }
  ```

---

## Layer 6 — Test (nuwis-test-gen)

**Estimasi**: 30-45 min
**Dependencies**: Semua layer selesai
**Dapat dijalankan setelah**: Layers 1-5 complete

### Tasks

- [ ] **Create E2E script** `testing/api-e2e/e2e-export-penghimpunan-website.sh`:
  ```bash
  #!/bin/bash
  set -e

  BASE_URL="http://localhost:7000"
  LOGIN_USER="ADM"
  LOGIN_PASS="test1234"
  
  # Colors
  GREEN='\033[0;32m'
  RED='\033[0;31m'
  NC='\033[0m'

  echo "=== E2E: Export Penghimpunan Website ==="
  
  # Step 1: Login
  echo -n "Logging in as $LOGIN_USER... "
  TOKEN=$(curl -s -X POST "$BASE_URL/api/auth/login" \
    -H "Content-Type: application/json" \
    -d "{\"username\": \"$LOGIN_USER\", \"password\": \"$LOGIN_PASS\"}" \
    | jq -r '.data.token')
  
  if [ -z "$TOKEN" ] || [ "$TOKEN" = "null" ]; then
    echo -e "${RED}FAILED${NC}"
    exit 1
  fi
  echo -e "${GREEN}OK${NC}"
  
  # Step 2: Get available batches
  echo -n "Fetching batch list... "
  BATCH_ID=$(curl -s -X GET "$BASE_URL/api/fundraising/batch" \
    -H "Authorization: Bearer $TOKEN" \
    | jq -r '.data[0].id // empty')
  
  if [ -z "$BATCH_ID" ]; then
    echo -e "${RED}FAILED (no batch data)${NC}"
    exit 1
  fi
  echo -e "${GREEN}OK (batch_id=$BATCH_ID)${NC}"
  
  # Test 3a: Export HC Batch (valid batch_id)
  echo -n "Test HC Batch export (valid)... "
  STATUS=$(curl -s -w "%{http_code}" -o /tmp/test_hc_batch.xlsx \
    -X GET "$BASE_URL/api/fundraising/export-penghimpunan-website/hc-batch?batch_id=$BATCH_ID" \
    -H "Authorization: Bearer $TOKEN")
  
  if [ "$STATUS" = "200" ]; then
    FILE_SIZE=$(stat -f%z /tmp/test_hc_batch.xlsx 2>/dev/null || stat -c%s /tmp/test_hc_batch.xlsx)
    if [ "$FILE_SIZE" -gt 0 ]; then
      echo -e "${GREEN}OK (${FILE_SIZE} bytes)${NC}"
    else
      echo -e "${RED}FAILED (empty file)${NC}"
      exit 1
    fi
  else
    echo -e "${RED}FAILED (HTTP $STATUS)${NC}"
    exit 1
  fi
  
  # Test 3b: Export HC Batch (invalid batch_id)
  echo -n "Test HC Batch export (invalid)... "
  STATUS=$(curl -s -w "%{http_code}" -o /dev/null \
    -X GET "$BASE_URL/api/fundraising/export-penghimpunan-website/hc-batch?batch_id=99999" \
    -H "Authorization: Bearer $TOKEN")
  
  if [ "$STATUS" = "404" ]; then
    echo -e "${GREEN}OK${NC}"
  else
    echo -e "${RED}FAILED (expected 404, got $STATUS)${NC}"
    exit 1
  fi
  
  # Test 3c: Export HC Batch (missing param)
  echo -n "Test HC Batch export (missing param)... "
  STATUS=$(curl -s -w "%{http_code}" -o /dev/null \
    -X GET "$BASE_URL/api/fundraising/export-penghimpunan-website/hc-batch" \
    -H "Authorization: Bearer $TOKEN")
  
  if [ "$STATUS" = "422" ]; then
    echo -e "${GREEN}OK${NC}"
  else
    echo -e "${RED}FAILED (expected 422, got $STATUS)${NC}"
    exit 1
  fi
  
  # Test 4a: Export Date Range (valid dates)
  echo -n "Test Date Range export (valid)... "
  DATE_FROM="2026-01-01"
  DATE_TO="2026-06-26"
  STATUS=$(curl -s -w "%{http_code}" -o /tmp/test_date_range.xlsx \
    -X GET "$BASE_URL/api/fundraising/export-penghimpunan-website/date-range?date_from=$DATE_FROM&date_to=$DATE_TO" \
    -H "Authorization: Bearer $TOKEN")
  
  if [ "$STATUS" = "200" ]; then
    FILE_SIZE=$(stat -f%z /tmp/test_date_range.xlsx 2>/dev/null || stat -c%s /tmp/test_date_range.xlsx)
    if [ "$FILE_SIZE" -gt 0 ]; then
      echo -e "${GREEN}OK (${FILE_SIZE} bytes)${NC}"
    else
      echo -e "${RED}FAILED (empty file)${NC}"
      exit 1
    fi
  else
    echo -e "${RED}FAILED (HTTP $STATUS)${NC}"
    exit 1
  fi
  
  # Test 4b: Export Date Range (invalid dates)
  echo -n "Test Date Range export (date_from > date_to)... "
  STATUS=$(curl -s -w "%{http_code}" -o /dev/null \
    -X GET "$BASE_URL/api/fundraising/export-penghimpunan-website/date-range?date_from=2026-06-26&date_to=2026-01-01" \
    -H "Authorization: Bearer $TOKEN")
  
  if [ "$STATUS" = "422" ]; then
    echo -e "${GREEN}OK${NC}"
  else
    echo -e "${RED}FAILED (expected 422, got $STATUS)${NC}"
    exit 1
  fi
  
  # Test 4c: Export Date Range (missing param)
  echo -n "Test Date Range export (missing param)... "
  STATUS=$(curl -s -w "%{http_code}" -o /dev/null \
    -X GET "$BASE_URL/api/fundraising/export-penghimpunan-website/date-range" \
    -H "Authorization: Bearer $TOKEN")
  
  if [ "$STATUS" = "422" ]; then
    echo -e "${GREEN}OK${NC}"
  else
    echo -e "${RED}FAILED (expected 422, got $STATUS)${NC}"
    exit 1
  fi
  
  echo ""
  echo -e "${GREEN}=== All E2E tests passed ===${NC}"
  ```

- [ ] **Make script executable**:
  ```bash
  chmod +x testing/api-e2e/e2e-export-penghimpunan-website.sh
  ```

- [ ] **Create unit tests** (optional, untuk business logic) `apps_zakat/api-python/tests/test_export_service.py`:
  ```python
  import pytest
  from datetime import date
  from app.modules.fundraising.export_service import ExportService
  
  @pytest.mark.asyncio
  async def test_export_hc_batch_success(pool):
      """Test export HC batch dengan valid batch_id"""
      service = ExportService(pool)
      result = await service.export_hc_batch(batch_id=1)
      assert result is not None
      assert len(result.getvalue()) > 0
  
  @pytest.mark.asyncio
  async def test_export_hc_batch_not_found(pool):
      """Test export HC batch dengan invalid batch_id"""
      service = ExportService(pool)
      with pytest.raises(ValueError):
          await service.export_hc_batch(batch_id=99999)
  
  @pytest.mark.asyncio
  async def test_export_date_range_success(pool):
      """Test export date range dengan valid dates"""
      service = ExportService(pool)
      result = await service.export_date_range(
          date_from=date(2026, 1, 1),
          date_to=date(2026, 6, 26)
      )
      assert result is not None
      assert len(result.getvalue()) > 0
  
  @pytest.mark.asyncio
  async def test_export_date_range_invalid_dates(pool):
      """Test export date range dengan invalid dates"""
      service = ExportService(pool)
      with pytest.raises(ValueError):
          await service.export_date_range(
              date_from=date(2026, 6, 26),
              date_to=date(2026, 1, 1)
          )
  ```

---

## Verifikasi & Deployment

```bash
# 1. Restart containers setelah semua layer selesai
cd infra
podman-compose -f docker-compose.zakat.yml restart api-python bff-api web-vue

# 2. Wait for services to be healthy
make health

# 3. Run E2E test script
bash testing/api-e2e/e2e-export-penghimpunan-website.sh

# 4. Manual test di browser
# - Buka http://localhost:5173
# - Login sebagai ADM / test1234
# - Navigate ke Laporan › Export Penghimpunan Website
# - HC Batch tab: Pilih batch → klik Unduh → DonationList_BATCH_XXX.xlsx
# - Date Range tab: Pilih range → klik Unduh → DonorTransactionList_YYYY-MM-DD_YYYY-MM-DD.xlsx
# - Verifikasi: file terunduh, kolom benar, data terisi
```

---

## Completion Checklist

- [ ] **Layer 1**: DWH views created + indexes
- [ ] **Layer 2**: api-python endpoints working (curl test)
- [ ] **Layer 3**: BFF proxy routes registered
- [ ] **Layer 4**: Menu + role_menu seeded di isf_auth_zakat
- [ ] **Layer 5**: Vue page created + route + sidebar
- [ ] **Layer 6**: E2E script passing (all 7 test cases)
- [ ] **Manual verification**: Browser test successful
- [ ] **Commit**: All changes pushed to main

---

## Rollback Plan

Jika ada issue serius:

1. **DB**: `DROP VIEW dwh.v_export_penghimpunan_hc_batch, dwh.v_export_penghimpunan_website;`
2. **API**: Remove router includes dari main.py, remove export_* files
3. **BFF**: Remove routes dari fundraising.py
4. **Menu**: Delete seeded rows dari isf_auth.menu + role_menu_permission
5. **UI**: Revert route + page + sidebar changes
6. **Restart**: `podman-compose restart`

---

## Notes

- **Performance**: DWH views ada index pada batch_id dan donation_date untuk fast filtering
- **Excel generation**: openpyxl handles NULL → empty cell, NUMERIC → formatted dengan 2 decimal places
- **Security**: Menu key check di BFF + api-python, user tidak bisa override batch_id dari payload
- **Soft delete**: Views exclude deleted_at IS NULL — pastikan transaction schema punya kolom ini
- **Product codes**: Hardcoded 8 produk di CASE statement (ZIS, INFAQ, WAKAF, QURAN, SADAQAH, QURBAN, TAHSIN, OTHER) — jika perlu tambah/kurang, update both DWH view dan ExportService.py
