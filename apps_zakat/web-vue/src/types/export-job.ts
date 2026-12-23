// Kontrak Export Job (#52 Fase 2) — BFF `/api/exports`.
export type ExportJobStatus = 'QUEUED' | 'RUNNING' | 'DONE' | 'FAILED' | 'EXPIRED'

export interface ExportJob {
  id: string
  report: string
  format: 'xlsx' | 'csv'
  title: string
  params: Record<string, string>
  status: ExportJobStatus
  bytes_written: number
  file_name: string | null
  file_size: number | null
  error: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
  expires_at: string | null
}

export interface ExportConfig {
  retention_hours: number
  max_active_per_user: number
}

export interface CreateExportBody {
  report: string
  format: 'xlsx' | 'csv'
  params: Record<string, string>
}

export function isActiveJob(j: Pick<ExportJob, 'status'>): boolean {
  return j.status === 'QUEUED' || j.status === 'RUNNING'
}

export function formatBytes(n: number | null | undefined): string {
  if (!n || n < 0) return '0 KB'
  if (n < 1024 * 1024) return `${Math.max(1, Math.round(n / 1024))} KB`
  return `${(n / (1024 * 1024)).toFixed(1)} MB`
}

/** "kedaluwarsa dalam 3 jam 20 mnt" dari expires_at; null bila tak ada. */
export function expiresIn(expiresAt: string | null, now = Date.now()): string | null {
  if (!expiresAt) return null
  const ms = new Date(expiresAt).getTime() - now
  if (Number.isNaN(ms)) return null
  if (ms <= 0) return 'kedaluwarsa'
  const min = Math.floor(ms / 60000)
  if (min < 1) return 'kedaluwarsa dalam <1 mnt'
  const h = Math.floor(min / 60)
  const m = min % 60
  return `kedaluwarsa dalam ${h > 0 ? `${h} jam ` : ''}${m} mnt`.replace(' 0 mnt', '')
}
