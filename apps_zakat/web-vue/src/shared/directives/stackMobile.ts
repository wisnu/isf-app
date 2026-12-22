import type { Directive } from 'vue'

/**
 * v-stack-mobile — tabel list (`table.data-table`) tampil sebagai kartu berlabel di bawah lg (#43).
 *
 * Directive hanya memberi atribut; tampilannya diatur CSS `table.data-table[data-stack]` di styles.css:
 *   - setiap `td` diberi `data-label` dari teks `th` pada kolom yang sama (memperhitungkan colspan),
 *   - kolom dengan `th.col-actions` diberi `data-actions` (baris aksi di bawah kartu),
 *   - label kosong (mis. kolom checkbox) → sel tampil tanpa label.
 * Tabel dengan header bertingkat (lebih dari satu baris `thead`) tidak diubah — tetap tabel geser.
 * Baris baru (data dimuat ulang, paginasi) diberi label lewat MutationObserver.
 * Jangan dipakai untuk laporan keuangan yang perlu dibandingkan per kolom.
 */

interface StackState {
  observer: MutationObserver
}

const STATE = new WeakMap<HTMLElement, StackState>()

function columns(table: HTMLTableElement): { label: string; actions: boolean }[] | null {
  const headRows = table.tHead?.rows
  if (!headRows || headRows.length !== 1) return null
  const cols: { label: string; actions: boolean }[] = []
  for (const th of Array.from(headRows[0].cells)) {
    const label = (th.textContent ?? '').replace(/\s+/g, ' ').trim()
    const actions = th.classList.contains('col-actions')
    for (let i = 0; i < Math.max(1, th.colSpan); i++) cols.push({ label, actions })
  }
  return cols
}

function label(table: HTMLTableElement) {
  const cols = columns(table)
  if (!cols) {
    table.removeAttribute('data-stack')
    return
  }
  table.setAttribute('data-stack', '')
  const sections = [...Array.from(table.tBodies), ...(table.tFoot ? [table.tFoot] : [])]
  for (const section of sections) {
    for (const row of Array.from(section.rows)) {
      let index = 0
      for (const cell of Array.from(row.cells)) {
        const col = cols[index]
        const span = Math.max(1, cell.colSpan)
        if (span > 1 || !col) {
          cell.removeAttribute('data-label')
          cell.removeAttribute('data-actions')
        } else {
          if (cell.getAttribute('data-label') !== col.label) cell.setAttribute('data-label', col.label)
          if (col.actions) cell.setAttribute('data-actions', '')
          else cell.removeAttribute('data-actions')
        }
        index += span
      }
    }
  }
}

export const vStackMobile: Directive<HTMLTableElement> = {
  mounted(el) {
    label(el)
    // Hanya perubahan struktur (baris/sel) yang memicu label ulang; atribut yang kita set tidak diamati.
    const observer = new MutationObserver(() => label(el))
    observer.observe(el, { childList: true, subtree: true })
    STATE.set(el, { observer })
  },
  updated(el) {
    label(el)
  },
  unmounted(el) {
    STATE.get(el)?.observer.disconnect()
    STATE.delete(el)
  },
}

declare module 'vue' {
  interface GlobalDirectives {
    vStackMobile: typeof vStackMobile
  }
}
