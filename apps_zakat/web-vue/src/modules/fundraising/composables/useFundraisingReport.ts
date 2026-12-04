import { computed, shallowRef } from 'vue'

import { ApiError, api, blob } from '@/shared/api/client'
import type { QueryParams } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { downloadBlob } from '@/shared/utils/download'

export interface ReportPage<R> {
  rows: R[]
  total: number
  summary?: Record<string, number | string | null>
}

export interface UseFundraisingReportOptions {
  /** Path BFF, mis. '/api/fundraising/report/top-donor' */
  path: string
  /** Mengembalikan pesan error validasi atau null */
  validate: () => string | null
  /** Filter -> query params (tanpa page/page_size) */
  params: () => QueryParams
  /** Nama file cadangan bila Content-Disposition tidak ada */
  filename: string
  /** Nama param yang tidak dikirim saat export (mis. 'tab') */
  exportOmit?: string[]
  /** Ambil rows dari respons (default: data langsung {rows,total,summary}) */
  extract?: (data: unknown) => ReportPage<Record<string, unknown>>
}

function defaultExtract(data: unknown): ReportPage<Record<string, unknown>> {
  const d = (data ?? {}) as Partial<ReportPage<Record<string, unknown>>>
  const rows = Array.isArray(d.rows) ? d.rows : []
  return { rows, total: typeof d.total === 'number' ? d.total : rows.length, summary: d.summary }
}

export function useFundraisingReport(opts: UseFundraisingReportOptions) {
  const toast = useToast()
  const rows = shallowRef<Record<string, unknown>[]>([])
  const total = shallowRef(0)
  const summary = shallowRef<Record<string, number | string | null> | null>(null)
  const page = shallowRef(1)
  const pageSize = shallowRef(25)
  const loading = shallowRef(false)
  const exporting = shallowRef(false)
  const hasLoaded = shallowRef(false)
  const errorMsg = shallowRef<string | null>(null)

  const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize.value)))
  const rangeFrom = computed(() => (rows.value.length === 0 ? 0 : (page.value - 1) * pageSize.value + 1))
  const rangeTo = computed(() => (page.value - 1) * pageSize.value + rows.value.length)
  const canExport = computed(() => hasLoaded.value && total.value > 0 && !loading.value && !exporting.value)

  async function fetchPage(): Promise<void> {
    loading.value = true
    errorMsg.value = null
    try {
      const data = await api.get<unknown>(opts.path, {
        ...opts.params(),
        page: page.value,
        page_size: pageSize.value,
      })
      const res = (opts.extract ?? defaultExtract)(data)
      rows.value = res.rows
      total.value = res.total
      summary.value = res.summary ?? null
      hasLoaded.value = true
    } catch (e) {
      errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat laporan'
      toast.error(errorMsg.value)
    } finally {
      loading.value = false
    }
  }

  /** Dipanggil tombol "Tampilkan" (reset ke halaman 1). */
  async function run(): Promise<void> {
    const err = opts.validate()
    if (err) {
      toast.warning(err)
      return
    }
    page.value = 1
    await fetchPage()
    if (hasLoaded.value && !errorMsg.value) {
      toast.success(total.value > 0 ? `${total.value.toLocaleString('id-ID')} baris ditemukan` : 'Tidak ada data')
    }
  }

  async function goto(target: number): Promise<void> {
    page.value = Math.min(Math.max(1, target), totalPages.value)
    await fetchPage()
  }

  async function setPageSize(size: number): Promise<void> {
    pageSize.value = size
    page.value = 1
    await fetchPage()
  }

  /** Reset hasil (dipanggil saat filter diubah agar export tidak memakai data usang). */
  function reset(): void {
    rows.value = []
    total.value = 0
    summary.value = null
    hasLoaded.value = false
    errorMsg.value = null
    page.value = 1
  }

  async function exportXlsx(): Promise<void> {
    const err = opts.validate()
    if (err) {
      toast.warning(err)
      return
    }
    exporting.value = true
    try {
      const qs = new URLSearchParams()
      const omit = new Set(opts.exportOmit ?? [])
      for (const [k, v] of Object.entries(opts.params())) {
        if (omit.has(k) || v === undefined || v === null || v === '') continue
        qs.set(k, String(v))
      }
      const { blob: file, headers } = await blob(`${opts.path}/export.xlsx`, qs)
      const disp = headers.get('Content-Disposition') ?? ''
      const m = /filename\s*=\s*"?([^";]+)"?/i.exec(disp)
      downloadBlob(file, m?.[1] ?? opts.filename)
      toast.success('Export berhasil')
    } catch (e) {
      toast.error(e instanceof ApiError ? `Export gagal: ${e.message}` : 'Export gagal')
    } finally {
      exporting.value = false
    }
  }

  return {
    rows, total, summary, page, pageSize, loading, exporting, hasLoaded, errorMsg,
    totalPages, rangeFrom, rangeTo, canExport,
    run, goto, setPageSize, reset, exportXlsx,
  }
}

export type FundraisingReport = ReturnType<typeof useFundraisingReport>
