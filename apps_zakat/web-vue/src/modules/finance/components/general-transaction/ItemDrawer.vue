<script setup lang="ts">
import { X } from 'lucide-vue-next'
import { computed, ref, shallowRef, useId, watch } from 'vue'

import AmountInput from '@/shared/components/AmountInput.vue'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Select from '@/shared/components/Select.vue'
import { useToast } from '@/shared/composables/useToast'

import CashBankPanel from './CashBankPanel.vue'
import CollectionPanel from './CollectionPanel.vue'
import { VALUTA_OPTIONS } from './constants'
import DistributionPanel from './DistributionPanel.vue'
import GlPanel from './GlPanel.vue'
import type {
  AnyItem, CashBankItem, CoaOption, CollectionItem, DistributionItem, GlItem,
  ItemBase, ItemPanelApi, ItemType,
} from './types'

// Drawer pengisian item. `type` + `item` ditetapkan induk SEBELUM `open` = true;
// state diinisialisasi saat drawer dibuka (item = null → tambah, item → edit).
const props = defineProps<{
  open: boolean
  type: ItemType | null
  item: AnyItem | null
}>()
const emit = defineEmits<{
  save: [item: AnyItem]
  close: []
}>()

const dialogTitleId = useId()
const toast = useToast()
const panel = ref<ItemPanelApi | null>(null)
// Cache COA (sekali muat per halaman), dipakai GlPanel
const coaOptions = ref<CoaOption[]>([])

// Nominal panel (shared)
const currency = shallowRef('IDR')
const rate = shallowRef(1)
const nominal = shallowRef<number | null>(null)
const mutationType = shallowRef<'D' | 'C'>('D')
const description = shallowRef('')
const equivalent = computed(() =>
  Math.round((nominal.value ?? 0) * (rate.value || 1))
)

const title = computed(() => {
  const titles: Record<string, string> = {
    G: 'Detail GL Accounting',
    B: 'Detail Kas / Bank',
    C: 'Detail Penghimpunan Dana',
    D: 'Detail Penyaluran Dana',
  }
  return titles[props.type ?? ''] ?? 'Tambah Detail'
})
const mutationOptions = computed(() => {
  if (props.type === 'C') {
    return [
      { value: 'C', label: 'Kredit (Penerimaan)' },
      { value: 'D', label: 'Debit (Reversal Penerimaan)' },
    ]
  }
  if (props.type === 'D') {
    return [
      { value: 'D', label: 'Debit (Penyaluran)' },
      { value: 'C', label: 'Kredit (Reversal Penyaluran)' },
    ]
  }
  return [
    { value: 'D', label: 'Debet' },
    { value: 'C', label: 'Kredit' },
  ]
})

function initNominal() {
  const it = props.item
  if (it) {
    currency.value = it.valuta
    rate.value = it.kurs
    nominal.value = it.nominal
    mutationType.value = it.mutation_type
    description.value = it.description
  } else {
    currency.value = 'IDR'
    rate.value = 1
    nominal.value = null
    mutationType.value = props.type === 'C' ? 'C' : 'D'
    description.value = ''
  }
}

watch(() => props.open, (isOpen) => {
  if (isOpen) initNominal()
}, { immediate: true })

// Reset kurs to 1 when switching back to IDR
watch(currency, (v) => {
  if (v === 'IDR') rate.value = 1
})

function save() {
  if (!nominal.value || nominal.value <= 0) {
    toast.error('Nilai harus lebih dari 0')
    return
  }
  const base: ItemBase = {
    valuta: currency.value,
    kurs: rate.value || 1,
    nominal: nominal.value,
    amount: equivalent.value,
    mutation_type: mutationType.value,
    description: description.value,
  }
  const built = panel.value?.build(base)
  if (!built) return
  emit('save', built)
}
</script>

<template>
  <Transition
    enter-active-class="transition-opacity duration-200"
    enter-from-class="opacity-0"
    enter-to-class="opacity-100"
    leave-active-class="transition-opacity duration-150"
    leave-from-class="opacity-100"
    leave-to-class="opacity-0"
  >
    <div
      v-if="open"
      class="fixed inset-0 z-50 flex justify-end bg-black/40"
      @click.self="emit('close')"
    >
      <aside role="dialog" aria-modal="true" :aria-labelledby="dialogTitleId" class="relative flex h-full w-full max-w-[960px] flex-col bg-surface shadow-2xl">
        <!-- Drawer header -->
        <div class="flex items-center justify-between border-b border-border px-4 py-3">
          <h2 :id="dialogTitleId" class="text-sm font-semibold text-foreground">{{ title }}</h2>
          <button aria-label="Tutup"
            class="rounded-lg p-1 text-subtle hover:bg-surface-muted hover:text-foreground"
            @click="emit('close')"
          >
            <X aria-hidden="true" class="h-4 w-4" />
          </button>
        </div>

        <!-- Drawer body: form (left) + nominal panel (right) -->
        <div class="flex min-h-0 flex-1">

          <!-- LEFT: type-specific form fields -->
          <div class="flex-1 overflow-y-auto p-4 space-y-4">
            <GlPanel v-if="type === 'G'" ref="panel" v-model:options="coaOptions" :item="item as GlItem | null" />
            <CashBankPanel v-else-if="type === 'B'" ref="panel" :item="item as CashBankItem | null" />
            <CollectionPanel v-else-if="type === 'C'" ref="panel" :item="item as CollectionItem | null" />
            <DistributionPanel v-else-if="type === 'D'" ref="panel" :item="item as DistributionItem | null" />
          </div>

          <!-- RIGHT: nominal panel -->
          <div class="w-60 flex-shrink-0 overflow-y-auto border-l border-border bg-surface-muted/80 p-4 space-y-3 dark:bg-surface-muted/50">
            <h3 class="text-xs font-semibold uppercase tracking-wide text-muted">Nominal Transaksi</h3>

            <div>
              <label class="mb-1 block text-xs font-medium text-muted uppercase tracking-wide">Jenis Mutasi</label>
              <Select v-model="mutationType">
                <option v-for="opt in mutationOptions" :key="opt.value" :value="opt.value">
                  {{ opt.label }}
                </option>
              </Select>
            </div>

            <div>
              <label class="mb-1 block text-xs font-medium text-muted uppercase tracking-wide">Valuta</label>
              <Select v-model="currency">
                <option v-for="v in VALUTA_OPTIONS" :key="v.value" :value="v.value">{{ v.label }}</option>
              </Select>
            </div>

            <div>
              <label class="mb-1 block text-xs font-medium text-muted uppercase tracking-wide">
                Nilai <span v-if="currency !== 'IDR'" class="text-subtle">({{ currency }})</span>
                <span class="text-red-500">*</span>
              </label>
              <AmountInput v-model="nominal" />
            </div>

            <template v-if="currency !== 'IDR'">
              <div>
                <label class="mb-1 block text-xs font-medium text-muted uppercase tracking-wide">Kurs (ke IDR)</label>
                <Input
                  v-model.number="rate"
                  type="number"
                  min="1"
                  step="1"
                  placeholder="Contoh: 15000"
                />
              </div>

              <div class="rounded-lg border border-blue-200 dark:border-blue-500/30 bg-blue-50 p-2.5 dark:bg-blue-900/20">
                <div class="text-2xs text-muted mb-1">Ekuivalen IDR</div>
                <div class="font-mono text-sm font-bold text-blue-700 dark:text-blue-400">
                  {{ equivalent.toLocaleString('id-ID') }}
                </div>
                <div class="mt-1 text-2xs text-subtle">
                  {{ (nominal ?? 0).toLocaleString('id-ID') }} × {{ rate.toLocaleString('id-ID') }}
                </div>
              </div>
            </template>

            <div>
              <label class="mb-1 block text-xs font-medium text-muted uppercase tracking-wide">Keterangan</label>
              <Input
                v-model="description"
                placeholder="Opsional"
              />
            </div>

            <!-- Summary preview -->
            <div v-if="nominal" class="rounded-lg border border-border bg-surface p-2.5 text-xs">
              <div class="flex justify-between text-muted">
                <span>Mutasi</span>
                <span :class="mutationType === 'D' ? 'font-semibold text-emerald-700 dark:text-emerald-300' : 'font-semibold text-red-600 dark:text-red-400'">
                  {{ mutationType === 'D' ? 'Debet' : 'Kredit' }}
                </span>
              </div>
              <div class="mt-1 flex justify-between">
                <span class="text-muted">IDR</span>
                <span class="font-mono font-bold text-foreground">
                  {{ equivalent.toLocaleString('id-ID') }}
                </span>
              </div>
            </div>
          </div><!-- end nominal panel -->

        </div><!-- end drawer body -->

        <!-- Drawer footer -->
        <div class="flex justify-end gap-2 border-t border-border px-4 py-2.5">
          <Button variant="outline" size="sm" @click="emit('close')">Batal</Button>
          <Button variant="success" size="sm" @click="save">Simpan Detail</Button>
        </div>
      </aside>
    </div>
  </Transition>
</template>
