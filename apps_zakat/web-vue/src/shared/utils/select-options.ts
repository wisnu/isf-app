// Helper untuk SearchSelect saat parent menyimpan baris lookup (objek) sebagai
// pilihan: SearchSelect hanya mengenal `{ value, label }` dan meng-emit `value`.

export interface SelectOption<V extends string | number> {
  value: V
  label: string
}

/**
 * Ubah baris lookup menjadi opsi SearchSelect. Baris terpilih disertakan bila
 * tidak ada di `rows` (mis. hasil pencarian remote berganti) agar label tetap tampil.
 */
export function toSelectOptions<T, V extends string | number>(
  rows: T[],
  selected: T | null,
  valueOf: (row: T) => V,
  labelOf: (row: T) => string,
): SelectOption<V>[] {
  const list = selected && !rows.some((r) => valueOf(r) === valueOf(selected)) ? [selected, ...rows] : rows
  return list.map((r) => ({ value: valueOf(r), label: labelOf(r) }))
}

/** Cari baris untuk value yang di-emit SearchSelect ('' = dikosongkan → null). */
export function findSelected<T, V extends string | number>(
  rows: T[],
  selected: T | null,
  value: V | '',
  valueOf: (row: T) => V,
): T | null {
  if (value === '') return null
  if (selected && valueOf(selected) === value) return selected
  return rows.find((r) => valueOf(r) === value) ?? null
}
