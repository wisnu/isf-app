<script setup lang="ts">
import { computed, onMounted, ref, shallowRef } from 'vue'

import { api } from '@/shared/api/client'
import { dmy } from '@/shared/utils/date'
import type { SubmissionRow } from '@/types/authorization'

// Renderer payload submission `hr_employee` (action create|edit). PII dimasker: no. identitas &
// rekening hanya 4 digit terakhir, gaji pokok TIDAK ditampilkan (hanya penanda berubah/diisi).
// Edit: dibandingkan dengan data karyawan SAAT INI dari server (bukan snapshot payload).

const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

type Kind = 'date' | 'gender' | 'status' | 'mask' | 'secret'
interface FieldDef { key: string; label: string; kind?: Kind }

const isEdit = computed(() => String(props.payload.action ?? 'create').toLowerCase() === 'edit')
const employeeId = computed(() => String(props.payload.employee_id ?? ''))

const STATUS_LABEL: Record<string, string> = { T: 'Tetap', K: 'Kontrak', M: 'Magang', S: 'Staff Ahli' }
const GENDER_LABEL: Record<string, string> = { L: 'Laki-laki', P: 'Perempuan' }

const FIELDS: FieldDef[] = [
  { key: 'full_name', label: 'Nama Lengkap' },
  { key: 'initial_name', label: 'Inisial' },
  { key: 'gender', label: 'Jenis Kelamin', kind: 'gender' },
  { key: 'birth_place', label: 'Tempat Lahir' },
  { key: 'birth_date', label: 'Tgl Lahir', kind: 'date' },
  { key: 'identity_number', label: 'No. Identitas', kind: 'mask' },
  { key: 'employment_status', label: 'Status Karyawan', kind: 'status' },
  { key: 'entry_date', label: 'Tgl Masuk', kind: 'date' },
  { key: 'work_unit_id', label: 'Bidang Kerja (kode)' },
  { key: 'position_id', label: 'Jabatan (kode)' },
  { key: 'rank', label: 'Grade' },
  { key: 'supervisor_id', label: 'Atasan (NIP)' },
  { key: 'attendance_id', label: 'ID Absensi' },
  { key: 'mobile_personal', label: 'HP Pribadi', kind: 'mask' },
  { key: 'personal_email', label: 'Email Pribadi' },
  { key: 'corporate_email', label: 'Email Kantor' },
  { key: 'account_no', label: 'No. Rekening', kind: 'mask' },
  { key: 'basic_salary', label: 'Gaji Pokok', kind: 'secret' },
]
const CHILD_LABELS: [string, string][] = [
  ['families', 'Keluarga'],
  ['formal_educations', 'Pendidikan Formal'],
  ['nonformal_educations', 'Pendidikan Non-Formal'],
  ['work_experiences', 'Riwayat Pekerjaan'],
  ['organization_experiences', 'Riwayat Organisasi'],
  ['training_seminars', 'Training & Seminar'],
]

const current = ref<Record<string, any> | null>(null)
const loadingCurrent = shallowRef(false)
const currentError = shallowRef<string | null>(null)

async function loadCurrent() {
  if (!isEdit.value || !employeeId.value) return
  loadingCurrent.value = true
  currentError.value = null
  try {
    current.value = await api.get<Record<string, any>>(`/api/hr/employees/${encodeURIComponent(employeeId.value)}`)
  } catch {
    currentError.value = 'Data karyawan saat ini tidak dapat dimuat — penanda perubahan tidak tersedia.'
  } finally {
    loadingCurrent.value = false
  }
}
onMounted(loadCurrent)

function present(v: unknown): boolean {
  return v !== null && v !== undefined && v !== ''
}
function mask(v: unknown): string {
  const s = String(v)
  return s.length <= 4 ? '••••' : `••••${s.slice(-4)}`
}
function show(f: FieldDef, v: unknown): string {
  if (!present(v)) return '—'
  switch (f.kind) {
    case 'date': return dmy(String(v))
    case 'gender': return GENDER_LABEL[String(v)] ?? String(v)
    case 'status': return STATUS_LABEL[String(v)] ?? String(v)
    case 'mask': return mask(v)
    case 'secret': return 'Diisi (tidak ditampilkan)'
    default: return String(v)
  }
}
function changed(f: FieldDef): boolean {
  if (!isEdit.value || !current.value) return false
  if (!(f.key in props.payload)) return false
  const a = props.payload[f.key]
  const b = current.value[f.key]
  if (b === undefined) return false
  if (!present(a) && !present(b)) return false
  return String(a ?? '') !== String(b ?? '')
}

const rows = computed(() =>
  FIELDS.filter((f) => present(props.payload[f.key])).map((f) => ({
    ...f,
    value: show(f, props.payload[f.key]),
    changed: changed(f),
  })),
)
const childCounts = computed(() =>
  CHILD_LABELS.filter(([k]) => Array.isArray(props.payload[k])).map(([k, label]) => ({
    label,
    count: (props.payload[k] as unknown[]).length,
  })),
)
</script>

<template>
  <div class="max-lg:min-w-0 max-lg:break-words max-lg:px-4 space-y-3">
    <div class="rounded border border-border bg-surface-muted px-3 py-2 text-xs">
      <span class="font-semibold">{{ isEdit ? 'Ubah data karyawan' : 'Karyawan baru' }}</span>
      · NIP <span class="font-mono">{{ employeeId }}</span>
    </div>
    <p v-if="loadingCurrent" class="text-xs text-muted">Memuat data saat ini...</p>
    <p v-if="currentError" class="text-xs text-muted italic">{{ currentError }}</p>

    <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-1.5">
      <div v-for="r in rows" :key="r.key" class="grid grid-cols-1 sm:grid-cols-[9rem_1fr] gap-2">
        <dt class="text-xs text-muted">{{ r.label }}</dt>
        <dd class="text-xs text-foreground break-words">
          {{ r.value }}
          <span
            v-if="r.changed"
            class="ml-1 inline-flex items-center rounded-full px-1.5 py-px text-2xs font-semibold bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300"
          >Berubah</span>
        </dd>
      </div>
    </dl>

    <div v-if="childCounts.length" class="rounded border border-border">
      <p class="px-3 py-1.5 border-b border-border text-2xs font-semibold uppercase tracking-wide text-muted">Data rinci (jumlah baris)</p>
      <ul class="divide-y divide-border">
        <li v-for="c in childCounts" :key="c.label" class="px-3 py-1 text-xs flex justify-between">
          <span>{{ c.label }}</span><span class="tabular-nums">{{ c.count }}</span>
        </li>
      </ul>
    </div>
  </div>
</template>
