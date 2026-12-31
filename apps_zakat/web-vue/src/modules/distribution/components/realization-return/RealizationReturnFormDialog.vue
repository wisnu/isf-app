<script setup lang="ts">
import { computed, shallowRef, watch } from 'vue'
import Dialog from 'primevue/dialog'
import TabView from 'primevue/tabview'
import TabPanel from 'primevue/tabpanel'

import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

import RealizationReturnCostTab from './RealizationReturnCostTab.vue'
import RealizationReturnDetailTab from './RealizationReturnDetailTab.vue'
import RealizationReturnSummary from './RealizationReturnSummary.vue'
import RealizationSearchDialog from './RealizationSearchDialog.vue'
import { API_PREFIX } from './helpers'
import { useRealizationReturnForm } from './useRealizationReturnForm'
import { useReturnCostItems } from './useReturnCostItems'
import type { FormMode, RealizationLookup, RealizationReturnDetail } from './types'

const props = defineProps<{
  mode: FormMode
  /** Detail pengembalian yang dipilih (dipakai mode edit). */
  detail: RealizationReturnDetail | null
}>()

const visible = defineModel<boolean>('visible', { required: true })

const emit = defineEmits<{ saved: [] }>()

const toast = useToast()
const saving = shallowRef(false)
const showSearch = shallowRef(false)

const {
  form,
  totalReturn,
  totalCost,
  totalBalance,
  balanceOk,
  resetForm,
  populateFormFromDetail,
  addCostRow,
  removeCostRow,
  applyRealization,
  validateForm,
  buildPayload,
} = useRealizationReturnForm()
const { costItemOptions, loadCostItems, onCostItemSelect } = useReturnCostItems()

const isReadOnly = computed(() => props.mode === 'view')

const header = computed(() =>
  props.mode === 'create'
    ? 'Tambah Pengembalian Realisasi'
    : props.mode === 'edit'
      ? 'Ubah Pengembalian Realisasi'
      : 'Detail Pengembalian Realisasi',
)

// Siapkan form saat dialog dibuka. Mode view diisi dari detail yang sama dengan edit
// (sebelumnya tidak menyentuh form → menampilkan isi kosong / data baris sebelumnya).
watch(visible, (open) => {
  if (!open) return
  if (props.mode === 'create') {
    resetForm()
    loadCostItems()
  } else if ((props.mode === 'edit' || props.mode === 'view') && props.detail) {
    loadCostItems()
    populateFormFromDetail(props.detail)
  }
})

async function onSelectRealization(r: RealizationLookup) {
  showSearch.value = false
  await applyRealization(r)
}

async function saveForm() {
  if (saving.value || !visible.value) return
  const errors = validateForm()
  if (errors.length > 0) {
    toast.add({ severity: 'error', summary: 'Validasi Gagal', detail: errors.join('; '), life: 6000 })
    return
  }

  saving.value = true
  try {
    const payload = buildPayload()

    if (props.mode === 'create') {
      await api.post(API_PREFIX, payload)
      toast.add({ severity: 'success', summary: 'Berhasil', detail: 'Pengembalian realisasi berhasil ditambahkan', life: 3000 })
    } else if (props.mode === 'edit' && props.detail) {
      await api.put(`${API_PREFIX}/${props.detail.return_id}`, payload)
      toast.add({ severity: 'success', summary: 'Berhasil', detail: 'Pengembalian realisasi berhasil diperbarui', life: 3000 })
    }

    visible.value = false
    emit('saved')
  } catch (e) {
    toast.add({
      severity: 'error',
      summary: 'Gagal Menyimpan',
      detail: e instanceof ApiError ? e.message : 'Terjadi kesalahan',
      life: 5000,
    })
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Dialog
    v-model:visible="visible"
    :header="header"
    modal
    :style="{ width: '900px', maxWidth: '98vw' }"
    :closable="!saving"
  >
    <!-- Header fields -->
    <div class="grid grid-cols-2 gap-4 mb-4">
      <div class="flex flex-col gap-1">
        <label class="text-xs font-medium text-secondary">Tgl Transaksi Pengembalian <span class="text-red-500">*</span></label>
        <DateField v-model="form.return_date" :disabled="isReadOnly" />
      </div>
      <div class="flex flex-col gap-1">
        <label class="text-xs font-medium text-secondary">Keterangan Pengembalian <span class="text-red-500">*</span></label>
        <Input size="sm" class="w-full"
          v-model="form.return_description"
          :disabled="isReadOnly"
          placeholder="Keterangan..."
        />
      </div>

      <RealizationReturnSummary
        :form="form"
        :readonly="isReadOnly"
        :total-return="totalReturn"
        :total-cost="totalCost"
        :total-balance="totalBalance"
        :balance-ok="balanceOk"
        @pick-realization="showSearch = true"
      />
    </div>

    <!-- Tabs -->
    <TabView v-if="form.realization_id">
      <TabPanel :value="0" header="Detail Realisasi">
        <RealizationReturnDetailTab :details="form.details" :readonly="isReadOnly" />
      </TabPanel>

      <TabPanel :value="1" header="Rincian Biaya">
        <RealizationReturnCostTab
          :costs="form.costs"
          :readonly="isReadOnly"
          :cost-item-options="costItemOptions"
          @add="addCostRow"
          @remove="removeCostRow"
          @select-cost-item="onCostItemSelect"
        />
      </TabPanel>
    </TabView>

    <div v-else class="py-6 text-center text-sm text-subtle italic">
      Pilih data realisasi terlebih dahulu untuk mengisi detail pengembalian
    </div>

    <!-- Dialog footer -->
    <template #footer>
      <div class="flex justify-end gap-2">
        <Button variant="outline" @click="visible = false" :disabled="saving">Tutup</Button>
        <Button
          v-if="!isReadOnly"
          :loading="saving"
          @click="saveForm"
        >
          Simpan
        </Button>
      </div>
    </template>
  </Dialog>

  <RealizationSearchDialog v-model:visible="showSearch" @select="onSelectRealization" />
</template>
