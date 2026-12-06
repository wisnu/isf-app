<script setup lang="ts">
import { computed, onMounted, ref, shallowRef } from 'vue'

import { api } from '@/shared/api/client'
import { dmy } from '@/shared/utils/date'
import type { SubmissionRow } from '@/types/authorization'

const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

const isDepreciation = computed(() => props.submission.entity_type === 'ga_asset_depreciation')
const assetId = computed(() => (props.payload.asset_id ? Number(props.payload.asset_id) : null))

const fmtIdr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0, maximumFractionDigits: 2 })
const rp = (n: unknown) => (n === null || n === undefined || n === '' ? '—' : 'Rp ' + fmtIdr.format(Number(n) || 0))

const CATEGORY_LABEL: Record<string, string> = { T: 'Aset Tetap', K: 'Aset Kelolaan' }
const STATUS_LABEL: Record<string, string> = { '1': 'Tersedia', '2': 'Dihapuskan' }
const RETIRE_LABEL: Record<string, string> = { '1': 'Dijual', '2': 'Dihibahkan', '3': 'Rusak', '4': 'Hilang' }
const FUND_LABEL: Record<number, string> = {
  1: 'Zakat',
  2: 'Infaq Terikat',
  3: 'Infaq Tidak Terikat',
  4: 'Wakaf',
}

// ── Depreciation payload ─────────────────────────────────────────────────────
const deprSummary = computed(() => props.payload.summary ?? {})
const deprRows = computed<Record<string, any>[]>(() => props.payload.preview_rows ?? [])

// ── Mutation payload (load current live asset from server, NEVER trust payload.before) ──
const current = ref<Record<string, any> | null>(null)
const loadingCurrent = shallowRef(false)
const currentError = shallowRef<string | null>(null)

async function loadCurrentAsset() {
  if (isDepreciation.value || !assetId.value) return
  loadingCurrent.value = true
  currentError.value = null
  try {
    current.value = await api.get<Record<string, any>>(`/api/generalaffair/assets/${assetId.value}`)
  } catch {
    currentError.value = 'Data aset saat ini tidak dapat dimuat — perbandingan tidak tersedia.'
  } finally {
    loadingCurrent.value = false
  }
}

interface MutationFieldDef {
  key: string
  label: string
  kind?: 'date' | 'amount' | 'category' | 'fund' | 'status' | 'retire' | 'yesno'
}

const MUTATION_FIELDS: MutationFieldDef[] = [
  { key: 'register_number', label: 'No. Register' },
  { key: 'name', label: 'Nama Asset' },
  { key: 'model', label: 'Model / Merk' },
  { key: 'category', label: 'Kategori', kind: 'category' },
  { key: 'fund_entity', label: 'Jenis Dana', kind: 'fund' },
  { key: 'register_date', label: 'Tgl Perolehan', kind: 'date' },
  { key: 'init_value', label: 'Nilai Perolehan', kind: 'amount' },
  { key: 'is_insured', label: 'Berasuransi', kind: 'yesno' },
  { key: 'insurance_due_date', label: 'Jatuh Tempo Asuransi', kind: 'date' },
  { key: 'stnk_due_date', label: 'Perpanjangan STNK', kind: 'date' },
  { key: 'status', label: 'Status Aset', kind: 'status' },
  { key: 'retire_date', label: 'Tgl Penghapusan', kind: 'date' },
  { key: 'retire_reason', label: 'Alasan Penghapusan', kind: 'retire' },
  { key: 'retire_description', label: 'Keterangan Penghapusan' },
  { key: 'description', label: 'Deskripsi' },
]

function norm(v: unknown): string {
  return v === null || v === undefined ? '' : String(v).trim()
}

function formatField(f: MutationFieldDef, raw: unknown): string {
  const s = norm(raw)
  if (!s) return '—'
  switch (f.kind) {
    case 'date': return dmy(s)
    case 'amount': return rp(raw)
    case 'category': return CATEGORY_LABEL[s] ?? s
    case 'fund': return FUND_LABEL[Number(s)] ?? s
    case 'status': return STATUS_LABEL[s] ?? s
    case 'retire': return RETIRE_LABEL[s] ?? s
    case 'yesno': return s === 'T' ? 'Ya' : 'Tidak'
    default: return s
  }
}

function isFieldChanged(f: MutationFieldDef): boolean {
  if (!current.value) return false
  if (f.kind === 'amount') {
    return Number(props.payload[f.key] ?? 0) !== Number(current.value[f.key] ?? 0)
  }
  return norm(props.payload[f.key]) !== norm(current.value[f.key])
}

const mutationRows = computed(() =>
  MUTATION_FIELDS.map(f => ({
    f,
    value: formatField(f, props.payload[f.key]),
    before: isFieldChanged(f) ? formatField(f, current.value?.[f.key]) : null,
  })).filter(r => r.value !== '—' || r.before !== null),
)

onMounted(loadCurrentAsset)
</script>

<template>
  <div>
    <!-- 1. Proses Depresiasi Aset -->
    <template v-if="isDepreciation">
      <div class="px-6 py-4 space-y-3">
        <div class="flex flex-wrap items-center gap-2">
          <span class="inline-block rounded px-2 py-0.5 text-2xs font-bold uppercase tracking-wide bg-indigo-100 text-indigo-700 dark:bg-indigo-500/20 dark:text-indigo-300">
            Depresiasi Tahun {{ payload.year }}
          </span>
          <span class="text-xs text-muted">Cabang {{ payload.branch_code || submission.branch_code }}</span>
        </div>

        <div class="grid grid-cols-3 gap-3">
          <div class="rounded-lg border border-border bg-surface-muted p-3">
            <p class="text-2xs text-muted uppercase">Total Aset</p>
            <p class="text-sm font-bold text-foreground tabular-nums">{{ deprSummary.total_assets ?? 0 }}</p>
          </div>
          <div class="rounded-lg border border-border bg-surface-muted p-3">
            <p class="text-2xs text-muted uppercase">Total Transaksi</p>
            <p class="text-sm font-bold text-foreground tabular-nums">{{ deprSummary.total_transactions ?? 0 }}</p>
          </div>
          <div class="rounded-lg border border-border bg-surface-muted p-3">
            <p class="text-2xs text-muted uppercase">Total Nominal</p>
            <p class="text-sm font-bold text-foreground tabular-nums">{{ rp(deprSummary.total_amount) }}</p>
          </div>
        </div>
      </div>

      <div v-if="deprRows.length" class="px-6 py-4 border-t border-border">
        <p class="text-2xs font-semibold uppercase tracking-wider text-subtle mb-2">
          Rincian Jadwal Depresiasi ({{ deprRows.length }} baris)
        </p>
        <div class="overflow-x-auto rounded-lg border border-border">
          <table class="w-full text-xs">
            <thead class="bg-surface-muted text-muted font-semibold">
              <tr>
                <th class="px-3 py-2 text-left">Tgl</th>
                <th class="px-3 py-2 text-left">No. Reg</th>
                <th class="px-3 py-2 text-left">Nama Asset</th>
                <th class="px-3 py-2 text-center">Ke-</th>
                <th class="px-3 py-2 text-right">Nominal</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(r, i) in deprRows" :key="i" class="border-t border-border">
                <td class="px-3 py-1.5 whitespace-nowrap">{{ dmy(r.process_date) }}</td>
                <td class="px-3 py-1.5 font-mono text-secondary">{{ r.register_number }}</td>
                <td class="px-3 py-1.5">{{ r.asset_name }}</td>
                <td class="px-3 py-1.5 text-center tabular-nums">{{ r.depreciation_sequence }}</td>
                <td class="px-3 py-1.5 text-right font-semibold tabular-nums">{{ rp(r.amount) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>

    <!-- 2. Mutasi / Penghapusan Aset -->
    <template v-else>
      <div class="px-6 py-4 flex flex-wrap items-center gap-2">
        <span
          class="inline-block rounded px-2 py-0.5 text-2xs font-bold uppercase tracking-wide"
          :class="payload.status === '2'
            ? 'bg-red-100 text-red-700 dark:bg-red-500/20 dark:text-red-300'
            : 'bg-amber-100 text-amber-700 dark:bg-amber-500/20 dark:text-amber-300'"
        >
          {{ payload.status === '2' ? 'Penghapusan Aset' : 'Ubah Nilai Perolehan' }}
        </span>
        <span v-if="assetId" class="text-xs text-subtle">ID Aset #{{ assetId }}</span>
        <span v-if="loadingCurrent" class="text-xs text-subtle">Memuat data saat ini...</span>
        <span v-if="currentError" class="text-xs text-amber-700 dark:text-amber-300">{{ currentError }}</span>
      </div>

      <div class="px-6 py-4 border-t border-border">
        <dl class="grid grid-cols-2 gap-x-8 gap-y-3">
          <div v-for="r in mutationRows" :key="r.f.key">
            <dt class="text-xs text-subtle mb-0.5">
              {{ r.f.label }}
              <span
                v-if="r.before !== null"
                class="ml-1 rounded bg-amber-100 px-1 text-2xs font-semibold text-amber-700 dark:bg-amber-500/20 dark:text-amber-300"
              >
                berubah
              </span>
            </dt>
            <dd class="text-sm font-medium text-foreground break-words">{{ r.value }}</dd>
            <dd v-if="r.before !== null" class="text-xs text-subtle break-words">Sebelumnya: {{ r.before }}</dd>
          </div>
        </dl>
      </div>
    </template>
  </div>
</template>
