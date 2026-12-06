import { shallowRef } from 'vue'

import { ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

import { SUBMITTED_MESSAGE, type SubmitResult } from '../types/payroll'

/**
 * Wrapper mutasi penggajian: loading + toast sukses ("diajukan, menunggu otorisasi") + toast error + finally.
 * Mutasi hanya MENGAJUKAN submission — pemanggil tidak boleh menganggap data sudah berubah.
 * Mengembalikan true bila pengajuan diterima.
 */
export function usePayrollSubmit() {
  const toast = useToast()
  const saving = shallowRef(false)
  const error = shallowRef<string | null>(null)

  async function run(fn: () => Promise<SubmitResult | unknown>, fallbackError = 'Gagal mengajukan data'): Promise<boolean> {
    saving.value = true
    error.value = null
    try {
      await fn()
      toast.success(SUBMITTED_MESSAGE)
      return true
    } catch (e) {
      error.value = e instanceof ApiError ? e.message : fallbackError
      toast.error(error.value)
      return false
    } finally {
      saving.value = false
    }
  }

  return { saving, error, run }
}
