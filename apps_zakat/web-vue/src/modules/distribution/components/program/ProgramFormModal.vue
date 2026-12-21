<script setup lang="ts">
import Button from '@/shared/components/Button.vue'
import Modal from '@/shared/components/Modal.vue'
import DateField from '@/shared/components/DateField.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import Input from '@/shared/components/Input.vue'
import type { LookupItem, ProgramForm, ProgramMode } from './types'

defineProps<{
  title: string
  mode: ProgramMode
  modalMode: 'create' | 'edit'
  modalLoading: boolean
  modalError: string | null
  form: ProgramForm
  productOptions: LookupItem[]
  mustahiqOptions: LookupItem[]
}>()
defineEmits<{ close: []; save: []; search: [value: string] }>()
</script>

<template>
  <Modal max-width="max-w-2xl" @close="$emit('close')">
    <template #header>
      <h2 class="text-base font-semibold">{{ modalMode === 'create' ? 'Tambah' : 'Ubah' }} {{ title }}</h2>
    </template>

    <div v-if="modalLoading" class="py-8 text-center text-muted-foreground text-sm">Memuat data...</div>
    <div v-else class="space-y-4">
      <div v-if="modalError" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ modalError }}</div>

      <div class="grid grid-cols-2 gap-4">
        <!-- Mustahiq -->
        <div class="col-span-2">
          <label class="block text-xs font-medium mb-1 text-muted">Mustahiq <span class="text-red-500">*</span></label>
          <SearchSelect
            v-model="form.mustahiq_id"
            :options="mustahiqOptions"
            placeholder="Pilih mustahiq..."
                @search="mode === 'N' && $emit('search', $event)"
          />
        </div>

        <!-- Program -->
        <div class="col-span-2">
          <label class="block text-xs font-medium mb-1 text-muted">Nama Program <span class="text-red-500">*</span></label>
          <SearchSelect
            v-model="form.product_id"
            :options="productOptions"
            placeholder="Pilih jenis program..."
          />
        </div>

        <!-- Nama Detail -->
        <div class="col-span-2">
          <label class="block text-xs font-medium mb-1 text-muted">Nama Program Detail / Keterangan <span class="text-red-500">*</span></label>
          <Input size="sm" class="w-full"
            v-model="form.program_detail_name"
            type="text"
            :placeholder="mode === 'R' ? 'Contoh: Beasiswa SD Kelas 3' : 'Contoh: Bantuan Sembako Ramadhan RT 03'"
          />
        </div>

        <!-- Nominal -->
        <div>
          <label class="block text-xs font-medium mb-1 text-muted">Nominal (Rp) <span class="text-red-500">*</span></label>
          <Input size="sm" class="w-full"
            v-model="form.distribution_amount"
            type="number"
            min="0"
            step="1000"
            placeholder="0"
          />
        </div>

        <!-- Proposal ID (optional) -->
        <div>
          <label class="block text-xs font-medium mb-1 text-muted">ID Proposal (opsional)</label>
          <Input size="sm" class="w-full"
            v-model="form.proposal_id"
            type="number"
            min="1"
            placeholder="Nomor proposal"
          />
        </div>

        <!-- Tanggal Mulai -->
        <div>
          <label class="block text-xs font-medium mb-1 text-muted">{{ mode === 'R' ? 'Tanggal Mulai' : 'Tanggal Program' }} <span class="text-red-500">*</span></label>
          <DateField v-model="form.date_start" class="w-full" />
        </div>

        <!-- Tanggal Selesai -->
        <div>
          <label class="block text-xs font-medium mb-1 text-muted">Tanggal Selesai <span v-if="mode === 'R'" class="text-red-500">*</span><span v-else>(opsional)</span></label>
          <DateField v-model="form.date_end" class="w-full" :min="form.date_start || undefined" />
        </div>
      </div>
    </div>

    <template #footer>
      <div class="flex justify-end gap-2">
        <Button variant="outline" size="sm" @click="$emit('close')">Batal</Button>
        <Button size="sm" :disabled="modalLoading" @click="$emit('save')">
          {{ modalLoading ? 'Menyimpan...' : 'Simpan' }}
        </Button>
      </div>
    </template>
  </Modal>
</template>
