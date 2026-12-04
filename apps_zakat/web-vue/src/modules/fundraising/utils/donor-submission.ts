/**
 * Hasil POST/PUT donatur: tambah/ubah donatur diajukan lewat otorisasi (save-and-submit),
 * bukan ditulis langsung. Donor baru belum punya `donor_id` sampai AUTHORIZED.
 */
export interface DonorSubmitResult {
  submission_id: number
  status: 'PENDING' | 'AUTHORIZED' | string
  transaction_id?: number | null
  bypassed_auth?: boolean
}

/** Pesan toast sukses dari hasil pengajuan donatur. `subject` mis. "donatur individu". */
export function donorSubmitMessage(res: DonorSubmitResult | null | undefined, subject: string): string {
  if (res?.status === 'AUTHORIZED') return `Data ${subject} berhasil disimpan.`
  const ref = res?.submission_id ? ` (Submission #${res.submission_id})` : ''
  return `Pengajuan ${subject} berhasil dikirim${ref} dan menunggu otorisasi supervisor.`
}

/** Submission donatur yang masih tertunda (PENDING/PROCESSING) — dari `GET .../donors/{type}/pending`. */
export interface DonorPendingItem {
  submission_id: number
  status: string
  action: 'create' | 'update' | string
  donor_id: number | null
  submitted_at: string | null
}
