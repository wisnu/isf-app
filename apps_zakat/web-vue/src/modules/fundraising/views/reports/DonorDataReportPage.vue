<script setup lang="ts">
import { shallowRef, watch } from 'vue'

import ReportActions from '@/modules/fundraising/components/ReportActions.vue'
import ReportTable from '@/modules/fundraising/components/ReportTable.vue'
import type { ReportColumn } from '@/modules/fundraising/components/ReportTable.vue'
import { useFundraisingReport } from '@/modules/fundraising/composables/useFundraisingReport'
import { validateOptionalDateRange } from '@/modules/fundraising/utils/report-validation'
import DateField from '@/shared/components/DateField.vue'

const donorType = shallowRef<'' | 'I' | 'C'>('')
const joinFrom = shallowRef<string | null>(null)
const joinTo = shallowRef<string | null>(null)

const report = useFundraisingReport({
  path: '/api/fundraising/report/donor-data',
  filename: 'DataDonatur.xlsx',
  validate: () => validateOptionalDateRange(joinFrom.value, joinTo.value),
  params: () => ({
    donor_type: donorType.value,
    join_date_from: joinFrom.value,
    join_date_to: joinTo.value,
  }),
})
watch([donorType, joinFrom, joinTo], () => report.reset())

const columns: ReportColumn[] = [
  { key: 'donor_no', label: 'No. Donatur' },
  { key: 'donor_type_label', label: 'Jenis Donatur' },
  { key: 'donor_name', label: 'Nama Donatur' },
  { key: 'work_identity_number', label: 'NIP/Identitas' },
  { key: 'join_date', label: 'Tgl Bergabung', type: 'date' },
  { key: 'gender', label: 'JK' },
  { key: 'birth_place', label: 'Tempat Lahir' },
  { key: 'birth_date', label: 'Tgl Lahir', type: 'date' },
  { key: 'marital_state', label: 'Status Nikah' },
  { key: 'npwp', label: 'NPWP' },
  { key: 'npwz', label: 'NPWZ' },
  { key: 'donor_group', label: 'Kelompok' },
  { key: 'status', label: 'Status' },
  { key: 'is_internal_employee', label: 'Pegawai Internal' },
  { key: 'address_street', label: 'Alamat' },
  { key: 'address_kelurahan', label: 'Kelurahan' },
  { key: 'address_kecamatan', label: 'Kecamatan' },
  { key: 'address_city', label: 'Kota' },
  { key: 'phone_number', label: 'Telepon' },
  { key: 'mobile_phone', label: 'HP' },
  { key: 'fax', label: 'Fax' },
  { key: 'email', label: 'Email' },
  { key: 'work_area_initial_name', label: 'Inisial Wilayah Kerja' },
  { key: 'work_area_name', label: 'Wilayah Kerja' },
  { key: 'work_unit', label: 'Unit Kerja' },
  { key: 'work_business_area', label: 'Area Bisnis' },
  { key: 'work_position', label: 'Posisi Kerja' },
  { key: 'field_of_work_name', label: 'Bidang Pekerjaan' },
  { key: 'economic_sector', label: 'Sektor Ekonomi' },
  { key: 'corporate_name', label: 'Nama Korporat' },
  { key: 'job_position', label: 'Jabatan' },
  { key: 'office_address', label: 'Alamat Kantor' },
  { key: 'office_kelurahan', label: 'Kelurahan Kantor' },
  { key: 'office_kecamatan', label: 'Kecamatan Kantor' },
  { key: 'office_city', label: 'Kota Kantor' },
  { key: 'office_phone_number', label: 'Telepon Kantor' },
]
</script>

<template>
  <div class="space-y-4">
    <div>
      <h1 class="text-xl font-bold tracking-tight">Laporan Data Donatur</h1>
      <p class="text-sm text-muted">Daftar donatur individu dan korporat</p>
    </div>
    <div class="space-y-4 rounded-xl border border-border bg-surface p-4" data-guide="donor-data.filters">
      <div class="flex flex-wrap items-end gap-4">
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Jenis Donatur</label>
          <select
            v-model="donorType"
            class="h-9 rounded-md border border-border-strong bg-surface px-3 text-sm"
          >
            <option value="">Semua</option>
            <option value="I">Individu</option>
            <option value="C">Korporat</option>
          </select>
        </div>
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Tanggal Bergabung Dari</label>
          <DateField v-model="joinFrom" />
        </div>
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Sampai</label>
          <DateField v-model="joinTo" />
        </div>
      </div>
      <ReportActions :report="report" />
    </div>

    <div v-if="!report.hasLoaded.value" class="rounded-xl border border-border bg-surface/30 p-10 text-center text-sm italic text-muted">Pilih filter lalu klik Tampilkan</div>
    <ReportTable v-else :report="report" :columns="columns" />
  </div>
</template>
