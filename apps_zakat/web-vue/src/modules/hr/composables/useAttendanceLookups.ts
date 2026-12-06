import { computed, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

import type { EmployeeLookupRow, SymbolRow } from '../types/attendance'

export interface LookupOption {
  value: string
  label: string
}

/**
 * Lookup karyawan (remote SearchSelect) & simbol absensi untuk modul Kehadiran/Cuti.
 * Hasil pencarian dicache labelnya agar opsi terpilih tetap tampil setelah daftar diganti
 * (SearchSelect: parent wajib menyertakan opsi terpilih di `options`).
 * Untuk non-HR, BFF/API membatasi hasil ke karyawan milik sendiri.
 */
export function useAttendanceLookups() {
  const toast = useToast()
  const results = shallowRef<EmployeeLookupRow[]>([])
  const labelCache = new Map<string, string>()
  const employeeLoading = shallowRef(false)
  const symbols = shallowRef<SymbolRow[]>([])

  const symbolOptions = computed<LookupOption[]>(() =>
    symbols.value.map((s) => ({ value: s.symbol, label: `${s.symbol} — ${s.description ?? ''}`.trim() })),
  )

  function labelOf(r: EmployeeLookupRow): string {
    return `${r.employee_id} — ${r.full_name}`
  }

  async function searchEmployees(q: string): Promise<void> {
    employeeLoading.value = true
    try {
      const rows = await api.get<EmployeeLookupRow[]>('/api/hr/attendance/lookups/employees', {
        search: q.trim() || undefined,
      })
      results.value = rows
      for (const r of rows) labelCache.set(r.employee_id, labelOf(r))
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : 'Gagal memuat daftar karyawan')
    } finally {
      employeeLoading.value = false
    }
  }

  function employeeOptions(selectedId: string | null | undefined): LookupOption[] {
    const opts = results.value.map((r) => ({ value: r.employee_id, label: labelOf(r) }))
    if (selectedId && !opts.some((o) => o.value === selectedId)) {
      opts.unshift({ value: selectedId, label: labelCache.get(selectedId) ?? selectedId })
    }
    return opts
  }

  async function loadSymbols(): Promise<void> {
    try {
      symbols.value = await api.get<SymbolRow[]>('/api/hr/attendance/lookups/symbols')
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : 'Gagal memuat simbol absensi')
    }
  }

  return { employeeLoading, employeeOptions, searchEmployees, symbolOptions, loadSymbols }
}
