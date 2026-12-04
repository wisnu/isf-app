<script setup lang="ts">
import { Plus, X } from 'lucide-vue-next'

import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import { formatIdr } from '@/shared/utils/format'

import { useMemoForm } from './useMemoForm'

const props = defineProps<{
  apiPrefix: string
  pageTitle: string
  /** Judul kotak pemilih program, mis. "Tambah Program" / "Tambah Program Non Rutin". */
  pickerHeading: string
  /** Label pencarian program, mis. "Cari Program Rutin". */
  searchLabel: string
}>()

const emit = defineEmits<{ saved: [] }>()

const {
  showForm, formMode, formLoading, form,
  programSearch, programLoading, selectedProgram, addAmount,
  filteredLookup, totalAmount,
  openCreate, openEdit, selectProgram, addProgramToDetail, removeDetail, save,
} = useMemoForm(props.apiPrefix, () => emit('saved'))

defineExpose({ openCreate, openEdit })
</script>

<template>
  <Modal v-model:open="showForm" :title="formMode === 'create' ? `Tambah ${pageTitle}` : `Edit ${pageTitle}`" size="xl">
    <div v-if="formLoading && formMode === 'edit'" class="flex items-center justify-center py-12 text-subtle">
      Memuat data...
    </div>
    <div v-else class="space-y-6">
      <!-- Header fields -->
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div>
          <label class="mb-1 block text-xs font-medium text-secondary">Nomor Memo <span class="text-red-500">*</span></label>
          <Input class="w-full"
            v-model="form.memo_number"
            placeholder="contoh: MAI.DPNY/00001/2026"
          />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium text-secondary">Tanggal Memo <span class="text-red-500">*</span></label>
          <DateField v-model="form.memo_date" class="w-full" />
        </div>
        <div class="md:col-span-2">
          <label class="mb-1 block text-xs font-medium text-secondary">Perihal <span class="text-red-500">*</span></label>
          <Input class="w-full"
            v-model="form.memo_subject"
            placeholder="Perihal memo..."
          />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium text-secondary">Dari <span class="text-red-500">*</span></label>
          <Input class="w-full"
            v-model="form.memo_from"
            placeholder="Pengirim memo"
          />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium text-secondary">Kepada <span class="text-red-500">*</span></label>
          <Input class="w-full"
            v-model="form.memo_to"
            placeholder="Penerima memo"
          />
        </div>
      </div>

      <!-- Total -->
      <div class="flex items-center gap-2 rounded bg-surface-muted border px-4 py-2">
        <span class="text-xs text-muted">Total Pencairan:</span>
        <span class="font-mono font-semibold text-sm text-primary">{{ formatIdr(totalAmount) }}</span>
      </div>

      <!-- Program Picker -->
      <div class="rounded border border-dashed border-border-strong p-4 space-y-3">
        <p class="text-xs font-semibold text-secondary uppercase tracking-wide">{{ pickerHeading }}</p>
        <div class="flex flex-wrap gap-2 items-end">
          <div class="flex-1 min-w-[200px]">
            <label class="mb-1 block text-xs text-muted">{{ searchLabel }}</label>
            <Input class="w-full"
              v-model="programSearch"
              placeholder="Nama program / mustahiq..."
            />
          </div>
          <div class="w-32">
            <label class="mb-1 block text-xs text-muted">Nominal</label>
            <Input class="w-full"
              v-model.number="addAmount"
              type="number"
              min="0"
            />
          </div>
          <Button
            size="sm"
            variant="outline"
            class="gap-1 h-9 text-xs"
            :disabled="!selectedProgram"
            @click="addProgramToDetail"
          >
            <Plus class="w-3 h-3" />
            Tambah
          </Button>
        </div>

        <!-- Program Search Results -->
        <div v-if="filteredLookup.length > 0 || programLoading" class="max-h-40 overflow-y-auto rounded border bg-surface text-xs">
          <div v-if="programLoading" class="px-3 py-2 text-subtle">Mencari...</div>
          <button
            v-for="p in filteredLookup.slice(0, 50)"
            :key="p.mustahiq_product_id"
            class="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-primary/10 transition"
            :class="selectedProgram?.mustahiq_product_id === p.mustahiq_product_id ? 'bg-primary/10 font-semibold' : ''"
            @click="selectProgram(p)"
          >
            <span class="flex-1 truncate">{{ p.product_name }} — {{ p.mustahiq_name }}</span>
            <span class="font-mono text-subtle">{{ formatIdr(p.distribution_amount ?? 0) }}</span>
          </button>
        </div>
        <p v-if="selectedProgram" class="text-xs text-primary">
          Dipilih: <strong>{{ selectedProgram.product_name }}</strong> ({{ selectedProgram.mustahiq_name }})
        </p>
      </div>

      <!-- Detail Table -->
      <div v-if="form.details.length > 0">
        <p class="mb-2 text-xs font-semibold text-secondary uppercase tracking-wide">Daftar Program ({{ form.details.length }})</p>
        <div class="overflow-x-auto rounded border">
          <table class="w-full text-xs">
            <thead class="bg-surface-muted border-b text-2xs uppercase tracking-widest text-muted">
              <tr>
                <th class="px-3 py-2 text-left">Program</th>
                <th class="px-3 py-2 text-left">Mustahiq</th>
                <th class="px-3 py-2 text-right">Nominal</th>
                <th class="px-3 py-2 text-center"></th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="d in form.details"
                :key="d._key"
                class="border-b last:border-0"
              >
                <td class="px-3 py-2">{{ d.product_name }}</td>
                <td class="px-3 py-2 text-muted">{{ d.mustahiq_name }}</td>
                <td class="px-3 py-2 text-right">
                  <Input class="w-28 text-right"
                    v-model.number="d.amount"
                    type="number"
                    min="0"
                  />
                </td>
                <td class="px-3 py-2 text-center">
                  <button aria-label="Hapus baris" class="text-red-400 hover:text-red-600 dark:hover:text-red-400 transition" @click="removeDetail(d._key)">
                    <X aria-hidden="true" class="w-3.5 h-3.5" />
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <p v-else class="text-xs text-subtle italic">Belum ada program yang ditambahkan.</p>
    </div>

    <template #footer>
      <Button variant="outline" @click="showForm = false">Batal</Button>
      <Button variant="success" :disabled="formLoading" @click="save">
        {{ formLoading ? 'Menyimpan...' : 'Simpan' }}
      </Button>
    </template>
  </Modal>
</template>
