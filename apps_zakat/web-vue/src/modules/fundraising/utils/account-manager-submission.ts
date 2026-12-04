import type { AccountManagerSubmitResult } from '@/modules/fundraising/types/account-manager'

/** Pesan toast sukses dari hasil pengajuan ZIS Account Manager (lewat otorisasi). */
export function accountManagerSubmitMessage(
  res: AccountManagerSubmitResult | null | undefined,
  subject: string,
): string {
  if (res?.status === 'AUTHORIZED') return `Data ${subject} berhasil disimpan.`
  const ref = res?.submission_id ? ` (Submission #${res.submission_id})` : ''
  return `Pengajuan ${subject} berhasil dikirim${ref} dan menunggu otorisasi supervisor.`
}
