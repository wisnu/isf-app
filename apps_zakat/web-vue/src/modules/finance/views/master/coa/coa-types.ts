// Tipe akun COA sesuai legacy (`fAccount_New.dfr`): A Harta, L Hutang, E Modal, I Pendapatan, X Biaya.
// 'M' (Administratif/off-balance) sengaja tidak tersedia (keputusan pemilik).
export interface CoaTypeOption {
  code: 'A' | 'L' | 'E' | 'I' | 'X'
  label: string
}

export const COA_TYPE_OPTIONS: readonly CoaTypeOption[] = [
  { code: 'A', label: 'Harta' },
  { code: 'L', label: 'Hutang' },
  { code: 'E', label: 'Saldo Dana' },
  { code: 'I', label: 'Pendapatan' },
  { code: 'X', label: 'Biaya' },
]

export const COA_TYPE_LABEL: Readonly<Record<string, string>> = Object.fromEntries(
  COA_TYPE_OPTIONS.map(t => [t.code, t.label]),
)

/** Tipe yang wajib memiliki keterhubungan CPA bila akun detail. */
export const COA_CPA_TYPES: readonly string[] = ['I', 'X']

export const COA_CODE_MAX = 20
export const COA_NAME_MAX = 100
export const COA_CODE_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._-]*$/
