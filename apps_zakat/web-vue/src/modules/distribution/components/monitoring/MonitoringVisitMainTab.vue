<script setup lang="ts">
import DateField from '@/shared/components/DateField.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'

import type {
  MonitoringVisitFormState,
  MustahiqLookupItem,
  ProgramLookupItem,
} from './types'

// Tab 1 — Data Utama (mustahiq, program, alamat, tempat, tanggal).
// `form` adalah state reaktif milik dialog induk; tab ini mengubah field-nya langsung.
defineProps<{
  form: MonitoringVisitFormState
  readonly: boolean
  mustahiqOptions: MustahiqLookupItem[]
  programOptions: ProgramLookupItem[]
  loadingMustahiq: boolean
  loadingPrograms: boolean
}>()

const emit = defineEmits<{
  'search-mustahiq': [search: string]
  'search-programs': [search: string]
  'mustahiq-change': [mustahiqId: number | null]
}>()
</script>

<template>
  <div class="space-y-4 pr-4">
    <!-- Mustahiq -->
    <div class="flex flex-col gap-1">
      <label class="text-sm font-medium text-foreground">Nama Mustahiq <span class="text-red-500">*</span></label>
      <SearchSelect
        v-model="form.mustahiq_id"
        :options="mustahiqOptions.map((m) => ({
          value: m.mustahiq_id,
          label: m.mustahiq_name,
        }))"
        :disabled="readonly || loadingMustahiq"
        placeholder="Pilih atau ketik nama mustahiq..."
        remote
        @search="emit('search-mustahiq', $event)"
        @update:model-value="emit('mustahiq-change', $event)"
      />
    </div>

    <!-- Program Penyaluran -->
    <div class="flex flex-col gap-1">
      <label class="text-sm font-medium text-foreground">Program Penyaluran</label>
      <SearchSelect
        v-model="form.mustahiq_product_id"
        :options="programOptions.map((p) => ({
          value: p.mustahiq_product_id,
          label: `${p.mustahiq_product_name || '–'} - ${p.program_name || '–'}`,
        }))"
        :disabled="readonly || !form.mustahiq_id || loadingPrograms"
        placeholder="Pilih atau ketik nama program..."
        remote
        @search="emit('search-programs', $event)"
      />
    </div>

    <!-- Alamat -->
    <div class="flex flex-col gap-1">
      <label class="text-sm font-medium text-foreground">Alamat <span class="text-red-500">*</span></label>
      <textarea class="w-full rounded-md border border-border-strong bg-surface px-3 py-2 text-sm text-foreground placeholder:text-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        v-model="form.visit_address"
        :disabled="readonly"
        maxlength="200"
        rows="2"
        placeholder="Masukkan alamat..."
      />
      <span class="text-2xs text-muted-foreground">{{ form.visit_address.length }}/200</span>
    </div>

    <!-- Tempat Pertemuan -->
    <div class="flex flex-col gap-1">
      <label class="text-sm font-medium text-foreground">Tempat Pertemuan <span class="text-red-500">*</span></label>
      <textarea class="w-full rounded-md border border-border-strong bg-surface px-3 py-2 text-sm text-foreground placeholder:text-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        v-model="form.visit_location"
        :disabled="readonly"
        maxlength="200"
        rows="2"
        placeholder="Masukkan tempat pertemuan..."
      />
      <span class="text-2xs text-muted-foreground">{{ form.visit_location.length }}/200</span>
    </div>

    <!-- Tanggal Pelaksanaan -->
    <div class="flex flex-col gap-1">
      <label class="text-sm font-medium text-foreground">Tanggal Pelaksanaan <span class="text-red-500">*</span></label>
      <DateField v-model="form.visit_date" :disabled="readonly" />
    </div>
  </div>
</template>
