<script setup lang="ts">
import { computed, onMounted, ref, shallowRef } from 'vue'

import { api } from '@/shared/api/client'
import { dmy } from '@/shared/utils/date'
import type { SubmissionRow } from '@/types/authorization'

// Renderer payload submission `donor_individual` / `donor_corporate` (grup FUND-011).
// Update: dibandingkan dengan data donatur SAAT INI dari server (bukan snapshot di payload,
// agar tidak bisa dipalsukan inputer) — field yang berubah ditandai.

const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

interface FieldDef { key: string; label: string; kind?: 'date' | 'yesno' | 'status' | 'gender' | 'ref'; wide?: boolean }
interface GroupDef { title: string; fields: FieldDef[] }
interface BankRow { bank_account_no?: string; bank_account_name?: string; bank_code?: string }
interface CommitmentRow { account_no?: string; commitment_amount?: number | string | null }

const isIndividual = computed(() => props.submission.entity_type === 'donor_individual')
const kind = computed(() => (isIndividual.value ? 'individual' : 'corporate'))
const isUpdate = computed(() => String(props.payload.action ?? 'create').toLowerCase() === 'update')
const donorId = computed(() => (props.payload.donor_id ? Number(props.payload.donor_id) : null))

const INDIVIDUAL_GROUPS: GroupDef[] = [
  { title: 'Data Personal', fields: [
    { key: 'donor_name', label: 'Nama' },
    { key: 'identity_number', label: 'No. KTP' },
    { key: 'gender', label: 'Jenis Kelamin', kind: 'gender' },
    { key: 'join_date', label: 'Tgl Bergabung', kind: 'date' },
    { key: 'birth_place', label: 'Tempat Lahir' },
    { key: 'birth_date', label: 'Tgl Lahir', kind: 'date' },
    { key: 'npwp', label: 'NPWP' },
    { key: 'npwz', label: 'NPWZ' },
    { key: 'mobile_phone', label: 'No. HP' },
    { key: 'phone_number', label: 'Telepon' },
    { key: 'email', label: 'Email' },
    { key: 'marketer_id', label: 'ZIS Account Manager', kind: 'ref' },
  ] },
  { title: 'Karyawan Internal', fields: [
    { key: 'is_internal_employee', label: 'Karyawan Internal', kind: 'yesno' },
    { key: 'work_identity_number', label: 'NIP' },
    { key: 'work_unit', label: 'Unit Kerja' },
    { key: 'work_position', label: 'Jabatan' },
  ] },
  { title: 'Alamat', fields: [
    { key: 'address_street', label: 'Alamat', wide: true },
    { key: 'address_kelurahan', label: 'Kelurahan' },
    { key: 'address_kecamatan', label: 'Kecamatan' },
    { key: 'address_city', label: 'Kota' },
    { key: 'address_postal_code', label: 'Kode Pos' },
    { key: 'id_propinsi', label: 'Propinsi', kind: 'ref' },
    { key: 'id_negara', label: 'Negara', kind: 'ref' },
  ] },
  { title: 'Pekerjaan / Kantor', fields: [
    { key: 'corporate_name', label: 'Perusahaan' },
    { key: 'job_position', label: 'Posisi' },
    { key: 'office_address', label: 'Alamat Kantor', wide: true },
    { key: 'office_phone_number', label: 'Telepon Kantor' },
  ] },
]

const CORPORATE_GROUPS: GroupDef[] = [
  { title: 'Data Lembaga', fields: [
    { key: 'donor_name', label: 'Nama Donatur' },
    { key: 'corporation', label: 'Badan Usaha' },
    { key: 'siupp', label: 'SIUP' },
    { key: 'join_date', label: 'Tgl Bergabung', kind: 'date' },
    { key: 'npwp', label: 'NPWP' },
    { key: 'npwz', label: 'NPWZ' },
    { key: 'phone_number', label: 'Telepon' },
    { key: 'fax', label: 'Fax' },
    { key: 'marketer_id', label: 'ZIS Account Manager', kind: 'ref' },
  ] },
  { title: 'Narahubung', fields: [
    { key: 'cp_name', label: 'Nama' },
    { key: 'cp_phone', label: 'Telepon' },
    { key: 'cp_mobile', label: 'No. HP' },
    { key: 'cp_email', label: 'Email' },
  ] },
  { title: 'Alamat', fields: [
    { key: 'address_street', label: 'Alamat', wide: true },
    { key: 'address_kelurahan', label: 'Kelurahan' },
    { key: 'address_kecamatan', label: 'Kecamatan' },
    { key: 'address_city', label: 'Kota' },
    { key: 'address_postal_code', label: 'Kode Pos' },
    { key: 'id_propinsi', label: 'Propinsi', kind: 'ref' },
    { key: 'id_negara', label: 'Negara', kind: 'ref' },
  ] },
]

const groups = computed(() => (isIndividual.value ? INDIVIDUAL_GROUPS : CORPORATE_GROUPS))

// ── Lookup nama (propinsi / negara / marketer) ───────────────────────────────
const refNames = ref<Record<string, Record<string, string>>>({ id_propinsi: {}, id_negara: {}, marketer_id: {} })

async function loadLookups() {
  try {
    const [prov, ctry, mkt] = await Promise.all([
      api.get<any>('/api/fundraising/donors/lookup/provinces'),
      api.get<any>('/api/fundraising/donors/lookup/countries'),
      api.get<any>('/api/fundraising/donors/lookup/marketers'),
    ])
    for (const p of prov?.data ?? []) refNames.value.id_propinsi[String(p.id_propinsi)] = p.province_name
    for (const c of ctry?.data ?? []) refNames.value.id_negara[String(c.id_negara)] = c.country_name
    for (const m of mkt?.data ?? []) {
      refNames.value.marketer_id[String(m.marketer_id)] = `${m.marketer_code ?? ''} — ${m.marketer_name ?? ''}`
    }
  } catch { /* nama tidak tersedia → tampilkan ID */ }
}

// ── Data donatur saat ini (untuk diff pada update) ───────────────────────────
const current = ref<Record<string, any> | null>(null)
const currentLoading = shallowRef(false)
const currentError = shallowRef<string | null>(null)

async function loadCurrent() {
  if (!isUpdate.value || !donorId.value) return
  currentLoading.value = true; currentError.value = null
  try {
    const res = await api.get<any>(`/api/fundraising/donors/${kind.value}/${donorId.value}`)
    current.value = res?.data ?? null
  } catch {
    currentError.value = 'Data donatur saat ini tidak dapat dimuat — perbandingan tidak tersedia.'
  } finally {
    currentLoading.value = false
  }
}

onMounted(() => { loadLookups(); loadCurrent() })

// ── Format nilai ─────────────────────────────────────────────────────────────
const GENDER: Record<string, string> = { L: 'Laki-laki', P: 'Perempuan' }

function norm(v: unknown): string {
  return v === null || v === undefined ? '' : String(v).trim()
}

function show(f: FieldDef, raw: unknown): string {
  const s = norm(raw)
  if (!s) return '—'
  switch (f.kind) {
    case 'date': return dmy(s)
    case 'yesno': return s === 'T' ? 'Ya' : 'Tidak'
    case 'status': return s === 'A' ? 'Aktif' : 'NonAktif'
    case 'gender': return GENDER[s] ?? s
    case 'ref': return refNames.value[f.key]?.[s] ?? `ID ${s}`
    default: return s
  }
}

function changed(f: FieldDef): boolean {
  if (!isUpdate.value || !current.value) return false
  return norm(props.payload[f.key]) !== norm(current.value[f.key])
}

const rowsByGroup = computed(() =>
  groups.value.map(g => ({
    title: g.title,
    fields: g.fields
      .map(f => ({
        f,
        value: show(f, props.payload[f.key]),
        before: changed(f) ? show(f, current.value?.[f.key]) : null,
        wide: f.wide,
      }))
      // sembunyikan field kosong di kedua sisi
      .filter(r => r.value !== '—' || r.before !== null),
  })).filter(g => g.fields.length > 0),
)

const changedCount = computed(() =>
  groups.value.reduce((n, g) => n + g.fields.filter(changed).length, 0),
)

// ── Rekening bank & komitmen ─────────────────────────────────────────────────
const banks = computed<BankRow[]>(() => (props.payload.bank_accounts as BankRow[] | undefined) ?? [])
const commitments = computed<CommitmentRow[]>(() => (props.payload.commitments as CommitmentRow[] | undefined) ?? [])

const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0 })
const rp = (n: unknown) => (n === null || n === undefined || n === '' ? '—' : 'Rp ' + idr.format(Number(n) || 0))

function sameList(a: unknown[], b: unknown[], pick: (x: any) => string): boolean {
  const sa = a.map(pick).sort().join('|')
  const sb = b.map(pick).sort().join('|')
  return sa === sb
}
const banksChanged = computed(() =>
  isUpdate.value && !!current.value
  && !sameList(banks.value, current.value.bank_accounts ?? [], b => `${norm(b.bank_code)}:${norm(b.bank_account_no)}:${norm(b.bank_account_name)}`),
)
const commitmentsChanged = computed(() =>
  isUpdate.value && !!current.value
  && !sameList(commitments.value, current.value.commitments ?? [], c => `${norm(c.account_no)}:${Number(c.commitment_amount) || 0}`),
)
</script>

<template>
  <div>
    <!-- Ringkasan aksi -->
    <div class="px-6 py-4 flex flex-wrap items-center gap-2">
      <span
        class="inline-block rounded px-2 py-0.5 text-2xs font-bold uppercase tracking-wide"
        :class="isUpdate
          ? 'bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-300'
          : 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300'"
      >{{ isUpdate ? 'Ubah donatur' : 'Donatur baru' }}</span>
      <span v-if="isUpdate && donorId" class="text-xs text-subtle">ID Donatur {{ donorId }}</span>
      <span v-if="isUpdate && current" class="text-xs text-secondary">
        · {{ changedCount }} field berubah{{ banksChanged ? ', rekening bank berubah' : '' }}{{ commitmentsChanged ? ', komitmen berubah' : '' }}
      </span>
      <span v-if="currentLoading" class="text-xs text-subtle">Memuat data saat ini...</span>
      <span v-if="currentError" class="text-xs text-amber-700 dark:text-amber-300">{{ currentError }}</span>
    </div>

    <!-- Section field -->
    <div v-for="g in rowsByGroup" :key="g.title" class="px-6 py-5 border-t border-border">
      <p class="text-2xs font-semibold uppercase tracking-wider text-subtle mb-3">{{ g.title }}</p>
      <dl class="grid grid-cols-2 gap-x-8 gap-y-3">
        <div v-for="r in g.fields" :key="r.f.key" :class="r.wide ? 'col-span-2' : ''">
          <dt class="text-xs text-subtle mb-0.5">
            {{ r.f.label }}
            <span v-if="r.before !== null" class="ml-1 rounded bg-amber-100 px-1 text-2xs font-semibold text-amber-700 dark:bg-amber-900/30 dark:text-amber-300">berubah</span>
          </dt>
          <dd class="text-sm font-medium text-foreground break-words">{{ r.value }}</dd>
          <dd v-if="r.before !== null" class="text-xs text-subtle break-words">Sebelumnya: {{ r.before }}</dd>
        </div>
      </dl>
    </div>

    <!-- Rekening bank -->
    <div v-if="banks.length || banksChanged" class="px-6 py-5 border-t border-border">
      <p class="text-2xs font-semibold uppercase tracking-wider text-subtle mb-3">
        Rekening Bank ({{ banks.length }})
        <span v-if="banksChanged" class="ml-1 rounded bg-amber-100 px-1 text-2xs font-semibold text-amber-700 dark:bg-amber-900/30 dark:text-amber-300">berubah</span>
      </p>
      <div v-if="banks.length" class="overflow-x-auto rounded-lg border border-border">
        <table class="w-full text-xs">
          <thead class="bg-surface-muted text-subtle font-semibold">
            <tr>
              <th class="px-3 py-2 text-left">Bank</th>
              <th class="px-3 py-2 text-left">No. Rekening</th>
              <th class="px-3 py-2 text-left">Atas Nama</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(b, i) in banks" :key="i" class="border-t border-border">
              <td class="px-3 py-2">{{ b.bank_code || '—' }}</td>
              <td class="px-3 py-2">{{ b.bank_account_no || '—' }}</td>
              <td class="px-3 py-2">{{ b.bank_account_name || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="text-xs text-subtle">Semua rekening bank dihapus.</p>
    </div>

    <!-- Komitmen -->
    <div v-if="commitments.length || commitmentsChanged" class="px-6 py-5 border-t border-border">
      <p class="text-2xs font-semibold uppercase tracking-wider text-subtle mb-3">
        Komitmen ({{ commitments.length }})
        <span v-if="commitmentsChanged" class="ml-1 rounded bg-amber-100 px-1 text-2xs font-semibold text-amber-700 dark:bg-amber-900/30 dark:text-amber-300">berubah</span>
      </p>
      <div v-if="commitments.length" class="overflow-x-auto rounded-lg border border-border">
        <table class="w-full text-xs">
          <thead class="bg-surface-muted text-subtle font-semibold">
            <tr>
              <th class="px-3 py-2 text-left">Akun</th>
              <th class="px-3 py-2 text-right">Jumlah</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(c, i) in commitments" :key="i" class="border-t border-border">
              <td class="px-3 py-2">{{ c.account_no || '—' }}</td>
              <td class="px-3 py-2 text-right font-semibold">{{ rp(c.commitment_amount) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="text-xs text-subtle">Semua komitmen dihapus.</p>
    </div>
  </div>
</template>
