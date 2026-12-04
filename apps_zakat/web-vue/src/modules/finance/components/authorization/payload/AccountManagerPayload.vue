<script setup lang="ts">
import { computed, onMounted, ref, shallowRef } from 'vue'

import { api } from '@/shared/api/client'
import { dmy } from '@/shared/utils/date'
import type { SubmissionRow } from '@/types/authorization'

// [FUND-ZISAM] Renderer payload submission `zisam_internal` / `zisam_external`.
// Update: dibandingkan dengan data SAAT INI dari server (bukan snapshot payload).
// Alamat dan No HP sengaja tidak ditampilkan (PII).

const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

interface TargetRow { target_id?: number | null; year?: number | string; target_amount?: number | string | null }

const isExternal = computed(() => props.submission.entity_type === 'zisam_external')
const kind = computed(() => (isExternal.value ? 'external' : 'internal'))
const isUpdate = computed(() => String(props.payload.action ?? 'create').toLowerCase() === 'edit')
const amId = computed(() => (props.payload.account_manager_id ? Number(props.payload.account_manager_id) : null))

const current = ref<Record<string, any> | null>(null)
const currentLoading = shallowRef(false)
const currentError = shallowRef<string | null>(null)
const supervisorNames = ref<Record<string, string>>({})

async function loadCurrent() {
  if (!isUpdate.value || !amId.value) return
  currentLoading.value = true; currentError.value = null
  try {
    const res = await api.get<any>(`/api/fundraising/account-managers/${kind.value}/${amId.value}`)
    current.value = res?.data ?? null
  } catch {
    currentError.value = 'Data saat ini tidak dapat dimuat — perbandingan tidak tersedia.'
  } finally {
    currentLoading.value = false
  }
}

async function loadSupervisors() {
  try {
    const res = await api.get<any>('/api/fundraising/account-managers/lookup/supervisors')
    for (const s of res?.data ?? []) {
      supervisorNames.value[String(s.account_manager_id)] = `${s.code ?? ''} — ${s.name ?? ''}`
    }
  } catch { /* tampilkan ID bila nama tidak tersedia */ }
}

onMounted(() => { loadCurrent(); loadSupervisors() })

function norm(v: unknown): string { return v === null || v === undefined ? '' : String(v).trim() }

const KIND_LABEL: Record<string, string> = { C: 'Korporat', P: 'Personal' }

interface Field { key: string; label: string; value: string; before: string | null }

function supLabel(id: unknown): string {
  const s = norm(id)
  return s ? (supervisorNames.value[s] ?? `ID ${s}`) : '—'
}

function build(key: string, label: string, fmt: (v: unknown) => string, curKey = key): Field {
  const value = fmt(props.payload[key])
  const cur = current.value
  const diff = isUpdate.value && cur !== null && norm(props.payload[key]) !== norm(cur[curKey])
  return { key, label, value, before: diff ? fmt(cur?.[curKey]) : null }
}

const plain = (v: unknown) => norm(v) || '—'
const dateFmt = (v: unknown) => (norm(v) ? dmy(norm(v)) : '—')

const fields = computed<Field[]>(() => {
  const f: Field[] = []
  if (isExternal.value) {
    f.push(build('name', 'Nama', plain))
    f.push(build('marketer_kind', 'Jenis', v => KIND_LABEL[norm(v)] ?? '—'))
    if (norm(props.payload.marketer_kind) === 'C') f.push(build('cp_name', 'Narahubung', plain))
  } else {
    f.push(build('employee_id', 'Karyawan (NIP)', plain))
    const nm = props.payload.employee_name ?? props.payload.name
    if (nm) f.push({ key: 'employee_name', label: 'Nama', value: norm(nm), before: null })
  }
  f.push(build('supervisor_id', 'Supervisor', supLabel))
  f.push(build('join_date', 'Tgl Bergabung', dateFmt))
  return f
})

const targets = computed<TargetRow[]>(() => (props.payload.targets as TargetRow[] | undefined) ?? [])
const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0 })
const rp = (n: unknown) => (n === null || n === undefined || n === '' ? '—' : 'Rp ' + idr.format(Number(n) || 0))

const targetsChanged = computed(() => {
  if (!isUpdate.value || !current.value) return false
  const pick = (t: TargetRow) => `${norm(t.year)}:${Number(t.target_amount) || 0}`
  const a = targets.value.map(pick).sort().join('|')
  const b = ((current.value.targets ?? []) as TargetRow[]).map(pick).sort().join('|')
  return a !== b
})
const changedCount = computed(() => fields.value.filter(f => f.before !== null).length)
</script>

<template>
  <div>
    <div class="px-6 py-4 flex flex-wrap items-center gap-2">
      <span
        class="inline-block rounded px-2 py-0.5 text-2xs font-bold uppercase tracking-wide"
        :class="isUpdate
          ? 'bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-300'
          : 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300'"
      >{{ isUpdate ? 'Ubah' : 'Tambah' }} ZIS Account Manager {{ isExternal ? 'Independen' : 'Internal' }}</span>
      <span v-if="isUpdate && amId" class="text-xs text-subtle">ID {{ amId }}</span>
      <span v-if="isUpdate && current" class="text-xs text-secondary">
        · {{ changedCount }} field berubah{{ targetsChanged ? ', target berubah' : '' }}
      </span>
      <span v-if="currentLoading" class="text-xs text-subtle">Memuat data saat ini...</span>
      <span v-if="currentError" class="text-xs text-amber-700 dark:text-amber-300">{{ currentError }}</span>
    </div>

    <div class="px-6 py-5 border-t border-border">
      <dl class="grid grid-cols-2 gap-x-8 gap-y-3">
        <div v-for="f in fields" :key="f.key">
          <dt class="text-xs text-subtle mb-0.5">
            {{ f.label }}
            <span v-if="f.before !== null" class="ml-1 rounded bg-amber-100 px-1 text-2xs font-semibold text-amber-700 dark:bg-amber-900/30 dark:text-amber-300">berubah</span>
          </dt>
          <dd class="text-sm font-medium text-foreground break-words">{{ f.value }}</dd>
          <dd v-if="f.before !== null" class="text-xs text-subtle break-words">Sebelumnya: {{ f.before }}</dd>
        </div>
      </dl>
    </div>

    <div v-if="targets.length || targetsChanged" class="px-6 py-5 border-t border-border">
      <p class="text-2xs font-semibold uppercase tracking-wider text-subtle mb-3">
        Target ({{ targets.length }})
        <span v-if="targetsChanged" class="ml-1 rounded bg-amber-100 px-1 text-2xs font-semibold text-amber-700 dark:bg-amber-900/30 dark:text-amber-300">berubah</span>
      </p>
      <div v-if="targets.length" class="overflow-x-auto rounded-lg border border-border">
        <table class="w-full text-xs">
          <thead class="bg-surface-muted text-subtle font-semibold">
            <tr>
              <th class="px-3 py-2 text-left">Tahun</th>
              <th class="px-3 py-2 text-right">Target</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(t, i) in targets" :key="i" class="border-t border-border">
              <td class="px-3 py-2">{{ t.year ?? '—' }}</td>
              <td class="px-3 py-2 text-right font-semibold">{{ rp(t.target_amount) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="text-xs text-subtle">Semua target dihapus.</p>
    </div>
  </div>
</template>
