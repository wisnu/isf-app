<script setup lang="ts">
import { CheckCircle2, Eye, FileSpreadsheet } from 'lucide-vue-next'
import { computed, ref, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import { useToast } from '@/shared/composables/useToast'
import { usePermission } from '@/shared/composables/usePermission'
import type { MenuKey } from '@/shared/constants/menu-keys'
import { dmy } from '@/shared/utils/date'

import {
  ATTENDANCE_STATUS_LABEL,
  type ImportCommitResponse,
  type ImportPreviewResponse,
} from '@/modules/hr/types/attendance'

// Import absensi Excel (format single-employee legacy). Alur: unggah → preview (server
// memvalidasi & menyimpan hasil sementara dengan preview_token) → commit memakai token itu.
// Halaman ini HRD-only; BFF/API menolak non-HR (403).
const MENU_KEY: MenuKey = 'hr.attendance.import'
const ALLOWED_EXT = ['.xls', '.xlsx']

const toast = useToast()
const { canAdd } = usePermission(MENU_KEY)

const fileInput = ref<HTMLInputElement | null>(null)
const selectedFile = shallowRef<File | null>(null)
const previewing = shallowRef(false)
const committing = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const preview = ref<ImportPreviewResponse | null>(null)
const result = ref<ImportCommitResponse | null>(null)

// Label alasan baris tidak valid dari api-python (service._classify & import_parser).
const REASON_LABEL: Record<string, string> = {
  TANGGAL_MASA_DEPAN: 'Tanggal di masa depan',
  DUPLIKAT_DI_FILE: 'Tanggal ganda dalam file',
  SUDAH_ADA: 'Absensi pada tanggal tersebut sudah ada',
  SIMBOL_KOSONG: 'Simbol absensi kosong',
  SIMBOL_TIDAK_VALID: 'Simbol absensi tidak valid',
}
function reasonText(code: string): string {
  return REASON_LABEL[code] ?? code
}

const canCommit = computed(() => !!preview.value?.preview_token && preview.value.summary.valid_rows > 0)

function onFileChange(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0] ?? null
  errorMsg.value = null
  preview.value = null
  result.value = null
  if (file) {
    const name = file.name.toLowerCase()
    if (!ALLOWED_EXT.some((ext) => name.endsWith(ext))) {
      selectedFile.value = null
      input.value = ''
      errorMsg.value = 'Format file harus .xls atau .xlsx'
      toast.error(errorMsg.value)
      return
    }
  }
  selectedFile.value = file
}

async function runPreview() {
  if (!selectedFile.value) return
  previewing.value = true
  errorMsg.value = null
  result.value = null
  try {
    const fd = new FormData()
    fd.append('file', selectedFile.value)
    preview.value = await api.upload<ImportPreviewResponse>('/api/hr/attendance/import/preview', fd)
    toast.success(`Preview siap: ${preview.value.summary.valid_rows} baris valid`, 3000)
  } catch (e) {
    preview.value = null
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memproses file Excel'
    toast.error(errorMsg.value, 3000)
  } finally {
    previewing.value = false
  }
}

async function runCommit() {
  if (!preview.value?.preview_token) return
  committing.value = true
  errorMsg.value = null
  try {
    result.value = await api.post<ImportCommitResponse>('/api/hr/attendance/import/commit', {
      preview_token: preview.value.preview_token,
    })
    const r = result.value
    toast.success(`Import selesai: ${r.succeeded_count} berhasil, ${r.failed_count} gagal`, 4000)
    // Token sudah dipakai (sekali pakai): kosongkan preview agar tidak commit ganda.
    preview.value = null
    selectedFile.value = null
    if (fileInput.value) fileInput.value.value = ''
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal menyimpan hasil import'
    toast.error(errorMsg.value, 4000)
  } finally {
    committing.value = false
  }
}

function resetAll() {
  preview.value = null
  result.value = null
  selectedFile.value = null
  errorMsg.value = null
  if (fileInput.value) fileInput.value.value = ''
}
</script>

<template>
  <div class="p-3 sm:p-4 space-y-3">
    <Alert v-if="errorMsg" variant="destructive">{{ errorMsg }}</Alert>

    <!-- Langkah 1: pilih file -->
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border">
        <h2 class="text-sm font-semibold text-foreground">1. Unggah File Excel</h2>
        <p class="text-2xs text-muted mt-0.5">Format .xls atau .xlsx sesuai template absensi per karyawan.</p>
      </div>
      <div class="px-4 py-4 flex flex-wrap items-center gap-3">
        <label class="inline-flex items-center gap-2 text-xs">
          <span class="sr-only">Pilih file Excel absensi</span>
          <input
            ref="fileInput"
            type="file"
            accept=".xls,.xlsx"
            class="block text-xs text-secondary file:mr-3 file:rounded file:border file:border-border-strong file:bg-surface file:px-3 file:py-1.5 file:text-xs file:text-foreground hover:file:bg-surface-muted"
            :disabled="!canAdd || previewing || committing"
            @change="onFileChange"
          />
        </label>
        <div v-if="selectedFile" class="inline-flex items-center gap-1.5 text-xs text-muted">
          <FileSpreadsheet class="w-3.5 h-3.5" aria-hidden="true" />
          <span class="truncate max-w-xs">{{ selectedFile.name }}</span>
        </div>
        <Button size="sm" :disabled="!canAdd || !selectedFile || previewing || committing" @click="runPreview">
          <Eye class="w-3.5 h-3.5 mr-1.5" aria-hidden="true" />
          {{ previewing ? 'Memproses...' : 'Preview' }}
        </Button>
        <Button v-if="preview || result || selectedFile" variant="outline" size="sm" :disabled="previewing || committing" @click="resetAll">
          Reset
        </Button>
      </div>
    </div>

    <!-- Langkah 2: hasil preview -->
    <div v-if="preview" class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 class="text-sm font-semibold text-foreground">2. Pratinjau Import</h2>
          <p class="text-xs text-muted mt-0.5">
            Karyawan:
            <span class="font-mono">{{ preview.employee.employee_id }}</span>
            — {{ preview.employee.full_name }}
          </p>
        </div>
        <div class="flex flex-wrap items-center gap-3 text-xs tabular-nums">
          <span class="text-muted">Total baris: <b class="text-foreground">{{ preview.summary.total_rows }}</b></span>
          <span class="text-muted">Valid: <b class="text-emerald-700 dark:text-emerald-300">{{ preview.summary.valid_rows }}</b></span>
          <span class="text-muted">Tidak valid: <b class="text-red-700 dark:text-red-300">{{ preview.summary.invalid_rows }}</b></span>
          <Button size="sm" :disabled="!canCommit || committing" @click="runCommit">
            <CheckCircle2 class="w-3.5 h-3.5 mr-1.5" aria-hidden="true" />
            {{ committing ? 'Menyimpan...' : `Commit ${preview.summary.valid_rows} baris` }}
          </Button>
        </div>
      </div>

      <div class="px-4 py-2 border-b border-border text-2xs text-muted uppercase tracking-widest">Baris valid</div>
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border bg-surface-muted">
            <tr>
              <th class="px-4 py-2 text-left font-medium">Baris</th>
              <th class="px-4 py-2 text-left font-medium">Tanggal</th>
              <th class="px-4 py-2 text-left font-medium">Status</th>
              <th class="px-4 py-2 text-left font-medium">Simbol</th>
              <th class="px-4 py-2 text-left font-medium">Masuk</th>
              <th class="px-4 py-2 text-left font-medium">Pulang</th>
              <th class="px-4 py-2 text-right font-medium">Telat (mnt)</th>
              <th class="px-4 py-2 text-right font-medium">Lembur (mnt)</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="!preview.rows.length">
              <td colspan="8" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada baris yang valid.</td>
            </tr>
            <tr v-for="r in preview.rows" :key="r.line" class="hover:bg-surface-muted transition-colors">
              <td class="px-4 py-1 text-xs tabular-nums">{{ r.line }}</td>
              <td class="px-4 py-1 text-xs whitespace-nowrap">{{ dmy(r.attendance_date) }}</td>
              <td class="px-4 py-1 text-xs">{{ ATTENDANCE_STATUS_LABEL[r.attendance_status] }}</td>
              <td class="px-4 py-1 text-xs font-mono">{{ r.attendance_symbol }}</td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ r.arrive_time || '—' }}</td>
              <td class="px-4 py-1 text-xs tabular-nums">{{ r.return_time || '—' }}</td>
              <td class="px-4 py-1 text-xs text-right tabular-nums">{{ r.late_minutes }}</td>
              <td class="px-4 py-1 text-xs text-right tabular-nums">{{ r.overtime_minutes }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <template v-if="preview.invalid_rows.length">
        <div class="px-4 py-2 border-t border-b border-border text-2xs text-muted uppercase tracking-widest">Baris tidak valid (tidak akan diimpor)</div>
        <div class="overflow-x-auto">
          <table class="w-full text-sm">
            <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border bg-surface-muted">
              <tr>
                <th class="px-4 py-2 text-left font-medium">Baris</th>
                <th class="px-4 py-2 text-left font-medium">Tanggal</th>
                <th class="px-4 py-2 text-left font-medium">Alasan</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-border">
              <tr v-for="r in preview.invalid_rows" :key="`${r.line}-${r.reason}`" class="hover:bg-surface-muted transition-colors">
                <td class="px-4 py-1 text-xs tabular-nums">{{ r.line }}</td>
                <td class="px-4 py-1 text-xs whitespace-nowrap">{{ r.attendance_date ? dmy(r.attendance_date) : '—' }}</td>
                <td class="px-4 py-1 text-xs text-red-700 dark:text-red-300">{{ reasonText(r.reason) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
    </div>

    <!-- Langkah 3: hasil commit -->
    <div v-if="result" class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border">
        <h2 class="text-sm font-semibold text-foreground">3. Hasil Import</h2>
        <p class="text-xs text-muted mt-0.5 tabular-nums">
          Berhasil: <b class="text-emerald-700 dark:text-emerald-300">{{ result.succeeded_count }}</b>
          &middot; Gagal: <b class="text-red-700 dark:text-red-300">{{ result.failed_count }}</b>
        </p>
      </div>
      <Alert v-if="result.failed_count > 0" variant="warning" class="m-4">
        Sebagian baris gagal diimpor. Periksa daftar di bawah; tanggal yang sudah ada tidak ditimpa.
      </Alert>
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border bg-surface-muted">
            <tr>
              <th class="px-4 py-2 text-left font-medium">Tanggal</th>
              <th class="px-4 py-2 text-left font-medium">Hasil</th>
              <th class="px-4 py-2 text-left font-medium">Keterangan</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="!result.succeeded.length && !result.failed.length">
              <td colspan="3" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada baris yang diproses.</td>
            </tr>
            <tr v-for="s in result.succeeded" :key="`ok-${s.attendance_id}`" class="hover:bg-surface-muted transition-colors">
              <td class="px-4 py-1 text-xs whitespace-nowrap">{{ dmy(s.attendance_date) }}</td>
              <td class="px-4 py-1 text-xs">
                <span class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold bg-emerald-100 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300">Berhasil</span>
              </td>
              <td class="px-4 py-1 text-xs text-secondary">{{ ATTENDANCE_STATUS_LABEL[s.attendance_status] }}</td>
            </tr>
            <tr v-for="f in result.failed" :key="`fail-${f.attendance_date}`" class="hover:bg-surface-muted transition-colors">
              <td class="px-4 py-1 text-xs whitespace-nowrap">{{ dmy(f.attendance_date) }}</td>
              <td class="px-4 py-1 text-xs">
                <span class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold bg-red-100 text-red-700 dark:bg-red-500/20 dark:text-red-300">Gagal</span>
              </td>
              <td class="px-4 py-1 text-xs text-secondary">{{ reasonText(f.reason) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
