import { ref } from 'vue'

export type ToastType = 'success' | 'error' | 'warning' | 'info'

export interface ToastItem {
  id: number
  type: ToastType
  message: string
  /** Aksi opsional (tombol tautan) di dalam toast, mis. "Unduh". */
  action?: ToastAction
}

export interface ToastAction {
  label: string
  onClick: () => void
}

const toasts = ref<ToastItem[]>([])
let nextId = 1

function push(type: ToastType, message: string, timeoutMs = 4000, action?: ToastAction) {
  const id = nextId++
  toasts.value.push({ id, type, message, action })
  if (timeoutMs > 0) {
    setTimeout(() => dismiss(id), timeoutMs)
  }
  return id
}

/**
 * Opsi bergaya PrimeVue `useToast().add()`. Dipertahankan agar pemanggil lama
 * (`toast.add({ severity, summary, detail, life })`) berfungsi; kode baru
 * sebaiknya memakai `toast.success()/error()/warning()/info()`.
 */
export interface ToastAddOptions {
  severity: ToastType | 'warn'
  summary?: string
  detail?: string
  life?: number
}

function add(opts: ToastAddOptions) {
  const type: ToastType = opts.severity === 'warn' ? 'warning' : opts.severity
  return push(type, opts.detail ?? opts.summary ?? '', opts.life)
}

function dismiss(id: number) {
  toasts.value = toasts.value.filter((t) => t.id !== id)
}

export function useToast() {
  return {
    toasts,
    success: (message: string, timeoutMs?: number, action?: ToastAction) => push('success', message, timeoutMs, action),
    error: (message: string, timeoutMs?: number) => push('error', message, timeoutMs),
    warning: (message: string, timeoutMs?: number) => push('warning', message, timeoutMs),
    info: (message: string, timeoutMs?: number) => push('info', message, timeoutMs),
    add,
    dismiss,
  }
}
