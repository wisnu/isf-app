<script setup lang="ts">
import { Plus, X } from 'lucide-vue-next'
import { onMounted, reactive, ref, shallowRef, useId } from 'vue'

import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

const dialogTitleId1 = useId()

// ── Types ─────────────────────────────────────────────────────────────────────

interface BudgetPeriod {
  period_id: number
  period_value: number
  /** 'T' = buka, 'F' = tutup */
  is_open: string
  /** jumlah periode bulan (anak) */
  child_count: number
}

// ── State ─────────────────────────────────────────────────────────────────────

const toast = useToast()

const periods = ref<BudgetPeriod[]>([])
const loading = shallowRef(false)

const modalOpen = shallowRef(false)
const submitting = shallowRef(false)

const form = reactive({
  period_year: new Date().getFullYear(),
})

// ── Load data ─────────────────────────────────────────────────────────────────

async function loadPeriods() {
  loading.value = true
  try {
    const res = await api.get<{ data: BudgetPeriod[] }>('/api/finance/budget/parameter/periods')
    periods.value = (res.data ?? []).sort((a, b) => b.period_value - a.period_value)
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat periode anggaran')
  } finally {
    loading.value = false
  }
}

// ── Modal handlers ────────────────────────────────────────────────────────────

function openAdd() {
  form.period_year = new Date().getFullYear() + 1
  modalOpen.value = true
}

function closeModal() {
  modalOpen.value = false
}

// ── Submit ────────────────────────────────────────────────────────────────────

async function submitForm() {
  if (!form.period_year || form.period_year < 2000 || form.period_year > 2099) {
    toast.error('Tahun harus antara 2000-2099')
    return
  }

  submitting.value = true
  try {
    // BFF menerima tahun lewat query (?year=), bukan body
    await api.post(`/api/finance/budget/parameter/periods?year=${form.period_year}`, {})

    toast.success(`Periode ${form.period_year} berhasil ditambahkan dengan 12 bulan`)
    closeModal()
    loadPeriods()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal menambah periode')
  } finally {
    submitting.value = false
  }
}

onMounted(loadPeriods)
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Periode Anggaran" subtitle="Daftar tahun anggaran dan bulan-bulannya">
      <template #actions>
        <Button size="sm" data-guide="budget-period.add" @click="openAdd">
          <Plus aria-hidden="true" class="w-3.5 h-3.5" /> Tambah Tahun
        </Button>
      </template>
    </PageHeader>

    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div data-guide="budget-period.count" class="px-4 py-2 border-b border-border text-xs text-muted tabular-nums">
        <template v-if="loading">Memuat…</template>
        <template v-else>{{ periods.length }} tahun anggaran · {{ periods.filter((p) => p.is_open === 'T').length }} terbuka</template>
      </div>

      <!-- Table -->
      <div class="overflow-x-auto">
        <table data-guide="budget-period.table" class="data-table">
          <thead>
            <tr>
              <th class="text-center w-24">Tahun</th>
              <th>Status</th>
              <th class="text-center">Jumlah Bulan</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td colspan="3" class="py-8 text-center text-muted">Memuat...</td>
            </tr>
            <tr v-else-if="periods.length === 0">
              <td colspan="3" class="py-8 text-center text-muted italic">
                Belum ada periode anggaran. Tambahkan tahun anggaran baru.
              </td>
            </tr>
            <tr
              v-for="period in periods"
              :key="period.period_id"
            >
              <td class="text-center font-semibold tabular-nums">{{ period.period_value }}</td>
              <td>
                <span
                  class="inline-block text-2xs font-semibold px-1.5 py-px rounded"
                  :class="period.is_open === 'T' ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300' : 'bg-surface-muted text-muted'"
                >
                  {{ period.is_open === 'T' ? 'Buka' : 'Tutup' }}
                </span>
              </td>
              <td class="text-center tabular-nums" :class="period.child_count === 12 ? '' : 'text-warning font-medium'">
                {{ period.child_count }} bulan
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Modal -->
    <Teleport to="body">
      <div
        v-if="modalOpen"
        class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
        @click.self="closeModal"
      >
        <div role="dialog" aria-modal="true" :aria-labelledby="dialogTitleId1" class="w-full max-w-sm rounded-xl border border-border bg-surface shadow-xl flex flex-col">
          <!-- Header -->
          <div class="flex items-center justify-between border-b border-border px-6 py-4">
            <div>
              <h2 :id="dialogTitleId1" class="text-base font-semibold">Tambah Periode Baru</h2>
              <p class="text-xs mt-0.5 text-muted">
                Akan otomatis membuat 12 bulan untuk tahun tersebut
              </p>
            </div>
            <button aria-label="Tutup"
              type="button"
              class="rounded-lg p-1.5 text-muted hover:bg-background transition-colors"
              @click="closeModal"
            >
              <X aria-hidden="true" class="w-4 h-4" />
            </button>
          </div>

          <!-- Body -->
          <div class="px-6 py-5">
            <div>
              <label class="mb-1.5 block text-sm font-medium">
                Tahun <span class="text-red-500">*</span>
              </label>
              <Input
                v-model.number="form.period_year"
                type="number"
                min="2000"
                max="2099"
                placeholder="mis. 2025"
                class="tabular-nums"
              />
            </div>
          </div>

          <!-- Footer -->
          <div class="border-t border-border px-6 py-3 flex justify-end gap-2">
            <Button variant="outline" size="sm" :disabled="submitting" @click="closeModal">
              Batal
            </Button>
            <Button size="sm" :disabled="submitting" @click="submitForm">
              {{ submitting ? 'Menambah...' : 'Tambah Periode' }}
            </Button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>
