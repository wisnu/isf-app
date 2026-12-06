import { ref, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

import type { SupervisorOption, WorkUnitOption, WorkUnitPositionOption } from '../types/employee'

interface Opt {
  value: string
  label: string
}

/** Lookup bidang kerja, jabatan per bidang kerja, dan karyawan (atasan/pilih karyawan). */
export function useEmployeeLookups() {
  const toast = useToast()
  const workUnits = ref<Opt[]>([])
  const positions = ref<Opt[]>([])
  const employees = ref<Opt[]>([])
  const loadingEmployees = shallowRef(false)

  async function loadWorkUnits() {
    try {
      const res = await api.get<{ rows: WorkUnitOption[] }>('/api/hr/lookups/work-units')
      workUnits.value = res.rows.map((r) => ({
        value: r.work_unit_id,
        label: `${r.work_unit_id} — ${r.work_unit_name ?? ''}`,
      }))
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : 'Gagal memuat bidang kerja')
    }
  }

  async function loadPositions(workUnitId: string) {
    positions.value = []
    if (!workUnitId) return
    try {
      const res = await api.get<{ rows: WorkUnitPositionOption[] }>('/api/hr/lookups/work-unit-positions', {
        work_unit_id: workUnitId,
      })
      positions.value = res.rows.map((r) => ({
        value: r.position_id,
        label: `${r.position_id} — ${r.position_name ?? ''}`,
      }))
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : 'Gagal memuat jabatan')
    }
  }

  async function searchEmployees(q: string, excludeId?: string, keepSelected?: Opt | null) {
    loadingEmployees.value = true
    try {
      const res = await api.get<{ rows: SupervisorOption[] }>('/api/hr/lookups/supervisors', {
        search: q.trim() || undefined,
        exclude_employee_id: excludeId || undefined,
      })
      const opts = res.rows.map((r) => ({
        value: r.employee_id,
        label: `${r.employee_id} — ${r.full_name ?? ''}`,
      }))
      if (keepSelected && !opts.some((o) => o.value === keepSelected.value)) opts.unshift(keepSelected)
      employees.value = opts
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : 'Gagal memuat daftar karyawan')
    } finally {
      loadingEmployees.value = false
    }
  }

  return { workUnits, positions, employees, loadingEmployees, loadWorkUnits, loadPositions, searchEmployees }
}
