<script setup lang="ts">
import { X } from 'lucide-vue-next'

import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import Select from '@/shared/components/Select.vue'
import { dmy } from '@/shared/utils/date'
import { formatIdr } from '@/shared/utils/format'

import { useRealizationForm } from './useRealizationForm'

const props = defineProps<{
  apiPrefix: string
  pageTitle: string
}>()

const emit = defineEmits<{ saved: [] }>()

const {
  showForm, formMode, formLoading, form,
  memoLookup, memoSearch, memoLoading, selectedMemo,
  totalMemoAmount, totalRealizationAmount,
  openCreate, openEdit, openView, selectMemo, removeDetail, save,
} = useRealizationForm(props.apiPrefix, () => emit('saved'))

defineExpose({ openCreate, openEdit, openView })
</script>

<template>
  <Modal
    v-model:open="showForm"
    :title="formMode === 'create' ? `Tambah ${pageTitle}` : formMode === 'edit' ? `Edit ${pageTitle}` : `Lihat ${pageTitle}`"
    size="2xl"
  >
    <div v-if="formLoading && formMode !== 'create'" class="flex items-center justify-center py-12 text-subtle">
      Memuat data...
    </div>
    <div v-else class="space-y-6">
      <!-- Header fields -->
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div>
          <label class="mb-1 block text-xs font-medium text-secondary">Tanggal Realisasi <span class="text-red-500">*</span></label>
          <DateField v-model="form.realization_date" :disabled="formMode === 'view'" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium text-secondary">Status Piutang <span class="text-red-500">*</span></label>
          <Select class="w-full"
            v-model="form.status_receivables"
            :disabled="formMode === 'view'"
          >
            <option value="T">Tidak</option>
            <option value="Y">Ya</option>
          </Select>
        </div>
      </div>

      <!-- Description & Location -->
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div>
          <label class="mb-1 block text-xs font-medium text-secondary">Deskripsi <span class="text-red-500">*</span></label>
          <Input class="w-full"
            v-model="form.realization_description"
            :disabled="formMode === 'view'"
            placeholder="Deskripsi realisasi..."
          />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium text-secondary">Lokasi <span class="text-red-500">*</span></label>
          <Input class="w-full"
            v-model="form.realization_location"
            :disabled="formMode === 'view'"
            placeholder="Lokasi realisasi..."
          />
        </div>
      </div>

      <!-- Memo Picker -->
      <div v-if="formMode !== 'view'" class="rounded border border-dashed border-border-strong p-4 space-y-3">
        <p class="text-xs font-semibold text-secondary uppercase tracking-wide">Pilih Memo <span class="text-red-500">*</span></p>
        <div>
          <label class="mb-1 block text-xs text-muted">Cari Memo</label>
          <Input class="w-full"
            v-model="memoSearch"
            placeholder="Nomor / perihal memo..."
          />
        </div>

        <!-- Memo Search Results -->
        <div v-if="memoLookup.length > 0 || memoLoading" class="max-h-40 overflow-y-auto rounded border bg-surface text-xs">
          <div v-if="memoLoading" class="px-3 py-2 text-subtle">Mencari...</div>
          <button
            v-for="m in memoLookup.slice(0, 50)"
            :key="m.realization_memo_id"
            class="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-primary/10 transition"
            :class="selectedMemo?.realization_memo_id === m.realization_memo_id ? 'bg-primary/10 font-semibold' : ''"
            @click="selectMemo(m)"
          >
            <span class="flex-1 truncate">{{ m.realization_memo_number }} — {{ dmy(m.realization_memo_date) }}</span>
            <span class="font-mono text-subtle">{{ formatIdr(m.realization_memo_amount ?? 0) }}</span>
          </button>
        </div>

        <p v-if="selectedMemo" class="text-xs text-primary">
          Dipilih: <strong>{{ selectedMemo.realization_memo_number }}</strong>
        </p>
      </div>

      <!-- Memo Info (view mode) -->
      <div v-if="formMode === 'view'" class="rounded border bg-surface-muted px-4 py-3 space-y-1 text-xs">
        <div><span class="text-muted">Nomor Memo:</span> <strong>{{ form.memo_number }}</strong></div>
        <div><span class="text-muted">Tanggal Memo:</span> {{ dmy(form.memo_date) }}</div>
      </div>

      <!-- Employee PJ (only if status_receivables === 'Y') -->
      <div v-if="form.status_receivables === 'Y'" class="grid grid-cols-1 gap-4">
        <div>
          <label class="mb-1 block text-xs font-medium text-secondary">Karyawan PJ Piutang <span class="text-red-500">*</span></label>
          <Input class="w-full"
            v-model="form.employee_id"
            :disabled="formMode === 'view'"
            placeholder="Nama / ID karyawan..."
          />
        </div>
      </div>

      <!-- Detail Realisasi (grid) -->
      <div v-if="form.details.length > 0">
        <p class="mb-2 text-xs font-semibold text-secondary uppercase tracking-wide">Detail Realisasi ({{ form.details.length }})</p>
        <div class="overflow-x-auto rounded border">
          <table class="w-full text-xs">
            <thead class="bg-surface-muted border-b text-2xs uppercase tracking-widest text-muted">
              <tr>
                <th class="px-3 py-2 text-left">Program</th>
                <th class="px-3 py-2 text-left">Mustahiq</th>
                <th class="px-3 py-2 text-left">Sumber Dana</th>
                <th class="px-3 py-2 text-right">Nominal Memo</th>
                <th class="px-3 py-2 text-right">Nominal Realisasi</th>
                <th v-if="formMode !== 'view'" class="px-3 py-2 text-center"></th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="d in form.details"
                :key="d._key"
                class="border-b last:border-0"
              >
                <td class="px-3 py-2">{{ d.program_detail_name || d.product_name }}</td>
                <td class="px-3 py-2 text-muted">{{ d.mustahiq_name }}</td>
                <td class="px-3 py-2 text-muted">{{ d.account_name || d.account_no || '-' }}</td>
                <td class="px-3 py-2 text-right font-mono">{{ formatIdr(d.memo_amount) }}</td>
                <td class="px-3 py-2 text-right font-mono">
                  <template v-if="formMode === 'view'">
                    {{ formatIdr(d.realization_amount) }}
                  </template>
                  <template v-else>
                    <Input class="w-24 text-right"
                      v-model.number="d.realization_amount"
                      type="number"
                      min="0"
                    />
                  </template>
                </td>
                <td v-if="formMode !== 'view'" class="px-3 py-2 text-center">
                  <button aria-label="Hapus baris" class="text-red-400 hover:text-red-600 dark:hover:text-red-400 transition" @click="removeDetail(d._key)">
                    <X aria-hidden="true" class="w-3.5 h-3.5" />
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <!-- Totals -->
        <div class="mt-2 space-y-1 text-xs">
          <div class="flex justify-between px-2">
            <span class="text-secondary">Total Memo:</span>
            <span class="font-mono font-semibold">{{ formatIdr(totalMemoAmount) }}</span>
          </div>
          <div class="flex justify-between px-2 border-t pt-1">
            <span class="text-secondary">Total Realisasi:</span>
            <span class="font-mono font-semibold text-primary">{{ formatIdr(totalRealizationAmount) }}</span>
          </div>
        </div>
      </div>
      <p v-else class="text-xs text-subtle italic">Belum ada detail. Pilih memo terlebih dahulu.</p>
    </div>

    <template #footer>
      <Button variant="outline" @click="showForm = false">{{ formMode === 'view' ? 'Tutup' : 'Batal' }}</Button>
      <Button v-if="formMode !== 'view'" variant="success" :disabled="formLoading" @click="save">
        {{ formLoading ? 'Menyimpan...' : 'Simpan' }}
      </Button>
    </template>
  </Modal>
</template>
