<script setup lang="ts">
import { CalendarDays } from 'lucide-vue-next'
import { onBeforeUnmount, shallowRef, useTemplateRef, watch } from 'vue'
import { toIsoDate } from '@/shared/utils/date'

// Input tanggal DD-MM-YYYY (tampilan) ↔ YYYY-MM-DD ISO (v-model).
//
// Keyboard typing:
//   - Ketik/paste DDMMYYYY, DD-MM-YYYY, DD/MM/YYYY, atau DD.MM.YYYY → DD-MM-YYYY
//   - Delapan digit yang valid langsung emit ISO tanpa perlu blur
//   - Input kosong saat blur/Enter → emit '' jika model sebelumnya terisi
//   - Validasi tanggal wajib dilakukan oleh halaman pemakai
//   - Enter key meng-commit input (sama seperti blur)
//   - Input invalid saat blur → tampil ring merah 800ms, lalu revert ke nilai valid terakhir
//
// Calendar:
//   - Klik ikon kalender → native date picker
//   - Pilihan picker langsung update text + emit ISO (tidak menunggu watch)
//
// Props tambahan (backward-compatible — semua optional):
//   - disabled : nonaktifkan input + tombol kalender
//   - min / max: ISO YYYY-MM-DD — batas tanggal yang diterima (inclusive)

const props = defineProps<{
  /** ISO YYYY-MM-DD; null/'' = kosong */
  modelValue: string | null
  disabled?: boolean
  /** ISO YYYY-MM-DD — tanggal minimum yang diterima (inclusive) */
  min?: string
  /** ISO YYYY-MM-DD — tanggal maksimum yang diterima (inclusive) */
  max?: string
}>()

const emit = defineEmits<{ 'update:modelValue': [string] }>()

// ─── Helpers ────────────────────────────────────────────────────────────────

function isoToDisplay(iso: string | null): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || '')
  return m ? `${m[3]}-${m[2]}-${m[1]}` : ''
}

function displayToIso(s: string): string | null {
  const m = /^(\d{2})-(\d{2})-(\d{4})$/.exec((s || '').trim())
  if (!m) return null
  const iso = `${m[3]}-${m[2]}-${m[1]}`
  const d = new Date(iso + 'T00:00:00')
  if (isNaN(d.getTime())) return null
  if (toIsoDate(d) !== iso) return null
  if (props.min && iso < props.min) return null
  if (props.max && iso > props.max) return null
  return iso
}

// ─── State ──────────────────────────────────────────────────────────────────

const text = shallowRef(isoToDisplay(props.modelValue))
const hasError = shallowRef(false)
const picker = useTemplateRef<HTMLInputElement>('picker')
let revertTimer: ReturnType<typeof setTimeout> | undefined

function cancelRevert() {
  clearTimeout(revertTimer)
  revertTimer = undefined
}

onBeforeUnmount(cancelRevert)

// Sinkronisasi saat v-model berubah dari luar — hindari overwrite saat user sedang mengetik
watch(
  () => props.modelValue,
  (v) => {
    cancelRevert()
    hasError.value = false
    const display = isoToDisplay(v)
    if (display !== text.value) {
      text.value = display
    }
  },
)

// ─── Keyboard typing ─────────────────────────────────────────────────────────

function onInput(e: Event) {
  const inp = e.target as HTMLInputElement
  cancelRevert()
  const raw = inp.value
  const caret = inp.selectionStart ?? raw.length
  const digits = raw.replace(/\D/g, '').slice(0, 8)
  const digitsBeforeCaret = raw.slice(0, caret).replace(/\D/g, '').length
  let formatted = [digits.slice(0, 2), digits.slice(2, 4), digits.slice(4)]
    .filter(Boolean).join('-')

  // Pertahankan separator manual di akhir segmen selama tanggal belum lengkap.
  if ((digits.length === 2 || digits.length === 4) && /[-/.]$/.test(raw)) {
    formatted += '-'
  }

  if (formatted !== raw) {
    // Posisi caret mengikuti jumlah digit di sebelah kirinya.
    let position = 0
    let count = 0
    while (position < formatted.length && count < digitsBeforeCaret) {
      if (formatted[position] !== '-') count++
      position++
    }
    // Delete maju pada separator harus bisa melewati separator yang disisipkan kembali.
    if (formatted[position] === '-' &&
        (/[-/.]/.test(raw[caret - 1] ?? '') || (e as InputEvent).inputType === 'deleteContentForward')) {
      position++
    }
    inp.value = formatted
    inp.setSelectionRange(position, position)
  }

  text.value = formatted
  hasError.value = false

  if (digits.length === 8) {
    const iso = displayToIso(formatted)
    if (iso) {
      emit('update:modelValue', iso)
    } else {
      hasError.value = true
    }
  }
}

function commit() {
  cancelRevert()
  const iso = displayToIso(text.value)
  if (iso) {
    text.value = isoToDisplay(iso)
    hasError.value = false
    emit('update:modelValue', iso)
    return
  }

  if (!text.value.trim()) {
    text.value = ''
    hasError.value = false
    if (props.modelValue) emit('update:modelValue', '')
    return
  }

  // Input ada tapi tidak valid — tunjukkan ring merah lalu revert
  hasError.value = true
  revertTimer = setTimeout(() => {
    revertTimer = undefined
    text.value = isoToDisplay(props.modelValue)
    hasError.value = false
  }, 800)
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Enter') {
    e.preventDefault()
    const input = e.target as HTMLInputElement
    input.blur()
  }
}

// ─── Calendar picker ─────────────────────────────────────────────────────────

function openPicker() {
  if (props.disabled) return
  const el = picker.value
  if (!el) return
  if (typeof el.showPicker === 'function') el.showPicker()
  else el.click()
}

function onPick(e: Event) {
  const v = (e.target as HTMLInputElement).value
  if (!v || !displayToIso(isoToDisplay(v))) return
  cancelRevert()
  // Update text langsung agar tampilan segera sinkron (tidak menunggu watch)
  text.value = isoToDisplay(v)
  hasError.value = false
  emit('update:modelValue', v)
}
</script>

<template>
  <div class="relative inline-flex items-center">
    <input
      :value="text"
      type="text"
      inputmode="numeric"
      placeholder="DD-MM-YYYY"
      maxlength="10"
      :disabled="disabled"
      :class="[
        'h-9 w-36 grow rounded-lg border bg-surface pl-2 pr-8 text-sm focus:outline-none focus:ring-1',
        'disabled:cursor-not-allowed disabled:opacity-50',
        hasError
          ? 'border-red-400 focus:ring-red-400'
          : 'border-border focus:ring-primary',
      ]"
      @input="onInput"
      @blur="commit"
      @keydown="onKeydown"
    />
    <button aria-label="Pilih tanggal"
      type="button"
      :disabled="disabled"
      class="absolute right-1 h-7 w-7 grid place-items-center text-muted hover:text-foreground disabled:cursor-not-allowed disabled:opacity-50"
      title="Pilih tanggal"
      @click="openPicker"
    >
      <CalendarDays aria-hidden="true" class="w-4 h-4" />
    </button>
    <input
      ref="picker"
      type="date"
      :value="modelValue"
      :min="min"
      :max="max"
      :disabled="disabled"
      class="sr-only absolute right-0 bottom-0"
      tabindex="-1"
      aria-hidden="true"
      @change="onPick"
    />
  </div>
</template>
